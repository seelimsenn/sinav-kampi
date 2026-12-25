import pytest

from sinavkampi.chunking import chunk_pages
from sinavkampi.types import Page


def sentence(words=10, mark="x"):
    return "Kelime " + " ".join([mark] * (words - 2)) + " biter."


def paragraph(sentences, mark="x"):
    return " ".join(sentence(mark=mark) for _ in range(sentences))


def pages(*texts):
    return [Page(n, text, "text" if text else "empty") for n, text in enumerate(texts, start=1)]


def check_invariants(source, chunks):
    assert [c.id for c in chunks] == list(range(len(chunks)))
    for chunk in chunks:
        text = source[chunk.page - 1].text
        assert chunk.text == text[chunk.start : chunk.end] == chunk.text.strip()
        assert chunk.start == 0 or text[chunk.start - 1].isspace()
        assert chunk.end == len(text) or text[chunk.end].isspace()


def test_every_word_lands_in_exactly_one_chunk_in_order():
    source = pages("\n\n".join([paragraph(5), paragraph(30), paragraph(2)]), paragraph(9))
    chunks = chunk_pages(source)
    check_invariants(source, chunks)
    assert " ".join(c.text for c in chunks).split() == " ".join(p.text for p in source).split()
    assert {c.page for c in chunks} == {1, 2}


def test_chunks_stay_near_the_wanted_size_and_end_at_sentences():
    source = pages(paragraph(50))
    chunks = chunk_pages(source)
    assert all(60 <= len(c.text.split()) <= 140 for c in chunks)
    assert all(c.text.endswith("biter.") for c in chunks)


def test_a_paragraph_end_is_preferred():
    source = pages(f"{paragraph(8, 'bir')}\n\n{paragraph(8, 'iki')}")
    first, second = chunk_pages(source)
    assert "iki" not in first.text and "bir" not in second.text


def test_a_sentence_longer_than_a_chunk_is_cut_between_words():
    source = pages(" ".join(["uzun"] * 500))
    chunks = chunk_pages(source)
    check_invariants(source, chunks)
    assert all(len(c.text.split()) <= 140 for c in chunks)


def test_a_short_tail_joins_the_chunk_before_it():
    source = pages(f"{paragraph(13)}\n\n{sentence()}")
    assert len(chunk_pages(source)) == 1


def test_headings_stay_in_the_text_and_carry_over_pages():
    source = pages(
        f"1. Kümeler\n\n{paragraph(7)}\n\n2. Sayma Kuralları\n\n{paragraph(7)}",
        paragraph(3),
        "Bayes Teoremi",
    )
    chunks = chunk_pages(source)
    check_invariants(source, chunks)
    assert [c.heading for c in chunks] == [
        "1. Kümeler",
        "2. Sayma Kuralları",
        "2. Sayma Kuralları",
        "Bayes Teoremi",
    ]
    assert chunks[0].text.startswith("1. Kümeler") and chunks[1].text.startswith("2. Sayma")


def test_formulas_and_full_sentences_are_not_headings():
    source = pages("P(A) = 0,5\n\nBu kısa bir cümledir.\n\n" + paragraph(2))
    assert chunk_pages(source)[0].heading == ""


def test_pages_without_text_give_no_chunks():
    assert chunk_pages(pages("", "12")) == []


@pytest.mark.parametrize("labels", ["S A B", "0 1 2 3 x", "P(A) E H", "0,2 A B C ort"])
def test_figure_labels_are_not_headings(labels):
    source = pages(f"Kümeler\n\n{paragraph(8)}\n\n{labels}\n\n{paragraph(9)}")
    chunks = chunk_pages(source)
    assert len(chunks) > 1
    assert {c.heading for c in chunks} == {"Kümeler"}


def test_numbered_section_headings_count():
    assert chunk_pages(pages(f"13 Alıştırmalar\n\n{paragraph(2)}"))[0].heading == "13 Alıştırmalar"


def test_a_heading_of_several_short_words_counts():
    assert chunk_pages(pages(f"En az bir kez\n\n{paragraph(2)}"))[0].heading == "En az bir kez"
