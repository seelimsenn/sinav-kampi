import json

import pytest

from sinavkampi.mathtree import from_latex, inline


def test_a_fraction_in_an_exponent():
    tree = from_latex(r"$P(T>8)=e^{-\frac{8}{5}}$")
    assert tree[0] == "math"
    assert '"mfrac"' in json.dumps(tree)
    assert '"msup"' in json.dumps(tree)


@pytest.mark.parametrize(
    "latex",
    [
        r"\text{<img src=x onerror=1>}",
        r"\text{<a href='javascript:x'>y</a>}",
        r"\text{<mi onclick='x()'/>}",
        "",
        "x" * 500,
        r"\frac{1}{",
    ],
)
def test_hostile_or_broken_input_never_becomes_markup(latex):
    found = json.dumps(from_latex(latex))
    assert "onerror" not in found or "<" not in found
    assert "onclick" not in found
    assert "javascript" not in found
    assert '"a"' not in found


@pytest.mark.parametrize("latex", [r"\href{javascript:alert(1)}{x}", r"\style{color:red}{x}"])
def test_links_and_styles_are_dropped(latex):
    found = json.dumps(from_latex(latex))
    assert "href" not in found
    assert "color" not in found


def test_a_bare_command_in_a_sentence_is_shown_as_its_sign():
    parts = inline("Sonuç 0,2 \\cdot 0,7 olur ve $B_1$ \\dots sürer.")
    assert parts[0] == "Sonuç 0,2 · 0,7 olur ve " and parts[-1] == " … sürer."
    assert inline("Sadece \\cdot var.") == ["Sadece · var."]


def test_a_decimal_comma_stays_inside_its_number():
    assert "0,5" in json.dumps(from_latex("P(X > 0,5)"))
    assert "1,2" not in json.dumps(from_latex("f(1, 2)"))
