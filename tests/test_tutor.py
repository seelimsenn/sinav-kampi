import json

import pytest
from fakes import CutOff, FakeModel, sample_pages

from sinavkampi import tutor
from sinavkampi.ollama import ModelUnavailable
from sinavkampi.outline import Segment, Topic
from sinavkampi.solution import solve
from sinavkampi.textnorm import fold
from sinavkampi.tutor import (
    _WORKED_EXAMPLE,
    Material,
    formulas,
    lesson,
    reply,
    reword,
    with_results,
)
from sinavkampi.types import Page

PAGES = sample_pages()
QUOTE = "İşlemci bir veriyi önce önbellekte arar."


def checks(*verdicts):
    """The model's verdicts on the quoted sentences, in the order they are asked."""
    found = {
        "yes": {"problem": "", "contradicts": False, "supported": True},
        "no": {"problem": "hızlı", "contradicts": False, "supported": False},
        "against": {"problem": "ana bellek", "contradicts": True, "supported": False},
    }
    return {"checks": [{"n": n, **found[v]} for n, v in enumerate(verdicts, start=1)]}


YES = checks("yes")
NO = checks("no")
PLAN = {"ideas": [{"title": "Önbellek"}], "mistake": "Isabet ile ıskayı karıştırmak."}


def material(kind="concept", pages=(1,)):
    segments = tuple(Segment(n, 0, len(PAGES[n - 1].text)) for n in pages)
    return Material([Topic(0, "Önbellek", kind, segments)], PAGES, {}, "Turkish")


def part(**changes):
    """One idea's part of a lesson, as the model writes it."""
    found = {
        "why": [
            {
                "text": "Bunu masanın üstüne sık kullandığın kitabı koymaya benzetebilirsin.",
                "quote": "",
            }
        ],
        "what": [{"text": "İşlemci veriyi önce önbellekte arar.", "quote": QUOTE}],
        "formulas": [],
        "how": [{"text": "Aranan veri orada değilse ana belleğe gidilir.", "quote": ""}],
        "problem": "",
        "steps": [],
    }
    return found | changes


def only(*sentences, **changes):
    return part(why=[], what=list(sentences), how=[], **changes)


def said(made):
    return [s for section in made["sections"] for k in ("why", "what", "how") for s in section[k]]


def test_note_sentences_keep_their_page_and_others_are_added_explanation():
    model = FakeModel(PLAN, part(), YES)
    made = lesson(material(), model)
    (section,) = made["sections"]
    assert section["title"] == "Önbellek"
    assert [s["page"] for s in said(made)] == [None, 1, None]
    assert (made["mistake"], made["check"], section["solution"]) == (PLAN["mistake"], None, None)
    # Only the sentence with a quote is judged, and all of them in one call.
    assert len(model.prompts) == 3 and "Item 1" in model.prompts[2][1]


def test_each_idea_gets_its_own_part_and_sees_what_came_before(monkeypatch):
    monkeypatch.setattr(tutor, "WORDS_FOR_TWO", 0)  # the sample pages are short
    plan = {"ideas": [{"title": "Arama"}, {"title": "Iska"}], "mistake": ""}
    second = only({"text": "Iska olunca blok ana bellekten getirilir.", "quote": ""})
    model = FakeModel(plan, part(), second, YES)
    made = lesson(material(), model)
    assert [section["title"] for section in made["sections"]] == ["Arama", "Iska"]
    assert "EARLIER" not in model.prompts[1][1] and "Arama" in model.prompts[2][1]


def test_a_sentence_the_quote_does_not_back_loses_its_page():
    made = lesson(material(), FakeModel(PLAN, part(), NO))
    assert [s["page"] for s in said(made)] == [None, None, None]
    assert said(made)[1]["quote"] == ""


def test_a_quote_that_is_not_on_the_page_is_not_a_source():
    wrong = only({"text": "Önbellek çok hızlıdır ve pahalıdır.", "quote": "Uydurma cümle burada."})
    assert said(lesson(material(), FakeModel(PLAN, wrong)))[0]["page"] is None


