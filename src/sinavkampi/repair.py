"""Repairs two faults in Turkish text taken from PDFs, keeping the map back to the source.

The text comes with one source index per character; every repair returns both together.
"""

import unicodedata

from sinavkampi.textnorm import lower

# Accent glyph (spacing or combining form) -> the letters it may belong to.
_ACCENTS = {
    "cedilla": ("¸\u0327", {"s": "ş", "S": "Ş", "c": "ç", "C": "Ç"}),
    "breve": ("˘\u0306", {"g": "ğ", "G": "Ğ"}),
    "diaeresis": ("¨\u0308", {"o": "ö", "O": "Ö", "u": "ü", "U": "Ü"}),
    "dot": ("˙\u0307", {"I": "İ", "ı": "i"}),
}
_BY_MARK = {mark: table for marks, table in _ACCENTS.values() for mark in marks}
LOOSE_ACCENTS = frozenset(_BY_MARK)
_CEDILLAS = frozenset(_ACCENTS["cedilla"][0])

_MOJIBAKE = str.maketrans("þýðÞÝÐ", "şığŞİĞ")
_MOJIBAKE_MIN = 5
_DOTLESS_SHARE = 0.015  # ı is about one letter in twenty in Turkish, ý is rare elsewhere
_FOREIGN_SHARE = 0.01  # Icelandic, the other user of þ and ð, is full of these
_FOREIGN = frozenset("áæéíó")


def is_mojibake(text: str) -> bool:
    """True when a whole document reads as Turkish decoded with the Western table."""
    letters = [c for c in lower(text) if c.isalpha()]
    dotless = letters.count("ý")
    if dotless < _MOJIBAKE_MIN or dotless < _DOTLESS_SHARE * len(letters):
        return False
    foreign = sum(c in _FOREIGN for c in letters)
    return foreign < _FOREIGN_SHARE * len(letters) and dotless > letters.count("ı")


def repair(text: str, index: list[int], *, mojibake: bool) -> tuple[str, list[int]]:
    """Join loose accents to their letters and, if asked, undo the code-page mix-up."""
    if mojibake:
        text = text.translate(_MOJIBAKE)
    if LOOSE_ACCENTS.isdisjoint(text):
        return text, index
    chars = list(text)
    index = list(index)
    position = 0
    while position < len(chars):
        target = _letter_for(chars, position)
        if target is None:
            position += 1
            continue
        chars[target] = _BY_MARK[chars[position]][chars[target]]
        del chars[position], index[position]
    return "".join(chars), index


def _letter_for(chars: list[str], position: int) -> int | None:
    """The neighbour an accent belongs to, or None."""
    mark = chars[position]
    table = _BY_MARK.get(mark)
    if table is None:
        return None
    before, after = position - 1, position + 1
    if unicodedata.combining(mark):
        order = (before,)
    elif mark in _CEDILLAS:
        order = (before, after)
    else:
        order = (after, before)
    return next((i for i in order if 0 <= i < len(chars) and chars[i] in table), None)
