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
        (r"F(x) = \int f(t) dt", r"F(x) = \int_{-\infty}^{x} f(t) dt"),
        (r"P(X > 2) = \int f(x) dx", r"P(X > 2) = \int_{2}^{\infty} f(x) dx"),
        (r"$E[X] = \int x f(x) dx$", r"$E[X] = \int_{-\infty}^{\infty} x f(x) dx$"),
        (r"E[X^2] = \int x^2 f(x) dx", r"E[X^2] = \int_{-\infty}^{\infty} x^2 f(x) dx"),
        (
            r"\text{Var}(X) = \int (x - \mu)^2 f(x) dx",
            r"\text{Var}(X) = \int_{-\infty}^{\infty} (x - \mu)^2 f(x) dx",
        ),
        (r"\int f(x) dx = 1", r"\int_{-\infty}^{\infty} f(x) dx = 1"),
        (r"P(a < X < b) = \int_a^b f(x) dx", r"P(a < X < b) = \int_a^b f(x) dx"),
        (r"E[X] = \sum x P(X = x)", r"E[X] = \sum x P(X = x)"),
        (r"G(x) = \int g(x) dx", r"G(x) = \int g(x) dx"),
    ],
)
def test_an_integral_takes_the_range_its_formula_names(latex, shown):
    assert with_range(latex) == shown


def formula(latex):
    return {"latex": latex, "tree": None, "meaning": "Ortalama.", "symbols": []}


def test_a_saved_lesson_is_repaired_and_says_why_the_limits_are_there():
    linked = {"text": "Bu yüzden alan ölçülür.", "text_parts": ["Bu yüzden alan ölçülür."]}
    later = {"text": "Bu yüzden ikinci cümle kalır."}
    section = {"why": [linked, later], "what": [], "how": []}
    lesson = {"sections": [section | {"formulas": [formula(r"$E[X] = \int x f(x) dx$")]}]}
    (made,) = tidy(lesson, "Turkish")["sections"]
    assert made["why"][0]["text"] == made["why"][0]["text_parts"][0] == "Alan ölçülür."
    assert made["why"][1] == later
    (bounded,) = made["formulas"]
    assert r"\int_{-\infty}^{\infty}" in bounded["latex"] and bounded["tree"]
    assert bounded["meaning"].startswith("Ortalama. Yoğunluk aralığın dışında 0")
    english = tidy(lesson, "English")["sections"][0]["formulas"][0]["meaning"]
    assert "The density is 0 outside its range" in english
    assert lesson["sections"][0]["why"][0] == linked  # the one given is left as it was