def test_a_number_from_nowhere_removes_the_sentence():
    wrong = only(
        {"text": "Ortalama süre 37 çevrimdir.", "quote": ""},
        {"text": "Blok boyutu 64 bayttır.", "quote": ""},
    )
    made = lesson(material(), FakeModel(PLAN, wrong))
    assert [s["text"] for s in said(made)] == ["Blok boyutu 64 bayttır."]


def test_the_same_thing_is_not_said_twice():
    twice = only(
        {"text": "Veri önbellekte aranır ve bulunursa isabet olur.", "quote": ""},
        {"text": "Veri önbellekte aranır, bulunursa isabet olur.", "quote": ""},
    )
    assert len(said(lesson(material(), FakeModel(PLAN, twice)))) == 1


STEPS = [
    {"say": "Iskaların payı.", "name": "p", "expression": "5/100"},
    {"say": "Ortalama süre.", "name": "t", "expression": "4 + p*200"},
]


def worked(made):
    return made["sections"][-1]["solution"]


def test_a_result_the_note_prints_needs_no_second_solution():
    text = "Örnek 1\n\nIska oranı %5, ceza 200, isabet 4 çevrimdir.\n\nt = 4 + 0,05 · 200 = 14,0"
    pages = [Page(1, text, "text")]
    topic = Topic(0, "Örnek 1", "example", (Segment(1, 0, len(text)),))
    written = only(
        {"text": "Ortalama süre aranıyor.", "quote": ""}, steps=STEPS, problem="Süre kaçtır?"
    )
    model = FakeModel(PLAN, written)
    found = worked(lesson(Material([topic], pages, {}, "Turkish"), model))
    assert [s["value"] for s in found["steps"]] == ["0,05", "14"]
    assert (found["status"], found["note"], found["agreed"]) == ("matches", "14,0", True)
    assert (found["problem"], len(model.prompts)) == ("Süre kaçtır?", 2)


def test_two_solutions_that_agree_confirm_a_result_the_note_does_not_print():
    model = FakeModel(PLAN, part(steps=STEPS, problem="Süre?"), {"steps": STEPS}, YES)
    found = worked(lesson(material("example"), model))
    assert (found["status"], found["agreed"]) == ("unchecked", True)
    # The second reading is told which task to solve.
    assert "Süre?" in model.prompts[2][1]


def test_a_result_no_two_solutions_share_is_marked():
    others = [{"steps": [{"say": "", "name": "", "expression": e}]} for e in ("200*5/100", "4*5")]
    model = FakeModel(PLAN, part(steps=STEPS), *others, YES)
    assert worked(lesson(material("example"), model))["agreed"] is False


def test_a_lesson_with_nothing_usable_is_an_error():
    with pytest.raises(ModelUnavailable):
        lesson(material(), FakeModel(PLAN, only()))


def chat(found=True, **changes):
    sentences = [*part()["what"], *part()["why"]]
    return {"found": found, "sentences": sentences, "formulas": [], "steps": []} | changes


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
    judged = checks("against", "yes")
    made = lesson(material(), FakeModel(PLAN, only(wrong, right), judged))
    assert [s["text"] for s in said(made)] == [right["text"]]
    answer = {"found": True, "sentences": [wrong, right], "formulas": [], "steps": []}
    events = list(reply("Nerede aranır?", material(), FakeModel(answer, judged)))
    assert [e["i"] for e in events if e["type"] == "drop"] == [0]
    assert [e["i"] for e in events if e["type"] == "source"] == [1]


