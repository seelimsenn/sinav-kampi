"""The API end to end with a real PDF and storage; only the model's work is replaced."""

import asyncio
import json
import re
import threading
import time
from dataclasses import asdict, replace

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from pdf_fixtures import image_pdf, plain_pdf, typst_pdf

from sinavkampi import examroom, server, studio
from sinavkampi.config import Settings
from sinavkampi.ollama import ModelUnavailable, Ollama
from sinavkampi.outline import Segment, Topic
from sinavkampi.solution import drawn, solve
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

    # What a lesson, a reply or a grade asks for; each test sets the ones it needs.
    def chat_json(self, system, user, schema, **kwargs):
        raise ModelUnavailable("bad_output")

    def stream_json(self, system, user, schema, **kwargs):
        raise ModelUnavailable("bad_output")
        yield


@pytest.fixture
def llm():
    return FakeOllama()


@pytest.fixture
def settings(tmp_path):
    return Settings(tmp_path / "data", "small", "embed", "http://127.0.0.1:1", 0)


def start(settings, llm, prepare=False):
    app = server.create_app(settings, llm, prepare=prepare)
    return TestClient(app, base_url="http://127.0.0.1")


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
    assert [(t["title"], t["pages"], t["written"]) for t in doc["topics"]] == [
        ("Önbellek", [1], False),
        ("Yazma", [2], False),
    ]
    assert "isabet" in client.get(f"/api/docs/{doc_id}/pages/1/text").json()["text"]


def test_a_page_is_served_as_an_image(client, doc_id):
    response = client.get(f"/api/docs/{doc_id}/pages/2/image?w=400")
    assert response.headers["content-type"] == "image/png"
    assert client.get(f"/api/docs/{doc_id}/pages/3/image").status_code == 404


def test_a_scanned_page_is_reported(client, tmp_path):
    doc = client.get(f"/api/docs/{add(client, image_pdf(tmp_path))}").json()
    assert [sheet["status"] for sheet in doc["sheets"]] == ["scanned"]
    refused = client.post(f"/api/docs/{doc['id']}/exams", json={"count": 5})
    assert refused.json() == {"detail": "no_text"}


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


def test_another_example_of_a_known_method_is_built_by_code(client, tmp_path):
    body = "= Poisson dağılımı\n\nBirim sürede gelen sayısı Poisson dağılımına uyar.\n"
    doc_id = add(client, typst_pdf(tmp_path, body))
    # the fake model fails every call, so an answer can only be the code's
    first = ask(client, doc_id, "Bir örnek daha ver")
    assert [event["type"] for event in first] == ["topic", "example", "done"]
    assert first[-1]["status"] == "answered"
    second = ask(client, doc_id, "bir örnek daha ver")
    assert first[1]["example"]["prompt_parts"] != second[1]["example"]["prompt_parts"]
    saved = client.get(f"/api/docs/{doc_id}/turns").json()
    assert saved[0]["reply"]["example"] == first[1]["example"]


def test_another_example_of_an_unknown_subject_is_asked_of_the_model(client, doc_id):
    events = ask(client, doc_id, "Bir örnek daha ver")
    assert "example" not in [event["type"] for event in events]


# lessons


@pytest.fixture(autouse=True)
def no_question_under_lessons(monkeypatch):
    monkeypatch.setattr(studio, "check_question", lambda *a, **k: None)


def lesson_stub(material, llm, seed=0, show=None):
    quote = "Veri oradaysa buna isabet denir."
    source = evidence_for(material.pages, quote)
    return {
        "topic": 0,
        "title": material.topics[0].title,
        "pages": material.topics[0].pages,
        "sections": [
            {
                "title": "İsabet",
                "why": [{"text": "Ek açıklama.", "page": None}],
                "what": [
                    {
                        "text": "Buna isabet denir.",
                        "page": 1,
                        "quote": quote,
                        "start": source.start,
                        "end": source.end,
                    }
                ],
                "formulas": [],
                "how": [{"text": "Oran $P(B \\mid A)$ ile, B1 parçasında.", "page": None}],
                "solution": None,
            }
        ],
        "mistake": "",
        "check": None,
    }


