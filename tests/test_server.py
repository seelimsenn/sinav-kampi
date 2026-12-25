"""The API end to end with a real PDF and storage; only the model's work is replaced."""

import asyncio
import json
import re
import sqlite3
import threading
import time
from dataclasses import replace

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from pdf_fixtures import image_pdf, plain_pdf, typst_pdf

from sinavkampi import examroom, server
from sinavkampi.config import Settings
from sinavkampi.ollama import ModelUnavailable, Ollama
from sinavkampi.store import Store
from sinavkampi.types import Evidence, Grade, Question

BODY = """
= Önbellek
İşlemci bir veriyi önce önbellekte arar. Veri oradaysa buna isabet denir.
#pagebreak()
= Yazma
Geri yazma yönteminde değişen blok, ancak önbellekten atılırken ana belleğe yazılır.
"""


class FakeOllama:
    def __init__(self):
        self.chat_model = "small"
        self.embed_model = "embed"
        self.running = True
        self.embed_works = True

    def status(self):
        names = ["small", "large", "some-embedding"] if self.running else []
        return {
            "running": self.running,
            "models": names,
            "chat_ready": self.chat_model in names,
            "embed_ready": self.running and self.embed_works,
        }

    def embed_documents(self, texts):
        if not self.embed_works:
            raise ModelUnavailable("model_missing")
        return np.eye(8, dtype=np.float32)[[len(text) % 8 for text in texts]]

    def embed_query(self, text):
        return self.embed_documents([text])[0]

    def stopped_by(self, event):
        return self


@pytest.fixture
def llm():
    return FakeOllama()


@pytest.fixture
def settings(tmp_path):
    return Settings(tmp_path / "data", "small", "embed", "http://127.0.0.1:1", 0)


def start(settings, llm):
    return TestClient(server.create_app(settings, llm), base_url="http://127.0.0.1")


@pytest.fixture
def client(settings, llm):
    return start(settings, llm)


def wait_for(read, done, seconds=20):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = read()
        if done(value):
            return value
        time.sleep(0.02)
    raise AssertionError(f"still waiting, last value: {value}")


def add(client, path, name="ders.pdf"):
    with path.open("rb") as file:
        doc_id = client.post("/api/docs", files={"file": (name, file)}).json()["id"]
    wait_for(lambda: client.get("/api/docs").json()[0], lambda doc: doc["status"] != "preparing")
    return doc_id


@pytest.fixture
def doc_id(client, tmp_path):
    return add(client, typst_pdf(tmp_path, BODY))


def evidence_for(pages, quote):
    page = next(page for page in pages if quote in page.text)
    start = page.text.index(quote)
    return Evidence(page.number, start, start + len(quote), quote)


def ask(client, doc_id, question):
    response = client.post(f"/api/docs/{doc_id}/ask", json={"question": question})
    assert response.status_code == 200
    return [json.loads(line) for line in response.text.splitlines()]


# documents


def test_a_document_reports_its_pages_and_headings(client, doc_id):
    doc = client.get(f"/api/docs/{doc_id}").json()
    assert [sheet["number"] for sheet in doc["sheets"]] == [1, 2]
    assert doc["sheets"][0]["ratio"] == pytest.approx(300 / 400, abs=0.01)
    assert doc["outline"] == [{"title": "Önbellek", "page": 1}, {"title": "Yazma", "page": 2}]
    assert "isabet" in client.get(f"/api/docs/{doc_id}/pages/1/text").json()["text"]


def test_a_page_is_served_as_an_image(client, doc_id):
    response = client.get(f"/api/docs/{doc_id}/pages/2/image?w=400")
    assert response.headers["content-type"] == "image/png"
    assert client.get(f"/api/docs/{doc_id}/pages/3/image").status_code == 404


def test_a_scanned_page_is_reported(client, tmp_path):
    doc = client.get(f"/api/docs/{add(client, image_pdf(tmp_path))}").json()
    assert [sheet["status"] for sheet in doc["sheets"]] == ["scanned"]
    assert client.post(
        f"/api/docs/{doc['id']}/exams", json={"count": 5, "kinds": ["choice"]}
    ).json() == {"detail": "no_text"}