def test_sentences_written_before_the_length_limit_are_kept():
    right = {"text": "Veri aramasına önbellekten başlanır.", "quote": QUOTE}
    half = '{"found": true, "sentences": [' + json.dumps(right) + ', {"text": "Ya'
    events = list(reply("Nerede aranır?", material(), FakeModel(CutOff(half), YES)))
    assert [e["type"] for e in events] == ["sentence", "source", "done"]
    assert events[-1]["status"] == "answered"
    made = lesson(material(), FakeModel(PLAN, CutOff(half), YES))
    assert [s["text"] for s in said(made)] == [right["text"]]
    assert (worked(made), made["sections"][0]["formulas"]) == (None, [])
    with pytest.raises(ModelUnavailable):
        list(reply("Nerede?", material(), FakeModel(CutOff('{"found": true, "sent'))))


def test_a_calculation_already_checked_is_not_worked_out_again():
    solved = {"steps": [{"say": "Iskaların payı.", "tree": None, "value": "0,05"}], "status": "x"}
    said_again = {"text": "Iskaların payı 0,05 çıkar.", "quote": ""}
    model = FakeModel({"found": True, "sentences": [said_again], "formulas": []})
    events = list(reply("örnek 1'i anlamadım", material("example"), model, solved=solved))
    assert [e["type"] for e in events] == ["sentence", "solution", "solution", "done"]
    assert events[1]["solution"] == solved and len(model.prompts) == 1
    assert "SOLVED" in model.prompts[0][1]


def test_a_task_does_not_give_its_answer_away_and_no_step_repeats_the_last():
    steps = [STEPS[0], {"say": "Sonuç budur.", "name": "q", "expression": "p"}]
    problem = "Iskaların oranı nedir? Cevap 0,05 olur."
    written = only({"text": "Oran aranıyor.", "quote": ""}, steps=steps, problem=problem)
    model = FakeModel(PLAN, written, {"steps": steps})
    found = worked(lesson(material("example"), model))
    assert [s["value"] for s in found["steps"]] == ["0,05"]
    assert found["problem"] == "Iskaların oranı nedir?"


def test_a_lone_expression_is_not_listed_as_a_formula():
    lone = {"latex": "P(A \\mid B)", "meaning": "x", "symbols": []}
    whole = {"latex": "P(A \\mid B) = \\frac{a}{b}", "meaning": "y", "symbols": []}
    assert [f["meaning"] for f in formulas([lone, whole])] == ["y"]


def test_more_detail_brings_new_sentences_only():
    old = "Önbellek sık kullanılan veriyi işlemcinin yanında tutar."
    new = "Masanın üstündeki defter de raftakinden hızlı açılır."
    cut = {"text": "Bu yüzden veri arandığında önce", "quote": ""}
    written = {
        "found": True,
        "plain": [{"text": old, "quote": ""}, {"text": new, "quote": ""}],
        "case": [cut, {"text": new, "quote": ""}],
    }
    model = FakeModel(written)
    events = list(reply("daha ayrıntılı açıkla", material(), model, previous=("nedir", old)))
    assert [e["text"] for e in events if e["type"] == "sentence"] == [new]


def test_a_question_that_asks_twice_is_not_one_question():
    from sinavkampi.quiz import _ALSO

    for asked in (
        "Sayıyı hesaplayınız. Ayrıca, beklenen değeri bulunuz.",
        "Ortalamayı hesaplayın ve sonra varyansı bulunuz.",
        "Bu sürecin beklenen sayısı ve varyansı nedir?",
    ):
        assert _ALSO.search(fold(asked)), asked
    assert not _ALSO.search(fold("Ayrıca ikinci makine bozuktur. Olasılık kaçtır?"))


def test_a_definition_that_is_dropped_is_replaced_by_the_notes_own_words():
    wrong = {"text": "İşlemci bir veriyi önce ana bellekte arar.", "quote": QUOTE}
    made = lesson(material(), FakeModel(PLAN, only(wrong), checks("against")))
    assert [(s["text"], s["page"]) for s in said(made)] == [(QUOTE, 1)]