def test_a_lesson_is_written_when_it_is_opened_and_kept(client, doc_id, monkeypatch):
    calls = []
    monkeypatch.setattr(studio, "lesson", lambda *a, **k: calls.append(1) or lesson_stub(*a))
    url = f"/api/docs/{doc_id}/topics/0"
    found = wait_for(lambda: client.get(url).json(), lambda r: r["state"] == "ready")
    (section,) = found["lesson"]["sections"]
    (added,), (noted,), (with_formula,) = section["why"], section["what"], section["how"]
    assert noted["rects"] and noted["page"] == 1
    assert added == {"text": "Ek açıklama.", "page": None}
    # A formula in a sentence arrives as a tree among the words.
    kinds = [type(part).__name__ for part in with_formula["text_parts"]]
    assert kinds == ["str", "list", "str", "list", "str"]
    assert client.get(url).json() == found and calls == [1]
    doc = client.get(f"/api/docs/{doc_id}").json()
    assert (doc["place"], doc["topics"][0]["written"]) == (0, True)
    assert client.get(f"/api/docs/{doc_id}/topics/9").status_code == 404


def test_reading_progress_counts_opened_topics_but_not_a_look(client, doc_id, monkeypatch):
    monkeypatch.setattr(studio, "lesson", lesson_stub)
    url = f"/api/docs/{doc_id}/topics/1"
    wait_for(lambda: client.get(f"{url}?peek=true").json(), lambda r: r["state"] == "ready")
    reading = client.get("/api/docs").json()[0]["reading"]
    assert (reading["read"], reading["started"], reading["topics"]) == (0, False, 2)
    client.get(url)
    reading = client.get("/api/docs").json()[0]["reading"]
    assert (reading["read"], reading["started"], reading["topic"]) == (1, True, 1)
    assert (reading["page"], reading["last"]) == (2, True)


def test_a_lesson_that_fails_says_why_and_can_be_tried_again(client, doc_id, monkeypatch):
    def broken(material, llm, seed=0, show=None):
        raise ModelUnavailable("out_of_memory")

    monkeypatch.setattr(studio, "lesson", broken)
    url = f"/api/docs/{doc_id}/topics/0"
    found = wait_for(lambda: client.get(url).json(), lambda r: r["state"] == "failed")
    assert found == {"state": "failed", "error": "out_of_memory", "draft": []}
    monkeypatch.setattr(studio, "lesson", lesson_stub)
    client.post(f"{url}/again")
    wait_for(lambda: client.get(url).json(), lambda r: r["state"] == "ready")


def test_opening_a_document_prepares_its_lessons(settings, llm, tmp_path, monkeypatch):
    monkeypatch.setattr(studio, "lesson", lesson_stub)
    monkeypatch.setattr(studio, "make", lambda *a, **k: iter(()))
    client = start(settings, llm, prepare=True)
    doc_id = add(client, typst_pdf(tmp_path, BODY))
    doc = wait_for(
        lambda: client.get(f"/api/docs/{doc_id}").json(),
        lambda d: all(topic["written"] for topic in d["topics"]),
    )
    assert doc["progress"]["lessons"] == 2


# conversation


def reply_stub(seen):
    def reply(question, material, llm, previous=None, named=False, solved=None, **more):
        seen.append((question, [t.title for t in material.topics], previous, named))
        quote = "Veri oradaysa buna isabet denir."
        source = evidence_for(material.pages, quote)
        yield {"type": "sentence", "i": 0, "text": "Buna isabet denir."}
        yield {
            "type": "source",
            "i": 0,
            "page": 1,
            "quote": quote,
            "start": source.start,
            "end": source.end,
            "text": "Buna isabet denir.",
        }
        yield {"type": "done", "status": "answered"}

    return reply


