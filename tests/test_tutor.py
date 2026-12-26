import json

import pytest
from fakes import CutOff, FakeModel, sample_pages

from sinavkampi.ollama import ModelUnavailable
from sinavkampi.outline import Segment, Topic
from sinavkampi.tutor import _WORKED_EXAMPLE, Material, lesson, reply
from sinavkampi.types import Page

PAGES = sample_pages()
QUOTE = "İşlemci bir veriyi önce önbellekte arar."
YES = {"problem": "", "supported": True}
NO = {"problem": "hızlı", "supported": False}


def material(kind="concept", pages=(1,)):
    segments = tuple(Segment(n, 0, len(PAGES[n - 1].text)) for n in pages)
    return Material([Topic(0, "Önbellek", kind, segments)], PAGES, {}, "Turkish")


def body(**changes):
    found = {
        "sentences": [
            {"text": "İşlemci veriyi önce önbellekte arar.", "quote": QUOTE},
            {
                "text": "Bunu masanın üstüne sık kullandığın kitabı koymaya benzetebilirsin.",
                "quote": "",
            },
        ],
        "formulas": [],
        "steps": [],
        "mistake": "Isabet ile ıskayı karıştırmak.",
        "question": "Veri önbellekte yoksa buna ne denir?",
        "expression": "",
        "answer": "Iska",
    }
    return found | changes


def test_note_sentences_keep_their_page_and_others_are_added_explanation():
    made = lesson(material(), FakeModel(body(), YES))
    assert [(s["page"], s["text"][:6]) for s in made["sentences"]] == [
        (1, "İşlemc"),
        (None, "Bunu m"),
    ]
    assert made["check"]["answer"] == "Iska"
    assert made["solution"] is None


def test_a_sentence_the_quote_does_not_back_loses_its_page():
    made = lesson(material(), FakeModel(body(), NO))
    assert [s["page"] for s in made["sentences"]] == [None, None]
    assert made["sentences"][0]["quote"] == ""


def test_a_quote_that_is_not_on_the_page_is_not_a_source():
    wrong = body(
        sentences=[
            {"text": "Önbellek çok hızlıdır ve pahalıdır.", "quote": "Uydurma cümle burada."}
        ]
    )
    made = lesson(material(), FakeModel(wrong))
    assert made["sentences"][0]["page"] is None


def test_a_number_from_nowhere_removes_the_sentence():
    wrong = body(
        sentences=[
            {"text": "Ortalama süre 37 çevrimdir.", "quote": ""},
            {"text": "Blok boyutu 64 bayttır.", "quote": ""},
        ]
    )
    made = lesson(material(), FakeModel(wrong))
    assert [s["text"] for s in made["sentences"]] == ["Blok boyutu 64 bayttır."]


def test_the_same_thing_is_not_said_twice():
    twice = body(
        sentences=[
            {"text": "Veri önbellekte aranır ve bulunursa isabet olur.", "quote": ""},
            {"text": "Veri önbellekte aranır, bulunursa isabet olur.", "quote": ""},
        ]
    )
    assert len(lesson(material(), FakeModel(twice))["sentences"]) == 1


STEPS = [
    {"say": "Iskaların payı.", "name": "p", "expression": "5/100"},
    {"say": "Ortalama süre.", "name": "t", "expression": "4 + p*200"},
]


def test_a_result_the_note_prints_needs_no_second_solution():
    text = "Örnek 1\n\nIska oranı %5, ceza 200, isabet 4 çevrimdir.\n\nt = 4 + 0,05 · 200 = 14,0"
    pages = [Page(1, text, "text")]
    topic = Topic(0, "Örnek 1", "example", (Segment(1, 0, len(text)),))
    model = FakeModel(
        body(steps=STEPS, sentences=[{"text": "Ortalama süre aranıyor.", "quote": ""}])
    )
    worked = lesson(Material([topic], pages, {}, "Turkish"), model)["solution"]
    assert [s["value"] for s in worked["steps"]] == ["0,05", "14"]
    assert (worked["status"], worked["note"], worked["agreed"]) == ("matches", "14,0", True)
    assert len(model.prompts) == 1