def test_a_file_that_is_not_a_pdf_is_refused(client):
    response = client.post("/api/docs", files={"file": ("not.pdf", b"hello")})
    assert (response.status_code, response.json()["detail"]) == (415, "not_pdf")
    assert client.get("/api/docs").json() == []


def test_a_file_over_the_limit_is_refused(client, monkeypatch):
    monkeypatch.setattr(server, "UPLOAD_LIMIT", 10)
    response = client.post("/api/docs", files={"file": ("a.pdf", b"%PDF-1.4 too long")})
    assert (response.status_code, response.json()["detail"]) == (413, "too_large")
    assert client.get("/api/docs").json() == []


@pytest.mark.parametrize(
    "code", ["not_pdf", "encrypted", "too_many_pages", "too_much_text", "no_text", "unexpected"]
)
def test_every_reason_a_document_can_fail_has_a_text_in_both_languages(code):
    words = (server.WEB / "js" / "i18n.js").read_text(encoding="utf-8")
    assert len(re.findall(rf"^ +{code}:", words, re.MULTILINE)) == 2


def test_a_damaged_page_has_no_image_but_the_document_opens(client, tmp_path):
    doc_id = add(client, plain_pdf(tmp_path, declared_pages=2))
    sheets = client.get(f"/api/docs/{doc_id}").json()["sheets"]
    assert [sheet["status"] for sheet in sheets] == ["text", "scanned"]
    assert client.get(f"/api/docs/{doc_id}/pages/1/image").status_code == 200
    assert client.get(f"/api/docs/{doc_id}/pages/2/image").status_code == 404


def test_the_sample_note_has_its_real_title(client):
    client.post("/api/docs/sample")
    assert client.get("/api/docs").json()[0]["title"] == "Olasılığın Temelleri"


def test_deleting_a_document_removes_its_file(client, doc_id, tmp_path):
    assert list((tmp_path / "data" / "files").iterdir())
    client.delete(f"/api/docs/{doc_id}")
    assert not list((tmp_path / "data" / "files").iterdir())
    assert client.get(f"/api/docs/{doc_id}").status_code == 404


# answers


def test_claims_arrive_with_boxes_and_are_remembered(client, doc_id, monkeypatch):
    quote = "Veri oradaysa buna isabet denir."

    def answer(question, hits, pages, llm):
        yield {
            "type": "claim",
            "text": "Buna isabet denir.",
            "evidence": evidence_for(pages, quote),
        }
        yield {"type": "dropped", "text": "x", "quote": "y", "reason": "quote_not_found"}
        yield {"type": "done", "status": "answered"}

    monkeypatch.setattr(server, "answer", answer)
    passages, claim, dropped, done = ask(client, doc_id, "İsabet nedir?")
    assert 1 in passages["pages"]
    assert claim["evidence"]["quote"] == quote
    assert all(0 <= rect["x"] <= 1 and rect["w"] > 0 for rect in claim["evidence"]["rects"])
    assert (dropped["type"], done["status"]) == ("dropped", "answered")

    [saved] = client.get(f"/api/docs/{doc_id}/answers").json()
    assert saved["claims"][0]["evidence"] == claim["evidence"]
    assert (saved["n"], saved["pages"]) == (done["n"], passages["pages"])
    monkeypatch.setattr(server, "highlight_rects", lambda *_: pytest.fail("the PDF was read"))
    assert client.get(f"/api/docs/{doc_id}/answers").json() == [saved]
    client.delete(f"/api/answers/{saved['id']}")
    assert client.get(f"/api/docs/{doc_id}/answers").json() == []


def test_a_model_failure_is_an_event_and_nothing_is_saved(client, doc_id, monkeypatch):
    def answer(question, hits, pages, llm):
        raise ModelUnavailable("not_running")
        yield

    monkeypatch.setattr(server, "answer", answer)
    assert ask(client, doc_id, "İsabet nedir?")[-1] == {"type": "error", "code": "not_running"}
    assert client.get(f"/api/docs/{doc_id}/answers").json() == []


def test_without_the_embedding_model_keyword_search_still_works(client, llm, tmp_path, monkeypatch):
    llm.embed_works = False
    doc_id = add(client, typst_pdf(tmp_path, BODY))
    assert client.get(f"/api/docs/{doc_id}").json()["embedded"] is False
    seen = []
    monkeypatch.setattr(
        server,
        "answer",
        lambda q, hits, p, m: seen.extend(hits) or iter([{"type": "done", "status": "unverified"}]),
    )
    passages, _ = ask(client, doc_id, "geri yazma")
    assert [hit.chunk.page for hit in seen] == [2]
    assert passages["keyword_only"] is True