def test_a_reply_shows_its_page_and_is_remembered(client, doc_id, monkeypatch):
    seen = []
    monkeypatch.setattr(server, "tutor_reply", reply_stub(seen))
    topic, sentence, source, done = ask(client, doc_id, "Önbellek isabet nedir?")
    assert (topic["type"], topic["title"], topic["pages"]) == ("topic", "Önbellek", [1])
    assert (sentence["type"], source["type"], source["i"]) == ("sentence", "source", 0)
    assert all(0 <= rect["x"] <= 1 and rect["w"] > 0 for rect in source["rects"])
    assert (done["status"], done["topic"]) == ("answered", 0)

    [saved] = client.get(f"/api/docs/{doc_id}/turns").json()
    assert saved["reply"]["sentences"][0]["rects"] == source["rects"]
    assert (saved["question"], saved["id"]) == ("Önbellek isabet nedir?", done["id"])

    ask(client, doc_id, "daha ayrıntılı açıkla")
    _, titles, previous, _ = seen[-1]
    assert titles == ["Önbellek"]
    assert previous == ("Önbellek isabet nedir?", "Buna isabet denir.")

    client.delete(f"/api/turns/{saved['id']}")
    assert len(client.get(f"/api/docs/{doc_id}/turns").json()) == 1


def test_a_model_failure_is_an_event_and_nothing_is_saved(client, doc_id, monkeypatch):
    def reply(*args, **kwargs):
        raise ModelUnavailable("not_running")
        yield

    monkeypatch.setattr(server, "tutor_reply", reply)
    assert ask(client, doc_id, "İsabet nedir?")[-1] == {"type": "error", "code": "not_running"}
    assert client.get(f"/api/docs/{doc_id}/turns").json() == []


def test_without_the_embedding_model_keyword_search_still_works(client, llm, tmp_path, monkeypatch):
    llm.embed_works = False
    doc_id = add(client, typst_pdf(tmp_path, BODY))
    assert client.get(f"/api/docs/{doc_id}").json()["embedded"] is False
    seen = []
    monkeypatch.setattr(server, "tutor_reply", reply_stub(seen))
    ask(client, doc_id, "geri yazma")
    assert seen[0][1] == ["Yazma"]


def test_opening_a_document_embeds_it_for_a_new_model(client, llm, settings, doc_id):
    llm.embed_model = "newer"
    again = start(replace(settings, embed_model="newer"), llm)
    assert again.get(f"/api/docs/{doc_id}").json()["embedded"] is False
    wait_for(lambda: again.get("/api/docs").json()[0], lambda doc: doc["embedded"])


def test_answers_from_before_become_turns(client, llm, settings, doc_id):
    store = Store(settings.data_dir / "sinav-kampi.db")
    evidence = evidence_for(store.get_pages(doc_id), "Veri oradaysa buna isabet denir.")
    claims = [{"text": "x", "evidence": asdict(evidence)}]
    store.add_answer(doc_id, "Eski soru", "answered", claims, [], [1])
    store.set_setting("old_answers_moved", False)
    again = start(settings, llm)
    [turn] = again.get(f"/api/docs/{doc_id}/turns").json()
    assert turn["question"] == "Eski soru"
    assert turn["reply"]["sentences"][0]["rects"]
    assert len(start(settings, llm).get(f"/api/docs/{doc_id}/turns").json()) == 1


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
    assert client.get(f"/api/docs/{doc_id}/turns").json() == []


# exams


def make_question(pages, kind="choice"):
    return Question(
        kind,
        f"Aranan veri önbellekteyse buna ne denir? ({kind})",
        ("ıska", "isabet", "blok", "küme") if kind == "choice" else (),
        "isabet",
        evidence_for(pages, "Veri oradaysa buna isabet denir."),
        level="medium",
        sort="choice",
        topic="Önbellek",
    )


def maker(*kinds, extra=()):
    def make(topics, pages, readings, llm, *, count, made=(), **kwargs):
        for kind in kinds:
            yield {"type": "question", "question": make_question(pages, kind)}
        yield from extra

    return make


