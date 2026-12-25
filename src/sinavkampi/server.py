"""The local web server: a JSON API and the static interface, on 127.0.0.1 only."""

import asyncio
import json
import threading
from collections.abc import AsyncIterator, Iterator
from dataclasses import asdict
from itertools import groupby
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints
from starlette.concurrency import iterate_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from sinavkampi.answering import answer
from sinavkampi.config import LOOPBACK_HOSTS, Settings, is_cloud_name
from sinavkampi.examroom import ExamRoom, WrongState
from sinavkampi.library import Library
from sinavkampi.ollama import ModelUnavailable, Ollama
from sinavkampi.reading import UnreadablePdf, highlight_rects, page_ratios, render_page
from sinavkampi.store import Document, Store
from sinavkampi.types import Evidence, Hit

WEB = Path(__file__).parent / "web"
SAMPLE = Path(__file__).parents[2] / "sample" / "olasiligin-temelleri.pdf"
SAMPLE_TITLE = "Olasılığın Temelleri"
UPLOAD_LIMIT = 100 * 1024 * 1024
PASSAGES = 6

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self'; "
        "connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
}


class SameOriginOnly:
    """Other websites open in the same browser must not be able to use this server."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = {name.decode(): value.decode("latin-1") for name, value in scope["headers"]}
        origin = headers.get("origin")
        foreign = origin is not None and urlsplit(origin).netloc != headers.get("host")
        if foreign or headers.get("sec-fetch-site") == "cross-site":
            return await JSONResponse({"detail": "foreign_origin"}, 403)(scope, receive, send)

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                extra = [(k.lower().encode(), v.encode()) for k, v in SECURITY_HEADERS.items()]
                message["headers"] = [*message["headers"], *extra]
            await send(message)

        await self.app(scope, receive, send_with_headers)


class Ask(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)]


class NewExam(BaseModel):
    count: int = Field(ge=1, le=20)
    kinds: set[Literal["choice", "short"]] = Field(min_length=1)


class Given(BaseModel):
    given: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class Review(BaseModel):
    correct: bool


class ModelChoice(BaseModel):
    chat_model: str = Field(min_length=1, max_length=200)


def create_app(settings: Settings, llm: Ollama | None = None) -> FastAPI:
    store = Store(settings.data_dir / "sinav-kampi.db")
    chosen = store.get_setting("chat_model")
    chat_model = chosen if chosen and not is_cloud_name(chosen) else settings.chat_model
    llm = llm or Ollama(settings.ollama_url, chat_model, settings.embed_model)
    library = Library(settings, store, llm.embed_documents)
    exams = ExamRoom(store, library, llm)

    exams.resume()
    for document in store.list_documents():
        if document.status == "preparing":
            _in_background(library.prepare, document.id)

    app = FastAPI(title="Sınav kampı", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(SameOriginOnly)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=sorted(LOOPBACK_HOSTS))
    app.include_router(_routes(settings, store, library, exams, llm), prefix="/api")
    app.mount("/", StaticFiles(directory=WEB, html=True))

    @app.exception_handler(KeyError)
    async def missing(request: Request, error: KeyError):
        return JSONResponse({"detail": "not_found"}, 404)

    @app.exception_handler(WrongState)
    async def wrong_state(request: Request, error: WrongState):
        return JSONResponse({"detail": "wrong_state"}, 409)

    return app


def _in_background(work, *args) -> None:
    threading.Thread(target=work, args=args, daemon=True).start()


def _routes(
    settings: Settings, store: Store, library: Library, exams: ExamRoom, llm: Ollama
) -> APIRouter:
    api = APIRouter()

    def ready_document(doc_id: str) -> Document:
        document = store.get_document(doc_id)
        if document is None:
            raise HTTPException(404, "not_found")
        if document.status != "ready":
            raise HTTPException(409, "not_ready")
        return document

    def with_rects(doc_id: str, evidence: Evidence | dict) -> dict:
        data = evidence if isinstance(evidence, dict) else asdict(evidence)
        path = library.file_path(doc_id)
        rects = highlight_rects(path, data["page"], data["start"], data["end"])
        return {**data, "rects": [asdict(rect) for rect in rects]}

    def exam_view(exam_id: int) -> dict:
        view = exams.view(exam_id)
        for question in view["questions"]:
            if "evidence" in question:
                question["evidence"] = with_rects(view["doc_id"], question["evidence"])
        return view

    def last_finished(doc_id: str):
        return next((e for e in store.list_exams(doc_id) if e.status == "finished"), None)

    def summary(document: Document) -> dict:
        last = last_finished(document.id)
        return {**asdict(document), "last_exam": exams.score(last) if last else None}

    def add(source: bytes, file_name: str, title: str | None = None) -> dict:
        doc_id = library.add_pdf(source, file_name, title)
        _in_background(library.prepare, doc_id)
        return {"id": doc_id}

    @api.get("/status")
    def status() -> dict:
        found = llm.status()
        # Embedding models cannot chat, so they are not offered as a language model.
        found["models"] = sorted(name for name in found["models"] if "embed" not in name)
        return {**found, "chat_model": llm.chat_model, "embed_model": llm.embed_model}

    @api.put("/settings")
    def choose_model(choice: ModelChoice) -> dict:
        if choice.chat_model not in llm.status()["models"]:
            raise HTTPException(409, "model_missing")
        llm.chat_model = choice.chat_model
        store.set_setting("chat_model", choice.chat_model)
        return {"chat_model": choice.chat_model}

    @api.get("/docs")
    def documents() -> list[dict]:
        return [summary(document) for document in store.list_documents()]

    @api.post("/docs", status_code=201)
    def upload(file: UploadFile) -> dict:
        if (file.size or 0) > UPLOAD_LIMIT:
            raise HTTPException(413, "too_large")
        source = file.file.read()
        if b"%PDF-" not in source[:1024]:
            raise HTTPException(415, "not_pdf")
        return add(source, file.filename or "")

    @api.post("/docs/sample", status_code=201)
    def add_sample() -> dict:
        if not SAMPLE.exists():
            raise HTTPException(404, "not_found")
        return add(SAMPLE.read_bytes(), SAMPLE.name, SAMPLE_TITLE)

    @api.get("/docs/{doc_id}")
    def document(doc_id: str) -> dict:
        found = ready_document(doc_id)
        if not found.embedded and llm.status()["embed_ready"]:
            _in_background(library.embed_missing, doc_id)
        path = library.file_path(doc_id)
        last = last_finished(doc_id)
        headings = [(c.heading, c.page) for c in library.index(doc_id).chunks if c.heading]
        return {
            **summary(found),
            "sheets": [
                {"number": page.number, "status": page.status, "ratio": round(ratio, 5)}
                for page, ratio in zip(library.pages(doc_id), page_ratios(path), strict=True)
            ],
            "outline": [
                {"title": title, "page": next(group)[1]}
                for title, group in groupby(headings, key=lambda item: item[0])
            ],
            "missed": [
                {"exam_id": last.id, "position": position, "page": evidence.page}
                for position, evidence in (exams.missed(last.id) if last else [])
            ],
        }

    @api.delete("/docs/{doc_id}", status_code=204)
    def delete_document(doc_id: str) -> None:
        exams.stop_document(doc_id)
        library.delete(doc_id)

    @api.get("/docs/{doc_id}/pages/{number}/image")
    def page_image(doc_id: str, number: int, w: Annotated[int, Query(ge=200, le=2400)] = 1200):
        if not 1 <= number <= ready_document(doc_id).page_count:
            raise HTTPException(404, "not_found")
        try:
            image = render_page(library.file_path(doc_id), number, w)
        except UnreadablePdf as error:  # this page is damaged
            raise HTTPException(404, "not_found") from error
        return Response(
            image, media_type="image/png", headers={"Cache-Control": "private, max-age=86400"}
        )

    @api.get("/docs/{doc_id}/pages/{number}/text")
    def page_text(doc_id: str, number: int) -> dict:
        if not 1 <= number <= ready_document(doc_id).page_count:
            raise HTTPException(404, "not_found")
        return {"text": library.pages(doc_id)[number - 1].text}

    @api.post("/docs/{doc_id}/ask")
    def ask(doc_id: str, body: Ask, request: Request) -> StreamingResponse:
        ready_document(doc_id)
        stopped = threading.Event()

        def events() -> Iterator[dict]:
            hits = _search(library, llm, doc_id, body.question)
            pages = list(dict.fromkeys(hit.chunk.page for hit in hits))
            # Search by meaning ranks every passage, so without such a rank it did not run.
            keyword_only = all(hit.meaning_rank is None for hit in hits)
            yield {"type": "passages", "pages": sorted(pages), "keyword_only": keyword_only}
            claims, dropped = [], []
            try:
                model = llm.stopped_by(stopped)
                for event in answer(body.question, hits, library.pages(doc_id), model):
                    if stopped.is_set():
                        return
                    if event["type"] == "claim":
                        evidence = with_rects(doc_id, event["evidence"])
                        claims.append({"text": event["text"], "evidence": evidence})
                        yield {**event, "evidence": evidence}
                    elif event["type"] == "dropped":
                        dropped.append({key: event[key] for key in ("text", "quote", "reason")})
                        yield event
                    else:
                        answer_id = store.add_answer(
                            doc_id, body.question, event["status"], claims, dropped, sorted(pages)
                        )
                        saved = store.get_answer(answer_id)
                        yield {**event, "id": saved.id, "n": saved.number}
            except ModelUnavailable as error:
                yield {"type": "error", "code": error.reason}

        async def lines() -> AsyncIterator[str]:
            # The model is read in a worker thread, which nothing can interrupt from outside.
            watcher = asyncio.create_task(_set_when_gone(request, stopped))
            try:
                async for event in iterate_in_threadpool(events()):
                    yield json.dumps(event, ensure_ascii=False) + "\n"
            finally:
                watcher.cancel()

        return StreamingResponse(lines(), media_type="application/x-ndjson")

    @api.get("/docs/{doc_id}/answers")
    def answers(doc_id: str) -> list[dict]:
        """Oldest first."""
        ready_document(doc_id)
        rows = [asdict(row) for row in reversed(store.list_answers(doc_id))]
        for row in rows:
            row["n"] = row.pop("number")
            row["phase"] = "done"
            missing = [claim for claim in row["claims"] if "rects" not in claim["evidence"]]
            for claim in missing:  # saved before boxes were kept with the claim
                claim["evidence"] = with_rects(doc_id, claim["evidence"])
            if missing:
                store.update_claims(row["id"], row["claims"])
        return rows

    @api.delete("/answers/{answer_id}", status_code=204)
    def delete_answer(answer_id: int) -> None:
        store.delete_answer(answer_id)

    @api.get("/docs/{doc_id}/exams")
    def list_exams(doc_id: str) -> list[dict]:
        """Newest first."""
        ready_document(doc_id)
        return [
            {"id": e.id, "status": e.status, "created_at": e.created_at, **exams.score(e)}
            for e in store.list_exams(doc_id)
        ]

    @api.post("/docs/{doc_id}/exams", status_code=201)
    def make_exam(doc_id: str, body: NewExam) -> dict:
        ready_document(doc_id)
        if not library.index(doc_id).chunks:
            raise HTTPException(409, "no_text")
        found = llm.status()
        if not found["chat_ready"]:
            raise HTTPException(503, "model_missing" if found["running"] else "not_running")
        return {"id": exams.start(doc_id, body.count, body.kinds)}

    @api.get("/exams/{exam_id}")
    def exam(exam_id: int) -> dict:
        return exam_view(exam_id)

    @api.put("/exams/{exam_id}/responses/{position}")
    def give_answer(exam_id: int, position: int, body: Given) -> dict:
        exams.answer(exam_id, position, body.given)
        return {"given": body.given}

    @api.post("/exams/{exam_id}/stop")
    def stop_exam(exam_id: int) -> dict:
        exams.stop(exam_id)
        return exam_view(exam_id)

    @api.post("/exams/{exam_id}/finish")
    def finish_exam(exam_id: int) -> dict:
        exams.finish(exam_id)
        return exam_view(exam_id)

    @api.post("/exams/{exam_id}/responses/{position}/review")
    def review_answer(exam_id: int, position: int, body: Review) -> dict:
        exams.review(exam_id, position, body.correct)
        return exam_view(exam_id)

    @api.delete("/exams/{exam_id}", status_code=204)
    def delete_exam(exam_id: int) -> None:
        exams.delete(exam_id)

    return api


async def _set_when_gone(request: Request, stopped: threading.Event) -> None:
    """Set the event when the browser closes the connection, as "stop" does."""
    while (await request.receive())["type"] != "http.disconnect":
        pass
    stopped.set()


def _search(library: Library, llm: Ollama, doc_id: str, question: str) -> list[Hit]:
    """Combined search, or keyword search alone when the embedding model cannot be used."""
    index = library.index(doc_id)
    if index.vectors is not None:
        try:
            return index.search(question, "combined", PASSAGES, llm.embed_query(question))
        except ModelUnavailable:
            pass
    return index.search(question, "keyword", PASSAGES)
