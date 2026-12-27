"""Two repairs of a written lesson, as pure functions, so that a saved lesson can be repaired too.

Two kinds of sentence the model gets wrong are taken out, a part must not open on a linking word
whose other half is not above it, and an integral must
carry the range that its formula names: a probability's own bounds, or the whole line for an
expectation, a variance and the total area. Sums are left alone.
"""

import re

from sinavkampi.mathtree import from_latex, inline
from sinavkampi.textnorm import fold

_LINK = re.compile(
    r"^(?P<link>Bu yüzden|Bu nedenle|Dolayısıyla|İşte|Ayrıca|Therefore|Thus|"
    r"So(?! (?:far|that|much|many)\b))\b\s*[,:]?\s+"
)
_BARE_INTEGRAL = re.compile(r"\\int(?![a-zA-Z])(?!\s*(?:_|\^|\\limits|\\nolimits))")
_NOISE = re.compile(r"\s+|\$|\\left|\\right|\\[,;!]")
_LESS = re.compile(r"\\leq?(?![a-z])|≤")
_MORE = re.compile(r"\\geq?(?![a-z])|≥")
_BOUND = r"[^<>|,]+?"
_BETWEEN = re.compile(rf"P\((?P<low>{_BOUND})<[A-Z]<(?P<high>{_BOUND})\)$")
_BELOW = re.compile(rf"P\([A-Z]<(?P<high>{_BOUND})\)$")
_ABOVE = re.compile(rf"P\([A-Z]>(?P<low>{_BOUND})\)$")
_PARTS = ("why", "what", "how")
# Integrals over the whole line: an expectation, a variance.
_WHOLE = re.compile(
    r"(?:E|(?:\\(?:text|operatorname|mathrm)\{Var\}|Var))[\[(].+[\])]$|\\sigma\^\{?2\}?$"
)
_CUMULATIVE = re.compile(r"F(?:_\{?X\}?)?\((?P<high>[a-z])\)$")
# Said with a formula whose limits the code put in.
_WHY_SO = {
    "Turkish": "Yoğunluk aralığın dışında 0 olduğu için integral pratikte yalnız "
    "o aralıkta alınır.",
    "English": "The density is 0 outside its range, so in practice the integral runs over that "
    "range only.",
}


# Two mistakes of the small model that no second reading of its own catches. Only what the model
# added is looked at: a line quoted from the note is the note's to answer for.
_CONTINUOUS = re.compile(r"surekli|yogunlu|continuous|density")
# The height of a density called the probability of a value.
_HEIGHT_AS_CHANCE = re.compile(
    r"(deger|nokta)\w* (olma |alma |gelme )?olasilig\w* "
    r"(gosteren|veren|belirten|gosterir|verir|belirtir|ifade eder)|"
    r"(f ?\(x\)|yogunluk (fonksiyonu\w*|deger\w*))[^.]{0,80}?"
    r"(olma olasilig|olasilig\w* (gosterir|verir|belirtir|ifade eder)|olasiliktir|olasiligidir)|"
    r"f ?\(x\)\$?[^.]{0,40}?\b(is|gives|represents|shows) the probability|"
    r"probability of (that|the|a|each|any) (value|point)\b[^.]{0,60}f ?\(x\)"
)
# It denies that, or speaks of what really is a probability: an area over an interval.
_SAID_RIGHT = re.compile(
    r"degil|vermez|gostermez|sanir|sanma|yanlis|karistir|\balan|integral|altinda|aralik|arasinda|"
    r"\bnot\b|n't\b|\barea|interval|between|under"
)
# A formula or a method declared useless elsewhere: nothing here can check such a claim.
_RULES_OUT = re.compile(
    r"\b(sadece|yalniz|yalnizca)\b[^.]{0,80}?\bicin (gecerli|kullanilabilir|kullanilir)|"
    r"\bise\b[^.]{0,80}?(formul|yontem|kural)\w* "
    r"(kullanamayiz|kullanilamaz|kullanilmaz|uygulanamaz|gecerli degil)|"
    r"\bonly (valid|applicable|true) (for|when|if)\b|\b(applies|works|holds|valid) only "
    r"(for|to|when|if)\b|\bonly (applies|works|holds) (for|to|when|if)\b|"
    r"\b(cannot|can't) (use|apply) (this|the|these|that) (formula|method|rule)"
)
# "Holds only for x ≥ 0" gives the range a formula is defined on, which is true and needed.
_RANGE = re.compile(r"[<>≤≥=]|\\[lg]eq?|negatif|negative|aralik|aralig|interval|\d")
_SENTENCES = re.compile(r"(?<=[.!?])\s+")


# The letter a formula takes a value in, explained as the expectation of the variable.
_VALUE_LETTER = {"x", "t", "y"}
_EXPECTATION = re.compile(r"beklenen|expected")
_A_VALUE = {"Turkish": "Değişkenin aldığı bir değer", "English": "A value the variable takes"}


# A number or an operation sign needs no line in the table of symbols.
_NOT_A_SYMBOL = re.compile(
    r"(?:\d+(?:[.,]\d+)?|\\(?:cdot|times|div|left|right|pm)|[+\-−·×÷*/=()\[\],]|\s)+"
)


def symbol_worth_explaining(latex: str) -> bool:
    return not _NOT_A_SYMBOL.fullmatch(latex.strip("$ "))


def continuous(text: str) -> bool:
    """Whether a topic deals with densities, where a height is not a probability."""
    return bool(_CONTINUOUS.search(fold(text)))


