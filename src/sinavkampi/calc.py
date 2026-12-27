"""Arithmetic that the model writes and this code carries out.

A model states a calculation as an expression; the result shown to the student is always computed
here. The expression is parsed into a syntax tree and only a short list of node types is walked:
nothing is ever passed to eval.
"""

import ast
import math
import re
from collections.abc import Mapping, Sequence

MAX_LENGTH = 300
MAX_NODES = 120
MAX_EXPONENT = 1000
MAX_FACTORIAL = 170  # the largest one that is still a float
INTEGRAL = "integral"  # integral(expression in x, lower, upper)
_PANELS = 2000  # of Simpson's rule

CONSTANTS = {"e": math.e, "pi": math.pi, "π": math.pi, "inf": math.inf}
# "lambda" is a word of Python itself, so it is written as the letter before parsing.
_GREEK = {"lambda": "λ", "mu": "μ", "sigma": "σ", "theta": "θ", "alpha": "α", "beta": "β"}
_SPELLING = str.maketrans(
    {"×": "*", "·": "*", "⋅": "*", "÷": "/", "−": "-", "–": "-", "^": "**", "∞": "inf"}
)


class CalcError(ValueError):
    """The expression cannot be computed."""


def _whole(value: float, limit: int) -> int:
    if not (value == int(value) and 0 <= value <= limit):
        raise CalcError("expected a small whole number")
    return int(value)


def _comb(n: float, k: float) -> float:
    n, k = _whole(n, MAX_EXPONENT), _whole(k, MAX_EXPONENT)
    return float(math.comb(n, k))


def _factorial(n: float) -> float:
    return float(math.factorial(_whole(n, MAX_FACTORIAL)))


# name -> (function, number of arguments)
_FUNCTIONS = {
    "exp": (math.exp, 1),
    "ln": (math.log, 1),
    "log": (math.log, 1),
    "log10": (math.log10, 1),
    "sqrt": (math.sqrt, 1),
    "abs": (abs, 1),
    "comb": (_comb, 2),
    "C": (_comb, 2),
    "factorial": (_factorial, 1),
    "min": (min, 2),
    "max": (max, 2),
}
_OPERATORS = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.Pow: lambda a, b: _power(a, b),
}


def _power(base: float, exponent: float) -> float:
    if abs(exponent) > MAX_EXPONENT:
        raise CalcError("the exponent is too large")
    result = base**exponent
    if isinstance(result, complex):
        raise CalcError("the result is not a real number")
    return result


def parse(expression: str) -> ast.expr:
    """The syntax tree of an expression that holds nothing but arithmetic."""
    if not expression.strip() or len(expression) > MAX_LENGTH:
        raise CalcError("empty or too long")
    text = expression.translate(_SPELLING)
    text = re.sub(r"\b(" + "|".join(_GREEK) + r")(?![A-Za-z])", lambda m: _GREEK[m[1]], text)
    try:
        tree = ast.parse(text.strip(), mode="eval").body
    except (SyntaxError, ValueError, RecursionError, MemoryError) as error:
        raise CalcError("not an arithmetic expression") from error
    if sum(1 for _ in ast.walk(tree)) > MAX_NODES:
        raise CalcError("too long")
    _check(tree)
    return tree


def _check(node: ast.expr) -> None:
    match node:
        case ast.Constant(value=value) if type(value) in (int, float):
            return
        case ast.Name():
            return
        case ast.BinOp(left=left, op=op, right=right) if type(op) in _OPERATORS:
            _check(left)
            _check(right)
        case ast.UnaryOp(op=ast.USub() | ast.UAdd(), operand=operand):
            _check(operand)
        case ast.Call(func=ast.Name(id=name), args=args, keywords=[]) if (
            name in _FUNCTIONS and len(args) == _FUNCTIONS[name][1]
        ) or (name == INTEGRAL and len(args) == 3 and not _integrates(args)):
            for argument in args:
                _check(argument)
        case _:
            raise CalcError("only numbers, names, + - * / ^ and a few functions are allowed")


def _integrates(args: list[ast.expr]) -> bool:
    """An integral inside an integral would take millions of evaluations."""
    return any(
        isinstance(node, ast.Call) and getattr(node.func, "id", "") == INTEGRAL
        for argument in args
        for node in ast.walk(argument)
    )


def _simpson(f, low: float, high: float, panels: int) -> float:
    step = (high - low) / panels
    inner = sum((4 if i % 2 else 2) * f(low + i * step) for i in range(1, panels))
    return (f(low) + inner + f(high)) * step / 3


