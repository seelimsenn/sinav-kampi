import pytest

from sinavkampi.tidy import opening, symbol_worth_explaining, tidy, trusted, with_range
from sinavkampi.tutor import formulas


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
    linked = {"text": "Bu yüzden $x^2$ alanı ölçülür.", "text_parts": ["eski"]}
    later = {"text": "Bu yüzden ikinci cümle kalır."}
    section = {"why": [linked, later], "what": [], "how": []}
    lesson = {"sections": [section | {"formulas": [formula(r"$E[X] = \int x f(x) dx$")]}]}
    (made,) = tidy(lesson, "Turkish")["sections"]
    assert made["why"][0]["text"] == "$x^2$ alanı ölçülür."
    assert made["why"][0]["text_parts"][-1] == " alanı ölçülür."  # typeset again
    assert made["why"][1] == later
    (bounded,) = made["formulas"]
    assert r"\int_{-\infty}^{\infty}" in bounded["latex"] and bounded["tree"]
    assert bounded["meaning"].startswith("Ortalama. Yoğunluk aralığın dışında 0")
    english = tidy(lesson, "English")["sections"][0]["formulas"][0]["meaning"]
    assert "The density is 0 outside its range" in english
    assert lesson["sections"][0]["why"][0] == linked  # the one given is left as it was


@pytest.mark.parametrize(
    "text",
    [
        "Her x değerini, o değerin olma olasılığını gösteren $f(x)$ fonksiyonu ile çarparız.",
        "Yoğunluk değeri o noktanın olasılığını verir.",
        "$f(x)$ sayısı, X'in x olma olasılığıdır.",
        "Here f(x) gives the probability of x.",
        "Bu formüller sadece sürekli değişkenler için geçerlidir.",
        "Eğer değişken kesikli ise bu integral formüllerini kullanamayız.",
        "Bu yöntem yalnızca bağımsız olaylar için kullanılabilir.",
        "This formula is only valid for continuous variables.",
    ],
)
def test_what_the_model_gets_wrong_is_taken_out(text):
    assert trusted(text, True) == ""
    assert trusted(f"Alan 1 olur. {text}", True) == "Alan 1 olur."


@pytest.mark.parametrize(
    "text",
    [
        "Yoğunluğun kendisi bir olasılık değildir.",
        "$f(x)$ eğrisinin altındaki alan olasılıktır.",
        "Öğrenciler $f(x)$ değerini bir olasılık olduğunu sanır.",
        "$f(x)$ fonksiyonunu a ile b arasında toplayınca X'in o aralıkta olma olasılığını verir.",
        "Olasılık yoğunluk fonksiyonu negatif olamaz.",
        "Bu formülü kullanmak için olasılıklar gerekir.",
        "Varyans kesikli değişkenlerde de aynı formülle bulunur.",
        "Yalnızca toplam alanın 1 olmasına bakılır.",
        "Bu fonksiyon sadece x ≥ 0 (süre negatif olamaz) için geçerlidir.",
        "Formül yalnız [a, b] aralığındaki değerler için geçerlidir.",
        "This density is valid only for x >= 0.",
    ],
)
def test_what_is_right_stays(text):
    assert trusted(text, True) == text


def test_a_value_has_a_probability_where_there_is_no_density():
    text = "f(x) o değerin olma olasılığını verir."
    assert trusted(text, False) == text


def test_a_quoted_line_stays_and_a_part_left_empty_is_gone():
    wrong = {"text": "Bu formüller sadece sürekli değişkenler için geçerlidir.", "page": None}
    quoted = wrong | {"page": 4}
    empty = {
        "title": "Boş",
        "why": [wrong],
        "what": [],
        "how": [],
        "formulas": [],
        "solution": None,
    }
    full = empty | {"title": "Dolu", "what": [quoted]}
    lesson = {"sections": [empty, full], "mistake": wrong["text"]}
    made = tidy(lesson, "Turkish")
    assert [(s["title"], s["why"], s["what"]) for s in made["sections"]] == [("Dolu", [], [quoted])]
    assert made["mistake"] == ""


def test_a_value_letter_is_not_explained_as_an_expectation():
    symbols = [
        {"latex": "$x$", "meaning": "Beklenen süre", "meaning_parts": ["Beklenen süre"]},
        {"latex": r"$E[X]$", "meaning": "Beklenen değer"},
        {"latex": "t", "meaning": "geçen süre"},
    ]
    section = {"why": [], "what": [], "how": [], "formulas": [formula("P(X > x) = 1")]}
    section["formulas"][0]["symbols"] = symbols
    (made,) = tidy({"sections": [section]}, "Turkish")["sections"]
    value, expectation, time = made["formulas"][0]["symbols"]
    assert value == {"latex": "$x$", "meaning": "Değişkenin aldığı bir değer"}
    assert [expectation, time] == symbols[1:]


@pytest.mark.parametrize("latex", ["1", "$2$", "0,5", "+", "−", r"\cdot", "·", "/", "=", "(", ")"])
def test_a_number_or_a_sign_has_no_line_among_the_symbols(latex):
    assert not symbol_worth_explaining(latex)


@pytest.mark.parametrize(
    "latex", ["x", "$a$", r"\int", r"\sum", r"\Phi", r"\mu", r"\sigma", r"\lambda", "e^2", "f(x)"]
)
def test_letters_and_named_signs_keep_their_line(latex):
    assert symbol_worth_explaining(latex)


def test_a_saved_table_loses_its_numbers_and_both_kinds_of_formula_agree():
    symbols = [{"latex": "1", "meaning": "Bir"}, {"latex": "a", "meaning": "alt sınır"}]
    section = {"why": [], "what": [], "how": [], "formulas": [formula("f = 1")]}
    section["formulas"][0]["symbols"] = symbols
    (made,) = tidy({"sections": [section]}, "Turkish")["sections"]
    assert made["formulas"][0]["symbols"] == symbols[1:]
    written = [{"symbol": s["latex"], "meaning": s["meaning"]} for s in symbols]
    (drawn,) = formulas([{"latex": "f(x) = 1 / (b - a)", "symbols": written}])
    assert [s["latex"] for s in drawn["symbols"]] == ["a"]
