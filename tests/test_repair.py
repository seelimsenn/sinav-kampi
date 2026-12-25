import pytest

from sinavkampi.repair import is_mojibake, repair


def run(text, mojibake=False):
    return repair(text, list(range(len(text))), mojibake=mojibake)


@pytest.mark.parametrize(
    ("broken", "fixed"),
    [
        ("s¸u", "şu"),
        ("¸su", "şu"),
        ("c¸ok", "çok"),
        ("a˘g", "ağ"),
        ("ag˘", "ağ"),
        ("g¨un", "gün"),
        ("gu¨n", "gün"),
        ("¨Ornek", "Örnek"),
        ("˙Iki", "İki"),
        ("I˙ki", "İki"),
        ("bı˙r", "bir"),
        ("s\u0327u", "şu"),
    ],
)
def test_loose_accents_are_joined_to_their_letter(broken, fixed):
    assert run(broken)[0] == fixed


def test_accent_that_fits_no_neighbour_is_left_alone():
    assert run("x ¨ y ˘a")[0] == "x ¨ y ˘a"


def test_index_map_follows_the_surviving_letter():
    text, index = run("a¸sk")
    assert text == "aşk"
    assert index == [0, 2, 3]


def test_mojibake_is_repaired_only_when_asked():
    assert run("þýð ÞÝÐ", mojibake=True)[0] == "şığ ŞİĞ"
    assert run("þýð")[0] == "þýð"


def test_mojibake_is_detected_in_broken_turkish():
    text = "Olasýlýk hesabý için þu kural kullanýlýr: baðýmsýz olaylarýn çarpýmý alýnýr."
    assert is_mojibake(text)


@pytest.mark.parametrize(
    "text",
    [
        "Þetta er íslenskur texti um líkindi og tölfræði. Það er ýmislegt að læra því miður.",
        "Olasılık hesabı için şu kural kullanılır.",
        "The Old English letter þ was called thorn.",
    ],
)
def test_other_text_is_not_called_mojibake(text):
    assert not is_mojibake(text)
