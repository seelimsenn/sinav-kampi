"""The API end to end with a real PDF and storage; only the model's work is replaced."""

import json
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient
from pdf_fixtures import image_pdf, typst_pdf

from sinavkampi import examroom, server
from sinavkampi.config import Settings
from sinavkampi.ollama import ModelUnavailable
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


@pytest.fixture
def llm():
    return FakeOllama()


@pytest.fixture
def client(tmp_path, llm):
    settings = Settings(tmp_path / "data", "small", "embed", "http://127.0.0.1:1", 0)
    return TestClient(server.create_app(settings, llm), base_url="http://127.0.0.1")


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
    ask(client, doc_id, "geri yazma")
    assert [hit.chunk.page for hit in seen] == [2]


# exams


def make_question(pages, kind="choice"):
    return Question(
        kind,
        "Aranan veri önbellekteyse buna ne denir?",
        ("ıska", "isabet", "blok", "küme") if kind == "choice" else (),
        "isabet",
        (),
        "Tanım gereği.",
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


def test_an_exam_needs_the_language_model(client, llm, doc_id):
    llm.running = False
    response = client.post(f"/api/docs/{doc_id}/exams", json={"count": 5, "kinds": ["choice"]})
    assert (response.status_code, response.json()["detail"]) == (503, "not_running")


# settings and access


def test_the_language_model_can_be_changed_and_is_remembered(client, llm):
    assert client.get("/api/status").json()["models"] == ["large", "small"]
    client.put("/api/settings", json={"chat_model": "large"})
    assert client.get("/api/status").json()["chat_model"] == "large"
    assert client.put("/api/settings", json={"chat_model": "missing"}).status_code == 409


@pytest.mark.parametrize(
    "headers", [{"Origin": "http://example.com"}, {"Sec-Fetch-Site": "cross-site"}]
)
def test_other_websites_cannot_use_the_server(client, headers):
    assert client.post("/api/docs/sample", headers=headers).status_code == 403


def test_other_host_names_are_refused(client):
    assert client.get("/api/docs", headers={"Host": "example.com"}).status_code == 400


def test_pages_forbid_inline_code(client):
    response = client.get("/")
    assert "script-src 'self'" in response.headers["content-security-policy"]
    assert "unsafe" not in response.headers["content-security-policy"]
