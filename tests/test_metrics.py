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
from sinavkampi.ollama import ModelUnavailable
from sinavkampi.reading import read_pdf
from sinavkampi.server import PASSAGES
from sinavkampi.types import Chunk, Claim, Evidence, Hit, Page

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


# Answers


def answer_row(status: str, cited=(), expected=(), dropped=(), seconds=1.0, confirmed=True) -> dict:
    return {
        "status": status,
        "expected_pages": list(expected),
        "claims": [{"evidence": {"page": page}, "quote_confirmed": confirmed} for page in cited],
        "dropped": [{"reason": reason} for reason in dropped],
        "seconds": seconds,
    }


def test_answers_to_answerable_questions_on_a_hand_computed_case():
    rows = [
        answer_row("answered", cited=[3, 3, 5], expected=[3], seconds=2.0),
        answer_row("answered", cited=[8], expected=[7], dropped=["not_supported"], seconds=9.0),
        answer_row("not_in_document", expected=[1], seconds=1.0),
        answer_row("unverified", expected=[2], dropped=["quote_not_found"], seconds=4.0),
        answer_row("error", expected=[2], seconds=3.0),
    ]
    rows[1]["claims"][0]["quote_confirmed"] = False
    assert metrics.summarise_answers(rows) == {
        "questions": 5,
        "answered": Rate(2, 5),
        "not_in_document": Rate(1, 5),
        "unverified": Rate(1, 5),
        "error": Rate(1, 5),
        "answered_citing_expected_page": Rate(1, 2),
        "cited_pages_expected": Rate(1, 3),  # pages 3 and 5, then page 8
        "quotes_confirmed": Rate(3, 4),
        "claims_shown": 4,
        "claims_dropped": {"not_supported": 1, "quote_not_found": 1},
        "seconds_median": 3.0,
        "seconds_max": 9.0,
    }


def test_refusals_are_counted_apart_from_unverified_answers():
    rows = [
        {**answer_row("not_in_document"), "kind": "off_topic"},
        {**answer_row("unverified"), "kind": "off_topic"},
        {**answer_row("answered", cited=[1]), "kind": "near_topic"},
    ]
    summary = metrics.summarise_refusals(rows)
    assert summary["not_in_document"] == Rate(1, 3)
    assert summary["unverified"] == Rate(1, 3)
    assert summary["answered"] == Rate(1, 3)
    assert summary["by_kind"]["off_topic"]["answered"] == Rate(0, 2)
    assert summary["by_kind"]["near_topic"]["answered"] == Rate(1, 1)


# Exams


def test_exam_attempts_are_counted_by_reason():
    exams = [
        {
            "asked": 2,
            "seconds": 30.0,
            "questions": [{"kind": "choice", "quote_confirmed": True}],
            "rejected": [{"reason": "duplicate"}, {"reason": "bad_options"}],
        },
        {
            "asked": 2,
            "seconds": 10.0,
            "questions": [{"kind": "short", "quote_confirmed": True}] * 2,
            "rejected": [{"reason": "duplicate"}],
        },
    ]
    assert metrics.summarise_exams(exams) == {
        "exams": 2,
        "asked": 4,
        "made": Rate(3, 4),
        "accepted": Rate(3, 6),
        "by_kind": {"short": 2, "choice": 1},
        "rejected": {"duplicate": 2, "bad_options": 1},
        "quotes_confirmed": Rate(3, 3),
        "seconds_per_accepted": pytest.approx(40 / 3),
    }


def test_an_exam_without_any_accepted_question_has_no_time_per_question():
    exams = [{"asked": 1, "seconds": 5.0, "questions": [], "rejected": [{"reason": "duplicate"}]}]
    assert metrics.summarise_exams(exams)["seconds_per_accepted"] is None


# The commands, without a model


TEXT = "Kısa bir sayfa metni."
SHOWN = Claim("Kısa cevap.", Evidence(1, 0, len(TEXT), TEXT))


def test_an_answer_row_keeps_what_a_person_needs_to_judge_it(monkeypatch):
    hits = [Hit(Chunk(0, 1, 0, len(TEXT), TEXT), 1.0)]
    calls = []

    def fake_answer(question, given_hits, pages, llm):
        calls.append((question, given_hits, pages))
        yield {"type": "claim", "text": SHOWN.text, "evidence": SHOWN.evidence}
        yield {"type": "dropped", "text": "Uydurma.", "quote": "yok", "reason": "quote_not_found"}
        yield {"type": "done", "status": "answered"}

    monkeypatch.setattr(run, "answer", fake_answer)
    monkeypatch.setattr(run, "search_as_the_app", lambda *args: hits)
    pages = [Page(1, TEXT, "text")]
    bench = run.Bench(library=None, llm=None, doc_id="", pages=pages, raw={1: TEXT})
    row = run.ask(bench, {"id": "x", "question": "Ne?", "tag": "same_words", "pages": [1]})
    assert calls == [("Ne?", hits, pages)]
    assert row["status"] == "answered"
    assert row["passage_pages"] == [1]
    assert row["claims"] == [
        {"text": "Kısa cevap.", "evidence": evidence(1, 0, 21, TEXT), "quote_confirmed": True}
    ]
    assert row["dropped"] == [{"text": "Uydurma.", "quote": "yok", "reason": "quote_not_found"}]


def test_a_broken_reply_is_recorded_but_a_missing_model_stops_the_run(monkeypatch):
    def broken(reason):
        def fake_answer(*args):
            raise ModelUnavailable(reason)
            yield

        return fake_answer

    monkeypatch.setattr(run, "search_as_the_app", lambda *args: [])
    bench = run.Bench(library=None, llm=None, doc_id="", pages=[], raw={})
    question = {"id": "x", "question": "Ne?", "kind": "off_topic"}
    monkeypatch.setattr(run, "answer", broken("bad_output"))
    assert run.ask(bench, question)["status"] == "error"
    monkeypatch.setattr(run, "answer", broken("not_running"))
    with pytest.raises(ModelUnavailable):
        run.ask(bench, question)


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


def test_the_answers_figure_is_valid_svg_and_leaves_out_empty_parts():
    answered = metrics.summarise_answers(
        [answer_row("answered", cited=[1], expected=[1]), answer_row("answered", [2], [1])]
    )
    refused = metrics.summarise_refusals([{**answer_row("not_in_document"), "kind": "off_topic"}])
    text = text_of(figures.answers_figure(answered, refused))
    assert "2 questions the note answers" in text
    assert "1 question it does not answer" in text
    assert "nan" not in text.lower()