def trusted(text: str, densities: bool) -> str:
    """The model's own text without the sentences it is known to get wrong; "" if none is left."""
    kept = []
    for sentence in _SENTENCES.split(text):
        said = fold(sentence)
        ruled_out = _RULES_OUT.search(said)
        # in English the range follows the words matched, in Turkish it is inside them
        wrong = (
            ruled_out and not _RANGE.search(said[ruled_out.start() : ruled_out.end() + 30])
        ) or (densities and _HEIGHT_AS_CHANCE.search(said) and not _SAID_RIGHT.search(said))
        if not wrong:
            kept.append(sentence)
    return text if len(kept) == len(_SENTENCES.split(text)) else " ".join(kept)


def opening(text: str) -> str:
    """Without the linking word it opens on. "Bu yöntem" points at a thing and stays."""
    rest, english = text, False
    while found := _LINK.match(rest):
        english = found["link"] in ("Therefore", "Thus", "So")
        rest = rest[found.end() :]
    if rest == text or not rest:
        return text
    first = "İ" if rest[0] == "i" and not english else rest[0].upper()
    return first + rest[1:]


def _side(latex: str) -> str:
    """One side of a formula, written one way."""
    return _NOISE.sub("", _MORE.sub(">", _LESS.sub("<", latex)))


def _limits(left: str, right: str) -> tuple[str, str] | None:
    """The range of an integral, from the side before it and the side after it."""
    if found := _BETWEEN.search(left) or _BELOW.search(left) or _ABOVE.search(left):
        named = found.groupdict()
        return named.get("low", r"-\infty"), named.get("high", r"\infty")
    if found := _CUMULATIVE.search(left):
        return r"-\infty", found["high"]
    if _WHOLE.search(left) or "1" in (left, right):  # "1": the whole area under a density
        return r"-\infty", r"\infty"
    return None


def with_range(latex: str) -> str:
    """The formula with its bare integrals given the range that its other side names."""
    parts = latex.split("=")
    for i, part in enumerate(parts):
        if not _BARE_INTEGRAL.search(part):
            continue
        left = _side(parts[i - 1]) if i else ""
        right = _side(parts[i + 1]) if i + 1 < len(parts) else ""
        if not (limits := _limits(left, right)):
            continue
        low, high = limits
        for variable in set(re.findall(r"d\s*([a-z])(?![a-z])", part)):
            if variable in (low, high):  # "up to x" integrates over another letter
                part = re.sub(rf"\(\s*{variable}\s*\)", "(t)", part)
                part = re.sub(rf"d\s*{variable}(?![a-z])", "dt", part)
        bounded = f"\\int_{{{low}}}^{{{high}}}"
        parts[i] = _BARE_INTEGRAL.sub(lambda _, bounded=bounded: bounded, part)
    return "=".join(parts)


def tidy(lesson: dict, language: str) -> dict:
    """The lesson with the repairs; the one given is left as it was."""
    every = " ".join(
        [section.get("title", "") for section in lesson["sections"]]
        + [s["text"] for x in lesson["sections"] for k in _PARTS for s in x[k]]
    )
    densities = continuous(f"{lesson.get('title', '')} {every}")
    sections = [_section(s, language, densities) for s in lesson["sections"]]
    # A part left with nothing to show is not shown.
    shown = [s for s in sections if any(s.get(k) for k in (*_PARTS, "formulas", "solution"))]
    made = {**lesson, "sections": shown or sections}
    if mistake := lesson.get("mistake"):
        made["mistake"] = trusted(mistake, densities)
        if made["mistake"] != mistake:
            _typeset(made, "mistake")
    return made


def _section(section: dict, language: str, densities: bool) -> dict:
    made = dict(section)
    for name in _PARTS:
        paragraph = []
        for sentence in section[name]:
            if sentence.get("page") is None:
                text = trusted(sentence["text"], densities)
                if not text:
                    continue
                sentence = _said(sentence, text)
            paragraph.append(sentence)
        if paragraph:
            paragraph[0] = _said(paragraph[0], opening(paragraph[0]["text"]))
        made[name] = paragraph
    made["formulas"] = [_explained(_bounded(f, language), language) for f in section["formulas"]]
    return made


def _explained(formula: dict, language: str) -> dict:
    """With no number or sign in its table and no value letter explained as an expectation."""
    symbols = []
    for symbol in formula["symbols"]:
        if not symbol_worth_explaining(symbol["latex"]):
            continue
        letter = symbol["latex"].strip("$ ")
        if letter in _VALUE_LETTER and _EXPECTATION.search(fold(symbol["meaning"])):
            meaning = _A_VALUE.get(language, _A_VALUE["English"])
            symbol = {k: v for k, v in symbol.items() if k != "meaning_parts"}
            symbol["meaning"] = meaning
        symbols.append(symbol)
    return formula if symbols == formula["symbols"] else {**formula, "symbols": symbols}


def _said(sentence: dict, text: str) -> dict:
    """The sentence with another text, its drawn parts along with it."""
    if text == sentence["text"]:
        return sentence
    made = {**sentence, "text": text}
    if "text_parts" in made:
        _typeset(made, "text")
    return made


def _typeset(item: dict, key: str) -> None:
    item.pop(f"{key}_parts", None)
    if parts := inline(item[key]):
        item[f"{key}_parts"] = parts


def _bounded(formula: dict, language: str) -> dict:
    latex = with_range(formula["latex"])
    if latex == formula["latex"]:
        return formula
    said = _WHY_SO.get(language, _WHY_SO["English"])
    made = {**formula, "latex": latex, "tree": from_latex(latex)}
    made["meaning"] = f"{formula['meaning']} {said}".strip()
    if parts := formula.get("meaning_parts"):
        made["meaning_parts"] = [*parts, f" {said}"]
    return made
