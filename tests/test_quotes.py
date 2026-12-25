import pytest

from sinavkampi.quotes import find_quote, locate, nearly_same, numbers, same_words
from sinavkampi.types import Page

SENTENCE = "Bir deneyin olası tüm sonuçlarının kümesine örnek uzay denir ve S ile gösterilir"
PAGE = (
    f"Örnek uzay\n\n{SENTENCE}. "
    "Düzgün bir zar için her sonucun olasılığı 1/6’dır; yani yaklaşık 0,1667 olur.\n\n"
    "İki olay “ayrık” ise kesişimleri boştur — ortak sonuçları yoktur. "
    "Ayrık olaylar genellikle bağımsız değildir. Sayfa boyutu büyüdükçe tablo küçülür."
)


def found(quote: str, page: str = PAGE) -> str | None:
    span = find_quote(page, quote)
    return None if span is None else page[span[0] : span[1]]


def test_exact_quote_gives_its_offsets():
    quote = "olası tüm sonuçlarının kümesine örnek uzay denir"
    start, end = find_quote(PAGE, quote)
    assert PAGE[start:end] == quote


@pytest.mark.parametrize(
    "quote",
    [
        "IKI OLAY AYRIK ISE KESISIMLERI BOSTUR",  # case and Turkish marks
        'İki olay "ayrık" ise\n  kesişimleri boştur',  # straight quote marks, line break
        "... İki olay 'ayrık' ise kesişimleri boştur ...",
        "“İki olay “ayrık” ise kesişimleri boştur.”",
        "• İki olay “ayrık” ise kesişimleri boştur - ",
    ],
)
def test_harmless_differences_still_count_as_exact(quote):
    assert found(quote) == "İki olay “ayrık” ise kesişimleri boştur"


def test_dash_and_apostrophe_variants_match():
    assert found("kesişimleri boştur - ortak sonuçları") == "kesişimleri boştur — ortak sonuçları"
    assert found("olasılığı 1/6'dır") == "olasılığı 1/6’dır"


def test_a_quote_may_cross_a_paragraph_gap():
    assert found("yaklaşık 0,1667 olur. İki olay") == "yaklaşık 0,1667 olur.\n\nİki olay"


def test_only_whole_words_match():
    assert found("eneyin olası tüm sonuçlarının") is None
    assert found("deneyin olası tüm sonuç") is None


def test_a_number_is_one_word():
    assert found("yaklaşık 0,16") is None
    assert found("1667 olur. İki olay") is None


def test_too_short_quotes_prove_nothing():
    assert found("örnek uzay") is None
    assert found("...") is None
    assert found("") is None
    assert found("sonuçlarının") == "sonuçlarının"  # 12 letters
    assert found("örnek uzay denir") == "örnek uzay denir"


def test_a_slightly_misspelt_quote_is_repaired_to_the_page_words():
    quote = "Bir deneyin olası tüm sonuçları kümesine örnek uzay denir ve S ile gösterilir"
    assert found(quote) == SENTENCE


def test_a_skipped_word_is_repaired():
    quote = "Bir deneyin olası sonuçlarının kümesine örnek uzay denir ve S ile gösterilir"
    assert found(quote) == SENTENCE


@pytest.mark.parametrize(
    "quote",
    [
        # a different number
        "Düzgün bir zar için her sonucun olasılığı 1/8’dır; yani yaklaşık 0,1667 olur",
        "Düzgün bir zar için her sonucun olasılığı 1/6’dır; yani yaklaşık 0,1677 olur",
        # negation added or lost
        "Ayrık olaylar genellikle bağımsız değildir hiç. Sayfa boyutu büyüdükçe tablo küçülür",
        "Ayrık olaylar genellikle bağımsız. Sayfa boyutu büyüdükçe tablo küçülür",
        "Ayrık olaylar genellikle bağımlı değildir. Sayfa boyutu büyüdükçe tablo küçülür",
        # an opposite, or an invented word, inside an otherwise true sentence
        "Ayrık olaylar genellikle bağımsız değildir. Sayfa boyutu büyüdükçe tablo büyür",
        "Bir deneyin olası tüm sonuçlarının kümesine daima örnek uzay denir ve S ile gösterilir",
        # two true halves joined
        "Bir deneyin olası tüm sonuçlarının kümesine örnek uzay denir. Ayrık olaylar bağımsız",
    ],
)
def test_changes_that_can_change_the_meaning_are_refused(quote):
    assert found(quote) is None


