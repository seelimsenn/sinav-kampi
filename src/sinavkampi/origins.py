"""Where a number in a calculation comes from: the operation the note computed it with.

A step that says 0,14 / 0,22 leaves a student asking where the two numbers come from. If the note
printed "0,2 · 0,7 = 0,14" before the example, that line is shown under the step. No model is
asked. A wrong source is worse than none, so whatever is doubtful is left out: whole numbers, a
number the step before worked out, a number the note computes in two different ways, and a number
the note also states as data: that one may be the datum and not the result of anything.

Two numbers can be equal by chance, so three more things must hold: the line is on the page of the
example or the one before, the example does not compute the number itself, and it does not follow
by one operation from what the example says before it first writes it.
"""

import copy
import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from sinavkampi.calc import CalcError, evaluate
from sinavkampi.reading import Page
from sinavkampi.solution import agrees

_SIGN = re.compile(r"[=≈]")
_SUM = re.compile(r"(?:C(?=\s?\()|[\d\s+−\-·×⋅*/÷^().,!])*$")
_RESULT = re.compile(r"\s*(\d+[.,]\d+)")
_OPERATION = re.compile(r"[+−\-·×⋅*/÷^!]|C\s?\(")
_STARTS_INSIDE = tuple("+−-·×⋅*/÷^!)")
_GOES_ON = tuple("+−-·×⋅*/÷^!%(")
_DECIMAL = re.compile(r"\d+[.,]\d+")
_PERCENT = re.compile(r"%\s?(\d+(?:[.,]\d+)?)|(\d+(?:[.,]\d+)?)\s?%")
_BESIDE = "+−-·×⋅*/÷^=≈"
_NUMBER = re.compile(r"(%\s?)?(\d+(?:[.,]\d+)?)(\s?%)?")
_LABEL = re.compile(r"(?i)(?:[öo]rnek|example)\s*\d+")
_EXAMPLE = re.compile(r"(?im)^\s*(?:[öo]rnek|example)\s*\d")


@dataclass(frozen=True)
class Origin:
    value: str  # the result as the note writes it
    operation: str
    page: int
    start: int
    end: int


def _sum(piece: str) -> tuple[str, int] | None:
    """The arithmetic a piece of text ends with and where it starts in it, if nothing of the
    expression was left behind: "P(A) · 0,7" ends with no arithmetic of its own."""
    found = _SUM.search(piece)
    start = found.start() + len(found[0]) - len(found[0].lstrip(" \t.,"))
    text = piece[start:].rstrip()
    if not text or text.startswith(_STARTS_INSIDE):
        return None
    if start and (piece[start - 1].isalnum() or piece[start - 1] in "%√∑∫′'"):
        return None
    if piece[:start].rstrip().endswith(("%", "√", "∑", "∫")):
        return None
    return text, start


def _computed(expression: str) -> float | None:
    text = re.sub(r"(?<=\d),(?=\d)", ".", expression)
    text = re.sub(r"(\d+)!", r"factorial(\1)", text)
    try:
        return evaluate(text)
    except CalcError:
        return None


def _on_page(number: int, text: str) -> list[tuple[Decimal, Origin]]:
    """Every "operation = result" of a page. In "a = b = c" the operation is a, the first."""
    text = text.replace("\n", " ")
    cuts = [-1, *(m.start() for m in _SIGN.finditer(text)), len(text)]
    pieces = [(cuts[i] + 1, text[cuts[i] + 1 : cuts[i + 1]]) for i in range(len(cuts) - 1)]
    found = []
    for i in range(1, len(pieces)):
        at, piece = pieces[i]
        result = _RESULT.match(piece)
        if not result:
            continue
        rest = piece[result.end() :]
        if rest[:1].isalnum() or rest.lstrip().startswith(_GOES_ON):
            continue  # the number only opens a longer expression
        value = Decimal(result[1].replace(",", "."))
        if value == value.to_integral_value():
            continue
        source, rounded = None, False
        for back in range(i - 1, -1, -1):
            begins, earlier = pieces[back]
            rounded = rounded or text[cuts[back + 1]] == "≈"
            part = _sum(earlier)
            if part is None:
                break
            expression, start = part
            computed = _computed(expression)
            if computed is None:
                break
            if not (agrees(computed, value) if rounded else abs(computed - float(value)) < 1e-9):
                break
            if _OPERATION.search(expression):
                source = (" ".join(expression.split()), begins + start)
            if earlier[:start].strip():
                break  # words stand before it, so the chain of equalities began here
        if source:
            operation, start = source
            end = at + result.end()
            found.append((value, Origin(result[1], operation, number, start, end)))
    return found