def new_exam(client, doc_id, count=2):
    body = {"count": count, "level": "medium"}
    return client.post(f"/api/docs/{doc_id}/exams", json=body).json()["id"]


def wait_open(client, exam_id):
    url = f"/api/exams/{exam_id}"
    return wait_for(lambda: client.get(url).json(), lambda e: e["status"] == "open")


@pytest.fixture
def exam_id(client, doc_id, monkeypatch):
    rejected = {"type": "rejected", "reason": "duplicate", "prompt": "x"}
    monkeypatch.setattr(examroom, "make", maker("choice", "short", extra=[rejected]))
    monkeypatch.setattr(
        examroom,
        "grade",
        lambda q, given, llm: Grade(given == q.answer, "model" if given else "blank"),
    )
    exam_id = new_exam(client, doc_id, 3)
    wait_open(client, exam_id)
    return exam_id


def check(client, exam_id, position, given):
    url = f"/api/exams/{exam_id}/responses/{position}/check"
    return client.post(url, json={"given": given})


def finish(client, exam_id):
    return client.post(f"/api/exams/{exam_id}/finish").json()


def test_an_open_exam_does_not_give_its_answers_away(client, exam_id):
    exam = client.get(f"/api/exams/{exam_id}").json()
    assert (len(exam["questions"]), exam["count"], exam["rejected"]) == (2, 3, 1)
    assert exam["rejected_by"] == {"duplicate": 1}
    for question in exam["questions"]:
        assert not {"answer", "steps", "evidence", "notes", "explanation"} & set(question)


def test_an_answer_is_checked_at_once_and_only_once(client, exam_id):
    first, second = check(client, exam_id, 0, "isabet").json()["questions"]
    assert first["grade"]["correct"] is True
    assert first["answer"] == "isabet" and first["evidence"]["rects"]
    assert "answer" not in second
    again = check(client, exam_id, 0, "ıska")
    assert (again.status_code, again.json()["detail"]) == (409, "wrong_state")


def test_wrong_answers_lead_back_to_their_page(client, doc_id, exam_id):
    check(client, exam_id, 0, "isabet")
    exam = finish(client, exam_id)
    assert exam["status"] == "finished"
    first, second = exam["questions"]
    assert first["grade"]["correct"] is True
    assert (second["grade"]["correct"], second["grade"]["method"]) == (False, "blank")
    assert second["evidence"]["page"] == 1 and second["evidence"]["rects"]

    doc = client.get(f"/api/docs/{doc_id}").json()
    assert (doc["missed"], doc["topics"][0]["missed"]) == (1, 1)
    assert doc["last_exam"] == {"correct": 1, "answered": 2, "total": 2}
    [missed] = client.get(f"/api/docs/{doc_id}/missed").json()
    assert (missed["exam"], missed["position"], missed["topic_id"]) == (exam_id, 1, 0)
    assert missed["answer"] == "isabet" and missed["evidence"]["rects"]


def test_the_student_can_overrule_a_grade(client, exam_id):
    early = client.post(f"/api/exams/{exam_id}/responses/1/review", json={"correct": True})
    assert early.status_code == 409
    assert (
        check(client, exam_id, 1, "isabet olur").json()["questions"][1]["grade"]["correct"] is False
    )
    changed = client.post(f"/api/exams/{exam_id}/responses/1/review", json={"correct": True}).json()
    assert changed["questions"][1]["grade"] == {"correct": True, "method": "self", "note": ""}


def test_prepared_questions_are_used_first_and_only_once(client, doc_id, settings, monkeypatch):
    store = Store(settings.data_dir / "sinav-kampi.db")
    store.add_to_pool(doc_id, "medium", make_question(store.get_pages(doc_id), "choice"))
    monkeypatch.setattr(examroom, "make", lambda *a, **k: pytest.fail("the pool was enough"))
    exam = wait_open(client, new_exam(client, doc_id, 1))
    assert len(exam["questions"]) == 1 and store.pool(doc_id, "medium") == []


