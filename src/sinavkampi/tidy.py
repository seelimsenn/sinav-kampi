"""Two repairs of a written lesson, as pure functions, so that a saved lesson can be repaired too.

A part must not open on a linking word whose other half is not above it, and an integral whose
range the left side of its formula names must carry that range.
"""

import re
from collections.abc import Sequence
from itertools import pairwise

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
_EXPECTED = re.compile(r"E[\[(].+[\])]$")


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


def _expected(latex: str) -> dict[str, str]:
    """{"E[X]": the side that integrates it with a range} of the formulas that have one."""
    found = {}
    parts = latex.strip("$ ").split("=")
    for left, right in pairwise(parts):
        if _EXPECTED.search(_side(left)) and re.search(r"\\int\s*[_^\\]", right):
            found[_side(left)] = right
    return found


def with_range(latex: str, known: dict[str, str]) -> str | None:
    """The formula with its integrals bounded, or None if it must not be shown: its integral has
    no range, the left side names none and no other formula of the lesson gives one."""
    parts = latex.split("=")
    for i in range(1, len(parts)):
        if not _BARE_INTEGRAL.search(parts[i]):
            continue
        left = _side(parts[i - 1])
        if found := _BETWEEN.search(left) or _BELOW.search(left) or _ABOVE.search(left):
            named = found.groupdict()
            low, high = named.get("low", r"-\infty"), named.get("high", r"\infty")
            right = parts[i]
            for variable in set(re.findall(r"d\s*([a-z])(?![a-z])", right)):
                if variable in (low, high):  # "up to x" integrates over another letter
                    right = re.sub(rf"\(\s*{variable}\s*\)", "(t)", right)
                    right = re.sub(rf"d\s*{variable}(?![a-z])", "dt", right)
            limits = f"\\int_{{{low}}}^{{{high}}}".replace("\\", "\\\\")
            parts[i] = _BARE_INTEGRAL.sub(limits, right)
        elif _EXPECTED.search(left):
            if left not in known:
                return None
            tail = "$" if parts[i].rstrip().endswith("$") else ""
            parts[i] = " " + known[left].strip(" $") + tail
    return "=".join(parts)


def tidy(lesson: dict) -> dict:
    """The lesson with both repairs; the one given is left as it was."""
    known: dict[str, str] = {}
    for section in lesson["sections"]:
        for formula in section["formulas"]:
            known |= _expected(formula["latex"])
    return {**lesson, "sections": [_section(s, known) for s in lesson["sections"]]}


def _section(section: dict, known: dict[str, str]) -> dict:
    made = dict(section)
    for name in ("why", "what", "how"):
        if paragraph := section[name]:
            made[name] = [_opened(paragraph[0]), *paragraph[1:]]
    made["formulas"] = _bounded(section["formulas"], known)
    return made


def _opened(sentence: dict) -> dict:
    made = {**sentence, "text": opening(sentence["text"])}
    parts: Sequence = sentence.get("text_parts") or ()
    if parts and isinstance(parts[0], str):
        made["text_parts"] = [opening(parts[0]), *parts[1:]]
    return made


def _bounded(formulas: list[dict], known: dict[str, str]) -> list[dict]:
    made = []
    for formula in formulas:
        latex = with_range(formula["latex"], known)
        if latex == formula["latex"]:
            made.append(formula)
        elif latex is not None:
            made.append({**formula, "latex": latex, "tree": from_latex(latex)})
    return made
