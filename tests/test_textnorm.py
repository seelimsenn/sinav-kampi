import unicodedata

from sinavkampi.textnorm import fold, lower, search_terms


def test_turkish_dotted_and_dotless_i():
    assert lower("IŞIK İLE") == "ışık ile"


def test_folding_keeps_every_offset():
    text = "İSTANBUL'da ÇÖĞÜŞ ıIiİ ß"
    assert len(fold(text)) == len(text)


def test_typing_without_turkish_letters_gives_the_same_terms():
    assert search_terms("kosullu olasilik") == search_terms("Koşullu OLASILIK")


def test_suffixed_forms_share_a_term():
    assert search_terms("olasılıkların") == search_terms("olasılığı") == ["olasi"]


def test_stopwords_are_dropped_and_numbers_are_kept_whole():
    assert search_terms("bu olay için 1234567") == ["olay", "1234567"]


def test_letters_with_separate_marks_give_the_same_terms():
    text = "Koşullu OLASILIK, örneğin İki çözüm"
    assert search_terms(unicodedata.normalize("NFD", text)) == search_terms(text)
