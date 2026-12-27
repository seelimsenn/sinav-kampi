"""SQLite storage for documents, their passages, answers and exams."""

import json
import secrets
import sqlite3
import threading
from dataclasses import asdict, dataclass, fields, is_dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from sinavkampi.types import Chunk, Evidence, Grade, Page, Question

_SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY, title TEXT NOT NULL, file_name TEXT NOT NULL, sha256 TEXT NOT NULL UNIQUE,
    page_count INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'preparing',
    progress REAL NOT NULL DEFAULT 0, error TEXT NOT NULL DEFAULT '',
    embedded INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS pages (
    document_id TEXT NOT NULL REFERENCES documents ON DELETE CASCADE,
    number INTEGER NOT NULL, text TEXT NOT NULL, status TEXT NOT NULL,
    PRIMARY KEY (document_id, number));
CREATE TABLE IF NOT EXISTS chunks (
    document_id TEXT NOT NULL REFERENCES documents ON DELETE CASCADE,
    id INTEGER NOT NULL, page INTEGER NOT NULL, start INTEGER NOT NULL, "end" INTEGER NOT NULL,
    text TEXT NOT NULL, heading TEXT NOT NULL, embedding BLOB, embed_model TEXT,
    PRIMARY KEY (document_id, id));
CREATE TABLE IF NOT EXISTS answers (
    id INTEGER PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents ON DELETE CASCADE,
    question TEXT NOT NULL, status TEXT NOT NULL, claims TEXT NOT NULL, dropped TEXT NOT NULL,
    pages TEXT NOT NULL, number INTEGER NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS exams (
    id INTEGER PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents ON DELETE CASCADE,
    settings TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL, finished_at TEXT,
    details TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS exam_questions (
    id INTEGER PRIMARY KEY, exam_id INTEGER NOT NULL REFERENCES exams ON DELETE CASCADE,
    position INTEGER NOT NULL, question TEXT NOT NULL, UNIQUE (exam_id, position));
CREATE TABLE IF NOT EXISTS exam_responses (
    question_id INTEGER PRIMARY KEY REFERENCES exam_questions ON DELETE CASCADE,
    given TEXT NOT NULL, grade TEXT);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS lessons (
    document_id TEXT NOT NULL REFERENCES documents ON DELETE CASCADE,
    topic INTEGER NOT NULL, body TEXT NOT NULL, model TEXT NOT NULL, created_at TEXT NOT NULL,
    PRIMARY KEY (document_id, topic));
CREATE TABLE IF NOT EXISTS readings (
    document_id TEXT NOT NULL REFERENCES documents ON DELETE CASCADE,
    page INTEGER NOT NULL, text TEXT NOT NULL, model TEXT NOT NULL,
    PRIMARY KEY (document_id, page));
CREATE TABLE IF NOT EXISTS turns (
    id INTEGER PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents ON DELETE CASCADE,
    question TEXT NOT NULL, reply TEXT NOT NULL, topic INTEGER, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS pool (
    id INTEGER PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents ON DELETE CASCADE,
    level TEXT NOT NULL, question TEXT NOT NULL, created_at TEXT NOT NULL);
"""

_DOCUMENT_UPDATES = {"status", "progress", "error", "page_count", "embedded"}


@dataclass(frozen=True)
class Document:
    id: str  # 32 hex digits
    title: str
    file_name: str  # as the user's file was called; never used as a path
    sha256: str
    page_count: int
    status: str  # "preparing", "ready" or "failed"
    progress: float  # 0..1
    error: str  # error code when failed, else ""
    embedded: bool  # every chunk has a vector, so search by meaning works
    created_at: str  # ISO 8601, UTC


@dataclass(frozen=True)
class Answer:
    id: int
    document_id: str
    question: str
    status: str
    claims: list  # plain dicts, as decoded from JSON
    dropped: list
    pages: list[int]  # the pages that were read
    number: int  # 0-based within the document; unchanged when other answers are deleted
    created_at: str


@dataclass(frozen=True)
class Exam:
    id: int
    document_id: str
    settings: dict
    status: str  # "making", "open", "grading" or "finished"
    created_at: str
    finished_at: str | None
    details: dict  # e.g. counts of rejected questions, an error code


@dataclass(frozen=True)
class ExamQuestion:
    id: int
    position: int
    question: Question


@dataclass(frozen=True)
class Response:
    given: str
    grade: Grade | None  # None until graded


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _dump(value) -> str:
    """JSON text; dataclasses (claims, questions, grades) are written as objects."""

    def plain(item):
        if is_dataclass(item):
            return asdict(item)
        raise TypeError(f"cannot store {type(item).__name__}")

    return json.dumps(value, ensure_ascii=False, default=plain)


def _question(text: str) -> Question:
    data = json.loads(text)
    data["options"] = tuple(data["options"])
    data["evidence"] = Evidence(**data["evidence"])
    # Older databases also hold fields that Question no longer has.
    return Question(**{f.name: data[f.name] for f in fields(Question) if f.name in data})


class Store:
    """One connection behind a lock, so any worker thread may call any method."""

    def __init__(self, path: Path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.execute("PRAGMA secure_delete=ON")  # overwrite deleted text, do not just unlink it
        self._db.executescript(_SCHEMA)

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def _write(self, sql: str, args=()) -> sqlite3.Cursor:
        with self._lock, self._db:
            return self._db.execute(sql, args)

    def _rows(self, sql: str, args=()) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    # documents

    def add_document(self, title: str, file_name: str, sha256: str, doc_id: str = "") -> Document:
        """A new "preparing" document. Raises sqlite3.IntegrityError for a known sha256."""
        doc_id = doc_id or secrets.token_hex(16)
        self._write(
            "INSERT INTO documents (id, title, file_name, sha256, created_at) VALUES (?,?,?,?,?)",
            (doc_id, title, file_name, sha256, _now()),
        )
        return self.get_document(doc_id)

    def _documents(self, clause: str, args=()) -> list[Document]:
        rows = self._rows(f"SELECT * FROM documents {clause}", args)
        return [Document(**{**dict(row), "embedded": bool(row["embedded"])}) for row in rows]

    def get_document(self, doc_id: str) -> Document | None:
        return next(iter(self._documents("WHERE id = ?", (doc_id,))), None)

    def find_by_sha(self, sha256: str) -> Document | None:
        return next(iter(self._documents("WHERE sha256 = ?", (sha256,))), None)

    def list_documents(self) -> list[Document]:
        """Newest first."""
        return self._documents("ORDER BY created_at DESC, id")

    def update_document(self, doc_id: str, **fields) -> None:
        unknown = set(fields) - _DOCUMENT_UPDATES
        if unknown:
            raise ValueError(f"cannot update {sorted(unknown)}")
        columns = ", ".join(f"{name} = ?" for name in fields)
        self._write(f"UPDATE documents SET {columns} WHERE id = ?", (*fields.values(), doc_id))

    def delete_document(self, doc_id: str) -> None:
        self._write("DELETE FROM documents WHERE id = ?", (doc_id,))
        with self._lock:  # the write-ahead log still holds the old text until it is emptied
            self._db.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    # pages, chunks, vectors

    def forget_derived(self, doc_id: str) -> None:
        """Lessons, formula readings and stocked questions, all made from the pages' text."""
        with self._lock, self._db:
            for table in ("lessons", "readings", "pool"):
                self._db.execute(f"DELETE FROM {table} WHERE document_id = ?", (doc_id,))

    def save_pages(self, doc_id: str, pages: list[Page]) -> None:
        with self._lock, self._db:
            self._db.execute("DELETE FROM pages WHERE document_id = ?", (doc_id,))
            self._db.executemany(
                "INSERT INTO pages VALUES (?,?,?,?)",
                [(doc_id, p.number, p.text, p.status) for p in pages],
            )

    def get_pages(self, doc_id: str) -> list[Page]:
        rows = self._rows(
            "SELECT number, text, status FROM pages WHERE document_id = ? ORDER BY number",
            (doc_id,),
        )
        return [Page(*row) for row in rows]

    def save_chunks(self, doc_id: str, chunks: list[Chunk]) -> None:
        """Replace the document's chunks; their vectors are dropped with them."""
        with self._lock, self._db:
            self._db.execute("DELETE FROM chunks WHERE document_id = ?", (doc_id,))
            self._db.executemany(
                "INSERT INTO chunks VALUES (?,?,?,?,?,?,?,NULL,NULL)",
                [(doc_id, c.id, c.page, c.start, c.end, c.text, c.heading) for c in chunks],
            )

    def get_chunks(self, doc_id: str) -> list[Chunk]:
        rows = self._rows(
            'SELECT id, page, start, "end", text, heading FROM chunks '
            "WHERE document_id = ? ORDER BY id",
            (doc_id,),
        )
        return [Chunk(*row) for row in rows]

    def save_embeddings(
        self, doc_id: str, chunk_ids: list[int], vectors: np.ndarray, model: str
    ) -> None:
        with self._lock, self._db:
            self._db.executemany(
                "UPDATE chunks SET embedding = ?, embed_model = ? WHERE document_id = ? AND id = ?",
                [
                    (np.asarray(vector, dtype="<f4").tobytes(), model, doc_id, chunk_id)
                    for chunk_id, vector in zip(chunk_ids, vectors, strict=True)
                ],
            )

    def get_embeddings(self, doc_id: str, model: str) -> np.ndarray | None:
        """One row per chunk in id order, or None unless every chunk has a vector of `model`."""
        rows = self._rows(
            "SELECT embedding, embed_model FROM chunks WHERE document_id = ? ORDER BY id",
            (doc_id,),
        )
        if not rows or any(row["embed_model"] != model for row in rows):
            return None
        return np.stack([np.frombuffer(row["embedding"], dtype="<f4") for row in rows])

    def drop_other_embeddings(self, model: str) -> None:
        """Mark documents whose vectors come from another model as not embedded."""
        self._write(
            "UPDATE documents SET embedded = 0 WHERE embedded AND id IN "
            "(SELECT document_id FROM chunks WHERE embed_model IS NOT ?)",
            (model,),
        )

    # answers

    def add_answer(
        self,
        doc_id: str,
        question: str,
        status: str,
        claims: list,
        dropped: list,
        pages: list[int],
    ) -> int:
        return self._write(
            "INSERT INTO answers "
            "(document_id, question, status, claims, dropped, pages, created_at, number) "
            "SELECT ?,?,?,?,?,?,?, coalesce(max(number) + 1, 0) "
            "FROM answers WHERE document_id = ?",
            (doc_id, question, status, _dump(claims), _dump(dropped), _dump(pages), _now(), doc_id),
        ).lastrowid

    def _answers(self, clause: str, args) -> list[Answer]:
        rows = self._rows(f"SELECT * FROM answers {clause}", args)
        return [
            Answer(
                **{
                    **dict(row),
                    "claims": json.loads(row["claims"]),
                    "dropped": json.loads(row["dropped"]),
                    "pages": json.loads(row["pages"]),
                }
            )
            for row in rows
        ]

    def get_answer(self, answer_id: int) -> Answer | None:
        return next(iter(self._answers("WHERE id = ?", (answer_id,))), None)

    def list_answers(self, doc_id: str) -> list[Answer]:
        """Newest first."""
        return self._answers("WHERE document_id = ? ORDER BY id DESC", (doc_id,))

    def update_claims(self, answer_id: int, claims: list) -> None:
        self._write("UPDATE answers SET claims = ? WHERE id = ?", (_dump(claims), answer_id))

    def delete_answer(self, answer_id: int) -> None:
        self._write("DELETE FROM answers WHERE id = ?", (answer_id,))

    # exams

    def create_exam(self, doc_id: str, settings: dict, status: str = "making") -> int:
        return self._write(
            "INSERT INTO exams (document_id, settings, status, created_at) VALUES (?,?,?,?)",
            (doc_id, _dump(settings), status, _now()),
        ).lastrowid

    def update_exam(
        self,
        exam_id: int,
        *,
        status: str | None = None,
        finished: bool = False,
        details: dict | None = None,
    ) -> None:
        """Change what is passed. `finished` records when the student handed the exam in."""
        self._write(
            "UPDATE exams SET status = coalesce(?, status), "
            "finished_at = coalesce(?, finished_at), details = coalesce(?, details) WHERE id = ?",
            (
                status,
                _now() if finished else None,
                None if details is None else _dump(details),
                exam_id,
            ),
        )

    def delete_exam(self, exam_id: int) -> None:
        self._write("DELETE FROM exams WHERE id = ?", (exam_id,))

    def _exams(self, clause: str, args) -> list[Exam]:
        rows = self._rows(f"SELECT * FROM exams {clause}", args)
        return [
            Exam(
                **{
                    **dict(row),
                    "settings": json.loads(row["settings"]),
                    "details": json.loads(row["details"]),
                }
            )
            for row in rows
        ]

    def get_exam(self, exam_id: int) -> Exam | None:
        return next(iter(self._exams("WHERE id = ?", (exam_id,))), None)

    def list_exams(self, doc_id: str) -> list[Exam]:
        """Newest first."""
        return self._exams("WHERE document_id = ? ORDER BY id DESC", (doc_id,))

    def list_exams_by_status(self, status: str) -> list[Exam]:
        """Newest first, across all documents."""
        return self._exams("WHERE status = ? ORDER BY id DESC", (status,))

    def add_exam_question(self, exam_id: int, position: int, question: Question) -> int:
        return self._write(
            "INSERT INTO exam_questions (exam_id, position, question) VALUES (?,?,?)",
            (exam_id, position, _dump(question)),
        ).lastrowid

    def get_exam_questions(self, exam_id: int) -> list[ExamQuestion]:
        rows = self._rows(
            "SELECT id, position, question FROM exam_questions WHERE exam_id = ? ORDER BY position",
            (exam_id,),
        )
        return [ExamQuestion(r["id"], r["position"], _question(r["question"])) for r in rows]

    def save_response(self, question_id: int, given: str, grade: Grade | None) -> None:
        """Insert or replace the student's answer to one question."""
        self._write(
            "INSERT INTO exam_responses VALUES (?,?,?) ON CONFLICT (question_id) "
            "DO UPDATE SET given = excluded.given, grade = excluded.grade",
            (question_id, given, None if grade is None else _dump(grade)),
        )

    def get_responses(self, exam_id: int) -> dict[int, Response]:
        """Responses of one exam, keyed by question id."""
        rows = self._rows(
            "SELECT r.question_id, r.given, r.grade FROM exam_responses r "
            "JOIN exam_questions q ON q.id = r.question_id WHERE q.exam_id = ?",
            (exam_id,),
        )
        return {
            row["question_id"]: Response(
                row["given"], Grade(**json.loads(row["grade"])) if row["grade"] else None
            )
            for row in rows
        }

    # lessons, readings of page pictures, conversation and prepared questions

    def save_lesson(self, doc_id: str, topic: int, body: dict, model: str) -> None:
        self._write(
            "INSERT INTO lessons VALUES (?,?,?,?,?) ON CONFLICT (document_id, topic) DO UPDATE "
            "SET body = excluded.body, model = excluded.model, created_at = excluded.created_at",
            (doc_id, topic, _dump(body), model, _now()),
        )

    def get_lesson(self, doc_id: str, topic: int) -> dict | None:
        rows = self._rows(
            "SELECT body FROM lessons WHERE document_id = ? AND topic = ?", (doc_id, topic)
        )
        return json.loads(rows[0]["body"]) if rows else None

    def lesson_topics(self, doc_id: str) -> set[int]:
        rows = self._rows("SELECT topic FROM lessons WHERE document_id = ?", (doc_id,))
        return {row["topic"] for row in rows}

    def delete_lesson(self, doc_id: str, topic: int) -> None:
        self._write("DELETE FROM lessons WHERE document_id = ? AND topic = ?", (doc_id, topic))

    def save_reading(self, doc_id: str, page: int, text: str, model: str) -> None:
        self._write(
            "INSERT INTO readings VALUES (?,?,?,?) ON CONFLICT (document_id, page) DO UPDATE "
            "SET text = excluded.text, model = excluded.model",
            (doc_id, page, text, model),
        )

    def get_readings(self, doc_id: str) -> dict[int, str]:
        rows = self._rows("SELECT page, text FROM readings WHERE document_id = ?", (doc_id,))
        return {row["page"]: row["text"] for row in rows}

    def add_turn(self, doc_id: str, question: str, reply: dict, topic: int | None) -> int:
        return self._write(
            "INSERT INTO turns (document_id, question, reply, topic, created_at) "
            "VALUES (?,?,?,?,?)",
            (doc_id, question, _dump(reply), topic, _now()),
        ).lastrowid

    def list_turns(self, doc_id: str) -> list[dict]:
        """Oldest first."""
        rows = self._rows("SELECT * FROM turns WHERE document_id = ? ORDER BY id", (doc_id,))
        return [{**dict(row), "reply": json.loads(row["reply"])} for row in rows]

    def delete_turn(self, turn_id: int) -> None:
        self._write("DELETE FROM turns WHERE id = ?", (turn_id,))

    def move_old_answers(self) -> None:
        """Answers saved before there was a conversation become turns of it, once. The old
        table is left as it is."""
        if self.get_setting("old_answers_moved"):
            return
        for row in self._rows("SELECT * FROM answers ORDER BY id"):
            sentences = [
                {"text": claim["text"], "page": claim["evidence"]["page"], **claim["evidence"]}
                for claim in json.loads(row["claims"])
            ]
            reply = {
                "status": row["status"],
                "sentences": sentences,
                "formulas": [],
                "solution": None,
            }
            self._write(
                "INSERT INTO turns (document_id, question, reply, topic, created_at) "
                "VALUES (?,?,?,NULL,?)",
                (row["document_id"], row["question"], _dump(reply), row["created_at"]),
            )
        self.set_setting("old_answers_moved", True)

    def add_to_pool(self, doc_id: str, level: str, question: Question) -> None:
        self._write(
            "INSERT INTO pool (document_id, level, question, created_at) VALUES (?,?,?,?)",
            (doc_id, level, _dump(question), _now()),
        )

    def pool(self, doc_id: str, level: str) -> list[tuple[int, Question]]:
        rows = self._rows(
            "SELECT id, question FROM pool WHERE document_id = ? AND level = ? ORDER BY id",
            (doc_id, level),
        )
        return [(row["id"], _question(row["question"])) for row in rows]

    def take_from_pool(self, pool_id: int) -> None:
        self._write("DELETE FROM pool WHERE id = ?", (pool_id,))

    # settings

    def get_setting(self, key: str, default=None):
        rows = self._rows("SELECT value FROM settings WHERE key = ?", (key,))
        return json.loads(rows[0]["value"]) if rows else default

    def set_setting(self, key: str, value) -> None:
        self._write(
            "INSERT INTO settings VALUES (?,?) ON CONFLICT (key) DO UPDATE SET value = "
            "excluded.value",
            (key, _dump(value)),
        )