def test_stopping_keeps_the_questions_made_so_far(client, doc_id, monkeypatch):
    went_on = threading.Event()
    stopped = threading.Event()

    def make(topics, pages, readings, llm, **kwargs):
        yield {"type": "question", "question": make_question(pages)}
        stopped.wait(10)
        yield {"type": "question", "question": make_question(pages, "short")}
        went_on.set()

    monkeypatch.setattr(examroom, "make", make)
    exam_id = new_exam(client, doc_id, 5)
    wait_for(lambda: client.get(f"/api/exams/{exam_id}").json(), lambda e: e["questions"])
    exam = client.post(f"/api/exams/{exam_id}/stop").json()
    stopped.set()
    assert (exam["status"], exam["error"], len(exam["questions"])) == ("open", None, 1)
    assert not went_on.wait(0.3)
    assert len(client.get(f"/api/exams/{exam_id}").json()["questions"]) == 1


def test_deleting_the_document_stops_the_exam(client, doc_id, monkeypatch):
    started, deleted, went_on = (threading.Event() for _ in range(3))

    def make(topics, pages, readings, llm, **kwargs):
        started.set()
        deleted.wait(10)
        yield {"type": "rejected", "reason": "duplicate", "prompt": "x"}
        went_on.set()

    monkeypatch.setattr(examroom, "make", make)
    new_exam(client, doc_id, 5)
    started.wait(10)
    client.delete(f"/api/docs/{doc_id}")
    deleted.set()
    assert not went_on.wait(0.3)


def test_a_grading_bug_still_grades_the_question(client, exam_id, monkeypatch):
    def grade(question, given, llm):
        raise ZeroDivisionError

    monkeypatch.setattr(examroom, "grade", grade)
    first = check(client, exam_id, 0, "isabet").json()["questions"][0]
    assert (first["grade"]["correct"], first["grade"]["note"]) == (False, "needs_review")


def test_unfinished_work_is_picked_up_after_a_restart(client, llm, settings, exam_id):
    store = Store(settings.data_dir / "sinav-kampi.db")
    doc_id = store.get_exam(exam_id).document_id
    writing = store.create_exam(doc_id, {"count": 3, "level": "medium", "seed": 1})
    store.update_exam(exam_id, status="grading")
    store.update_document(doc_id, status="preparing")

    again = start(settings, llm)
    wait_for(lambda: again.get("/api/docs").json()[0], lambda doc: doc["status"] == "ready")
    assert again.get(f"/api/exams/{writing}").json()["status"] == "open"
    assert again.get(f"/api/exams/{exam_id}").json()["status"] == "open"


def test_an_exam_needs_the_language_model(client, llm, doc_id):
    llm.running = False
    response = client.post(f"/api/docs/{doc_id}/exams", json={"count": 5})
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


def test_files_are_asked_about_again_but_page_pictures_are_kept(client, doc_id):
    assert client.get("/js/app.js").headers["cache-control"] == "no-cache"
    picture = client.get(f"/api/docs/{doc_id}/pages/1/image?w=400")
    assert "max-age" in picture.headers["cache-control"]


def test_a_lesson_being_written_shows_what_it_has_so_far(client, doc_id, monkeypatch):
    release = threading.Event()

    def slow(material, llm, seed=0, show=None):
        show("İlk cümle hazır.")
        release.wait(10)
        return lesson_stub(material, llm)

    monkeypatch.setattr(studio, "lesson", slow)
    url = f"/api/docs/{doc_id}/topics/0"
    found = wait_for(lambda: client.get(url).json(), lambda r: r.get("draft"))
    assert (found["state"], found["draft"]) == ("making", [["İlk cümle hazır."]])
    release.set()
    found = wait_for(lambda: client.get(url).json(), lambda r: r["state"] == "ready")
    assert "draft" not in found


