"""Find a model's quote on the page. What is returned is always the page's own text."""

import re
import unicodedata
from collections.abc import Iterator, Sequence
from decimal import Decimal
from difflib import SequenceMatcher
from functools import lru_cache
from typing import NamedTuple

from sinavkampi.textnorm import fold
from sinavkampi.types import Evidence, Page

MIN_WORDS = 3
MIN_LETTERS = 12
MIN_SIMILARITY = 0.9  # of the whole quote
MIN_WORD_SIMILARITY = 0.8  # of one word that is spelt differently

_NUMBER = r"\d+(?:[.,]\d+)*"
_TOKEN = re.compile(rf"{_NUMBER}(?![^\W_])|[^\W_]+|[^\w\s]|_")
_VARIANTS = str.maketrans(
    dict.fromkeys('“”„‟‘’‚‛«»‹›`´′″"', "'")
    | dict.fromkeys("‐‑‒–—―−", "-")
    | {"⟦": "[", "⟧": "]"}  # the prompt shows these as plain brackets, see answering.py
)
_PUNCTUATION = set(".,;:?…()[]{}'•_")
# Folded words that turn a sentence around: değil, yok, hiç, -maz, -mayan, -madı, -sız ...
_NEGATION = re.compile(
    r"degil\w*|yok|yoktur|yoksa|hic\w*|asla|ne|not?|nor|never|none|cannot|without|\w+less"
    r"|\w+(?:m[ae]z|s[iu]z|m[ae]y[aeiu]|m[ae]d[aeiu]|m[iu]yor|m[ae]m[aeiu])\w*"
)

# Folded number words, Turkish and English.
NUMBER_WORDS = {
    word: value
    for names in (
        "sifir bir iki uc dort bes alti yedi sekiz dokuz on",
        "zero one two three four five six seven eight nine ten",
    )
    for value, word in enumerate(names.split())
}
_TENS = "yirmi otuz kirk elli altmis yetmis seksen doksan yuz bin milyon hundred thousand million"
# "bir" and "one" are left out: they are mostly articles.
_NUMERALS = {*NUMBER_WORDS, *_TENS.split()} - {"bir", "one"}

_PARAGRAPH = re.compile(r"\n\n+")
_SENTENCE_GAP = re.compile(r"(?<=[.!?…])\s+(?=\S)")
# A full stop after these does not end a sentence: "3. Aksiyom", "bkz. P(A)".
_ABBREVIATION = re.compile(r"(?:(?<![^\s(\[])\d{1,2}|\b(?:bkz|vb|vs|örn))\.$", re.IGNORECASE)


class _Token(NamedTuple):
    text: str
    start: int
    end: int


def find_quote(page_text: str, quote: str) -> tuple[int, int] | None:
    """Offsets of the quote in page_text, or None. See _repaired for the one allowed repair."""
    return _exact(page_text, quote) or _repaired(page_text, quote)


def locate(pages: Sequence[Page], quote: str, prefer: list[int]) -> Evidence | None:
    """Look for the quote on the preferred pages only, in that order.

    The evidence is the whole sentence or sentences around it: Turkish puts "değildir" last, so
    part of a sentence can say the opposite of all of it.
    """
    texts = {page.number: page.text for page in pages}
    for search in (_exact, _repaired):
        for number in prefer:
            text = texts.get(number, "")
            if span := search(text, quote):
                start, end = _whole_sentences(text, *span)
                return Evidence(number, start, end, text[start:end])
    return None


def _whole_sentences(text: str, start: int, end: int) -> tuple[int, int]:
    gaps = [match.span() for match in _PARAGRAPH.finditer(text)]
    gaps += [
        m.span()
        for m in _SENTENCE_GAP.finditer(text)
        if not text[m.end()].islower() and not _ABBREVIATION.search(text, 0, m.start())
    ]
    first = max((after for _, after in gaps if after <= start), default=0)
    last = min((before for before, _ in gaps if before >= end), default=len(text.rstrip()))
    return first, last


def same_text(text: str, other: str) -> bool:
    """The same tokens in the same order; only case, Turkish marks and spacing may differ.

    Punctuation counts, because "P(A')" is not "P(A)". Only a full stop or the like at the ends
    and quote marks around the whole are ignored.
    """
    left, right = _core(text), _core(other)
    return bool(left) and left == right


def nearly_same(text: str, other: str) -> bool:
    """Same words up to spelling or a suffix, so a reader would not see two different things."""
    left, right = _core(text), _core(other)
    return len(left) == len(right) and all(map(_likeness, left, right))


def is_numeral(word: str) -> bool:
    """Whether a folded word is a number word."""
    return word in _NUMERALS or word in NUMBER_WORDS


def numbers(text: str) -> set[Decimal]:
    """The numbers written with digits, by value: 0,50 = 0.5 and 1.000 = 1000."""
    return {value for match in re.findall(_NUMBER, text) for value in _values(match)}


def number_readings(number: str) -> set[Decimal]:
    """All values one written number can have: 3,142 is 3142 or 3.142, but 1.500 is only 1500."""
    values = _values(number.lstrip("+"))
    if len(values) > 1:
        return set()
    one_comma = re.fullmatch(r"[-+]?\d+,\d+", number)
    return {*values, Decimal(number.replace(",", "."))} if one_comma else set(values)


def _values(number: str) -> list[Decimal]:
    parts = re.split(r"[.,]", number)
    separators = re.findall(r"[.,]", number)
    if not separators:
        return [Decimal(number)]
    groups_of_three = 1 <= len(parts[0]) <= 3 and parts[0] != "0"
    if groups_of_three and all(len(part) == 3 for part in parts[1:]) and len(set(separators)) == 1:
        return [Decimal("".join(parts))]
    if len(separators) == 1 or separators[-1] not in separators[:-1]:
        return [Decimal("".join(parts[:-1]) + "." + parts[-1])]
    return [Decimal(part) for part in parts]  # a list such as 1,2,3 or a section number


