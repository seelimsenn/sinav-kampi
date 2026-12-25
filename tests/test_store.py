import sqlite3
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

from sinavkampi.store import Store
from sinavkampi.types import Chunk, Claim, Evidence, Grade, Page, Question

EVIDENCE = Evidence(1, 0, 3, "Zar")
QUESTION = Question("choice", "Kaç yüz?", ("4", "6", "8", "10"), "6", EVIDENCE)


@pytest.fixture
def store(tmp_path):
    store = Store(tmp_path / "db.sqlite")
    yield store
    store.close()


def add(store, sha="abc"):
    return store.add_document("Notlar", "notlar.pdf", sha)


def test_document_lifecycle(store):
    document = add(store)
    assert (document.status, document.progress, document.embedded) == ("preparing", 0.0, False)
    assert len(document.id) == 32
    store.update_document(document.id, status="ready", progress=1.0, page_count=2)
    assert store.get_document(document.id).page_count == 2
    assert store.find_by_sha("abc").id == document.id
    assert [d.id for d in store.list_documents()] == [document.id]
    assert store.get_document("yok") is None and store.find_by_sha("yok") is None


def test_same_content_cannot_be_stored_twice(store):
    add(store)
    with pytest.raises(sqlite3.IntegrityError):
        add(store)


def test_unknown_column_is_refused(store):
    with pytest.raises(ValueError):
        store.update_document(add(store).id, sha256="x")


def test_pages_chunks_and_embeddings_round_trip(store):
    doc = add(store).id
    pages = [Page(1, "Zar atılır.", "text"), Page(2, "", "scanned")]
    chunks = [Chunk(0, 1, 0, 3, "Zar", "Başlık"), Chunk(1, 1, 4, 11, "atılır.")]
    store.save_pages(doc, pages)
    store.save_chunks(doc, chunks)
    assert store.get_pages(doc) == pages
    assert store.get_chunks(doc) == chunks
    vectors = np.array([[1, 0], [0, 1]], dtype=np.float32)
    store.save_embeddings(doc, [0], vectors[:1], "m")
    assert store.get_embeddings(doc, "m") is None  # not all of them yet
    store.save_embeddings(doc, [1], vectors[1:], "m")
    assert np.array_equal(store.get_embeddings(doc, "m"), vectors)
    assert store.get_embeddings(doc, "other-model") is None


def test_answers_keep_claims(store):
    doc = add(store).id
    answer = store.add_answer(
        doc, "Soru?", "answered", [Claim("İddia", EVIDENCE)], [{"r": 1}], [3, 1]
    )
    stored = store.get_answer(answer)
    assert stored.claims[0]["evidence"]["quote"] == "Zar"
    assert stored.dropped == [{"r": 1}]
    assert stored.pages == [3, 1]
    assert store.list_answers(doc) == [stored]


def test_exam_questions_and_responses(store):
    doc = add(store).id
    exam = store.create_exam(doc, {"count": 1})
    question_id = store.add_exam_question(exam, 0, QUESTION)
    [stored] = store.get_exam_questions(exam)
    assert (stored.id, stored.position, stored.question) == (question_id, 0, QUESTION)
    store.save_response(question_id, "4", None)
    store.save_response(question_id, "6", Grade(True, "choice"))
    assert store.get_responses(exam)[question_id].given == "6"
    assert store.get_responses(exam)[question_id].grade == Grade(True, "choice")
    assert store.get_exam(exam).finished_at is None
    store.update_exam(exam, status="finished", finished=True)
    assert store.get_exam(exam).finished_at
    assert store.get_exam(exam).settings == {"count": 1}
    assert [e.id for e in store.list_exams(doc)] == [exam]


def test_deleting_a_document_deletes_everything(store):
    doc = add(store).id
    store.save_pages(doc, [Page(1, "Zar", "text")])
    store.save_chunks(doc, [Chunk(0, 1, 0, 3, "Zar")])
    answer = store.add_answer(doc, "?", "unverified", [], [], [])
    exam = store.create_exam(doc, {})
    store.save_response(store.add_exam_question(exam, 0, QUESTION), "6", None)
    store.delete_document(doc)
    assert store.get_answer(answer) is None and store.get_exam(exam) is None
    tables = ["documents", "pages", "chunks", "answers", "exams", "exam_questions"]
    for table in [*tables, "exam_responses"]:
        assert store._db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0, table


def test_settings_and_reopening(tmp_path):
    first = Store(tmp_path / "s.sqlite")
    assert first.get_setting("mode", "combined") == "combined"
    first.set_setting("mode", "keyword")
    first.set_setting("mode", "meaning")
    first.close()
    second = Store(tmp_path / "s.sqlite")
    assert second.get_setting("mode") == "meaning"
    assert second._db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    second.close()


def test_many_threads_can_write(store):
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda n: add(store, sha=str(n)), range(40)))
    assert len(store.list_documents()) == 40


def test_answers_and_exams_can_be_deleted_one_by_one(store):
    doc = add(store).id
    answers = [store.add_answer(doc, "?", "unverified", [], [], []) for _ in range(2)]
    exams = [store.create_exam(doc, {}) for _ in range(2)]
    store.save_response(store.add_exam_question(exams[0], 0, QUESTION), "6", None)
    store.delete_answer(answers[0])
    store.delete_exam(exams[0])
    assert [a.id for a in store.list_answers(doc)] == answers[1:]
    assert [e.id for e in store.list_exams(doc)] == exams[1:]
    assert store._db.execute("SELECT count(*) FROM exam_responses").fetchone()[0] == 0


def test_exam_update_changes_only_what_is_passed(store):
    exam = store.create_exam(add(store).id, {})
    assert (store.get_exam(exam).status, store.get_exam(exam).details) == ("making", {})
    store.update_exam(exam, details={"rejected": {"duplicate": 2}})
    assert store.get_exam(exam).status == "making"
    store.update_exam(exam, status="open")
    store.update_exam(exam, finished=True)
    stored = store.get_exam(exam)
    assert (stored.status, stored.details) == ("open", {"rejected": {"duplicate": 2}})
    assert stored.finished_at
    store.update_exam(exam)
    assert store.get_exam(exam) == stored


def test_exams_can_be_listed_by_status(store):
    doc = add(store).id
    first, second, third = (store.create_exam(doc, {}) for _ in range(3))
    store.update_exam(second, status="open")
    assert [e.id for e in store.list_exams_by_status("making")] == [third, first]
    assert [e.id for e in store.list_exams_by_status("open")] == [second]


def test_answers_are_numbered_per_document_and_keep_their_number(store):
    first, second = add(store).id, add(store, sha="other").id

    def ask(doc):
        return store.add_answer(doc, "?", "answered", [], [], [])

    ids = [ask(first) for _ in range(3)]
    assert store.get_answer(ask(second)).number == 0
    assert [store.get_answer(i).number for i in ids] == [0, 1, 2]
    store.delete_answer(ids[1])
    assert store.get_answer(ids[2]).number == 2
    assert store.get_answer(ask(first)).number == 3


def test_deleted_text_is_gone_from_the_files(store, tmp_path):
    doc = add(store).id
    store.save_pages(doc, [Page(n, "GIZLI-METIN " * 500, "text") for n in range(1, 20)])
    store.delete_document(doc)
    assert not any(b"GIZLI-METIN" in path.read_bytes() for path in tmp_path.iterdir())
