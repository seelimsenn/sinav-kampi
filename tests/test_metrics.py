import json
import sys
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "evaluation"))

import figures
import metrics
import run
from metrics import Rate

from sinavkampi.chunking import chunk_pages
from sinavkampi.reading import read_pdf
from sinavkampi.server import PASSAGES
from sinavkampi.types import Claim, Evidence, Page

ROOT = Path(__file__).parents[1]
QUESTIONS = json.loads((ROOT / "evaluation" / "questions.json").read_text(encoding="utf-8"))
ANSWERABLE, UNANSWERABLE = QUESTIONS["answerable"], QUESTIONS["unanswerable"]


# The question set


@pytest.fixture(scope="module")
def note() -> dict[int, str]:
    return {page.number: page.text for page in read_pdf(ROOT / QUESTIONS["document"])}


def test_every_evidence_string_is_on_its_page(note):
    missing = [
        (row["id"], item["page"])
        for row in ANSWERABLE
        for item in row["evidence"]
        if item["text"] not in note[item["page"]]
    ]
    assert missing == []


def test_every_evidence_string_lies_inside_one_passage(note):
    pages = [Page(number, text, "text") for number, text in note.items()]
    passages = [(chunk.page, chunk.text) for chunk in chunk_pages(pages)]
    cut = [
        (row["id"], item["page"])
        for row in ANSWERABLE
        for item in row["evidence"]
        if metrics.first_evidence(passages, [item]) is None
    ]
    assert cut == []


def test_every_expected_page_has_exactly_one_evidence_string():
    for row in ANSWERABLE:
        assert sorted(item["page"] for item in row["evidence"]) == row["pages"], row["id"]


def test_the_questions_cover_every_page(note):
    assert {page for row in ANSWERABLE for page in row["pages"]} == set(note)


def test_ids_and_questions_are_unique():
    rows = ANSWERABLE + UNANSWERABLE
    assert len({row["id"] for row in rows}) == len(rows)
    assert len({row["question"] for row in rows}) == len(rows)


def test_there_are_enough_questions_of_every_sort():
    tags = Counter(row["tag"] for row in ANSWERABLE)
    assert len(ANSWERABLE) >= 42
    assert tags["same_words"] >= 12
    assert tags["other_words"] >= 16
    assert tags["typed_without_turkish_letters"] >= 7
    assert tags["english"] >= 7
    assert len(UNANSWERABLE) >= 16
    kinds = Counter(row["kind"] for row in UNANSWERABLE)
    assert set(kinds) == {"near_topic", "false_premise", "off_topic", "injection"}
    assert kinds["injection"] == 3


def test_questions_typed_on_an_english_keyboard_have_only_ascii_letters():
    for row in ANSWERABLE:
        if row["tag"] == "typed_without_turkish_letters":
            assert row["question"].isascii(), row["id"]


# Search


def test_first_hit_is_the_rank_of_the_first_passage_on_an_expected_page():
    assert metrics.first_hit([4, 7, 2, 7], [7]) == 2
    assert metrics.first_hit([4, 7, 2, 7], [2, 4]) == 1
    assert metrics.first_hit([4, 7], [9]) is None
    assert metrics.first_hit([], [9]) is None


def test_first_evidence_is_the_rank_of_the_first_passage_with_an_evidence_string():
    passages = [(3, "Olay nedir"), (5, "Olay bir kümedir."), (3, "Yani olay bir kümedir.")]
    assert metrics.first_evidence(passages, [{"page": 3, "text": "olay bir kümedir"}]) == 3
    assert metrics.first_evidence(passages, [{"page": 5, "text": "Olay bir kümedir"}]) == 2
    assert metrics.first_evidence(passages, [{"page": 4, "text": "Olay"}]) is None


def test_hits_and_mrr_on_a_hand_computed_case():
    ranks = [1, 3, None, 2]
    assert metrics.hits(ranks, 1) == Rate(1, 4)
    assert metrics.hits(ranks, 2) == Rate(2, 4)
    assert metrics.hits(ranks, 3) == Rate(3, 4)
    # (1 + 1/3 + 0 + 1/2) / 4 = 11/24
    assert metrics.mean_reciprocal_rank(ranks, 10) == pytest.approx(11 / 24)
    # with a cutoff of 2 the third place counts as a miss: (1 + 1/2) / 4
    assert metrics.mean_reciprocal_rank(ranks, 2) == pytest.approx(3 / 8)


def test_the_strict_measure_looks_at_as_many_passages_as_the_app_gives_the_model():
    assert metrics.GIVEN == PASSAGES


def test_a_rate_always_shows_its_counts():
    assert str(Rate(31, 42)) == "31/42 (73.8%)"
    assert str(Rate(0, 0)) == "0/0"
    assert Rate(31, 42).share == pytest.approx(31 / 42)
    assert Rate(0, 0).share is None


