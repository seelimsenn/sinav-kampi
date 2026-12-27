"""Turkish-aware text folding, shared by search, quote checking and grading.

Folding maps every character to exactly one character, so an offset in the folded
string is the same offset in the original one.
"""

import re
import unicodedata

_FOLD = str.maketrans("çğıöşüâîû", "cgiosuaiu")
_LOWER = str.maketrans({"I": "ı", "İ": "i"})
_WORD = re.compile(r"[^\W_]+", re.UNICODE)

# Turkish adds suffixes to the end of a word, so its first letters carry the meaning.
STEM_LENGTH = 5

_STOPWORDS_RAW = """
acaba ama ancak bir biri birkaç bu bunu bunun böyle da daha de değil diye en gibi hangi hem hep
için ile ise işte kadar ki kim mi mı mu mü nasıl ne neden nedir nerede niçin niye o olan olarak
olur oldu onun ya ve veya yani şey şu tüm her çok var yok eder edilir
a an and are as at be by do does for from how in is it of on or that the this to was what when
where which who why with
"""


def lower(text: str) -> str:
    """Lowercase with the Turkish rule: I becomes ı and İ becomes i."""
    out = []
    for char in text.translate(_LOWER):
        low = char.lower()
        out.append(low if len(low) == 1 else char)
    return "".join(out)


def fold(text: str) -> str:
    """Lowercase and drop Turkish marks, so "olasilik" also finds "olasılık"."""
    return lower(text).translate(_FOLD)


STOPWORDS = frozenset(fold(_STOPWORDS_RAW).split())


def words(text: str) -> list[str]:
    # NFC first: some systems write "ş" as "s" and a separate mark.
    return _WORD.findall(fold(unicodedata.normalize("NFC", text)))


def _stem(word: str) -> str:
    if word.isdigit():
        return word
    # "kümeler" is "küme": cut to five letters it would not find "kümesi".
    return word[:4] if word[4:7] in ("ler", "lar") else word[:STEM_LENGTH]


def search_terms(text: str) -> list[str]:
    """Words used for keyword search: folded, without stopwords, cut to STEM_LENGTH letters."""
    return [_stem(w) for w in words(text) if w not in STOPWORDS]


# Function words only, without those that are also words of the other language ("on", "an") or
# of a formula or programming language ("and", "or", "for", "from").
_TURKISH_RAW = """
ve bir bu şu ile için ne nedir neden niçin nasıl hangi hangisi hangisidir hangileri kaç kaçtır kim
nerede neyi neye olan olarak olur değil değildir daha çok ise gibi kadar göre veya
"""
_ENGLISH_RAW = """
the is are was were be been what which who whose why how when does did that this these those with
by it its to has have can than into
"""
_TURKISH_WORDS = frozenset(_TURKISH_RAW.split())
_ENGLISH_WORDS = frozenset(_ENGLISH_RAW.split())


def language_of(text: str) -> str | None:
    """A guess from function words; None for formulas, numbers and bare terms."""
    found = re.findall(r"[^\W\d_]+", text)
    english = sum(word.lower() in _ENGLISH_WORDS for word in found)
    # One Turkish function word is enough; of words that only have a Turkish letter, two are.
    turkish = sum(
        2 if lower(word) in _TURKISH_WORDS else any(char in "ğış" for char in word)
        for word in found
    )
    if max(english, turkish) < 2 or english == turkish:
        return None
    return "English" if english > turkish else "Turkish"


_SCRIPTS = (
    "LATIN", "GREEK", "MATHEMATICAL", "DOUBLE-STRUCK", "SCRIPT", "BLACK-LETTER", "MODIFIER",
    "FEMININE", "MASCULINE", "MICRO", "PLANCK", "EULER", "INFORMATION", "OHM", "KELVIN", "ANGSTROM",
)  # fmt: skip


def foreign_letters(text: str) -> bool:
    """Whether a text has letters of a script that neither a Turkish nor an English note uses:
    a small model sometimes slips into Chinese in the middle of a sentence."""
    return any(c.isalpha() and not unicodedata.name(c, "").startswith(_SCRIPTS) for c in text)
