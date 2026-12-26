import pytest

from sinavkampi.solution import clean, compare, drawn, printed_results, solve, stray_numbers

NOTE = "P T > 8 = e^(−5/4) = 0,2865\n\nP X ≥ 2 = 1 − 0,7135 ... = 0,5421"
STEPS = [
    {"say": "Oran ortalamanın tersidir.", "name": "lambda", "expression": "λ = 1/4"},
    {"say": "Bir vananın 5 ayı aşması.", "name": "p", "expression": "exp(-lambda*5)"},
    {
        "say": "En az ikisi.",
        "name": "sonuc",
        "expression": "1 - (1-p)^6 - comb(6,1)*p*(1-p)^5",
    },
]


@pytest.mark.parametrize(
    ("written", "expected"),
    [
        ("p = exp(-5/4)", "exp(-5/4)"),
        ("$0,5*2$", "0.5*2"),
        ("comb(5,1)*0.5", "comb(5,1)*0.5"),
        ("1/5.", "1/5"),
    ],
)
def test_cleans_what_a_model_writes(written, expected):
    assert clean(written) == expected


def test_solves_the_steps_in_order():
    solved = solve(STEPS)
    assert [round(s["value"], 4) for s in solved] == [0.25, 0.2865, 0.5502]
    assert drawn(solved)[-1]["value"] == "0,5502"


@pytest.mark.parametrize(
    "steps", [[], None, [{"expression": "x+1"}], [{"expression": "1"}] * 9, ["1"]]
)
def test_a_step_that_cannot_be_computed_voids_the_solution(steps):
    assert solve(steps) is None


def test_reads_the_results_the_note_prints():
    assert [written for written, _ in printed_results(NOTE)] == ["0,2865", "0,5421"]


def test_says_when_the_note_disagrees():
    assert compare(solve(STEPS), NOTE) == {"status": "differs", "note": "0,5421"}


def test_says_when_the_note_agrees():
    assert compare(solve(STEPS[:2]), NOTE) == {"status": "matches", "note": "0,2865"}


def test_says_nothing_when_the_note_has_no_result():
    assert compare(solve(STEPS), "Bir vana 5 ay çalışıyor.")["status"] == "unchecked"


def test_finds_numbers_that_come_from_nowhere():
    assert stray_numbers(["exp(-5/4)", "1-7"], "5 ay, ortalama 4 ay") == {7}


def test_the_two_numbers_of_a_combination_are_not_one_decimal():
    assert stray_numbers(["comb(6,1) * 0.2865 * (1-0.2865)^5"], "6 vana, 5'i, 0,2865") == set()
    assert stray_numbers(["comb(7,1)"], "6 vana") == {7}
