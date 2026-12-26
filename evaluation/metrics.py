"""Counts and rates for the evaluation. Pure functions over plain rows; no files, no model."""

import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

GIVEN = 6  # how many passages the app gives the model
CUTS = (1, 3, 5, GIVEN)
MRR_CUTOFF = 10
STATUSES = ("answered", "not_in_document", "unverified", "error")


@dataclass(frozen=True)
class Rate:
    """A share that never loses its counts."""

    count: int
    total: int

    @property
    def share(self) -> float | None:
        return self.count / self.total if self.total else None

    def __str__(self) -> str:
        counts = f"{self.count}/{self.total}"
        return f"{counts} ({self.share:.1%})" if self.total else counts


def rate(flags: Iterable[bool]) -> Rate:
    flags = list(flags)
    return Rate(sum(flags), len(flags))


# Search


def first_hit(ranked_pages: Sequence[int], expected: Iterable[int]) -> int | None:
    """Rank (from 1) of the first passage that lies on an expected page."""
    expected = set(expected)
    return next((i for i, page in enumerate(ranked_pages, start=1) if page in expected), None)


def first_evidence(passages: Sequence[tuple[int, str]], evidence: Iterable[dict]) -> int | None:
    """Rank of the first (page, text) passage that holds an evidence string of its page.

    Stricter than first_hit: another passage of the right page does not count.
    """
    evidence = list(evidence)
    for i, (page, text) in enumerate(passages, start=1):
        if any(item["page"] == page and item["text"] in text for item in evidence):
            return i
    return None


def hits(ranks: Sequence[int | None], k: int) -> Rate:
    return rate(rank is not None and rank <= k for rank in ranks)


def mean_reciprocal_rank(ranks: Sequence[int | None], cutoff: int) -> float:
    return sum(1 / rank for rank in ranks if rank and rank <= cutoff) / len(ranks)


def summarise_retrieval(rows: Sequence[dict], cuts: Sequence[int] = CUTS) -> dict:
    """{mode: {"all" or tag: {"questions", "hit@k", "mrr@10", "evidence@6"}}}"""
    groups = {"all": rows}
    for row in rows:
        groups.setdefault(row["tag"], [])
        groups[row["tag"]] = [*groups[row["tag"]], row]
    return {
        mode: {
            name: {
                **_page_scores([row["first_hit"][mode] for row in group], cuts),
                f"evidence@{GIVEN}": hits([row["first_evidence"][mode] for row in group], GIVEN),
            }
            for name, group in groups.items()
        }
        for mode in rows[0]["first_hit"]
    }


def _page_scores(ranks: Sequence[int | None], cuts: Sequence[int]) -> dict:
    return {
        "questions": len(ranks),
        **{f"hit@{k}": hits(ranks, k) for k in cuts},
        f"mrr@{MRR_CUTOFF}": mean_reciprocal_rank(ranks, MRR_CUTOFF),
    }


# Quotes


def quote_on_page(evidence: dict, pages: Mapping[int, str], raw: Mapping[int, str]) -> bool:
    """Whether a shown quote really stands on the page it names. Shares no code with the app.

    The offsets must give the quote in the page text, and its letters and digits must stand in
    the text PDFium gives for that page, so a fault of the app's reading step is noticed too.
    """
    text = pages.get(evidence["page"], "")
    start, end = evidence["start"], evidence["end"]
    if not 0 <= start < end <= len(text) or text[start:end] != evidence["quote"]:
        return False
    letters = _letters(evidence["quote"])
    return bool(letters) and letters in _letters(raw[evidence["page"]])


def _letters(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKC", text) if c.isalnum())


# Exams