def test_negative_verb_forms_are_not_repaired_away():
    page = "Blok kullanılmazsa önbellekten atılır ve yerine yenisi konur, bu işlem sırayla sürer."
    assert (
        found("Blok kullanılırsa önbellekten atılır ve yerine yenisi konur, bu işlem", page) is None
    )


def test_operators_are_not_repaired_away():
    page = "Her olay için olasılık değeri en az sıfırdır ve toplam P(A) + P(B) - P(C) biçimindedir."
    quote = "Her olay için olasılık değeri en az sıfırdır ve toplam P(A) + P(B) + P(C) biçimindedir"
    assert found(quote, page) is None


def test_letters_and_digits_stay_together():
    assert found("koşul P(A1) olur A", "Bu koşul P(A1) olur A2 için geçerli.") is None


def pages() -> list[Page]:
    return [
        Page(1, "Bir isabet yaklaşık dört çevrim sürer. Ortak cümle burada.", "text"),
        Page(2, "Iska cezası ana belleğe gitme süresidir. Ortak cümle burada.", "text"),
        Page(3, "Kirli bit bloğun değiştiğini söyler.", "text"),
    ]


def test_locate_tries_pages_in_the_preferred_order():
    evidence = locate(pages(), "Ortak cümle burada", [2, 1])
    assert evidence.page == 2
    assert evidence.quote == "Ortak cümle burada"
    assert pages()[1].text[evidence.start : evidence.end] == evidence.quote


def test_locate_moves_on_to_the_next_preferred_page():
    assert locate(pages(), "Iska cezası ana belleğe gitme süresidir", [1, 2]).page == 2


def test_locate_does_not_look_at_other_pages():
    assert locate(pages(), "Kirli bit bloğun değiştiğini söyler", [1, 2, 9]) is None


def test_an_exact_match_beats_an_earlier_repaired_one():
    near = Page(1, "Kirli bit bloğun değiştiğinde söyler.", "text")
    assert locate([near, pages()[2]], "Kirli bit bloğun değiştiğini söyler", [1, 3]).page == 3


def test_numbers_compare_by_value():
    assert numbers("0,50 ve 0.5") == numbers("0,5 ve 0,5")
    assert numbers("1.000 adet") == numbers("1000 adet")
    assert numbers("A1 için %15'i") == numbers("15 ve 1")
    assert numbers("0.125") != numbers("125")
    assert numbers("1.234,5") == numbers("1234.5")
    assert numbers("sayı yok") == set()


def test_same_words_ignores_spelling_marks_but_not_operators():
    assert same_words("Zorunlu ıska.", "ZORUNLU ISKA")
    assert same_words("np(1 − p)", "np(1-p)")
    assert not same_words("n-1", "n+1")
    assert not same_words("n!", "n")


def test_nearly_same_needs_the_same_meaning():
    assert nearly_same("sanal sayfa", "Sanal sayfası")
    assert not nearly_same("kapasite artar, hız düşer", "kapasite düşer, hız artar")
    assert not nearly_same("bağımlı olaylar", "bağımsız olaylar")
    assert not nearly_same("4 çevrim", "14 çevrim")
    assert not nearly_same("possible", "impossible")


def test_a_power_mark_is_part_of_the_quote():
    page = "Elemanı n olan bir kümenin alt küme sayısı 2^n olur."
    assert found("alt küme sayısı 2^n olur", page) == "alt küme sayısı 2^n olur"
    assert found("bir kümenin alt küme sayısı 2n olur", page) is None