def test_a_sentence_of_the_tutors_own_that_turns_something_round_is_not_shown():
    wrong = {"text": "Önbellekte olmayan veri daha hızlı gelir.", "quote": ""}
    right = {"text": "Önbellek büyüdükçe ıska azalır.", "quote": ""}
    verdicts = {"reviews": [{"n": 1, "false": True}, {"n": 2, "false": False}]}
    answer = {"found": True, "sentences": [wrong, right], "formulas": [], "steps": []}
    events = list(reply("Neden hızlı?", material(), FakeModel(answer, verdicts)))
    assert [e["i"] for e in events if e["type"] == "drop"] == [0]
    assert events[-1]["status"] == "answered"
    alone = {"found": True, "sentences": [wrong], "formulas": [], "steps": []}
    none = {"reviews": [{"n": 1, "false": True}]}
    events = list(reply("Neden hızlı?", material(), FakeModel(alone, none)))
    assert events[-1]["status"] == "unverified"


def test_only_a_sentence_that_could_turn_something_round_is_read_again():
    plain = {"text": "Önbellek küçük ve hızlı bir bellektir.", "quote": ""}
    negated = {"text": "Veri $x$ önbellekte bulunmuyor.", "quote": ""}
    answer = {"found": True, "sentences": [plain, negated], "formulas": [], "steps": []}
    english = {"translations": [{"n": 1, "english": "The data [1] is not in the cache."}]}
    llm = FakeModel(answer, english, {"reviews": [{"n": 1, "false": False}]})
    events = list(reply("Nerede?", material(), llm))
    assert not [e for e in events if e["type"] == "drop"]
    assert "küçük" not in llm.prompts[1][1] and "[1]" in llm.prompts[1][1]
    assert "The data $x$ is not in the cache." in llm.prompts[2][1]


def test_the_words_of_a_step_are_written_from_its_formula_alone():
    steps = [{"say": "Iskaların oranı.", "name": "a", "expression": "1 - 0.05"}]
    steps.append({"say": "Yanlış anlatım.", "name": "b", "expression": "a * 4"})
    written = {"wordings": [{"n": 1, "say": "İsabetlerin oranı"}, {"n": 2, "say": "Yarım " * 40}]}
    llm = FakeModel(written)
    found = reword(solve(steps), "0,05 ve 4", "Turkish", llm)
    assert [s["say"] for s in found] == ["İsabetlerin oranı.", ""]
    assert [s["value"] for s in found] == [0.95, 3.8]
    assert "Yanlış anlatım" not in llm.prompts[0][1]
    invented = {"wordings": [{"n": 1, "say": "Oran 37 olur."}]}
    assert reword(solve(steps[:1]), "0,05", "Turkish", FakeModel(invented))[0]["say"] == ""


def test_a_sentence_that_swaps_a_thing_for_itself_is_not_shown():
    nonsense = {"text": "Ceza yerine doğrudan ceza alınır.", "quote": ""}
    fine = {"text": "Ceza yerine isabet süresi alınır.", "quote": ""}
    answer = {"found": True, "sentences": [nonsense, fine], "formulas": [], "steps": []}
    events = list(reply("Hata ne?", material(), FakeModel(answer)))
    assert [e["text"] for e in events if e["type"] == "sentence"] == [fine["text"]]


def test_a_short_topic_is_one_part_however_many_ideas_the_model_finds():
    plan = {"ideas": [{"title": "Arama"}, {"title": "Iska"}], "mistake": ""}
    made = lesson(material(), FakeModel(plan, part(), YES))
    assert [section["title"] for section in made["sections"]] == ["Arama"]


def test_a_formula_is_shown_once_in_a_lesson(monkeypatch):
    monkeypatch.setattr(tutor, "WORDS_FOR_TWO", 0)
    plan = {"ideas": [{"title": "Arama"}, {"title": "Iska"}], "mistake": ""}
    formula = {"latex": "t = h + m \\cdot p", "meaning": "Ortalama süre.", "symbols": []}
    again = {**formula, "latex": "t=h + m\\cdot p"}
    first = part(formulas=[formula])
    second = {**only({"text": "Iska olunca ana bellek okunur.", "quote": ""}), "formulas": [again]}
    made = lesson(material(), FakeModel(plan, first, second, YES))
    assert [len(section["formulas"]) for section in made["sections"]] == [1, 0]


