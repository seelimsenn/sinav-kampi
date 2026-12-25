import numpy as np
import pytest

from sinavkampi.search import SearchIndex
from sinavkampi.types import Chunk


def chunk(number, text, heading=""):
    return Chunk(number, 1, 0, len(text), text, heading)


CHUNKS = [
    chunk(0, "Kümeler ve olaylar anlatılır."),
    chunk(1, "Koşullu olasılık, bir olay bilindiğinde hesaplanır."),
    chunk(2, "Varyans yayılımı ölçer.", heading="Beklenen Değer"),
    chunk(3, "Varyans yayılımı ölçer.", heading="Beklenen Değer"),
]
VECTORS = np.array([[1, 0], [1, 1], [0, 2], [0, 2]], dtype=np.float32)


@pytest.fixture
def index():
    return SearchIndex(CHUNKS, VECTORS)


def ids(hits):
    return [h.chunk.id for h in hits]


def test_keyword_ignores_turkish_marks_and_suffixes(index):
    hits = index.keyword("kosullu olasiligi", 5)
    assert ids(hits) == [1]
    assert hits[0].keyword_rank == 1 and hits[0].meaning_rank is None


def test_keyword_searches_the_heading_and_breaks_ties_by_id(index):
    assert ids(index.keyword("beklenen", 5)) == [2, 3]


def test_bm25_score_matches_a_hand_computation():
    index = SearchIndex([chunk(0, "zar zar para"), chunk(1, "para")], None)
    [hit] = index.keyword("zar", 5)
    idf = np.log(1 + (2 - 1 + 0.5) / 1.5)
    assert hit.score == pytest.approx(idf * 2 * 2.2 / (2 + 1.2 * (0.25 + 0.75 * 3 / 2)))


@pytest.mark.parametrize("query", ["zebra", "", "ve bir bu"])
def test_no_matching_term_gives_nothing(index, query):
    assert index.keyword(query, 5) == []


def test_meaning_ranks_by_cosine_not_length(index):
    hits = index.meaning(np.array([0, 5], dtype=np.float32), 3)
    assert ids(hits) == [2, 3, 1]
    assert hits[0].score == pytest.approx(1.0)
    assert [h.meaning_rank for h in hits] == [1, 2, 3]


def test_combined_fuses_the_full_rankings(index):
    hits = index.combined("olasılık", np.array([1, 0], dtype=np.float32), 2)
    assert ids(hits) == [1, 0]
    assert hits[0].score == pytest.approx(1 / 61 + 1 / 62)
    assert (hits[0].keyword_rank, hits[0].meaning_rank) == (1, 2)
    assert (hits[1].keyword_rank, hits[1].meaning_rank) == (None, 1)


def test_without_vectors_meaning_is_empty_and_combined_is_keyword_order():
    index = SearchIndex(CHUNKS, None)
    query = np.array([1, 0], dtype=np.float32)
    assert index.meaning(query, 5) == []
    assert ids(index.combined("varyans", query, 5)) == [2, 3]


def test_search_dispatches_by_mode(index):
    query = np.array([1, 0], dtype=np.float32)
    assert index.search("varyans", "keyword", 5) == index.keyword("varyans", 5)
    assert index.search("varyans", "meaning", 2, query) == index.meaning(query, 2)
    assert index.search("varyans", "combined", 2, query) == index.combined("varyans", query, 2)
    assert index.search("varyans", "meaning", 2) == []


def test_empty_index_and_wrong_vector_count():
    assert SearchIndex([], None).keyword("zar", 3) == []
    with pytest.raises(ValueError):
        SearchIndex(CHUNKS, VECTORS[:2])


@pytest.mark.parametrize("query", ["2^n", "2 üzeri n"])
def test_a_power_is_found_however_it_is_asked(query):
    index = SearchIndex([chunk(0, "Örnek uzayın 2^n olayı vardır."), chunk(1, "Kümeler.")], None)
    assert ids(index.keyword(query, 5)) == [0]


def test_a_short_word_finds_its_suffixed_forms_and_the_other_way_round():
    texts = ["Boş küme verilir.", "Olayların kesişimi.", "Bir olay.", "Olan oldu, ola ki."]
    index = SearchIndex([chunk(n, text) for n, text in enumerate(texts)], None)
    assert ids(index.keyword("kümeler", 5)) == [0]
    assert sorted(ids(index.keyword("olay", 5))) == [1, 2]
    assert sorted(ids(index.keyword("olaylar", 5))) == [1, 2]


def test_the_plural_of_a_short_word_finds_its_other_forms():
    texts = ["Boş kümesi verilir.", "Bu olayın sonucu.", "Kümülatif toplam."]
    index = SearchIndex([chunk(n, text) for n, text in enumerate(texts)], None)
    assert ids(index.keyword("kümeler", 5)) == [0]
    assert ids(index.keyword("olaylarda", 5)) == [1]


def test_three_letters_and_numbers_only_match_whole():
    index = SearchIndex([chunk(0, "Zarf 12345"), chunk(1, "Kart 1234")], None)
    assert index.keyword("zar", 5) == []
    assert ids(index.keyword("1234", 5)) == [1]
