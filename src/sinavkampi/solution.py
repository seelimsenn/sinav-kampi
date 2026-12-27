"""A step-by-step calculation: the model states the steps, the code works out every value.

What comes out is checked against the numbers the note itself prints, so that a difference
between the two is shown to the student instead of being passed over.
"""

import re
from collections.abc import Iterable, Sequence
from decimal import Decimal

from sinavkampi.calc import CalcError, evaluate, name_of, show, to_tree
from sinavkampi.quotes import numbers

MAX_STEPS = 8
# A printed result this close to the computed one is meant to be the same quantity.
CLOSE = 0.03


def clean(expression: str) -> str:
    """The expression without what a model likes to wrap around it: "p = ...", "$", "%"."""
    text = expression.strip().strip("$").strip()
    text = text.rsplit("=", 1)[-1] if "=" in text else text
    # "0,5" is one number; "comb(5,1)" and "comb(5, 1)" are two arguments and stay.
    if not re.search(r"\b(comb|C|min|max)\s*\(", text):
        text = re.sub(r"(?<=\d),(?=\d)", ".", text)
    return text.strip().rstrip(".")


def solve(steps: Sequence[object]) -> list[dict] | None:
    """[{"say", "name", "expression", "value"}], or None if any step cannot be computed."""
    if not isinstance(steps, list) or not 0 < len(steps) <= MAX_STEPS:
        return None
    known: dict[str, float] = {}
    solved = []
    for step in steps:
        if not isinstance(step, dict):
            return None
        say, name, expression = (
            str(step.get(k) or "").strip() for k in ("say", "name", "expression")
        )
        expression = clean(expression)
        try:
            value = evaluate(expression, known)
        except CalcError:
            return None
        if name:
            known[name_of(name)] = value
        solved.append({"say": say, "name": name, "expression": expression, "value": value})
    return solved


def _filled(expression: str, known: dict[str, float]) -> str:
    """The expression as text, with the numbers of earlier steps in place of their names."""
    return re.sub(
        r"[^\W\d]\w*(?!\s*\()",
        lambda m: show(known[name_of(m[0])]) if name_of(m[0]) in known else m[0],
        expression,
    )


def drawn(solved: Iterable[dict]) -> list[dict]:
    """Each step as the page shows it: the sentence, the formula with the numbers of earlier
    steps filled in, and the computed value."""
    known: dict[str, float] = {}
    shown = []
    for step in solved:
        if step["expression"]:
            tree = to_tree(step["expression"], known)
            row = {"say": step["say"], "tree": tree, "value": show(step["value"])}
            row["sum"] = _filled(step["expression"], known)
        else:  # a step that only says something
            row = {"say": step["say"], "tree": None, "value": ""}
        if gantt := step.get("gantt"):
            row["gantt"] = gantt
        shown.append(row)
        if step["name"]:
            known[name_of(step["name"])] = step["value"]
    return shown


def printed_results(text: str) -> list[tuple[str, Decimal]]:
    """The numbers the note gives as results: decimals that follow "=" or "≈"."""
    found = []
    for match in re.finditer(r"[=≈]\s*([−-]?\d+[.,]\d+)(?!\d)", text):
        written = match[1]
        value = Decimal(written.replace("−", "-").replace(",", "."))
        found.append((written, value))
    return found


def agrees(value: float, printed: Decimal) -> bool:
    """Whether the printed number is the value rounded or cut to as many places as it has."""
    step = Decimal(1).scaleb(printed.as_tuple().exponent)
    return abs(Decimal(str(value)) - printed) < step


def compare(solved: Sequence[dict], text: str) -> dict:
    """{"status": "matches" | "differs" | "unchecked", "note": what the note prints}."""
    value = solved[-1]["value"]
    results = printed_results(text)
    for written, printed in results:
        if agrees(value, printed):
            return {"status": "matches", "note": written}
    near = [
        (abs(float(printed) - value), written)
        for written, printed in results
        if value and abs(float(printed) - value) <= CLOSE * abs(value)
    ]
    # An earlier step's value printed in the note is not a disagreement about the answer.
    shared = {
        written
        for written, printed in results
        if any(agrees(s["value"], printed) for s in solved[:-1])
    }
    near = [item for item in near if item[1] not in shared]
    if near:
        return {"status": "differs", "note": min(near)[1]}
    return {"status": "unchecked", "note": ""}


def same_result(value: float, other: float) -> bool:
    return abs(value - other) <= 1e-6 + 0.001 * abs(value)


_COMB = re.compile(r"comb\(([^(),;]+),")


def stray_numbers(expressions: Iterable[str], text: str) -> set[Decimal]:
    """Numbers used in a calculation that the text does not give and that are not unit counts."""
    allowed = numbers(text) | {Decimal(n) for n in ("0", "1", "2", "3", "24", "60", "100", "1000")}
    used = set()
    for expression in expressions:
        # "comb(5,1)" holds 5 and 1, not the Turkish decimal "5,1".
        used |= numbers(_COMB.sub(r"comb(\1 ; ", expression))
    return used - allowed