def test_two_solutions_that_agree_confirm_a_result_the_note_does_not_print():
    model = FakeModel(body(steps=STEPS), {"steps": STEPS}, YES)
    worked = lesson(material("example"), model)["solution"]
    assert (worked["status"], worked["agreed"]) == ("unchecked", True)


def test_a_result_no_two_solutions_share_is_marked():
    others = [{"steps": [{"say": "", "name": "", "expression": e}]} for e in ("200*5/100", "4*5")]
    model = FakeModel(body(steps=STEPS), *others, YES)
    assert lesson(material("example"), model)["solution"]["agreed"] is False


def test_a_lesson_with_nothing_usable_is_an_error():
    with pytest.raises(ModelUnavailable):
        lesson(material(), FakeModel(body(sentences=[])))


def chat(found=True, **changes):
    return {"found": found, "sentences": body()["sentences"], "formulas": [], "steps": []} | changes


def test_sentences_arrive_before_their_sources_are_checked():
    events = list(reply("önbellek nedir", material(), FakeModel(chat(), YES)))
    assert [e["type"] for e in events] == ["sentence", "sentence", "source", "done"]
    assert (events[2]["i"], events[2]["page"]) == (0, 1)
    assert events[-1]["status"] == "answered"


def test_a_follow_up_sees_the_last_answer():
    model = FakeModel(chat(), YES)
    list(reply("daha ayrıntılı", material(), model, previous=("önbellek nedir", "Bir bellektir.")))
    assert "Bir bellektir." in model.prompts[0][1]


def test_not_in_the_note_only_when_nothing_points_at_the_topic():
    model = FakeModel(chat(found=False, sentences=[]))
    events = list(reply("Fransa'nın başkenti", material(), model, named=False))
    assert events == [{"type": "done", "status": "not_in_document"}]


@pytest.mark.parametrize(
    ("text", "found"), [("Örnek 3 (simit). Bir fırın", True), ("örneğin 3 kez", False)]
)
def test_a_topic_with_a_worked_example_is_one_with_a_numbered_example(text, found):
    assert bool(_WORKED_EXAMPLE.search(text)) is found


def test_a_sentence_the_note_contradicts_is_not_shown():
    wrong = {"text": "İşlemci bir veriyi önce ana bellekte arar.", "quote": QUOTE}
    right = {"text": "Veri aramasına önbellekten başlanır.", "quote": QUOTE}
    lesson_reply = {"sentences": [wrong, right], "formulas": [], "steps": []}
    no = {"problem": "ana bellek", "contradicts": True, "supported": False}
    made = lesson(material(), FakeModel(lesson_reply, no, YES))
    assert [s["text"] for s in made["sentences"]] == [right["text"]]
    events = list(
        reply("Nerede aranır?", material(), FakeModel({"found": True, **lesson_reply}, no, YES))
    )
    assert [e["i"] for e in events if e["type"] == "drop"] == [0]
    assert [e["i"] for e in events if e["type"] == "source"] == [1]


def test_sentences_written_before_the_length_limit_are_kept():
    right = {"text": "Veri aramasına önbellekten başlanır.", "quote": QUOTE}
    half = '{"found": true, "sentences": [' + json.dumps(right) + ', {"text": "Ya'
    events = list(reply("Nerede aranır?", material(), FakeModel(CutOff(half), YES)))
    assert [e["type"] for e in events] == ["sentence", "source", "done"]
    assert events[-1]["status"] == "answered"
    made = lesson(material(), FakeModel(CutOff(half), YES))
    assert [s["text"] for s in made["sentences"]] == [right["text"]]
    assert (made["solution"], made["formulas"], made["check"]) == (None, [], None)
    with pytest.raises(ModelUnavailable):
        list(reply("Nerede?", material(), FakeModel(CutOff('{"found": true, "sent'))))
