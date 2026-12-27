"""Runs exams: takes prepared questions, writes the missing ones, checks answers one by one."""

import logging
import random
import threading
from dataclasses import asdict

from sinavkampi.grading import NEEDS_REVIEW, grade
from sinavkampi.ollama import ModelUnavailable
from sinavkampi.quiz import has_methods, make
from sinavkampi.store import Exam, Store
from sinavkampi.studio import POOL_LEVEL, Studio
from sinavkampi.types import Evidence, Grade, Question

_log = logging.getLogger(__name__)


class WrongState(Exception):
    """The exam is not at a step where this can be done."""


class ExamRoom:
    """Exam statuses: making -> open -> finished. A question is checked as soon as it is answered,
    and its solution is shown then; it cannot be answered again."""

    def __init__(self, store: Store, studio: Studio):
        self._store = store
        self._studio = studio
        self._library = studio.library
        self._stopping: dict[int, threading.Event] = {}
        self._changing = threading.Lock()

    def resume(self) -> None:
        """After a restart, close exams that were cut off while questions were being written."""
        for status in ("making", "grading"):
            for exam in self._store.list_exams_by_status(status):
                self._store.update_exam(exam.id, status="open")

    def start(self, doc_id: str, count: int, level: str) -> int:
        settings = {"count": count, "level": level, "seed": random.randrange(1 << 30)}
        exam_id = self._store.create_exam(doc_id, settings)
        self._stopping[exam_id] = threading.Event()
        threading.Thread(target=self._write_questions, args=(exam_id,), daemon=True).start()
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

    def check(self, exam_id: int, position: int, given: str) -> None:
        """Grade one answer. WrongState if it was graded before or the exam is over."""
        exam = self._require(exam_id)
        item = self._question(exam_id, position)
        with self._changing:
            previous = self._store.get_responses(exam_id).get(item.id)
            if exam.status == "finished" or (previous and previous.grade):
                raise WrongState
            self._store.save_response(item.id, given, None)
        result = self._grade_one(item.question, given)
        self._store.save_response(item.id, given, result)

    def finish(self, exam_id: int) -> None:
        """Close the exam; what was not answered counts as blank."""
        with self._changing:
            if self._require(exam_id).status not in ("open", "making"):
                raise WrongState
            responses = self._store.get_responses(exam_id)
            for item in self._store.get_exam_questions(exam_id):
                if not ((found := responses.get(item.id)) and found.grade):
                    self._store.save_response(item.id, "", Grade(False, "blank"))
            self._store.update_exam(exam_id, status="finished", finished=True)
        if stopping := self._stopping.get(exam_id):
            stopping.set()

    def review(self, exam_id: int, position: int, correct: bool) -> None:
        """The student overrules a grade."""
        item = self._question(exam_id, position)
        with self._changing:
            response = self._store.get_responses(exam_id).get(item.id)
            if not (response and response.grade):
                raise WrongState
            self._store.save_response(item.id, response.given, Grade(correct, "self"))

    def delete(self, exam_id: int) -> None:
        if stopping := self._stopping.get(exam_id):
            stopping.set()
        self._store.delete_exam(exam_id)

    def score(self, exam: Exam) -> dict:
        grades = [response.grade for response in self._store.get_responses(exam.id).values()]
        return {
            "correct": sum(1 for item in grades if item and item.correct),
            "answered": sum(1 for item in grades if item),
            "total": len(self._store.get_exam_questions(exam.id)),
        }

    def retry(self, doc_id: str, exam_id: int, position: int, given: str) -> Grade:
        """A new try at a question of the list of mistakes. A right one takes it off the list;
        the exam it came from keeps its score."""
        if self._require(exam_id).document_id != doc_id:
            raise WrongState
        result = self._grade_one(self._question(exam_id, position).question, given)
        if result.correct:
            with self._changing:
                solved = self._store.get_setting(f"solved:{doc_id}", [])
                self._store.set_setting(f"solved:{doc_id}", [*solved, f"{exam_id}:{position}"])
        return result

    def missed(self, doc_id: str) -> list[dict]:
        """Questions answered wrongly and not answered rightly since, newest first."""
        solved = set(self._store.get_setting(f"solved:{doc_id}", []))
        state: dict[str, dict] = {}
        for exam in reversed(self._store.list_exams(doc_id)):
            responses = self._store.get_responses(exam.id)
            for item in self._store.get_exam_questions(exam.id):
                response = responses.get(item.id)
                if not (response and response.grade):
                    continue
                key = item.question.prompt
                if response.grade.correct:
                    state.pop(key, None)
                else:
                    state[key] = {
                        "exam": exam.id,
                        "position": item.position,
                        "question": item.question,
                        "given": response.given,
                    }
        return [
            entry
            for entry in reversed(state.values())
            if f"{entry['exam']}:{entry['position']}" not in solved
        ]

    def view(self, exam_id: int) -> dict:
        """What the interface may see: a question's answer and solution only once it is graded."""
        exam = self._require(exam_id)
        responses = self._store.get_responses(exam_id)
        questions = []
        for item in self._store.get_exam_questions(exam_id):
            response = responses.get(item.id)
            row = question_view(item.question, reveal=bool(response and response.grade))
            row["position"] = item.position
            row["given"] = response.given if response else ""
            if response and response.grade:
                row["grade"] = asdict(response.grade)
            questions.append(row)
        rejected = exam.details.get("rejected", {})
        return {
            "id": exam.id,
            "doc_id": exam.document_id,
            "status": exam.status,
            "count": exam.settings["count"],
            "level": exam.settings.get("level", ""),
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

    def _question(self, exam_id: int, position: int):
        for item in self._store.get_exam_questions(exam_id):
            if item.position == position:
                return item
        raise KeyError(position)

    def _write_questions(self, exam_id: int) -> None:
        exam = self._require(exam_id)
        stopping = self._stopping[exam_id]
        details: dict = {"rejected": {}}
        try:
            made = self._from_pool(exam)
            if len(made) < exam.settings["count"]:
                self._write_new(exam, made, details, stopping)
        except ModelUnavailable as error:
            if error.reason != "stopped":
                details["error"] = error.reason
        except Exception:
            if self._store.get_exam(exam_id):  # else deleted while we were working
                _log.exception("writing exam %s failed", exam_id)
            details["error"] = "unexpected"
        with self._changing:
            current = self._store.get_exam(exam_id)
            if current:
                status = "open" if current.status == "making" else None
                self._store.update_exam(exam_id, status=status, details=details)
        self._stopping.pop(exam_id, None)
        self._studio.prepare(exam.document_id)  # refill the pool

    def _from_pool(self, exam: Exam) -> list[Question]:
        """Questions that were prepared in the background, each used only once."""
        level = exam.settings["level"]
        if level != POOL_LEVEL:
            return []
        made: list[Question] = []
        for pool_id, question in self._store.pool(exam.document_id, level):
            if len(made) == exam.settings["count"]:
                break
            self._store.add_exam_question(exam.id, len(made), question)
            self._store.take_from_pool(pool_id)
            made.append(question)
        return made

    def _write_new(self, exam, made: list[Question], details: dict, stopping) -> None:
        doc_id = exam.document_id
        topics = self._studio.topics(doc_id)
        with self._studio.foreground():
            llm = self._studio.llm.stopped_by(stopping)
            # Questions built by code need no slide read from its picture: none is waited for.
            pages, language = self._library.pages(doc_id), self._studio.language(doc_id)
            if exam.settings["level"] == "easy" or not has_methods(topics, pages, language):
                for topic in topics:
                    self._studio.read_pages(doc_id, topic.pages, llm)
            events = make(
                topics,
                self._library.pages(doc_id),
                self._store.get_readings(doc_id),
                llm,
                count=exam.settings["count"],
                level=exam.settings["level"],
                seed=exam.settings["seed"],
                language=self._studio.language(doc_id),
                made=list(made),
            )
            position = len(made)
            for event in events:
                if stopping.is_set():
                    break
                if event["type"] == "question":
                    self._store.add_exam_question(exam.id, position, event["question"])
                    position += 1
                elif event["type"] == "rejected":
                    reasons = details["rejected"]
                    reasons[event["reason"]] = reasons.get(event["reason"], 0) + 1
                    self._store.update_exam(exam.id, details=details)

    def _grade_one(self, question: Question, given: str) -> Grade:
        try:
            try:
                with self._studio.foreground():
                    return grade(question, given, self._studio.llm)
            except ModelUnavailable:
                return grade(question, given, None)
        except Exception:
            _log.exception("grading a question failed")
            return Grade(False, "exact", NEEDS_REVIEW)


def question_view(question: Question, *, reveal: bool) -> dict:
    row = {
        "kind": question.kind,
        "sort": question.sort,
        "level": question.level,
        "topic": question.topic,
        "prompt": question.prompt,
        "options": list(question.options),
        "shown": question.shown,
    }
    if reveal:
        row |= {
            "answer": question.answer,
            "steps": question.steps,
            "notes": question.notes,
            "explanation": question.explanation,
            "evidence": Evidence(**asdict(question.evidence)),
        }
    return row
