"""Data passed between the parts. Page numbers are 1-based PDF page positions."""

from dataclasses import dataclass
from typing import Literal

PageStatus = Literal["text", "scanned", "empty"]
SearchMode = Literal["keyword", "meaning", "combined"]
QuestionKind = Literal["choice", "short"]


@dataclass(frozen=True)
class Page:
    number: int
    text: str  # cleaned text; every start/end offset in the project points into this string
    status: PageStatus


@dataclass(frozen=True)
class Chunk:
    """A passage that never crosses a page boundary, so its page number is exact."""

    id: int
    page: int
    start: int
    end: int
    text: str  # == page.text[start:end]
    heading: str = ""


@dataclass(frozen=True)
class Rect:
    """A box on the rendered page, as fractions of its width and height, from the top left."""

    x: float
    y: float
    w: float
    h: float


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float
    keyword_rank: int | None = None
    meaning_rank: int | None = None


@dataclass(frozen=True)
class Evidence:
    """A stretch of page text that code has located: quote == page.text[start:end]."""

    page: int
    start: int
    end: int
    quote: str


@dataclass(frozen=True)
class Claim:
    text: str
    evidence: Evidence


@dataclass(frozen=True)
class Question:
    kind: QuestionKind
    prompt: str
    options: tuple[str, ...]  # four options for "choice", empty for "short"
    answer: str  # the correct option's text, or the model answer
    accepted: tuple[str, ...]  # other accepted spellings of a short answer
    explanation: str
    evidence: Evidence


@dataclass(frozen=True)
class Grade:
    correct: bool
    method: Literal["choice", "exact", "number", "model", "blank", "self"]  # self: by the student
    note: str = ""