def _core(text: str) -> list[str]:
    tokens = [token.text for token in _tokens(unicodedata.normalize("NFKC", text))]
    changed = True
    while changed:
        changed = False
        if tokens and tokens[-1] in {".", ",", ";", ":", "…"}:
            tokens, changed = tokens[:-1], True
        if len(tokens) > 2 and tokens[0] == tokens[-1] == "'":
            tokens, changed = tokens[1:-1], True
    return tokens


def _exact(page_text: str, quote: str) -> tuple[int, int] | None:
    page = _tokens(page_text)
    wanted = _tokens(unicodedata.normalize("NFKC", quote))
    if not _long_enough(wanted):
        return None
    return _run_of(page, wanted) or _run_of(page, _without_edges(wanted))


def _run_of(page: Sequence[_Token], wanted: Sequence[_Token]) -> tuple[int, int] | None:
    texts = [token.text for token in wanted]
    for i in range(len(page) - len(texts) + 1):
        if page[i].text == texts[0] and [t.text for t in page[i : i + len(texts)]] == texts:
            return page[i].start, page[i + len(texts) - 1].end
    return None


def _repaired(page_text: str, quote: str) -> tuple[int, int] | None:
    """Best stretch of the page of which the quote is a slightly wrong copy.

    The copy may skip a word or spell one differently. It may not add a word, and numbers,
    negations and operators must be the same, because those change what the sentence says.
    """
    wanted = _content(unicodedata.normalize("NFKC", quote))
    page = _content(page_text)
    if not page or not _long_enough(wanted):
        return None
    allowed = (1 - MIN_SIMILARITY) * len(wanted) + 1e-9
    # reach[j] = (cost, first page token) of the cheapest copy so far that ends before token j
    reach: dict[int, tuple[float, int]] = {j: (0.0, j) for j in range(len(page))}
    for i, word in enumerate(wanted):
        following: dict[int, tuple[float, int]] = {}
        for j, token in enumerate(page, start=1):
            options = []
            if j - 1 in reach and (likeness := _likeness(word.text, token.text)):
                cost, first = reach[j - 1]
                options.append((cost + 1 - likeness, first))
            if j - 1 in following and i < len(wanted) - 1 and not _changes_meaning(token.text):
                cost, first = following[j - 1]
                options.append((cost + 1, first))
            if options and min(options)[0] <= allowed:
                following[j] = min(options)
        reach = following
    if not reach:
        return None
    last = min(reach, key=lambda j: (reach[j][0], j))
    return page[reach[last][1]].start, page[last - 1].end


@lru_cache(maxsize=20_000)
def _likeness(word: str, other: str) -> float:
    """1 for the same word, 0 when the two may mean different things."""
    if word == other:
        return 1.0
    if _changes_meaning(word) or _changes_meaning(other) or word[:3] != other[:3]:
        return 0.0
    ratio = SequenceMatcher(None, word, other, autojunk=False).ratio()
    short, long = sorted((word, other), key=len)
    suffixed = len(short) >= 4 and long.startswith(short)  # blok, bloklar
    return ratio if suffixed or ratio >= MIN_WORD_SIMILARITY else 0.0


def _changes_meaning(token: str) -> bool:
    return not token.isalpha() or token in _NUMERALS or bool(_NEGATION.fullmatch(token))


def _content(text: str) -> list[_Token]:
    """Tokens without punctuation. A dash stays only where it can be a minus sign, a prime only
    where it can mark a complement."""
    tokens = _tokens(text)
    return [
        token
        for i, token in enumerate(tokens)
        if (token.text not in _PUNCTUATION or _is_complement(tokens, i))
        and (token.text != "-" or _is_minus(tokens[i + 1 : i + 2]))
    ]


def _is_complement(tokens: Sequence[_Token], i: int) -> bool:
    """The prime in A′ or (A ∪ B)′, not the apostrophe in B'nin or a closing quote mark."""
    prime = tokens[i]
    if prime.text != "'" or i == 0 or tokens[i - 1].end != prime.start:
        return False
    before = tokens[i - 1].text
    opened = i > 1 and tokens[i - 2].text == "'" and tokens[i - 2].end == tokens[i - 1].start
    after = tokens[i + 1] if i + 1 < len(tokens) else None
    suffix = after is not None and after.start == prime.end and after.text.isalpha()
    return not suffix and (before == ")" or (len(before) == 1 and before.isalpha() and not opened))


def _is_minus(following: Sequence[_Token]) -> bool:
    return any(token.text[0].isdigit() or len(token.text) == 1 for token in following)


def _tokens(text: str) -> list[_Token]:
    return list(_iter_tokens(fold(text).translate(_VARIANTS)))


def _iter_tokens(folded: str) -> Iterator[_Token]:
    for match in _TOKEN.finditer(folded):
        yield _Token(match.group(), match.start(), match.end())


def _without_edges(tokens: Sequence[_Token]) -> Sequence[_Token]:
    edge = _PUNCTUATION | {"-"}
    start, end = 0, len(tokens)
    while start < end and tokens[start].text in edge:
        start += 1
    while end > start and tokens[end - 1].text in edge:
        end -= 1
    return tokens[start:end]


def _long_enough(tokens: Sequence[_Token]) -> bool:
    found = [token.text for token in tokens if token.text[0].isalnum()]
    letters = sum(char.isalpha() for word in found for char in word)
    return len(found) >= MIN_WORDS or letters >= MIN_LETTERS
