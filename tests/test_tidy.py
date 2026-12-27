import pytest

from sinavkampi.tidy import opening, tidy, with_range


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("Bu yüzden, sürekli değişkende alan ölçülür.", "Sürekli değişkende alan ölçülür."),
        ("Bu nedenle integral alınır.", "İntegral alınır."),
        ("İşte bu yüzden alan ölçülür.", "Bu yüzden alan ölçülür."),
        ("Dolayısıyla ılık su kullanılır.", "Ilık su kullanılır."),
        ("Thus it is an area.", "It is an area."),
        ("So far nothing is summed.", "So far nothing is summed."),
        ("Bu yöntem alan ölçer.", "Bu yöntem alan ölçer."),
        ("Ayrıcalık tanınmaz.", "Ayrıcalık tanınmaz."),
    ],
)
def test_a_part_does_not_open_on_a_linking_word(text, shown):
    assert opening(text) == shown


@pytest.mark.parametrize(
    ("latex", "shown"),
    [
        (r"$P(a < X < b) = \int f(x) \, dx$", r"$P(a < X < b) = \int_{a}^{b} f(x) \, dx$"),
        (r"P(1 \le X \le 3) = \int f(x) dx", r"P(1 \le X \le 3) = \int_{1}^{3} f(x) dx"),
        (r"F(x) = P(X \leq x) = \int f(x) dx", r"F(x) = P(X \leq x) = \int_{-\infty}^{x} f(t) dt"),
        (r"P(X > 2) = \int f(x) dx", r"P(X > 2) = \int_{2}^{\infty} f(x) dx"),
        (r"P(a < X < b) = \int_a^b f(x) dx", r"P(a < X < b) = \int_a^b f(x) dx"),
        (r"\int f(x) dx = 1", r"\int f(x) dx = 1"),
        (r"E[X] = \int x f(x) dx", None),
    ],
)
def test_an_integral_takes_the_range_its_left_side_names(latex, shown):
    assert with_range(latex, {}) == shown


def formula(latex):
    return {"latex": latex, "tree": None, "meaning": "m", "symbols": []}


def test_a_saved_lesson_is_repaired_from_its_own_formulas():
    linked = {"text": "Bu yüzden alan ölçülür.", "text_parts": ["Bu yüzden alan ölçülür."]}
    later = {"text": "Bu yüzden ikinci cümle kalır."}
    one = {"why": [linked, later], "what": [], "how": []}
    lesson = {
        "sections": [
            one | {"formulas": [formula(r"$E[X] = \int x f(x) dx$")]},
            one | {"formulas": [formula(r"$E[X] = \int_0^4 x f(x) dx$")]},
        ]
    }
    made = tidy(lesson)
    first = made["sections"][0]
    assert first["why"][0]["text"] == first["why"][0]["text_parts"][0] == "Alan ölçülür."
    assert first["why"][1] == later
    assert first["formulas"][0]["latex"] == r"$E[X] = \int_0^4 x f(x) dx$"
    assert first["formulas"][0]["tree"]
    assert lesson["sections"][0]["why"][0] == linked  # the one given is left as it was