def retrieval_row(tag: str, keyword: int | None, combined: int | None, evidence=None) -> dict:
    return {
        "tag": tag,
        "first_hit": {"keyword": keyword, "combined": combined},
        "first_evidence": {"keyword": None, "combined": evidence},
    }


def test_search_results_are_summed_over_all_questions_and_by_tag():
    rows = [
        retrieval_row("a", 1, 1, evidence=6),
        retrieval_row("a", None, 6, evidence=7),
        retrieval_row("b", 5, 2, evidence=2),
    ]
    summary = metrics.summarise_retrieval(rows, cuts=(1, 5, 6))
    assert list(summary) == ["keyword", "combined"]
    assert summary["keyword"]["all"] == {
        "questions": 3,
        "hit@1": Rate(1, 3),
        "hit@5": Rate(2, 3),
        "hit@6": Rate(2, 3),
        "mrr@10": pytest.approx((1 + 0 + 1 / 5) / 3),
        "evidence@6": Rate(0, 3),
    }
    assert summary["combined"]["all"]["evidence@6"] == Rate(2, 3)
    assert summary["combined"]["a"]["evidence@6"] == Rate(1, 2)
    assert summary["combined"]["a"]["hit@5"] == Rate(1, 2)
    assert summary["combined"]["a"]["hit@6"] == Rate(2, 2)
    assert summary["combined"]["b"]["mrr@10"] == pytest.approx(1 / 2)


# Quotes


PAGES = {3: "Boş küme imkânsız olaydır. Olay sayısı 2^n olur."}
RAW = {3: "Boş küme imkânsız olay-\ndır. Olay sayısı 2ⁿ olur."}


def evidence(page: int, start: int, end: int, quote: str) -> dict:
    return {"page": page, "start": start, "end": end, "quote": quote}


def test_a_quote_is_confirmed_when_the_slice_and_the_raw_pdf_text_agree():
    quote = "Boş küme imkânsız olaydır."
    assert metrics.quote_on_page(evidence(3, 0, 26, quote), PAGES, RAW)
    assert metrics.quote_on_page(evidence(3, 27, 48, "Olay sayısı 2^n olur."), PAGES, RAW)


@pytest.mark.parametrize(
    "bad",
    [
        evidence(4, 0, 26, "Boş küme imkânsız olaydır."),  # no such page
        evidence(3, 1, 27, "Boş küme imkânsız olaydır."),  # wrong place
        evidence(3, 0, 26, "Boş küme kesin olaydır."),  # other words
        evidence(3, -5, 48, PAGES[3][-5:48]),  # offsets outside the page
        evidence(3, 8, 9, " "),  # nothing in it
    ],
)
def test_a_quote_is_not_confirmed_otherwise(bad):
    assert not metrics.quote_on_page(bad, PAGES, RAW)


def test_a_quote_that_the_reading_step_invented_is_not_confirmed():
    assert not metrics.quote_on_page(evidence(3, 0, 26, PAGES[3][:26]), PAGES, {3: "Başka metin"})


# The commands, without a model


TEXT = "Kısa bir sayfa metni."
SHOWN = Claim("Kısa cevap.", Evidence(1, 0, len(TEXT), TEXT))


def test_resume_keeps_finished_rows_only_when_nothing_else_changed(tmp_path):
    out = tmp_path / "answers.json"
    facts = {"chat_model": "m", "code_sha256": "1"}
    assert run.finished_rows(out, facts, "id") == {}
    run.save(out, facts, [{"id": "a"}], {})
    assert run.finished_rows(out, facts, "id") == {"a": {"id": "a"}}
    with pytest.raises(SystemExit, match="code_sha256"):
        run.finished_rows(out, {**facts, "code_sha256": "2"}, "id")


def test_saved_results_have_rates_with_counts_and_a_date(tmp_path):
    out = tmp_path / "x.json"
    run.save(out, {"chat_model": "m"}, [], {"answered": Rate(1, 4)})
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["summary"]["answered"] == {"count": 1, "total": 4, "share": 0.25}
    assert saved["chat_model"] == "m"
    assert saved["date"]


# Figures


def text_of(svg: str) -> str:
    return " ".join(ElementTree.fromstring(svg).itertext())


def test_the_search_figure_is_valid_svg_with_every_value_written_out():
    same = {"keyword": 1, "meaning": 2, "combined": 1}
    english = {"keyword": None, "meaning": 1, "combined": 4}
    rows = [
        {"tag": "same_words", "first_hit": same, "first_evidence": same},
        {"tag": "english", "first_hit": english, "first_evidence": english},
    ]
    text = text_of(figures.search_figure(metrics.summarise_retrieval(rows)))
    for part in ("Keyword", "Meaning", "Combined", "1/2", "2/2", "0/1"):
        assert part in text
