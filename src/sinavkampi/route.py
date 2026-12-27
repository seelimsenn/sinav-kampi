"""Decides which topic a question is about, so the model is given the right pages whole.

The words of the question decide when they can: an example named by its number (as a heading, or
as the line inside a section that opens it), or the title of a topic. A follow-up such as "explain
it in more detail" stays with the topic of the last turn. Only then does the search over passages
have a say.
"""

# ruff: noqa: SIM905  (word lists read better as one string)

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from sinavkampi.outline import Topic
from sinavkampi.textnorm import fold, search_terms
from sinavkampi.types import Hit

TITLE_SHARE = 0.75  # of a topic title's terms that the question must contain

_NUMBERED = re.compile(r"\b(ornek|example|soru|uygulama|problem)\s*(\d{1,2})\b")
_REVERSED = re.compile(
    r"\b(\d{1,2})\s*\.?\s*(?:inci |nci |uncu |ncu )?(ornek|example|soru|uygulama)"
)
_FOLLOW_UP = re.compile(
    r"\b(daha (ayrinti|detay|acik|basit|yavas)|ayrintili|detayli|anlamadim|anlamiyorum|tekrar|"
    r"bir daha|baska (bir )?(ornek|sekilde|turlu)|(bir )?ornek (ver|daha)|bunu|bunun|buna|"
    r"burada|peki|nasil yani|ne demek bu|devam|ozetle|"
    r"(more|in) detail|again|another example|did not (get|understand)|don'?t (get|understand)|"
    r"simpler|what do you mean|why is that)\b"
)
_ANOTHER = re.compile(
    r"\bornek (daha|ver(ir|sene|ebilir)?\b|coz\b|goster\b)|\b(baska|yeni) (bir )?ornek\b|"
    r"\b(another|one more|a new) (worked )?example\b|\bgive me an example\b"
)
# Words a follow-up may hold besides the above without naming a new subject.
_EMPTY = frozenset(
    "acikla anlat neden nasil ne bu su o da de mi musun misin lutfen yap ver bir daha "
    "explain tell me please it this that why how".split()
)


@dataclass(frozen=True)
class Route:
    topics: tuple[int, ...]
    follow_up: bool
    named: bool  # the question or the conversation points at the topic, not only the search


def wants_example(question: str) -> bool:
    """Whether the question asks for an example other than the note's."""
    return bool(_ANOTHER.search(fold(question)))


def route(
    question: str,
    topics: Sequence[Topic],
    last: int | None,
    hits: Sequence[Hit],
    pages: Mapping[int, str] | None = None,
) -> Route:
    """`last` is the topic of the previous turn, if any; `pages` maps page numbers to text."""
    folded = fold(question)
    if found := _by_number(folded, topics, pages or {}):
        return Route((found.id,), follow_up=False, named=True)
    follow_up = bool(_FOLLOW_UP.search(folded))
    titled = _by_title(folded, topics)
    if titled is not None and not (follow_up and titled.id != last and last is not None):
        return Route((titled.id,), follow_up=follow_up and titled.id == last, named=True)
    # Part of the title of the topic being read is enough: the question was asked beside it.
    if last is not None and len(_title_terms(topics[last]) & set(search_terms(folded))) >= 2:
        return Route((last,), follow_up=False, named=True)
    if last is not None and (follow_up or not _subject(folded)):
        return Route((last,), follow_up=True, named=True)
    found = _by_hits(topics, hits)
    if last in found:
        found = (last, *(t for t in found if t != last))
    return Route(found, follow_up=False, named=False)


def _by_number(folded: str, topics: Sequence[Topic], pages: Mapping[int, str]) -> Topic | None:
    match = _NUMBERED.search(folded)
    if match:
        kind, number = match[1], match[2]
    elif match := _REVERSED.search(folded):
        number, kind = match[1], match[2]
    else:
        return None
    wanted = re.compile(rf"\b{kind}\s*{number}\b")
    if titled := next((topic for topic in topics if wanted.search(fold(topic.title))), None):
        return titled
    # Not a topic of its own: the topic in whose text a line opens with it. "Örnek 4 (…)" or
    # "Örnek 4:" first; a line such as "Örnek 4'teki" only refers to it.
    start = rf"(?m)^[\s\d.)•-]*{kind}\s*{number}"
    texts = [
        (topic, fold("\n".join(pages.get(s.page, "")[s.start : s.end] for s in topic.segments)))
        for topic in topics
    ]
    for end in (r"[ \t]*(?=[(:.–—-]|\r?$)", r"(?![\d'’])"):
        if opened := next((t for t, text in texts if re.search(start + end, text)), None):
            return opened
    return None


def _title_terms(topic: Topic) -> set[str]:
    """The words of a title, without its number."""
    return set(search_terms(re.sub(r"^[\d. ]+", "", topic.title)))


def _by_title(folded: str, topics: Sequence[Topic]) -> Topic | None:
    """The topic whose title the question contains best; concepts before examples."""
    asked = set(search_terms(folded))
    best, score = None, (0.0, 0)
    for topic in topics:
        terms = _title_terms(topic)
        if not terms:
            continue
        common = len(terms & asked)
        share = common / len(terms)
        if share >= TITLE_SHARE and (share, common) > score:
            best, score = topic, (share, common)
    return best


def _subject(folded: str) -> bool:
    """Whether the question names anything of its own."""
    return any(word not in _EMPTY for word in re.findall(r"\w{3,}", folded))


def _by_hits(topics: Sequence[Topic], hits: Sequence[Hit]) -> tuple[int, ...]:
    """The topics of the two best passages."""
    found: list[int] = []
    for hit in hits[:3]:
        chunk = hit.chunk
        for topic in topics:
            inside = any(
                s.page == chunk.page and s.start < chunk.end and chunk.start < s.end
                for s in topic.segments
            )
            if inside and topic.id not in found:
                found.append(topic.id)
    return tuple(found[:2])
