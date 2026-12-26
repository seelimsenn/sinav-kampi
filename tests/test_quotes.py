import pytest

from sinavkampi.quotes import find_quote, locate, nearly_same, numbers, same_text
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
    assert evidence.quote == "Ortak cümle burada."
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


@pytest.mark.parametrize(
    ("text", "other"),
    [
        ("Zorunlu ıska.", "ZORUNLU ISKA"),
        ("np(1 − p)", "np(1-p)"),
        ("“Zorunlu ıska”", "zorunlu iska"),
    ],
)
def test_same_text_ignores_case_marks_and_the_outer_punctuation(text, other):
    assert same_text(text, other)


@pytest.mark.parametrize(
    ("text", "other"),
    [
        ("n-1", "n+1"),
        ("n!", "n"),
        ("altmış", "altı"),
        ("Blok yazılmamıştır.", "Blok yazılmıştır."),
        ("(a+b)*c", "a+(b*c)"),
        ("P(A')", "P(A)"),
        ("A'", "A"),
        ("[0,1]", "(0,1)"),
        ("-np", "np"),
        ("", "."),
    ],
)
def test_same_text_sees_every_inner_mark(text, other):
    assert not same_text(text, other)


def test_nearly_same_needs_the_same_meaning():
    assert nearly_same("sanal sayfa", "Sanal sayfası")
    assert not nearly_same("kapasite artar, hız düşer", "kapasite düşer, hız artar")
    assert not nearly_same("bağımlı olaylar", "bağımsız olaylar")
    assert not nearly_same("4 çevrim", "14 çevrim")
    assert not nearly_same("possible", "impossible")
    assert not nearly_same("altmış satır", "altı satır")
    assert not nearly_same("P(A')", "P(A)")
    assert not nearly_same("yazılmamıştır", "yazılmıştır")


def test_a_power_mark_is_part_of_the_quote():
    page = "Elemanı n olan bir kümenin alt küme sayısı 2^n olur."
    assert found("alt küme sayısı 2^n olur", page) == "alt küme sayısı 2^n olur"
    assert found("bir kümenin alt küme sayısı 2n olur", page) is None


@pytest.mark.parametrize(
    ("page", "quote", "sentence"),
    [
        # the word that turns the sentence around comes last
        (
            "Giriş cümlesi. Ayrık olaylar bağımsız değildir. Sonra gelen cümle.",
            "Ayrık olaylar bağımsız",
            "Ayrık olaylar bağımsız değildir.",
        ),
        ("Başlık\n\nİki olay ayrık olur\n\nBaşka", "olay ayrık olur", "İki olay ayrık olur"),
        # a stop inside a number or before a small letter does not end a sentence
        (
            "Önce. Oran 0.5 olur, vb. durumlar aynı kalır! Sonra.",
            "durumlar aynı kalır",
            "Oran 0.5 olur, vb. durumlar aynı kalır!",
        ),
        # a quote over two sentences brings both in full
        (
            "Bir küme boştur. İki küme ayrıktır… Üç küme kesişir? Dört.",
            "küme ayrıktır… Üç küme",
            "İki küme ayrıktır… Üç küme kesişir?",
        ),
        ("Tek cümle burada durur. ", "cümle burada durur.", "Tek cümle burada durur."),
        # a full stop after a small number or an abbreviation does not end the sentence
        (
            "Bu sonuç (3. Aksiyom) ile tutarlı değildir.",
            "Bu sonuç (3",
            "Bu sonuç (3. Aksiyom) ile tutarlı değildir.",
        ),
        (
            "Bu sonuç 3. Aksiyom ile tutarlı değildir.",
            "Bu sonuç 3",
            "Bu sonuç 3. Aksiyom ile tutarlı değildir.",
        ),
        (
            "Bu eşitlik bkz. P(A) formülünden farklıdır.",
            "Bu eşitlik bkz",
            "Bu eşitlik bkz. P(A) formülünden farklıdır.",
        ),
        (
            "Olasılık 0,75. Kalan kısım başkadır.",
            "Kalan kısım başkadır",
            "Kalan kısım başkadır.",
        ),
    ],
)
def test_locate_returns_whole_sentences(page, quote, sentence):
    evidence = locate([Page(1, page, "text")], quote, [1])
    assert evidence.quote == sentence == page[evidence.start : evidence.end]


@pytest.mark.parametrize(
    ("page_word", "quoted"),
    [
        ("yazılmadı", "yazıldı"),
        ("kullanılmayan", "kullanılan"),
        ("yazılmamıştır", "yazılmıştır"),
        ("bağımsız", "bağımlı"),
        ("altmış", "altı"),
    ],
)
def test_a_repair_never_swaps_a_word_for_its_opposite(page_word, quoted):
    line = "Bu örnekte önbellekten atılan blok ana belleğe geri {} biçimde kabul edilir sonra"
    assert found(line.format(quoted), line.format(page_word)) is None


@pytest.mark.parametrize("skipped", ["değil", "hiç", "yazılmadı", "olmayan"])
def test_a_repair_never_skips_a_negation(skipped):
    line = "Bu örnekte önbellekten atılan blok ana belleğe geri {}biçimde kabul edilir sonra"
    assert found(line.format(""), line.format("güzel ")) is not None  # other words may be skipped
    assert found(line.format(""), line.format(f"{skipped} ")) is None


@pytest.mark.parametrize(
    ("page", "quote"),
    [
        ("A olayının olasılığı P(A) = 0,3 olarak verilir.", "olasılığı P(A′) = 0,3 olarak verilir"),
        ("Burada A′ olayının olasılığı 0,7 olarak bulunur.", "A olayının olasılığı 0,7 olarak"),
        ("Burada (A ∪ B)′ olayının olasılığı bulunur.", "(A ∪ B) olayının olasılığı bulunur"),
    ],
)
def test_a_repair_never_adds_or_drops_a_complement_mark(page, quote):
    assert locate([Page(1, page, "text")], quote, [1]) is None


@pytest.mark.parametrize(
    ("page", "quote"),
    [
        ("Buna “başarı” denir ve p ile yazılır.", "Buna başarı denir ve p ile yazılır"),
        ("Burada, B’nin olasılığı ayrıca hesaplanır.", "Burada B'nin olasılığı ayrıca hesaplanır"),
        ("Burada ‘S’ örnek uzayı gösterir her zaman.", "Burada S örnek uzayı gösterir her zaman"),
    ],
)
def test_quote_marks_and_suffix_apostrophes_are_still_ignored(page, quote):
    assert locate([Page(1, page, "text")], quote, [1]) is not None
