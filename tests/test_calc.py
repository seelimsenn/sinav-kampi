import math

import pytest

from sinavkampi.calc import CalcError, evaluate, literals, run_steps, show, to_tree


def test_evaluates_the_shape_of_a_binomial_tail():
    p = math.exp(-5 / 4)
    value = evaluate("1 - comb(6, 0) * (1-p)^6 - comb(6,1) * p * (1-p)^5", {"p": p})
    assert value == pytest.approx(0.5502073, abs=1e-6)


@pytest.mark.parametrize(
    ("expression", "value"),
    [
        ("e^(-2)", math.exp(-2)),
        ("exp(−3/40)", math.exp(-3 / 40)),
        ("2 × 3 · 4 ÷ 6", 4.0),
        ("factorial(4)", 24.0),
        ("sqrt(16) + ln(e)", 5.0),
        ("-λ * 2", -0.2),
        ("lambda*10", 1.0),
    ],
)
def test_accepts_the_notation_a_model_writes(expression, value):
    assert evaluate(expression, {"λ": 0.1}) == pytest.approx(value)


@pytest.mark.parametrize(
    "expression",
    [
        "__import__('os').system('true')",
        "open('x')",
        "(1).__class__",
        "[1, 2][0]",
        "x if x else 1",
        "unknown + 1",
        "exp(x=1)",
        "1 < 2",
        "True + 1",
        "1/0",
        "9^9^9",
        "10.0**400 * 10.0**400",
        "factorial(1000000)",
        "comb(10**9, 2)",
        "comb(5, 2.5)",
        "log(-1)",
        "(-8)^(1/3)",
        "0,5 + 1",
        "",
        "1+" * 400 + "1",
    ],
)
def test_refuses_everything_else(expression):
    with pytest.raises(CalcError):
        evaluate(expression)


def test_steps_pass_their_values_on():
    steps = [
        {"name": "lambda", "expression": "1/4"},
        {"name": "p", "expression": "exp(-lambda*5)"},
        {"name": "sonuc", "expression": "1 - (1-p)^6 - 6*p*(1-p)^5"},
    ]
    assert run_steps(steps) == pytest.approx([0.25, 0.2865048, 0.5502073], abs=1e-6)


def test_a_step_may_not_use_a_later_one():
    with pytest.raises(CalcError):
        run_steps([{"name": "a", "expression": "b + 1"}, {"name": "b", "expression": "2"}])


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (0.0, "0"),
        (100.0, "100"),
        (0.5502073, "0,5502"),
        (0.2, "0,2"),
        (-1.5, "−1,5"),
        (0.000123456, "0,0001235"),
        (4.1270232e-7, "4,127 × 10⁻⁷"),
        (12345678.5, "1,235 × 10⁷"),
    ],
)
def test_shows_numbers_the_turkish_way(value, text):
    assert show(value) == text


def test_literals_are_the_numbers_the_writer_typed():
    assert literals("1 - comb(5,0)*exp(-0.5*8)") == {1.0, 5.0, 0.0, 0.5, 8.0}


def tags(tree):
    yield tree[0]
    if isinstance(tree[2], list):
        for child in tree[2]:
            yield from tags(child)


def test_draws_what_it_computes():
    tree = to_tree("exp(-5/4) + comb(6,1)*p^2")
    assert tree[0] == "math"
    found = list(tags(tree))
    assert "mfrac" in found
    assert "msup" in found
    assert found.count("mfrac") == 2  # one fraction and one binomial


def test_greek_names_are_drawn_as_letters():
    assert "λ" in str(to_tree("lambda * t"))


def test_a_fraction_raised_to_a_power_keeps_its_brackets():
    _, _, (row,) = to_tree("(5/6)^3")
    power = row[2][0]
    assert power[0] == "msup"
    base = power[2][0]
    assert [child[2] for child in base[2] if child[0] == "mo"] == ["(", ")"]


@pytest.mark.parametrize(
    ("expression", "value"),
    [
        ("integral(4*x - 2*x^2, 0, 2)", 8 / 3),
        ("3/8 * integral(4*x - 2*x^2, 1, 2)", 0.5),
        ("integral(0.2 * e^(-0.2*x), 8, inf)", math.exp(-1.6)),
        ("integral(x * exp(-x), 0, ∞)", 1.0),
        ("integral(x, 2, 0)", -2.0),
    ],
)
def test_definite_integrals(expression, value):
    assert evaluate(expression) == pytest.approx(value, rel=1e-6)


@pytest.mark.parametrize(
    "expression",
    [
        "integral(1, 0, inf)",  # has no value
        "integral(1/x, 0, 1)",
        "integral(integral(x, 0, 1), 0, 1)",
        "integral(x, 0)",
    ],
)
def test_integrals_that_are_refused(expression):
    with pytest.raises(CalcError):
        evaluate(expression)


def test_the_variable_of_an_integral_is_not_filled_in():
    assert run_steps(
        [{"name": "x", "expression": "5"}, {"name": "a", "expression": "integral(x, 0, x)"}]
    ) == [5, pytest.approx(12.5)]
    drawn = str(to_tree("integral(c*x, 0, 2)", {"c": 7, "x": 9}))
    assert "'7'" in drawn and "'9'" not in drawn and "∫" in drawn