def test_a_lesson_without_an_example_points_to_the_ones_after_it():
    from sinavkampi.outline import Segment, Topic
    from sinavkampi.server import solved_elsewhere

    topics = [
        Topic(0, "Bayes", "concept", (Segment(1, 0, 5),)),
        Topic(1, "Örnek 2", "example", (Segment(3, 0, 5),)),
        Topic(2, "Entropi", "concept", (Segment(5, 0, 5),)),
    ]
    lesson = {"sections": [{"solution": None, "formulas": [{"latex": "a = b"}]}]}
    assert solved_elsewhere(topics, 0, lesson) == [{"id": 1, "title": "Örnek 2", "page": 3}]
    lesson["sections"][0]["solution"] = {"steps": []}
    assert solved_elsewhere(topics, 0, lesson) == []


def test_a_known_method_gets_the_apps_own_worked_example():
    from sinavkampi.server import app_examples

    examples = app_examples("Bayes Teoremi", "", 3, "Turkish")
    assert [p.family for p in examples] == ["bayes"] and len(examples[0].steps) >= 3
    assert app_examples("Bayes Teoremi", "", 3, "Turkish") == examples
    assert app_examples("Giriş", "Kernel donanımı yönetir.", 3, "Turkish") == []
    assert len(app_examples("Özet", "FCFS, SJF ve Round Robin anlatılır.", 3, "Turkish")) == 2


def test_an_example_the_lesson_could_not_solve_points_at_its_page():
    from sinavkampi.server import unsolved_pages

    example = Topic(0, "Örnek 1", "example", (Segment(7, 0, 5),))
    concept = Topic(1, "Tanım", "concept", (Segment(2, 0, 5),))
    assert unsolved_pages(example, {"sections": [{"solution": None}]}) == [7]
    long = Topic(0, "Örnek 2", "example", (Segment(7, 0, 5), Segment(8, 0, 5), Segment(9, 0, 5)))
    assert unsolved_pages(long, {"sections": []}) == [8, 9]
    texts = {7: "Soru", 8: "Verilenler", 9: "Çözüm: ..."}
    assert unsolved_pages(long, {"sections": []}, texts) == [9]
    assert unsolved_pages(example, {"sections": [{"solution": {"steps": []}}]}) == []
    assert unsolved_pages(concept, {"sections": [{"solution": None}]}) == []


def test_a_mistake_put_right_leaves_the_list_and_stays_off(client, doc_id, exam_id):
    finish(client, exam_id)
    before = client.get(f"/api/docs/{doc_id}/missed").json()
    first = before[0]
    url = f"/api/docs/{doc_id}/missed/{first['exam']}/{first['position']}"
    assert client.post(url, json={"given": "bambaşka bir şey"}).json() == {"correct": False}
    assert len(client.get(f"/api/docs/{doc_id}/missed").json()) == len(before)
    assert client.post(url, json={"given": first["answer"]}).json() == {"correct": True}
    assert len(client.get(f"/api/docs/{doc_id}/missed").json()) == len(before) - 1
    assert client.get(f"/api/docs/{doc_id}").json()["missed"] == len(before) - 1
    sat = client.get(f"/api/exams/{first['exam']}").json()["questions"]
    assert not any(q["grade"]["correct"] for q in sat)  # the exam keeps what was answered then


def test_the_processes_of_a_question_are_drawn_as_a_table():
    from sinavkampi.server import paragraph

    table = paragraph("P1: geliş 0, işlemci süresi 5\nP2: geliş 3, işlemci süresi x")
    assert table == {
        "head": ["Süreç", "Geliş", "İşlemci süresi"],
        "rows": [["P1", "0", "5"], ["P2", "3", "x"]],
    }
    english = paragraph("P1: arrives at 0, burst 5, priority 2")
    assert english["head"] == ["Process", "Arrival", "Burst", "Priority"]
    assert paragraph("Ortalama bekleme süresi kaçtır?") == ["Ortalama bekleme süresi kaçtır?"]


