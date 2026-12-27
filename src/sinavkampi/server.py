"""The local web server: a JSON API and the static interface, on 127.0.0.1 only."""

import asyncio
import copy
import json
import re
import threading
import zlib
from collections.abc import AsyncIterator, Iterator
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints
from starlette.concurrency import iterate_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from sinavkampi.config import LOOPBACK_HOSTS, Settings, is_cloud_name
from sinavkampi.examroom import ExamRoom, WrongState, question_view
from sinavkampi.families import Problem, build, families_of
from sinavkampi.library import Library
from sinavkampi.mathtree import inline
from sinavkampi.ollama import ModelUnavailable, Ollama
from sinavkampi.origins import example_span, with_origins
from sinavkampi.outline import Topic
from sinavkampi.quiz import has_methods, is_worked, materials
from sinavkampi.reading import Page, UnreadablePdf, highlight_rects, page_ratios, render_page
from sinavkampi.route import asked_about, route, wants_example
from sinavkampi.store import Document, Store
from sinavkampi.studio import Studio
from sinavkampi.textnorm import fold
from sinavkampi.tutor import reply as tutor_reply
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
                # Ask before reusing, so that an updated app is not mixed with old files.
                if not any(name.lower() == b"cache-control" for name, _ in message["headers"]):
                    extra.append((b"cache-control", b"no-cache"))
                message["headers"] = [*message["headers"], *extra]
            await send(message)

        await self.app(scope, receive, send_with_headers)


class Ask(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)]
    topic: int | None = None  # the topic open on the page, if any


class NewExam(BaseModel):
    count: int = Field(ge=1, le=20)
    level: Literal["easy", "medium", "hard"] = "medium"


class Given(BaseModel):
    given: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class Review(BaseModel):
    correct: bool


class ModelChoice(BaseModel):
    chat_model: str = Field(min_length=1, max_length=200)


def solved_elsewhere(topics: list, topic: int, lesson: dict) -> list[dict]:
    """A lesson that states formulas and works none of them: the worked examples the note puts
    right after it."""
    sections = lesson["sections"]
    if topics[topic].kind != "concept" or any(s["solution"] for s in sections):
        return []
    if not any(s["formulas"] for s in sections):
        return []
    found = []
    for later in topics[topic + 1 : topic + 4]:
        if later.kind != "example":
            break
        found.append({"id": later.id, "title": later.title, "page": later.pages[0]})
    return found


def app_examples(title: str, note: str, seed: int, language: str) -> list[Problem]:
    """The app's own worked examples of the methods a topic is about, built by code."""
    return [
        build(f.key, f.shows[0], seed, language, f.shows[1]) for f in families_of(title, note)[:2]
    ]


_PROCESS_ROW = re.compile(
    r"(P\d): (?:geliş (\d+), işlemci süresi (\d+|x)(?:, öncelik (\d+))?"
    r"|arrives at (\d+), burst (\d+|x)(?:, priority (\d+))?)"
)


def paragraph(text: str) -> list | dict:
    """A paragraph of a question as the page draws it: processes as a table, anything else as
    text and formulas."""
    rows = [_PROCESS_ROW.fullmatch(line) for line in text.split("\n")]
    if not all(rows):
        return inline(text) or [text]
    cells = [[row[1], *(value for value in row.groups()[1:] if value)] for row in rows]
    head = (
        ["Süreç", "Geliş", "İşlemci süresi", "Öncelik"]
        if "geliş" in text
        else ["Process", "Arrival", "Burst", "Priority"]
    )
    return {"head": head[: len(cells[0])], "rows": cells}


_SOLUTION_WORD = re.compile(r"\b(cozum|cevap|yanit|solution|answer)\b")


def unsolved_pages(topic, lesson: dict, texts: dict[int, str] | None = None) -> list[int]:
    """The pages of a worked example of the note that the lesson could not work out itself."""
    if not is_worked(topic) or any(s["solution"] for s in lesson["sections"]):
        return []
    # The first slide of an example usually only asks; the solution follows it.
    pages = list(topic.pages)
    for at, page in enumerate(pages):
        if _SOLUTION_WORD.search(fold((texts or {}).get(page, ""))):
            return pages[at:]
    return pages[1:] or pages


