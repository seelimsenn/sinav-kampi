"""The mistakes students make in a calculation, made on purpose in a correct solution.

Each one changes a single step and says in words what went wrong. The results of the wrong
solutions become the other options of a question, and a wrong solution itself becomes a
"find the mistake" question. Because the code makes the change, the explanation always fits.
"""

import ast
from collections.abc import Iterator, Sequence

from sinavkampi.calc import CalcError, parse
from sinavkampi.solution import solve

RECIPROCAL = "Oran ile ortalama karıştırıldı: biri ötekinin tersidir."
OTHER_SIDE = "İstenen olayın tersi hesaplandı: P(X > x) ile P(X ≤ x) karıştırıldı."
SIGN = "Üsteki eksi işareti unutuldu."
NO_COEFFICIENT = "Binom katsayısı unutuldu: seçimin kaç farklı yolla olabileceği sayılmadı."
MISSING_TERM = "Çıkarılması gereken terimlerden biri unutuldu."


def _text(node: ast.expr) -> str:
    return ast.unparse(node).replace("**", "^")


def _changes(node: ast.expr) -> Iterator[tuple[ast.expr, str]]:
    """Every way of making one known mistake somewhere inside the expression."""
    match node:
        case ast.BinOp(left=ast.Constant(value=1), op=ast.Div(), right=right):
            yield right, RECIPROCAL
        case ast.Call(func=ast.Name(id="exp"), args=[inner]):
            yield ast.BinOp(ast.Constant(1), ast.Sub(), node), OTHER_SIDE
            if isinstance(inner, ast.UnaryOp) and isinstance(inner.op, ast.USub):
                yield ast.Call(node.func, [inner.operand], []), SIGN
        case ast.BinOp(left=ast.Constant(value=1), op=ast.Sub(), right=ast.Call() as right):
            yield right, OTHER_SIDE
        case ast.BinOp(left=ast.BinOp(op=ast.Sub()) as left, op=ast.Sub()):
            yield left, MISSING_TERM
        case ast.BinOp(left=ast.Call(func=ast.Name(id="comb" | "C")), op=ast.Mult(), right=right):
            yield right, NO_COEFFICIENT
    for field, value in ast.iter_fields(node):
        children = value if isinstance(value, list) else [value]
        for index, child in enumerate(children):
            if not isinstance(child, ast.expr):
                continue
            for changed, why in _changes(child):
                if isinstance(value, list):
                    replaced = [*value[:index], changed, *value[index + 1 :]]
                else:
                    replaced = changed
                yield type(node)(**{**dict(ast.iter_fields(node)), field: replaced}), why


def wrong_solutions(solved: Sequence[dict]) -> Iterator[tuple[int, list[dict], str]]:
    """(changed step, the whole wrong solution, what went wrong), one mistake each.

    Only wrong solutions that can be computed and end in another number are given.
    """
    right = solved[-1]["value"]
    seen: list[float] = [right]
    for at, step in enumerate(solved):
        try:
            tree = parse(step["expression"])
        except CalcError:
            continue
        for changed, why in _changes(tree):
            steps = [dict(s) for s in solved]
            steps[at]["expression"] = _text(changed)
            found = solve(steps)
            if found is None:
                continue
            value = found[-1]["value"]
            if abs(value) < 1e-12:  # rounding noise: nobody would pick it
                continue
            if any(abs(value - old) <= 0.01 * max(abs(old), 1e-9) for old in seen):
                continue
            # A probability that leaves 0..1 gives itself away at once.
            if 0 <= right <= 1 and not 0 <= value <= 1:
                continue
            seen.append(value)
            yield at, found, why
