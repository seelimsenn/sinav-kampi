"""Cuts page text into passages small enough to search and to show a model."""

import re
from dataclasses import dataclass

from sinavkampi.types import Chunk, Page

MIN_WORDS = 60
MAX_WORDS = 140
_SHORT_TAIL = 30
_MAX_TAIL_MERGE = 170  # a little over MAX_WORDS is better than a passage of a few words
_HEADING_WORDS = 12
_HEADING_CHARS = 90
# Figures are lettered with less: a long word, or a phrase of short ones.
_REAL_WORD = re.compile(r"[^\W\d_]{4}")
_PHRASE = re.compile(r"(?:\b[^\W\d_]{2,}\b\W+){2}\b[^\W\d_]{2,}\b")

_PARAGRAPH = re.compile(r"[^\n]+(?:\n(?!\n)[^\n]*)*")
_SENTENCE_END = re.compile(r"[.!?…][\"'”’)\]]*\s+(?=[^a-zçğıöşü\s])")
_WORD = re.compile(r"\S+")


@dataclass
class _Unit:
    """A sentence, a heading, or a slice of an overlong sentence."""

    start: int
    end: int
    words: int
    starts_paragraph: bool
    is_heading: bool


def _is_heading(line: str) -> bool:
    words = line.split()
    letters = sum(c.isalpha() for c in line)
    return (
        0 < len(words) <= _HEADING_WORDS
        and len(line) <= _HEADING_CHARS
        and not line.endswith((".", "!", "?", ":", ";", ",", "-"))
        and "=" not in line
        and letters >= 3
        and letters >= len(line) / 2
        and bool(_REAL_WORD.search(line) or _PHRASE.search(line))
        and (line[0].isupper() or line[0].isdigit())
    )


def _sentences(text: str, start: int, end: int):
    for match in _SENTENCE_END.finditer(text, start, end):
        yield start, start + len(text[start : match.end()].rstrip())
        start = match.end()
    yield start, end


def _units(text: str):
    for paragraph in _PARAGRAPH.finditer(text):
        heading = _is_heading(paragraph.group().strip())
        first = True
        span = (paragraph.start(), paragraph.end())
        # "1. Kümeler" is one heading, not two sentences.
        for start, end in [span] if heading else _sentences(text, *span):
            words = list(_WORD.finditer(text, start, end))
            for at in range(0, len(words), MAX_WORDS):
                piece = words[at : at + MAX_WORDS]
                yield _Unit(piece[0].start(), piece[-1].end(), len(piece), first, heading)
                first = False


def _size(units: list[_Unit]) -> int:
    return sum(u.words for u in units)


def _group(units) -> list[list[_Unit]]:
    """Pack units into passages, preferring to cut at a heading or paragraph, then a sentence."""
    groups: list[list[_Unit]] = []
    current: list[_Unit] = []
    for unit in units:
        full = _size(current) + unit.words > MAX_WORDS
        if current and (full or (unit.starts_paragraph and _size(current) >= MIN_WORDS)):
            # A heading belongs with what follows it, not at the end of a passage.
            keep = len(current)
            while keep and current[keep - 1].is_heading:
                keep -= 1
            if keep:
                groups.append(current[:keep])
                current = current[keep:]
        current.append(unit)
        if _size(current) > MAX_WORDS and len(current) > 1:
            groups.append(current[:-1])  # only headings were held back and they do not fit
            current = [unit]
    if current:
        groups.append(current)
    if (
        len(groups) > 1
        and _size(groups[-1]) < _SHORT_TAIL
        and _size(groups[-2]) + _size(groups[-1]) <= _MAX_TAIL_MERGE
    ):
        groups[-2:] = [groups[-2] + groups[-1]]
    return groups


def chunk_pages(pages: list[Page]) -> list[Chunk]:
    """Passages in reading order. None crosses a page, so each has one exact page number."""
    chunks: list[Chunk] = []
    heading = ""
    for page in pages:
        if not any(c.isalpha() for c in page.text):
            continue
        for group in _group(_units(page.text)):
            own = None
            for unit in group:
                if unit.is_heading:
                    heading = page.text[unit.start : unit.end]
                elif own is None:
                    own = heading  # the one in effect where the passage's body begins
            start, end = group[0].start, group[-1].end
            text = page.text[start:end]
            chunks.append(Chunk(len(chunks), page.number, start, end, text, own or heading))
    return chunks
