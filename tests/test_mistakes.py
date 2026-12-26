import pytest

from sinavkampi.mistakes import (
    MISSING_TERM,
    NO_COEFFICIENT,
    OTHER_SIDE,
    RECIPROCAL,
    wrong_solutions,
)
from sinavkampi.solution import solve

SOLVED = solve(
    [
        {"say": "Oran.", "name": "lambda", "expression": "1/4"},
        {"say": "Bir vana.", "name": "p", "expression": "exp(-lambda*5)"},
        {"say": "En az iki.", "name": "s", "expression": "1 - (1-p)^6 - comb(6,1)*p*(1-p)^5"},
    ]
)


def test_each_wrong_solution_makes_one_mistake_and_ends_elsewhere():
    found = list(wrong_solutions(SOLVED))
    whys = {why for _, _, why in found}
    assert {OTHER_SIDE, MISSING_TERM, NO_COEFFICIENT} <= whys
    values = [steps[-1]["value"] for _, steps, _ in found]
    assert len({round(v, 3) for v in values}) == len(values)
    for at, steps, _ in found:
        changed = [i for i, s in enumerate(steps) if s["expression"] != SOLVED[i]["expression"]]
        assert changed == [at]
        assert 0 <= steps[-1]["value"] <= 1


def test_the_reciprocal_mistake():
    solved = solve(
        [
            {"say": "Oran.", "name": "lambda", "expression": "1/4"},
            {"say": "Aşma olasılığı.", "name": "p", "expression": "exp(-lambda*2)"},
        ]
    )
    at, steps, _ = next(f for f in wrong_solutions(solved) if f[2] == RECIPROCAL)
    assert at == 0
    assert steps[0]["value"] == pytest.approx(4)


def test_nothing_to_get_wrong_in_a_plain_sum():
    assert list(wrong_solutions(solve([{"say": "", "name": "", "expression": "2+3"}]))) == []