def test_no_lesson_is_made_up_for_a_slide_that_is_all_picture():
    page = Page(1, "Kurulum ekranı", "ok")
    bare = Material([Topic(0, "Kurulum", "concept", (Segment(1, 0, 14),))], [page], {}, "Turkish")
    model = FakeModel()
    with pytest.raises(ModelUnavailable) as refused:
        lesson(bare, model)
    assert refused.value.reason == "thin_topic" and not model.prompts


def test_a_figure_worked_out_from_the_quoted_line_is_not_shown():
    summed = only(
        {"text": "İşlemci 64 baytı 2 adımda arar.", "quote": QUOTE},
        {"text": "Blok boyutu 64 bayttır.", "quote": ""},
    )
    made = lesson(material(), FakeModel(PLAN, summed, YES))
    assert [s["text"] for s in said(made)] == ["Blok boyutu 64 bayttır."]


def test_a_common_mistake_the_second_reading_does_not_accept_is_left_out():
    plan = {"ideas": [{"title": "Arama"}], "mistake": "Önbellek hiç aranmaz sanmak."}
    made = lesson(material(), FakeModel(plan, part(), YES, {"sound": False}))
    assert made["mistake"] == ""
    made = lesson(material(), FakeModel(plan, part(), YES))
    assert made["mistake"] == plan["mistake"]


def test_a_run_of_the_slide_s_own_words_is_tied_to_its_page():
    line = " ".join(PAGES[0].text.split()[:8])
    copied = only({"text": f"Yani {line}", "quote": ""})
    assert said(lesson(material(), FakeModel(PLAN, copied, YES)))[0]["page"] == 1


@pytest.mark.parametrize(
    "text", ["Bu olay gerçekleşmiş条件下 bulunur.", "Bu kural toplam olasılığıyla çâ"]
)
def test_an_unreadable_or_broken_sentence_is_not_shown(text):
    checker = tutor.Checker(material())
    assert checker.sentence({"text": text}) is None
    assert checker.sentence({"text": "P(B) sıfırdan büyüktür, λ da öyle."}) is not None


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("Olasılık (12 - 9) / 12 hesaplanır.", "Olasılık (12 - 9) / 12 = 0,25 hesaplanır."),
        ("Beklenen değer 64 / 24 olur.", "Beklenen değer 64 / 24 = 2,6667 olur."),
        ("Sonuç 3 / 12 = 0,25 olur.", "Sonuç 3 / 12 = 0,25 olur."),
        ("Cevap 0,25 çünkü 3 / 12 alınır.", "Cevap 0,25 çünkü 3 / 12 alınır."),
        ("Sayfa 3-4'te 2 kez geçer.", "Sayfa 3-4'te 2 kez geçer."),
        ("Sınav 27/12/2026 günü, 24/7 açık.", "Sınav 27/12/2026 günü, 24/7 açık."),
        ("Pay (12 - 9)/12 olur.", "Pay (12 - 9)/12 = 0,25 olur."),
    ],
)
def test_a_sum_left_open_gets_its_result(text, shown):
    assert with_results(text)[0] == shown


def test_an_asked_example_is_worked_out_first_and_has_its_result():
    open_sum = {"text": "Ceza payı 200 × 5 ile bulunur.", "quote": ""}
    about = {"text": "Öğrenci, bu örneği daha ayrıntılı anlamak istiyor.", "quote": ""}
    answer = {"found": True, "sentences": [about, open_sum], "formulas": []}
    model = FakeModel({"steps": STEPS}, {"steps": STEPS}, answer)
    task = "Örnek 1. Yüz erişimin 5 tanesi ıskadır."
    events = list(reply("örnek 1'i anlamadım", material(), model, example=task))
    assert [e["type"] for e in events] == ["sentence", "solution", "solution", "done"]
    assert events[0]["text"] == "Ceza payı 200 × 5 = 1000 ile bulunur."
    assert [s["value"] for s in events[1]["solution"]["steps"]] == ["0,05", "14"]
    assert "Örnek 1. Yüz erişimin" in model.prompts[0][1]  # the task it solves is the example's
    assert "SOLVED" in model.prompts[-1][1]


