"""Two repairs of a written lesson, as pure functions, so that a saved lesson can be repaired too.

A part must not open on a linking word whose other half is not above it, and an integral must
carry the range that its formula names: a probability's own bounds, or the whole line for an
expectation, a variance and the total area. Sums are left alone.
"""

import re
from collections.abc import Sequence

from sinavkampi.mathtree import from_latex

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
    """The lesson with both repairs; the one given is left as it was."""
    return {**lesson, "sections": [_section(s, language) for s in lesson["sections"]]}


def _section(section: dict, language: str) -> dict:
    made = dict(section)
    for name in ("why", "what", "how"):
        if paragraph := section[name]:
            made[name] = [_opened(paragraph[0]), *paragraph[1:]]
    made["formulas"] = [_bounded(f, language) for f in section["formulas"]]
    return made


def _opened(sentence: dict) -> dict:
    made = {**sentence, "text": opening(sentence["text"])}
    parts: Sequence = sentence.get("text_parts") or ()
    if parts and isinstance(parts[0], str):
        made["text_parts"] = [opening(parts[0]), *parts[1:]]
    return made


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
