"""Where a number of a calculation comes from, found in the note's own lines."""

from decimal import Decimal

import pytest

from sinavkampi.origins import example_span, printed_before, with_origins
from sinavkampi.reading import Page
from sinavkampi.solution import drawn, solve

TREE = "Ağaçta sisli ve gecikmeli yol 0,2 · 0,7 = 0,14 olur."
BEFORE = "Sisli olma olasılığı 0,2 · 0,7 = 0,14 idi. Gecikme 0,2 · 0,7 +\n0,8 · 0,1 = 0,22.\n"
OWN = "Örnek 2. Sorulan oran 0,14 / 0,22 = 7/11 ≈ 0,636 olur."
NOTE = [Page(1, TREE, "text"), Page(2, BEFORE + OWN, "text")]
EXAMPLE = (2, len(BEFORE))


def found(text: str) -> dict[str, str]:
    known = printed_before([Page(1, text, "text")], (2, 0))
    return {origin.value: origin.operation for origin in known.values()}


def solved(*steps: tuple[str, str]) -> dict:
    """A solution as the app keeps it, from (name, expression) pairs."""
    made = solve([{"say": "", "name": n, "expression": e} for n, e in steps])
    return {"steps": drawn(made)}


def sources(solution: dict) -> list[list[tuple[str, str, int]]]:
    return [
        [(s["value"], s["operation"], s["page"]) for s in step.get("sources", [])]
        for step in solution["steps"]
    ]


def test_each_number_names_the_operation_and_the_first_page_that_has_it():
    shown = with_origins(solved(("", "0.14 / 0.22")), NOTE, EXAMPLE, OWN)
    assert sources(shown) == [[("0,14", "0,2 · 0,7", 1), ("0,22", "0,2 · 0,7 + 0,8 · 0,1", 2)]]
    first = shown["steps"][0]["sources"][0]
    assert NOTE[0].text[first["start"] : first["end"]] == "0,2 · 0,7 = 0,14"


def test_the_stored_solution_is_not_changed():
    solution = solved(("", "0.14 / 0.22"))
    with_origins(solution, NOTE, EXAMPLE)
    assert "sources" not in solution["steps"][0]


def test_only_what_stands_before_the_example_counts():
    assert sources(with_origins(solved(("", "0.14 / 0.22")), NOTE, (1, 0))) == [[]]


def test_a_number_the_step_before_worked_out_needs_no_source():
    shown = with_origins(solved(("a", "0.2 * 0.7"), ("", "a / 0.22")), NOTE, EXAMPLE)
    assert sources(shown) == [[], [("0,22", "0,2 · 0,7 + 0,8 · 0,1", 2)]]


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Oran (44 + 30 − 14) / 80 = 60/80 = 0,75 olur.", {"0,75": "(44 + 30 − 14) / 80"}),
        ("Seçim C(8, 2) / C(12, 3) ≈ 0,127 olur.", {"0,127": "C(8, 2) / C(12, 3)"}),
        ("So 112/220 = 28/55 ≈ 0.509.", {"0.509": "112/220"}),
        ("Sonuç 3/5 · 2/4 = 0,3.", {"0,3": "3/5 · 2/4"}),
    ],
)
def test_a_chain_is_traced_to_where_it_begins(text, expected):
    assert found(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Burada 0,2 · 0,7 = 0,15 yazılmış.",  # the note's arithmetic is wrong
        "Yaklaşık 7/11 = 0,636 olur.",  # rounded, but written as equal
        "Önce 0,2 · 0,7 = 0,14; sonra 0,28 / 2 = 0,14.",  # two ways to the same number
        "P(A) · 0,7 = 0,14",  # the expression began with something that is no number
        "x = %20 · 0,7 = 0,14",
        "Toplam 0,8 + 0,6 = 1,4 + 0,1",  # the number only opens a longer expression
        "Toplam 6 · 7 = 42 ve 1/2 · 4 = 2,0.",  # whole numbers are not traced
        "0,45 olasılıkla simit alır. Bu 0,15 + 0,30 = 0,45 eder.",  # also given as data
        "Sisli günler %14'tür. Ayrıca 0,2 · 0,7 = 0,14.",
    ],
)
def test_a_doubtful_source_is_left_out(text):
    assert found(text) == {}


def test_a_number_the_example_itself_gives_is_not_traced():
    pages = [Page(1, "Bir oran 1 − 0,75 = 0,25 çıkar.", "text")]
    assert printed_before(pages, (2, 0))[Decimal("0.25")].operation == "1 − 0,75"
    own = "Örnek. Öğrenci 0,25 olasılıkla bir çay alır."
    assert printed_before(pages, (2, 0), own) == {}


def test_an_example_is_found_by_the_result_it_computes():
    text = "Toplam 0,22.\nÖrnek 12 (vapur). Oran 0,14 / 0,22 = 0,636.\nÖrnek 13. 1 − 0,4 = 0,6."
    first, second = text.index("Örnek 12"), text.index("Örnek 13")
    assert example_span(text, "0,636") == (first, second)
    assert example_span(text, "0,6") == (second, len(text))
    assert example_span(text, "0,5") is None
    assert example_span(text, "") is None


def test_a_line_two_pages_back_is_too_far_to_be_meant():
    pages = [Page(1, "Oran 30/80 = 0,375 olur.", "text")]
    assert printed_before(pages, (2, 0))
    assert printed_before(pages, (3, 0)) == {}


@pytest.mark.parametrize(
    "own",
    [
        "Örnek 4. Bekleme (12 − 9) / 12 = 0,25 olur.",  # the example computes it itself
        "Örnek 5. Kapların %75'i dolu; kalanı için 1,5 puan: 0,25 · 1,5.",  # 1 − 0,75
        "Örnek 6. 3 kutudan 12'sini 0,25 ile çarpın.",  # 3 / 12
    ],
)
def test_a_number_the_example_can_make_itself_is_not_traced(own):
    pages = [Page(1, "Tramvay için 2 · 0,25 / 2 = 0,25 bulunur.", "text")]
    assert printed_before(pages, (2, 0))
    assert printed_before(pages, (2, 0), own) == {}


def test_numbers_written_after_it_may_come_from_it():
    pages = [Page(1, "Varyans 5,05 − 3,8025 = 1,2475 olur.", "text")]
    own = "Örnek 18. Varyans 225 · 1,2475 = 280,6875 olur; 280,6875 / 225 de odur."
    assert Decimal("1.2475") in printed_before(pages, (2, 0), own)