def test_a_detailed_answer_gives_reasons_under_the_steps_and_is_not_a_summary():
    solved = {
        "steps": [{"say": "Iskaların payı.", "tree": None, "value": "0,05", "sum": "5/100"}],
        "status": "x",
    }
    said = ["Önbellek işlemcinin yanındaki küçük bir depodur.", "Aranan veri önce orada aranır."]
    written = {"found": True, "plain": [{"text": t, "quote": ""} for t in said]}
    why = "Yüz erişimin 5 tanesi ıska olduğu için 5 yüze bölünür."
    more = [
        {"text": "Iska olursa ana belleğe gidilir.", "quote": ""},
        {"text": "Ana bellek önbellekten çok daha yavaştır.", "quote": ""},
        {"text": "Bu yüzden ıska sayısı azaldıkça program hızlanır.", "quote": ""},
    ]
    whys = {"whys": [{"n": 1, "text": why}]}
    model = FakeModel(written, whys, {"sentences": more})
    events = list(
        reply(
            "daha ayrıntılı açıkla",
            material("example"),
            model,
            previous=("örnek 1", "Iskaların payı hesaplanır."),
            solved=solved,
            seen=True,
        )
    )
    (shown,) = [e["solution"] for e in events if e["type"] == "solution"]  # only with reasons
    assert shown["steps"][0]["why"] == why and not shown["folded"]
    told = [e["text"] for e in events if e["type"] == "sentence"]
    assert len(told) + 1 >= tutor.DETAILED and told[:2] == said
    assert "5/100" in model.prompts[1][1]


def test_a_calculation_already_on_the_screen_is_folded_away():
    solved = {"steps": [{"say": "Iskaların payı.", "tree": None, "value": "0,05"}], "status": "x"}
    answer = {"found": True, "sentences": [{"text": "Iska payı 0,05 olur.", "quote": ""}]}
    events = list(
        reply("peki neden", material("example"), FakeModel(answer), solved=solved, seen=True)
    )
    (shown,) = [e["solution"] for e in events if e["type"] == "solution"]
    assert shown["folded"]


def test_reasons_already_given_are_not_printed_again():
    why = "Yüz erişimin 5 tanesi ıska olduğu için 5 yüze bölünür."
    step = {"say": "Iskaların payı.", "tree": None, "value": "0,05", "why": why}
    solved = {"steps": [step], "status": "x", "folded": False}
    old = "Önbellek işlemcinin yanındaki küçük bir depodur."
    written = {"found": True, "plain": [{"text": "Aranan veri önce orada aranır.", "quote": ""}]}
    more = [
        old,  # said by the answer before
        "Iska olursa ana belleğe gidilir.",
        "Ana bellek önbellekten çok daha yavaştır.",
        "Iska sayısı azaldıkça program hızlanır.",
        "Sık kullanılan veri bu yüzden yakında tutulur.",
    ]
    model = FakeModel(written, {"sentences": [{"text": t, "quote": ""} for t in more]})
    events = list(
        reply(
            "daha ayrıntılı açıkla",
            material("example"),
            model,
            previous=("örnek 1 anlamadım", old),
            solved=solved,
            seen=True,
        )
    )
    (shown,) = [e["solution"] for e in events if e["type"] == "solution"]
    assert shown["folded"] and shown["steps"][0]["why"] == why
    told = [e["text"] for e in events if e["type"] == "sentence"]
    assert len(told) == tutor.DETAILED and old not in told