def _integral(f, low: float, high: float) -> float:
    """The definite integral by Simpson's rule, or CalcError if it does not settle."""
    if low == high:
        return 0.0
    if low > high:
        return -_integral(f, high, low)
    if math.isinf(low) and math.isinf(high):
        return _integral(f, low, 0.0) + _integral(f, 0.0, high)
    if math.isinf(low):
        return _integral(lambda x: f(-x), -high, math.inf)
    if math.isinf(high):
        # x = low + u / (1 - u) brings the whole half line into 0..1.
        def mapped(u: float) -> float:
            return 0.0 if u >= 1 else f(low + u / (1 - u)) / (1 - u) ** 2

        return _integral(mapped, 0.0, 1.0)
    rough, fine = _simpson(f, low, high, _PANELS // 2), _simpson(f, low, high, _PANELS)
    if not math.isclose(rough, fine, rel_tol=1e-6, abs_tol=1e-9):
        raise CalcError("the integral does not settle")
    return fine


def _value(node: ast.expr, variables: Mapping[str, float]) -> float:
    match node:
        case ast.Constant(value=value):
            return float(value)
        case ast.Name(id=name):
            if name in variables:
                return variables[name]
            if name in CONSTANTS:
                return CONSTANTS[name]
            raise CalcError(f"unknown name {name!r}")
        case ast.BinOp(left=left, op=op, right=right):
            return _OPERATORS[type(op)](_value(left, variables), _value(right, variables))
        case ast.UnaryOp(op=op, operand=operand):
            value = _value(operand, variables)
            return -value if isinstance(op, ast.USub) else value
        case ast.Call(func=ast.Name(id=name), args=args) if name == INTEGRAL:
            body, low, high = args
            return _integral(
                lambda x: _value(body, {**variables, "x": x}),
                _value(low, variables),
                _value(high, variables),
            )
        case ast.Call(func=ast.Name(id=name), args=args):
            return float(_FUNCTIONS[name][0](*(_value(a, variables) for a in args)))
    raise CalcError("not an arithmetic expression")  # unreachable after _check


def name_of(name: str) -> str:
    """A variable name as it is looked up: "lambda" and "λ" are the same one."""
    return _GREEK.get(name.strip(), name.strip())


def evaluate(expression: str, variables: Mapping[str, float] | None = None) -> float:
    tree = parse(expression)
    try:
        result = _value(tree, {name_of(k): v for k, v in (variables or {}).items()})
    except (ArithmeticError, ValueError, TypeError, RecursionError) as error:
        raise CalcError(str(error)) from error
    if not math.isfinite(result):
        raise CalcError("the result is not finite")
    return result


def run_steps(steps: Sequence[Mapping[str, str]]) -> list[float]:
    """The value of every {"name", "expression"}; later steps may use earlier names."""
    known: dict[str, float] = {}
    values = []
    for step in steps:
        value = evaluate(step["expression"], known)
        if name := step.get("name"):
            known[name_of(name)] = value
        values.append(value)
    return values


def literals(expression: str) -> set[float]:
    """The numbers written in the expression."""
    return {
        float(node.value) for node in ast.walk(parse(expression)) if isinstance(node, ast.Constant)
    }


# --- showing -------------------------------------------------------------------------------

_SUPERSCRIPT = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")


def show(value: float) -> str:
    """A number as a Turkish textbook writes it: a decimal comma and about four figures."""
    if value == 0:
        return "0"
    size = abs(value)
    if size < 1e12 and abs(value - round(value)) < 1e-9:
        text = str(round(value))
    elif 1e-4 <= size < 1e6:
        places = 4 if size >= 0.01 else 3 - math.floor(math.log10(size))
        text = f"{value:.{places}f}".rstrip("0").rstrip(".")
    else:
        mantissa, exponent = f"{value:.3e}".split("e")
        text = f"{mantissa} × 10{str(int(exponent)).translate(_SUPERSCRIPT)}"
    return text.replace(".", ",").replace("-", "−")


def _element(tag: str, content, **attributes: str) -> list:
    return [tag, attributes, content]


def _row(*children: list) -> list:
    return _element("mrow", list(children))


def _op(sign: str) -> list:
    return _element("mo", sign)


def _fenced(node: list) -> list:
    return _row(_op("("), node, _op(")"))


def _binding(node: ast.expr) -> int:
    """How tightly the node holds together; a looser one inside a tighter one needs brackets."""
    match node:
        case ast.BinOp(op=ast.Add() | ast.Sub()):
            return 1
        case ast.UnaryOp():
            return 1
        case ast.BinOp(op=ast.Mult()):
            return 2
        case ast.BinOp(op=ast.Pow()):
            return 4
    return 5


def _draw(node: ast.expr, need: int = 0) -> list:
    drawn = _shape(node)
    return _fenced(drawn) if _binding(node) < need else drawn


class _Filled(ast.NodeTransformer):
    """Puts the value of an earlier step where an expression names it."""

    def __init__(self, values: Mapping[str, float]) -> None:
        self.values = values

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if node.id not in self.values:
            return node
        value = self.values[node.id]
        number = ast.Constant(abs(value))
        return ast.UnaryOp(ast.USub(), number) if value < 0 else number

    def visit_Call(self, node: ast.Call) -> ast.expr:
        # The function's name is not a value, and neither is the x an integral runs over.
        if node.func.id == INTEGRAL:
            inside = _Filled({k: v for k, v in self.values.items() if k != "x"})
            node.args = [inside.visit(node.args[0]), *(self.visit(a) for a in node.args[1:])]
        else:
            node.args = [self.visit(a) for a in node.args]
        return node


def _name(name: str) -> list:
    base, _, sub = name.partition("_")
    letter = _element("mi", base)
    return _element("msub", [letter, _element("mtext", sub)]) if sub else letter


def _shape(node: ast.expr) -> list:
    match node:
        case ast.Constant(value=value):
            return _element("mn", show(float(value)))
        case ast.Name(id=name):
            return _element("mi", "∞") if name == "inf" else _name(name)
        case ast.BinOp(left=left, op=ast.Div(), right=right):
            return _element("mfrac", [_row(_draw(left)), _row(_draw(right))])
        case ast.BinOp(left=left, op=ast.Pow(), right=right):
            # A power of a power, or of e to a power, needs brackets to be read correctly.
            base = _draw(left, 5)
            if isinstance(left, ast.BinOp) and isinstance(left.op, ast.Div):
                base = _fenced(base)  # or the exponent reads as part of the numerator
            return _element("msup", [base, _row(_draw(right))])
        case ast.BinOp(left=left, op=ast.Add(), right=right):
            return _row(_draw(left, 1), _op("+"), _draw(right, 1))
        case ast.BinOp(left=left, op=ast.Sub(), right=right):
            return _row(_draw(left, 1), _op("−"), _draw(right, 2))
        case ast.BinOp(left=left, op=ast.Mult(), right=right):
            return _row(_draw(left, 2), _op("⋅"), _draw(right, 2))
        case ast.UnaryOp(op=op, operand=operand):
            sign = "−" if isinstance(op, ast.USub) else "+"
            return _row(_op(sign), _draw(operand, 2))
        case ast.Call(func=ast.Name(id=name), args=args):
            return _call(name, args)
    raise CalcError("not an arithmetic expression")


def _call(name: str, args: list[ast.expr]) -> list:
    if name == "exp":
        return _element("msup", [_element("mi", "e"), _row(_draw(args[0]))])
    if name == "sqrt":
        return _element("msqrt", [_draw(args[0])])
    if name in ("comb", "C"):
        stacked = _element("mfrac", [_row(_draw(args[0])), _row(_draw(args[1]))], linethickness="0")
        return _row(_op("("), stacked, _op(")"))
    if name == "factorial":
        return _row(_draw(args[0], 5), _op("!"))
    if name == INTEGRAL:
        sign = _element("msubsup", [_op("∫"), _row(_draw(args[1])), _row(_draw(args[2]))])
        return _row(sign, _draw(args[0], 2), _element("mi", "d"), _element("mi", "x"))
    if name == "abs":
        return _row(_op("|"), _draw(args[0]), _op("|"))
    inner = [_draw(args[0])]
    for argument in args[1:]:
        inner += [_op(","), _draw(argument)]
    return _row(_element("mi", name), _op("("), *inner, _op(")"))


def to_tree(expression: str, values: Mapping[str, float] | None = None) -> list:
    """The expression as a MathML tree of [tag, attributes, children or text]. A name found in
    `values` is drawn as its number."""
    tree = parse(expression)
    if values:
        tree = _Filled({name_of(k): v for k, v in values.items()}).visit(tree)
    return _element("math", [_row(_draw(tree))], display="block")