def test_opening_a_document_embeds_it_for_a_new_model(client, llm, settings, doc_id):
    llm.embed_model = "newer"
    again = start(replace(settings, embed_model="newer"), llm)
    assert again.get(f"/api/docs/{doc_id}").json()["embedded"] is False
    wait_for(lambda: again.get("/api/docs").json()[0], lambda doc: doc["embedded"])


def test_the_reply_says_whether_only_keyword_search_ran(client, llm, doc_id, monkeypatch):
    done = {"type": "done", "status": "unverified"}
    monkeypatch.setattr(server, "answer", lambda *_: iter([done]))
    assert ask(client, doc_id, "geri yazma")[0]["keyword_only"] is False
    llm.embed_works = False
    first = ask(client, doc_id, "geri yazma")[0]
    assert (first["type"], first["keyword_only"]) == ("passages", True)


def test_old_answers_get_their_boxes_once(client, doc_id, settings, monkeypatch):
    store = Store(settings.data_dir / "sinav-kampi.db")
    evidence = evidence_for(store.get_pages(doc_id), "Veri oradaysa buna isabet denir.")
    store.add_answer(doc_id, "?", "answered", [{"text": "x", "evidence": evidence}], [], [1])
    [first] = client.get(f"/api/docs/{doc_id}/answers").json()
    assert first["claims"][0]["evidence"]["rects"]
    monkeypatch.setattr(server, "highlight_rects", lambda *_: pytest.fail("the PDF was read"))
    assert client.get(f"/api/docs/{doc_id}/answers").json() == [first]


