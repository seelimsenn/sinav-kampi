"""Splits a document into topics: the units that get a lesson and that a student asks about.

A topic is a title and the stretches of page text under it. In a slide deck the title is the
first line of each slide, and slides that build one example up step by step share it. In a
running text the topics are the headings, the numbered ones if the text numbers them.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from sinavkampi.chunking import is_heading
from sinavkampi.textnorm import fold, words
from sinavkampi.types import Page

MIN_WORDS = 15  # less than this and no formula: a cover or a section divider
MIN_HEADINGS = 3
MIN_TEACHABLE = 12  # words: with fewer and no formula there is nothing to teach or ask
_SKIP = re.compile(r"^(icerik|icindekiler|contents|outline|agenda|kaynak|references|alistirma)")
_EXAMPLE = re.compile(r"^(cozumlu )?(ornek|example|soru|problem|uygulama)\b")
_NUMBERED = re.compile(r"^\d{1,2}(\.\d{1,2})?\.?\s+[^\d\s]")
_SECTION = re.compile(r"^\d{1,2}(\.\d{1,2})*\.?\s+(?=\D)")
_PARAGRAPH = re.compile(r"[^\n]+(?:\n(?!\n)[^\n]*)*")


@dataclass(frozen=True)
class Segment:
    page: int
    start: int
    end: int


@dataclass(frozen=True)
class Topic:
    id: int
    title: str
    kind: str  # "concept" or "example"
    segments: tuple[Segment, ...]

    @property
    def pages(self) -> list[int]:
        return list(dict.fromkeys(segment.page for segment in self.segments))


def text_of(topic: Topic, pages: Sequence[Page]) -> list[tuple[int, str]]:
    """(page, text) for each paragraph of the topic, leaving out what a later slide repeats."""
    by_number = {page.number: page for page in pages}
    seen: set[str] = set()
    found = []
    for segment in topic.segments:
        text = by_number[segment.page].text[segment.start : segment.end]
        for paragraph in text.split("\n\n"):
            key = " ".join(paragraph.split())
            if key and key not in seen:
                seen.add(key)
                found.append((segment.page, paragraph.strip()))
    return found


def is_thin(topic: Topic, pages: Sequence[Page]) -> bool:
    """A topic whose slides are nearly all picture. A lesson on it would be made up."""
    body = " ".join(text for _, text in text_of(topic, pages))
    return len(words(body)) < MIN_TEACHABLE and "=" not in body


def is_front_matter(topic: Topic, pages: Sequence[Page]) -> bool:
    """A cover or a table of contents: nothing to ask about."""
    if fold(topic.title).strip(" :.") in _CONTENTS:
        return True
    body = " ".join(text for _, text in text_of(topic, pages))
    return len(pages) > 1 and topic.pages[0] == 1 and len(words(body)) < 25 and "=" not in body


_CONTENTS = {"icindekiler", "contents", "outline", "chapter outline", "ajanda", "agenda"}


def outline(pages: Sequence[Page], slides: bool) -> list[Topic]:
    """`slides` says that the pages are wider than tall, as a presentation exports them."""
    parts = _by_slide(pages) if slides else _by_heading(pages)
    # A very short note would be left with nothing; then every part with a word in it counts.
    return _topics(parts, pages, MIN_WORDS) or _topics(parts, pages, 1)


def _topics(parts, pages: Sequence[Page], min_words: int) -> list[Topic]:
    topics: list[Topic] = []
    for title, segments in parts:
        folded = fold(title)
        if _SKIP.match(re.sub(r"^[\d. ]+", "", folded)):
            continue
        # The list numbers the topics itself; a note's own section number would double it.
        topic = Topic(len(topics), _SECTION.sub("", title), _kind(folded), tuple(segments))
        body = " ".join(text for _, text in text_of(topic, pages))
        if len(words(body)) < min_words and "=" not in body:
            continue
        topics.append(topic)
    return topics


def _kind(folded_title: str) -> str:
    return "example" if _EXAMPLE.match(re.sub(r"^[\d. ]+", "", folded_title)) else "concept"


def _title(line: str) -> bool:
    return is_heading(line) or bool(_EXAMPLE.match(fold(line)) and len(line.split()) <= 4)


def _by_slide(pages: Sequence[Page]) -> list[tuple[str, list[Segment]]]:
    parts: list[tuple[str, list[Segment]]] = []
    for page in pages:
        if not page.text.strip():
            continue
        first = page.text.split("\n\n", 1)[0].strip()
        title = " ".join(first.split()) if _title(first) else ""
        segment = Segment(page.number, 0, len(page.text))
        if parts and (not title or fold(title) == fold(parts[-1][0])):
            parts[-1][1].append(segment)
        else:
            parts.append((title or _fallback(page), [segment]))
    return parts


def _by_heading(pages: Sequence[Page]) -> list[tuple[str, list[Segment]]]:
    headings = [
        (page.number, match.start(), " ".join(match.group().split()))
        for page in pages
        for match in _PARAGRAPH.finditer(page.text)
        if is_heading(match.group().strip())
    ]
    numbered = [found for found in headings if _NUMBERED.match(found[2])]
    if len(numbered) >= MIN_HEADINGS:
        headings = numbered
    if not headings:  # no headings at all: one topic for each page
        return [(_fallback(p), [Segment(p.number, 0, len(p.text))]) for p in pages if p.text]
    parts: list[tuple[str, list[Segment]]] = []
    bounds = [(number, start) for number, start, _ in headings]
    ends = [*bounds[1:], (pages[-1].number, len(pages[-1].text))]
    for (number, start, title), (last, stop) in zip(headings, ends, strict=True):
        segments = [
            Segment(page.number, a, b)
            for page in pages
            if number <= page.number <= last
            for a, b in [
                (
                    start if page.number == number else 0,
                    stop if page.number == last else len(page.text),
                )
            ]
            if page.text[a:b].strip()
        ]
        parts.append((title, segments))
    return parts


def _fallback(page: Page) -> str:
    line = " ".join(page.text.split("\n\n", 1)[0].split())
    return " ".join(line.split()[:6]) or f"{page.number}"