def test_an_exam_on_a_named_method_starts_without_the_model(client, llm, tmp_path):
    body = BODY + "\n\nRound Robin her surece sirayla bir zaman dilimi verir."
    doc_id = add(client, typst_pdf(tmp_path, body, "rr"))
    llm.running = False
    llm.replies = [ModelUnavailable("not_running")]
    response = client.post(f"/api/docs/{doc_id}/exams", json={"count": 4, "level": "medium"})
    assert response.status_code == 201
    exam_id = response.json()["id"]
    exam = wait_for(
        lambda: client.get(f"/api/exams/{exam_id}").json(), lambda e: e["status"] != "making"
    )
    assert [q["sort"] for q in exam["questions"]] == ["family"] * 4
    easy = client.post(f"/api/docs/{doc_id}/exams", json={"count": 4, "level": "easy"})
    assert easy.status_code == 503


# A note that computes numbers on one page and uses them in an example on the next.
CHAIN = """
= Ağaç
Sisli ve gecikmeli olma olasılığı 0,2 · 0,7 = 0,14 olur. Gecikme olasılığı ise
0,2 · 0,7 + 0,8 · 0,1 = 0,22 bulunur.
#pagebreak()
= Örnek 1
Örnek 1 (vapur gecikti). Sisli olma olasılığı 0,14 / 0,22 = 0,636 olur.
"""


class Silent(FakeOllama):
    """Writes no sentence, so that a reply is the calculation alone."""

    def stream_json(self, system, user, schema, **kwargs):
        yield '{"found": true, "sentences": []}'


def chain_example(client, settings, tmp_path) -> tuple[str, int]:
    """The note, its example's topic, and that topic's lesson as the app would have kept it."""
    path = typst_pdf(tmp_path, CHAIN)
    doc_id = client.post("/api/docs", files={"file": ("zincir.pdf", path.read_bytes())}).json()[
        "id"
    ]
    wait_for(lambda: client.get("/api/docs").json()[0], lambda d: d["status"] == "ready")
    topics = client.get(f"/api/docs/{doc_id}").json()["topics"]
    topic = next(t["id"] for t in topics if t["title"].startswith("Örnek"))
    worked = {
        "steps": drawn(solve([{"say": "Bölelim.", "expression": "0.14 / 0.22"}])),
        "status": "matches",
        "note": "0,636",
        "agreed": True,
    }
    section = {"title": "Vapur", "why": [], "what": [], "how": [], "formulas": []}
    lesson = {"topic": topic, "title": "Örnek 1", "pages": [2], "mistake": "", "check": None}
    lesson["sections"] = [{**section, "solution": worked}]
    Store(settings.data_dir / "sinav-kampi.db").save_lesson(doc_id, topic, lesson, "small")
    return doc_id, topic


def brought(solution: dict) -> list[tuple[str, str, int, bool]]:
    return [
        (s["value"], s["operation"], s["page"], bool(s["rects"]))
        for step in solution["steps"]
        for s in step.get("sources", [])
    ]


EXPECTED = [("0,14", "0,2 · 0,7", 1, True), ("0,22", "0,2 · 0,7 + 0,8 · 0,1", 1, True)]


def test_a_lesson_and_an_answer_name_where_the_numbers_of_a_step_come_from(settings, tmp_path):
    client = start(settings, Silent())
    doc_id, topic = chain_example(client, settings, tmp_path)
    shown = client.get(f"/api/docs/{doc_id}/topics/{topic}").json()["lesson"]
    assert brought(shown["sections"][0]["solution"]) == EXPECTED

    response = client.post(f"/api/docs/{doc_id}/ask", json={"question": "Örnek 1 nasıl çözülür?"})
    events = [json.loads(line) for line in response.text.splitlines()]
    [sent] = [e for e in events if e["type"] == "solution"]
    assert brought(sent["solution"]) == EXPECTED
    [saved] = client.get(f"/api/docs/{doc_id}/turns").json()
    assert brought(saved["reply"]["solution"]) == EXPECTED
    # Worked out when shown: what is kept holds no source of its own.
    [kept] = Store(settings.data_dir / "sinav-kampi.db").list_turns(doc_id)
    assert not brought(kept["reply"]["solution"])