def test_leaving_stops_the_model_and_saves_nothing(settings, tmp_path):
    """The browser goes away while the model is still writing."""
    writing = threading.Event()
    finished = threading.Event()

    def long_reply():
        for _ in range(400):
            writing.set()
            yield b'{"message": {"content": " "}}\n'
            time.sleep(0.005)
        finished.set()
        yield b'{"message": {"content": "{\\"claims\\": []}"}, "done_reason": "stop"}\n'

    def ollama(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "small"}, {"name": "embed"}]})
        if request.url.path == "/api/embed":
            count = len(json.loads(request.content)["input"])
            return httpx.Response(200, json={"embeddings": [[1.0, 0.0]] * count})
        return httpx.Response(200, content=long_reply())

    llm = Ollama("http://127.0.0.1:1", "small", "embed", transport=httpx.MockTransport(ollama))
    client = start(settings, llm)
    doc_id = add(client, typst_pdf(tmp_path, BODY))

    async def ask_and_leave():
        body = [{"type": "http.request", "body": b'{"question": "isabet nedir"}'}]

        async def receive():
            if body:
                return body.pop()
            await asyncio.to_thread(writing.wait, 10)
            return {"type": "http.disconnect"}

        async def send(message):
            pass

        scope = {
            "type": "http",
            "asgi": {"spec_version": "2.3"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": f"/api/docs/{doc_id}/ask",
            "query_string": b"",
            "headers": [(b"host", b"127.0.0.1"), (b"content-type", b"application/json")],
        }
        await client.app(scope, receive, send)

    asyncio.run(ask_and_leave())
    assert not finished.wait(3)  # left alone, the reply is complete after about 2 s
    assert client.get(f"/api/docs/{doc_id}/answers").json() == []


# exams


def make_question(pages, kind="choice"):
    return Question(
        kind,
        "Aranan veri önbellekteyse buna ne denir?",
        ("ıska", "isabet", "blok", "küme") if kind == "choice" else (),
        "isabet",
        evidence_for(pages, "Veri oradaysa buna isabet denir."),
    )


@pytest.fixture
def exam_id(client, doc_id, monkeypatch):
    def make_exam(chunks, pages, llm, *, count, kinds, seed):
        yield {"type": "question", "question": make_question(pages)}
        yield {"type": "rejected", "reason": "duplicate", "prompt": "x"}
        yield {"type": "question", "question": make_question(pages, "short")}
        yield {"type": "done", "made": 2, "asked": count}

    monkeypatch.setattr(examroom, "make_exam", make_exam)
    monkeypatch.setattr(
        examroom,
        "grade",
        lambda q, given, llm: Grade(given == q.answer, "model" if given else "blank"),
    )
    body = {"count": 3, "kinds": ["choice", "short"]}
    exam_id = client.post(f"/api/docs/{doc_id}/exams", json=body).json()["id"]
    wait_for(lambda: client.get(f"/api/exams/{exam_id}").json(), lambda e: e["status"] == "open")
    return exam_id


def finish(client, exam_id):
    client.post(f"/api/exams/{exam_id}/finish")
    return wait_for(
        lambda: client.get(f"/api/exams/{exam_id}").json(), lambda e: e["status"] == "finished"
    )


def test_an_open_exam_does_not_give_its_answers_away(client, exam_id):
    exam = client.get(f"/api/exams/{exam_id}").json()
    assert (len(exam["questions"]), exam["count"], exam["rejected"]) == (2, 3, 1)
    for question in exam["questions"]:
        assert set(question) == {"position", "kind", "prompt", "options", "given"}


def test_wrong_answers_lead_back_to_their_page(client, doc_id, exam_id):
    client.put(f"/api/exams/{exam_id}/responses/0", json={"given": "isabet"})
    first, second = finish(client, exam_id)["questions"]
    assert first["grade"]["correct"] is True
    assert (second["grade"]["correct"], second["grade"]["method"]) == (False, "blank")
    assert second["evidence"]["page"] == 1 and second["evidence"]["rects"]

    doc = client.get(f"/api/docs/{doc_id}").json()
    assert doc["missed"] == [{"exam_id": exam_id, "position": 1, "page": 1}]
    assert doc["last_exam"] == {"correct": 1, "total": 2}


def test_the_student_can_overrule_a_grade_but_not_change_answers_afterwards(client, exam_id):
    client.put(f"/api/exams/{exam_id}/responses/1", json={"given": "isabet olur"})
    assert finish(client, exam_id)["questions"][1]["grade"]["correct"] is False
    changed = client.post(f"/api/exams/{exam_id}/responses/1/review", json={"correct": True}).json()
    assert changed["questions"][1]["grade"] == {"correct": True, "method": "self", "note": ""}
    late = client.put(f"/api/exams/{exam_id}/responses/1", json={"given": "başka"})
    assert (late.status_code, late.json()["detail"]) == (409, "wrong_state")


def test_stopping_keeps_the_questions_made_so_far(client, doc_id, monkeypatch):
    went_on = threading.Event()
    stopped = threading.Event()

    def make_exam(chunks, pages, llm, *, count, kinds, seed):
        yield {"type": "question", "question": make_question(pages)}
        stopped.wait(10)
        yield {"type": "question", "question": make_question(pages, "short")}
        went_on.set()

    monkeypatch.setattr(examroom, "make_exam", make_exam)
    body = {"count": 5, "kinds": ["choice"]}
    exam_id = client.post(f"/api/docs/{doc_id}/exams", json=body).json()["id"]
    wait_for(lambda: client.get(f"/api/exams/{exam_id}").json(), lambda e: e["questions"])
    exam = client.post(f"/api/exams/{exam_id}/stop").json()
    stopped.set()
    assert (exam["status"], exam["error"], len(exam["questions"])) == ("open", None, 1)
    assert not went_on.wait(0.3)
    assert len(client.get(f"/api/exams/{exam_id}").json()["questions"]) == 1


def test_deleting_the_document_stops_the_exam(client, doc_id, monkeypatch):
    started, deleted, went_on = (threading.Event() for _ in range(3))

    def make_exam(chunks, pages, llm, *, count, kinds, seed):
        started.set()
        deleted.wait(10)
        yield {"type": "rejected", "reason": "duplicate", "prompt": "x"}
        went_on.set()

    monkeypatch.setattr(examroom, "make_exam", make_exam)
    client.post(f"/api/docs/{doc_id}/exams", json={"count": 5, "kinds": ["choice"]})
    started.wait(10)
    client.delete(f"/api/docs/{doc_id}")
    deleted.set()
    assert not went_on.wait(0.3)


def test_a_grading_bug_does_not_leave_the_exam_unfinished(client, exam_id, monkeypatch):
    def grade(question, given, llm):
        if question.kind == "choice":
            raise ZeroDivisionError
        return Grade(True, "exact")

    monkeypatch.setattr(examroom, "grade", grade)
    client.put(f"/api/exams/{exam_id}/responses/0", json={"given": "isabet"})
    first, second = finish(client, exam_id)["questions"]
    assert (first["grade"]["correct"], first["grade"]["note"]) == (False, "needs_review")
    assert second["grade"]["correct"] is True


def test_an_exam_whose_grades_cannot_be_saved_can_be_handed_in_again(client, exam_id, monkeypatch):
    real = Store.save_response
    client.put(f"/api/exams/{exam_id}/responses/0", json={"given": "isabet"})

    def full_disk(self, question_id, given, grade):
        raise sqlite3.OperationalError("database or disk is full")

    monkeypatch.setattr(Store, "save_response", full_disk)
    client.post(f"/api/exams/{exam_id}/finish")
    exam = wait_for(
        lambda: client.get(f"/api/exams/{exam_id}").json(), lambda e: e["status"] != "grading", 5
    )
    assert (exam["status"], exam["questions"][0]["given"]) == ("open", "isabet")
    monkeypatch.setattr(Store, "save_response", real)
    assert finish(client, exam_id)["questions"][0]["grade"]["correct"] is True


def test_unfinished_work_is_picked_up_after_a_restart(client, llm, settings, exam_id, tmp_path):
    client.put(f"/api/exams/{exam_id}/responses/0", json={"given": "isabet"})
    store = Store(settings.data_dir / "sinav-kampi.db")
    doc_id = store.get_exam(exam_id).document_id
    writing = store.create_exam(doc_id, {"count": 3, "kinds": ["choice"], "seed": 1})
    store.update_exam(exam_id, status="grading")
    store.update_document(doc_id, status="preparing")

    again = start(settings, llm)
    wait_for(lambda: again.get("/api/docs").json()[0], lambda doc: doc["status"] == "ready")
    assert again.get(f"/api/exams/{writing}").json()["status"] == "open"
    exam = wait_for(
        lambda: again.get(f"/api/exams/{exam_id}").json(), lambda e: e["status"] == "finished"
    )
    assert exam["questions"][0]["grade"]["correct"] is True


def test_an_exam_needs_the_language_model(client, llm, doc_id):
    llm.running = False
    response = client.post(f"/api/docs/{doc_id}/exams", json={"count": 5, "kinds": ["choice"]})
    assert (response.status_code, response.json()["detail"]) == (503, "not_running")


# settings and access


def test_the_language_model_can_be_changed_and_is_remembered(client, llm, settings):
    assert client.get("/api/status").json()["models"] == ["large", "small"]
    client.put("/api/settings", json={"chat_model": "large"})
    assert client.get("/api/status").json()["chat_model"] == "large"
    assert Store(settings.data_dir / "sinav-kampi.db").get_setting("chat_model") == "large"
    assert start(settings, None).get("/api/status").json()["chat_model"] == "large"
    assert client.put("/api/settings", json={"chat_model": "missing"}).status_code == 409


@pytest.mark.parametrize(
    "headers", [{"Origin": "http://example.com"}, {"Sec-Fetch-Site": "cross-site"}]
)
def test_other_websites_cannot_use_the_server(client, headers):
    assert client.post("/api/docs/sample", headers=headers).status_code == 403


def test_the_apps_own_pages_can_use_the_server(client, doc_id):
    headers = {"Origin": "http://127.0.0.1", "Sec-Fetch-Site": "same-origin"}
    assert client.delete(f"/api/docs/{doc_id}", headers=headers).status_code == 204


def test_a_cloud_model_chosen_earlier_is_not_used(settings):
    Store(settings.data_dir / "sinav-kampi.db").set_setting("chat_model", "big:120b-cloud")
    client = start(settings, None)
    assert client.get("/api/status").json()["chat_model"] == "small"


def test_other_host_names_are_refused(client):
    assert client.get("/api/docs", headers={"Host": "example.com"}).status_code == 400


def test_pages_forbid_inline_code(client):
    response = client.get("/")
    assert "script-src 'self'" in response.headers["content-security-policy"]
    assert "unsafe" not in response.headers["content-security-policy"]
