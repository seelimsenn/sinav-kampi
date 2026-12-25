"""Runs exams in the background: writing questions, keeping answers, grading."""

import logging
import random
import sqlite3
import threading
from dataclasses import asdict

from sinavkampi.exam import make_exam
from sinavkampi.grading import NEEDS_REVIEW, grade
from sinavkampi.library import Library
from sinavkampi.ollama import ModelUnavailable, Ollama
from sinavkampi.store import Exam, Store
from sinavkampi.types import Evidence, Grade, Question, QuestionKind

_log = logging.getLogger(__name__)


class WrongState(Exception):
    """The exam is not at a step where this can be done."""


class ExamRoom:
    """Exam statuses: making -> open -> grading -> finished."""

    def __init__(self, store: Store, library: Library, llm: Ollama):
        self._store = store
        self._library = library
        self._llm = llm
        self._stopping: dict[int, threading.Event] = {}
        self._changing = threading.Lock()

    def resume(self) -> None:
        """After a restart, close exams that were cut off while questions were being written."""
        for exam in self._store.list_exams_by_status("making"):
            self._store.update_exam(exam.id, status="open")
        for exam in self._store.list_exams_by_status("grading"):
            self._in_background(self._grade_all, exam.id)

    def start(self, doc_id: str, count: int, kinds: set[QuestionKind]) -> int:
        settings = {"count": count, "kinds": sorted(kinds), "seed": random.randrange(1 << 30)}
        exam_id = self._store.create_exam(doc_id, settings)
        self._stopping[exam_id] = threading.Event()
        self._in_background(self._write_questions, exam_id)
        return exam_id

    def stop(self, exam_id: int) -> None:
        """Keep the questions made so far."""
        if stopping := self._stopping.get(exam_id):
            stopping.set()
        with self._changing:
            if self._require(exam_id).status == "making":
                self._store.update_exam(exam_id, status="open")

    def stop_document(self, doc_id: str) -> None:
        """Stop writing for a document that is about to be deleted."""
        for exam in self._store.list_exams(doc_id):
            if stopping := self._stopping.get(exam.id):
                stopping.set()

    def answer(self, exam_id: int, position: int, given: str) -> None:
        with self._changing:
            if self._require(exam_id).status not in ("making", "open"):
                raise WrongState
            self._store.save_response(self._question_id(exam_id, position), given, None)

    def finish(self, exam_id: int) -> None:
        with self._changing:
            if self._require(exam_id).status != "open":
                raise WrongState
            self._store.update_exam(exam_id, status="grading")
        self._in_background(self._grade_all, exam_id)

    def review(self, exam_id: int, position: int, correct: bool) -> None:
        """The student overrules a grade."""
        with self._changing:
            if self._require(exam_id).status != "finished":
                raise WrongState
            question_id = self._question_id(exam_id, position)
            given = self._store.get_responses(exam_id)[question_id].given
            self._store.save_response(question_id, given, Grade(correct, "self"))

    def delete(self, exam_id: int) -> None:
        if stopping := self._stopping.get(exam_id):
            stopping.set()
        self._store.delete_exam(exam_id)

    def score(self, exam: Exam) -> dict:
        grades = [response.grade for response in self._store.get_responses(exam.id).values()]
        return {
            "correct": sum(1 for item in grades if item and item.correct),
            "total": len(self._store.get_exam_questions(exam.id)),
        }

    def missed(self, exam_id: int) -> list[tuple[int, Evidence]]:
        """Position and source of every question that was not answered correctly."""
        responses = self._store.get_responses(exam_id)
        return [
            (item.position, item.question.evidence)
            for item in self._store.get_exam_questions(exam_id)
            if not ((r := responses.get(item.id)) and r.grade and r.grade.correct)
        ]

    def view(self, exam_id: int) -> dict:
        """What the interface may see: answers and sources only once the exam is finished."""
        exam = self._require(exam_id)
        responses = self._store.get_responses(exam_id)
        questions = []
        for item in self._store.get_exam_questions(exam_id):
            question, response = item.question, responses.get(item.id)
            row = {
                "position": item.position,
                "kind": question.kind,
                "prompt": question.prompt,
                "options": list(question.options),
                "given": response.given if response else "",
            }
            if exam.status == "finished" and response and response.grade:
                row |= {
                    "answer": question.answer,
                    "evidence": question.evidence,
                    "grade": asdict(response.grade),
                }
            questions.append(row)
        rejected = exam.details.get("rejected", {})
        return {
            "id": exam.id,
            "doc_id": exam.document_id,
            "status": exam.status,
            "count": exam.settings["count"],
            "created_at": exam.created_at,
            "error": exam.details.get("error"),
            "rejected": sum(rejected.values()),
            "rejected_by": rejected,
            "questions": questions,
        }

    def _require(self, exam_id: int) -> Exam:
        exam = self._store.get_exam(exam_id)
        if exam is None:
            raise KeyError(exam_id)
        return exam

    def _question_id(self, exam_id: int, position: int) -> int:
        for item in self._store.get_exam_questions(exam_id):
            if item.position == position:
                return item.id
        raise KeyError(position)

    def _in_background(self, work, exam_id: int) -> None:
        threading.Thread(target=work, args=(exam_id,), daemon=True).start()

    def _write_questions(self, exam_id: int) -> None:
        exam = self._require(exam_id)
        stopping = self._stopping[exam_id]
        details = {"rejected": {}}
        made = 0
        try:
            events = make_exam(
                self._library.index(exam.document_id).chunks,
                self._library.pages(exam.document_id),
                self._llm.stopped_by(stopping),
                count=exam.settings["count"],
                kinds=set(exam.settings["kinds"]),
                seed=exam.settings["seed"],
            )
            for event in events:
                if stopping.is_set():
                    break
                if event["type"] == "question":
                    self._store.add_exam_question(exam_id, made, event["question"])
                    made += 1
                elif event["type"] == "rejected":
                    reasons = details["rejected"]
                    reasons[event["reason"]] = reasons.get(event["reason"], 0) + 1
                    self._store.update_exam(exam_id, details=details)
        except ModelUnavailable as error:
            if error.reason != "stopped":
                details["error"] = error.reason
        except Exception:
            if self._store.get_exam(exam_id):  # else deleted while we were working
                _log.exception("writing exam %s failed", exam_id)
            details["error"] = "unexpected"
        with self._changing:
            current = self._store.get_exam(exam_id)
            if current and current.status == "making":
                self._store.update_exam(exam_id, status="open", details=details)
        self._stopping.pop(exam_id, None)

    def _grade_one(self, question: Question, given: str) -> Grade:
        try:
            try:
                return grade(question, given, self._llm)
            except ModelUnavailable:
                return grade(question, given, None)
        except Exception:
            # One bad question must not keep the whole exam from being finished.
            _log.exception("grading a question failed")
            return Grade(False, "exact", NEEDS_REVIEW)

    def _grade_all(self, exam_id: int) -> None:
        try:
            self._grade_and_finish(exam_id)
        except Exception:
            _log.exception("grading exam %s failed", exam_id)
            # Open again with its answers, so it can be handed in once more.
            self._store.update_exam(exam_id, status="open")

    def _grade_and_finish(self, exam_id: int) -> None:
        responses = self._store.get_responses(exam_id)
        for item in self._store.get_exam_questions(exam_id):
            given = responses[item.id].given if item.id in responses else ""
            result = self._grade_one(item.question, given)
            try:
                self._store.save_response(item.id, given, result)
            except sqlite3.IntegrityError:
                return  # deleted while we were working
        self._store.update_exam(exam_id, status="finished", finished=True)