def _same(operation: str) -> str:
    return re.sub(r"\s", "", operation).translate(str.maketrans("×⋅*-", "···−"))


def _stated(text: str) -> set[Decimal]:
    """The numbers a text gives as data: percentages, and decimals no formula sign touches."""
    text = text.replace("\n", " ")
    found = {Decimal((m[1] or m[2]).replace(",", ".")) / 100 for m in _PERCENT.finditer(text)}
    for match in _DECIMAL.finditer(text):
        before, after = text[: match.start()].rstrip()[-1:], text[match.end() :].lstrip()[:1]
        if not (before and before in _BESIDE) and not (after and after in _BESIDE):
            found.add(Decimal(match[0].replace(",", ".")))
    return found


def _one_step_away(value: Decimal, own: str) -> bool:
    """Whether one operation on the numbers the example writes before `value` gives it."""
    before = []
    for match in _NUMBER.finditer(_LABEL.sub(" ", own)):
        number = Decimal(match[2].replace(",", "."))
        if match[1] or match[3]:
            number /= 100
        if number == value:
            break  # what follows may be computed from it
        before.append(number)
    made = {1 - a for a in before}
    for a in before:
        for b in before:
            made |= {a + b, a - b, a * b}
            if b:
                made.add(a / b)
    return any(abs(result - value) < Decimal("1e-9") for result in made)


def printed_before(
    pages: Sequence[Page], place: tuple[int, int], own: str = ""
) -> dict[Decimal, Origin]:
    """The results the note computes before (page, offset), each with its one operation, where
    they can be what the example that starts there means. `own` is that example's text."""
    ways: dict[Decimal, dict[str, Origin]] = {}
    given = _stated(own)
    given |= {value for value, _ in _on_page(place[0], own)}  # the example computes these itself
    for page in pages:
        if page.number > place[0]:
            continue
        text = page.text[: place[1]] if page.number == place[0] else page.text
        given |= _stated(text)
        for value, origin in _on_page(page.number, text):
            ways.setdefault(value, {}).setdefault(_same(origin.operation), origin)
    known = {v: next(iter(found.values())) for v, found in ways.items() if len(found) == 1}
    return {
        value: origin
        for value, origin in known.items()
        if value not in given and origin.page >= place[0] - 1 and not _one_step_away(value, own)
    }


def example_span(text: str, result: str) -> tuple[int, int] | None:
    """Where the example begins and ends in which the text first computes `result`."""
    found = re.search(rf"[=≈]\s*{re.escape(result)}(?![\d]|[.,]\d)", text) if result else None
    if not found:
        return None
    start = max((m.start() for m in _EXAMPLE.finditer(text, 0, found.start())), default=None)
    if start is None:
        return None
    later = _EXAMPLE.search(text, found.end())
    return start, later.start() if later else len(text)


def _numbers(tree: list | str) -> list[str]:
    """The numbers of a drawn formula."""
    if not isinstance(tree, list):
        return []
    if tree and tree[0] == "mn":
        return [part for part in tree[1:] if isinstance(part, str)][:1]
    return [number for child in tree for number in _numbers(child)]


def with_origins(
    solution: dict, pages: Sequence[Page], place: tuple[int, int], own: str = ""
) -> dict:
    """The solution, each step naming where the note computed the numbers it brings in."""
    known = printed_before(pages, place, own)
    if not known:
        return solution
    solution = copy.deepcopy(solution)
    worked_out: set[str] = set()
    named: set[Decimal] = set()
    for step in solution["steps"]:
        for written in _numbers(step.get("tree")):
            if written in worked_out:
                continue
            try:
                value = Decimal(written.replace("−", "-").replace(",", "."))
            except ArithmeticError:
                continue
            if value in known and value not in named:
                named.add(value)
                origin = known[value]
                step.setdefault("sources", []).append(
                    {name: getattr(origin, name) for name in Origin.__dataclass_fields__}
                )
        if step.get("value"):
            worked_out.add(step["value"])
    return solution