def create_app(settings: Settings, llm: Ollama | None = None, *, prepare: bool = True) -> FastAPI:
    """`prepare` turns the background writing of lessons and questions on."""
    store = Store(settings.data_dir / "sinav-kampi.db")
    chosen = store.get_setting("chat_model")
    chat_model = chosen if chosen and not is_cloud_name(chosen) else settings.chat_model
    llm = llm or Ollama(settings.ollama_url, chat_model, settings.embed_model)
    library = Library(settings, store, llm.embed_documents)
    studio = Studio(store, library, llm, background=prepare)
    exams = ExamRoom(store, studio)

    store.move_old_answers()
    exams.resume()
    library.reread_if_reader_changed()

    def read_and_prepare(doc_id: str) -> None:
        library.prepare(doc_id)
        if llm.status()["chat_ready"]:
            studio.prepare(doc_id)

    for document in store.list_documents():
        if document.status == "preparing":
            _in_background(read_and_prepare, document.id)

    app = FastAPI(title="Sınav kampı", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(SameOriginOnly)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=sorted(LOOPBACK_HOSTS))
    routes = _routes(store, studio, exams, llm, read_and_prepare)
    app.include_router(routes, prefix="/api")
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
    store: Store,
    studio: Studio,
    exams: ExamRoom,
    llm: Ollama,
    read_and_prepare,
) -> APIRouter:
    api = APIRouter()
    library = studio.library

    def ready_document(doc_id: str) -> Document:
        document = store.get_document(doc_id)
        if document is None:
            raise HTTPException(404, "not_found")
        if document.status != "ready":
            raise HTTPException(409, "not_ready")
        return document

    def need_model() -> None:
        found = llm.status()
        if not found["chat_ready"]:
            raise HTTPException(503, "model_missing" if found["running"] else "not_running")

    def with_rects(doc_id: str, evidence: Evidence | dict) -> dict:
        data = evidence if isinstance(evidence, dict) else asdict(evidence)
        if data.get("rects"):
            return data
        path = library.file_path(doc_id)
        rects = highlight_rects(path, data["page"], data["start"], data["end"])
        return {**data, "rects": [asdict(rect) for rect in rects]}

    def with_sources(doc_id: str, sentences: list[dict]) -> list[dict]:
        return [s if s["page"] is None else with_rects(doc_id, s) for s in sentences]

    def typeset(item: dict | None, *keys: str) -> dict | None:
        """Where a text holds a formula, add it in parts that can be drawn: "<key>_parts"."""
        for key in keys if item else ():
            value = item.get(key)
            if isinstance(value, str) and (parts := inline(value)):
                item[f"{key}_parts"] = parts
        return item

    def place_of_topic(topic: Topic, pages: list[Page], result: str = "") -> dict:
        """Where a solution of a topic's lesson stands in the note, and the topic's own words.
        In a topic of several examples that is the one that computes `result`, else the start."""
        texts = {page.number: page.text for page in pages}
        own = "\n".join(texts[s.page][s.start : s.end] for s in topic.segments)
        for segment in topic.segments:
            part = texts[segment.page][segment.start : segment.end]
            if (found := example_span(part, result)) is not None:
                start, end = found
                return {"at": [segment.page, segment.start + start], "own": part[start:end]}
        return {"at": [topic.segments[0].page, topic.segments[0].start], "own": own}

    def place_of_example(example: str, chosen: list[Topic], pages: list[Page]) -> dict | None:
        """Where the example of the note that was asked about begins."""
        first = example.strip().split("\n")[0].strip()
        texts = {page.number: page.text for page in pages}
        for segment in (s for topic in chosen for s in topic.segments):
            at = texts[segment.page].find(first, segment.start, segment.end) if first else -1
            if at >= 0:
                return {"at": [segment.page, at], "own": example}
        return None

    def shown_solution(
        solution: dict | None, doc_id: str, place: dict | None, pages: list[Page]
    ) -> dict | None:
        """`place` is where the note's example that is solved begins; only what the note
        computed before it can be where a number comes from."""
        if solution and place:
            solution = with_origins(solution, pages, tuple(place["at"]), place["own"])
            for step in solution["steps"]:
                if "sources" in step:
                    step["sources"] = [with_rects(doc_id, source) for source in step["sources"]]
        for step in solution["steps"] if solution else ():
            typeset(step, "say")
            typeset(step, "why")
        return typeset(solution, "problem")

    def shown_formulas(formulas: list[dict]) -> list[dict]:
        for formula in formulas:
            typeset(formula, "meaning")
            for symbol in formula["symbols"]:
                typeset(symbol, "meaning")
        return formulas

    def shown_lesson(doc_id: str, lesson: dict, topic: Topic) -> dict:
        pages = library.pages(doc_id)
        for section in lesson["sections"]:
            typeset(section, "title")
            for name in ("why", "what", "how"):
                section[name] = [typeset(s, "text") for s in with_sources(doc_id, section[name])]
            shown_formulas(section["formulas"])
            if worked := section["solution"]:
                result = worked["note"] if worked["status"] == "matches" else ""
                place = place_of_topic(topic, pages, result)
                section["solution"] = shown_solution(worked, doc_id, place, pages)
        typeset(lesson, "mistake")
        if check := lesson["check"]:
            typeset(check, "answer", "why")
            check["prompt_parts"] = [paragraph(part) for part in check["question"].split("\n\n")]
            if check["options"]:
                check["options_parts"] = [inline(o) or [o] for o in check["options"]]
            for step in check["steps"] or ():
                typeset(step, "say")
        return lesson

    def shown_example(problem: Problem) -> dict:
        steps = problem.steps
        for step in steps:
            typeset(step, "say")
        return {
            "prompt_parts": [paragraph(part) for part in problem.prompt.split("\n\n")],
            "steps": steps,
            "answer": problem.answer,
        }

    def shown_question(row: dict) -> dict:
        """The formulas of a question typeset for the page; the texts stay as they are, because
        an answer is compared with them."""
        row["prompt_parts"] = [paragraph(part) for part in row["prompt"].split("\n\n")]
        row["options_parts"] = [inline(option) or [option] for option in row["options"]]
        for step in [*row.get("steps", []), *row.get("shown", [])]:
            typeset(step, "say")
        return typeset(row, "explanation")

    def exam_view(exam_id: int) -> dict:
        view = exams.view(exam_id)
        for question in view["questions"]:
            if "evidence" in question:
                question["evidence"] = with_rects(view["doc_id"], question["evidence"])
            shown_question(question)
        return view

    def summary(document: Document) -> dict:
        finished = (e for e in store.list_exams(document.id) if e.status == "finished")
        last = next(finished, None)
        return {
            **asdict(document),
            "last_exam": exams.score(last) if last else None,
            "reading": reading_of(document.id) if document.status == "ready" else None,
        }

    def weak_topics(doc_id: str, topics: list) -> list[dict]:
        """The topics with the most questions still answered wrongly, three at most."""
        titles = [entry["question"].topic for entry in exams.missed(doc_id)]
        counted = [(titles.count(t.title), t.id, t.title) for t in topics if t.title in titles]
        counted.sort(key=lambda row: (-row[0], row[1]))
        return [{"topic": i, "title": title, "missed": n} for n, i, title in counted[:3]]

    def reading_of(doc_id: str) -> dict | None:
        """How far the student has come: topics opened, and the one to go on with."""
        topics = studio.topics(doc_id)
        if not topics:
            return None
        place = store.get_setting(f"place:{doc_id}")
        at = place if place is not None and 0 <= place < len(topics) else 0
        opened = [t for t in store.get_setting(f"read:{doc_id}", []) if t < len(topics)]
        later = [t for t in [*range(at + 1, len(topics)), *range(at)] if t not in opened]
        return {
            "topics": len(topics),
            "read": len(opened),
            "opened": opened,
            "next": {"topic": later[0], "title": topics[later[0]].title} if later else None,
            "weak": weak_topics(doc_id, topics),
            "started": place is not None,
            "topic": at,
            "title": topics[at].title,
            "page": topics[at].pages[0],
            "last": store.get_setting("last_read") == doc_id,
        }

    def add(source: bytes, file_name: str, title: str | None = None) -> dict:
        doc_id = library.add_pdf(source, file_name, title)
        _in_background(read_and_prepare, doc_id)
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
        if llm.status()["chat_ready"]:
            studio.prepare(doc_id)
        path = library.file_path(doc_id)
        written = store.lesson_topics(doc_id)
        missed = exams.missed(doc_id)
        titles = [entry["question"].topic for entry in missed]
        return {
            **summary(found),
            "sheets": [
                {"number": page.number, "status": page.status, "ratio": round(ratio, 5)}
                for page, ratio in zip(library.pages(doc_id), page_ratios(path), strict=True)
            ],
            "topics": [
                {
                    "id": topic.id,
                    "title": topic.title,
                    "kind": topic.kind,
                    "pages": topic.pages,
                    "written": topic.id in written,
                    "missed": titles.count(topic.title),
                }
                for topic in studio.topics(doc_id)
            ],
            "place": store.get_setting(f"place:{doc_id}"),
            "missed": len(missed),
            "progress": studio.progress(doc_id),
            "garbled": library.garbled(doc_id),
        }

    @api.delete("/docs/{doc_id}", status_code=204)
    def delete_document(doc_id: str) -> None:
        exams.stop_document(doc_id)
        studio.forget(doc_id)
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

    # lessons

    def known_topic(doc_id: str, topic: int) -> None:
        ready_document(doc_id)
        if not 0 <= topic < len(studio.topics(doc_id)):
            raise HTTPException(404, "not_found")

    def own_text(doc_id: str, topic: int) -> str:
        """What the topic's own part of the note says, to tell which method it is about."""
        language = studio.language(doc_id)
        return materials(studio.topics(doc_id), library.pages(doc_id), {}, language)[topic].own()

    def lesson_view(doc_id: str, topic: int, state: str) -> dict:
        lesson = store.get_lesson(doc_id, topic)
        if lesson is None:
            draft = [inline(text) or [text] for text in studio.draft(doc_id, topic)]
            return {"state": state, "error": studio.failure(doc_id, topic), "draft": draft}
        checking = studio.checking(doc_id, topic)
        topics = studio.topics(doc_id)
        examples = solved_elsewhere(topics, topic, lesson)
        texts = {page.number: page.text for page in library.pages(doc_id)}
        unsolved = unsolved_pages(topics[topic], lesson, texts)
        own = app_examples(
            topics[topic].title,
            own_text(doc_id, topic),
            zlib.crc32(f"{doc_id}:{topic}".encode()),
            studio.language(doc_id),
        )
        lesson = {
            **shown_lesson(doc_id, lesson, topics[topic]),
            "examples": examples,
            "unsolved": unsolved,
            "own_examples": [shown_example(problem) for problem in own],
        }
        return {"state": "ready", "lesson": lesson, "checking": checking}

    @api.get("/docs/{doc_id}/topics/{topic}")
    def read_lesson(doc_id: str, topic: int, peek: bool = False) -> dict:
        """The lesson, asking for it first if it is not written yet; poll until "ready".

        `peek` is for showing where the student is, without counting as reading it.
        """
        known_topic(doc_id, topic)
        if not peek:
            store.set_setting(f"place:{doc_id}", topic)
        if store.get_lesson(doc_id, topic) is None:
            need_model()
        view = lesson_view(doc_id, topic, studio.want_lesson(doc_id, topic))
        if view["state"] == "ready" and not peek:
            opened = set(store.get_setting(f"read:{doc_id}", [])) | {topic}
            store.set_setting(f"read:{doc_id}", sorted(opened))
            store.set_setting("last_read", doc_id)
        return view

    @api.post("/docs/{doc_id}/topics/{topic}/again")
    def write_again(doc_id: str, topic: int) -> dict:
        known_topic(doc_id, topic)
        need_model()
        return lesson_view(doc_id, topic, studio.retry_lesson(doc_id, topic))

    # conversation

    @api.post("/docs/{doc_id}/ask")
    def ask(doc_id: str, body: Ask, request: Request) -> StreamingResponse:
        ready_document(doc_id)
        stopped = threading.Event()

        def events() -> Iterator[dict]:
            try:
                with studio.foreground():
                    yield from converse(doc_id, body, stopped)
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

    def solved_before(doc_id: str, chosen: list, turns: list[dict], again: bool) -> dict | None:
        """The checked calculation of an example: its lesson's, else the last answer's. So a
        second question neither waits for it again nor gets another one. `again` says that the
        question follows up the last one."""
        last = turns[-1] if turns else None
        if again and last and last["topic"] == chosen[0].id and last["reply"].get("solution"):
            return last["reply"]["solution"]
        if len(chosen) != 1 or chosen[0].kind != "example":
            return None
        lesson = store.get_lesson(doc_id, chosen[0].id)
        made = [s["solution"] for s in lesson["sections"]] if lesson else []
        made += [t["reply"]["solution"] for t in reversed(turns) if t["topic"] == chosen[0].id]
        return next(filter(None, made), None)

    def asked_example(doc_id: str, topic: int, question: str, turn: int) -> dict | None:
        """ "Another example" of a method the app knows is built by code, so that its numbers
        are right; the model's own examples are not to be trusted."""
        if not wants_example(question):
            return None
        title = studio.topics(doc_id)[topic].title
        methods = families_of(question, "") or families_of(title, own_text(doc_id, topic))
        if not methods:
            return None
        family = methods[turn % len(methods)]
        seed = zlib.crc32(f"{doc_id}:{topic}:{turn}".encode())
        problem = build(family.key, "medium", seed, studio.language(doc_id))
        said = [problem.prompt, *(f"{s['say']} {s.get('text', '')}" for s in problem.steps)]
        return {"said": " ".join([*said, problem.answer]), "example": shown_example(problem)}

    def converse(doc_id: str, body: Ask, stopped: threading.Event) -> Iterator[dict]:
        model = llm.stopped_by(stopped)
        topics = studio.topics(doc_id)
        turns = store.list_turns(doc_id)
        last = turns[-1] if turns else None
        previous_topic = body.topic if body.topic is not None else (last or {}).get("topic")
        if previous_topic is not None and not 0 <= previous_topic < len(topics):
            previous_topic = None
        hits = _search(library, llm, doc_id, body.question)
        texts = {page.number: page.text for page in library.pages(doc_id)}
        found = route(body.question, topics, previous_topic, hits, texts)
        reply = {"status": "not_in_document", "sentences": [], "formulas": [], "solution": None}
        topic = found.topics[0] if found.topics else None
        if found.topics:
            chosen = [topics[i] for i in found.topics]
            yield {
                "type": "topic",
                "id": topic,
                "title": topics[topic].title,
                "pages": sorted({p for t in chosen for p in t.pages}),
            }
            previous = None
            if found.follow_up and last:
                said = " ".join(s["text"] for s in last["reply"]["sentences"])
                previous = (last["question"], last["reply"].get("said", said))
            earlier = [turn["question"] for turn in turns if turn["topic"] == topic]
            about = asked_about(body.question, found.follow_up, earlier, topics, chosen, texts)
            if built := asked_example(doc_id, topic, body.question, len(turns)):
                reply |= {"status": "answered", **built}
                yield {"type": "example", "example": built["example"]}
            solved = solved_before(doc_id, chosen, turns, found.follow_up)
            pages = library.pages(doc_id)
            place = place_of_example(about, chosen, pages)
            if not place and solved and last and solved == last["reply"].get("solution"):
                place = last["reply"].get("place")
            elif not place and solved and len(chosen) == 1 and chosen[0].kind == "example":
                place = place_of_topic(chosen[0], pages)
            events = (
                ()
                if built
                else tutor_reply(
                    body.question,
                    studio.material(doc_id, chosen),
                    model,
                    previous=previous,
                    named=found.named,
                    solved=solved,
                    example=about,
                    seen=bool(solved) and solved == (last or {}).get("reply", {}).get("solution"),
                )
            )
            for event in events:
                if stopped.is_set():
                    return
                match event["type"]:
                    case "sentence":
                        sentence = {"text": event["text"], "page": None}
                        reply["sentences"].append(sentence)
                        yield typeset({**event}, "text")
                    case "source":
                        source = with_rects(doc_id, {k: v for k, v in event.items() if k != "type"})
                        source.pop("i")
                        reply["sentences"][event["i"]] = source
                        yield typeset({**source, "type": "source", "i": event["i"]}, "text")
                    case "drop":
                        reply["sentences"][event["i"]] = None
                        yield event
                    case "formulas" | "solution":
                        reply[event["type"]] = event[event["type"]]
                        if event["type"] == "solution" and place:
                            reply["place"] = place
                        if event["type"] == "formulas":
                            event = {
                                **event,
                                "formulas": shown_formulas(copy.deepcopy(event["formulas"])),
                            }
                        if event["type"] == "solution":
                            event = {
                                **event,
                                "solution": shown_solution(
                                    copy.deepcopy(event["solution"]), doc_id, place, pages
                                ),
                            }
                        yield event
                    case "done":
                        reply["status"] = event["status"]
        if stopped.is_set():
            return
        reply["sentences"] = [s for s in reply["sentences"] if s]
        turn_id = store.add_turn(doc_id, body.question, reply, topic)
        yield {"type": "done", "status": reply["status"], "id": turn_id, "topic": topic}

    @api.get("/docs/{doc_id}/turns")
    def turns(doc_id: str) -> list[dict]:
        """Oldest first."""
        ready_document(doc_id)
        found = store.list_turns(doc_id)
        pages = library.pages(doc_id)
        for turn in found:
            reply = turn["reply"]
            reply["sentences"] = [
                typeset(s, "text") for s in with_sources(doc_id, reply["sentences"])
            ]
            shown_formulas(reply.get("formulas") or [])
            if solution := reply.get("solution"):
                place = reply.pop("place", None)
                reply["solution"] = shown_solution(solution, doc_id, place, pages)
        return found

    @api.delete("/turns/{turn_id}", status_code=204)
    def delete_turn(turn_id: int) -> None:
        store.delete_turn(turn_id)

    # exams

    @api.get("/docs/{doc_id}/exams")
    def list_exams(doc_id: str) -> list[dict]:
        """Newest first."""
        ready_document(doc_id)
        return [
            {
                "id": e.id,
                "status": e.status,
                "level": e.settings.get("level", ""),
                "created_at": e.created_at,
                **exams.score(e),
            }
            for e in store.list_exams(doc_id)
        ]

    @api.post("/docs/{doc_id}/exams", status_code=201)
    def make_exam(doc_id: str, body: NewExam) -> dict:
        ready_document(doc_id)
        if not studio.topics(doc_id):
            raise HTTPException(409, "no_text")
        # Calculations are written by code: a note that names a method needs no model for them.
        pages = library.pages(doc_id)
        if body.level == "easy" or not has_methods(
            studio.topics(doc_id), pages, studio.language(doc_id)
        ):
            need_model()
        return {"id": exams.start(doc_id, body.count, body.level)}

    @api.get("/docs/{doc_id}/missed")
    def missed(doc_id: str) -> list[dict]:
        """Wrongly answered questions that were not answered rightly since."""
        ready_document(doc_id)
        topics = {topic.title: topic.id for topic in studio.topics(doc_id)}
        found = []
        for entry in exams.missed(doc_id):
            row = question_view(entry["question"], reveal=True)
            row["evidence"] = with_rects(doc_id, row["evidence"])
            row |= {"exam": entry["exam"], "position": entry["position"], "given": entry["given"]}
            row["topic_id"] = topics.get(row["topic"])
            found.append(shown_question(row))
        return found

    @api.post("/docs/{doc_id}/missed/{exam_id}/{position}")
    def retry_missed(doc_id: str, exam_id: int, position: int, body: Given) -> dict:
        ready_document(doc_id)
        return {"correct": exams.retry(doc_id, exam_id, position, body.given).correct}

    @api.get("/exams/{exam_id}")
    def exam(exam_id: int) -> dict:
        return exam_view(exam_id)

    @api.post("/exams/{exam_id}/responses/{position}/check")
    def check_answer(exam_id: int, position: int, body: Given) -> dict:
        exams.check(exam_id, position, body.given)
        return exam_view(exam_id)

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
