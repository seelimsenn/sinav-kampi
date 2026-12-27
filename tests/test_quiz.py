import itertools
import random
import re
from collections import Counter

import pytest
from fakes import FakeModel

from sinavkampi import quiz
from sinavkampi.families import BY_KEY, families_of
from sinavkampi.ollama import ModelUnavailable
from sinavkampi.outline import Segment, Topic
from sinavkampi.quiz import (
    REASONS,
    Calculation,
    _attempt,
    _check_wording,
    _Rejected,
    _what_if,
    check_question,
    make,
    materials,
    plan,
)
from sinavkampi.solution import solve
from sinavkampi.types import Page

TEXT = (
    "Örnek 1\n\nBir sulama vanasının arızasız süresi 4 ay ortalamalı üstel dağılımlıdır. "
    "5 aydan uzun çalışma olasılığı nedir?"
)
PAGES = [Page(1, TEXT, "text")]
EXAMPLE = Topic(0, "Örnek 1", "example", (Segment(1, 0, len(TEXT)),))

PROMPT = (
    "Bir pompanın ömrü ortalaması 4 yıl olan üstel dağılıma uyuyor. Birbirinden bağımsız 3 "
    "pompadan en az birinin 6 yıldan uzun çalışma olasılığı kaçtır?"
)
STEPS = [
    {"say": "Oran.", "name": "lambda", "expression": "1/4"},
    {"say": "Bir pompa.", "name": "p", "expression": "exp(-lambda*6)"},
    {"say": "En az biri.", "name": "s", "expression": "1 - (1-p)^3"},
]
CALC = {"question": PROMPT, "steps": STEPS, "wrong": []}
SECOND = {"steps": STEPS}


@pytest.fixture(autouse=True)
def methods(monkeypatch):
    """Most of these tests are about questions the model writes, so no method is recognised."""
    real = quiz.families_of
    monkeypatch.setattr(quiz, "families_of", lambda title, note: [])
    return lambda: monkeypatch.setattr(quiz, "families_of", real)


def run(*replies, count=1, level="medium", seed=1, topics=(EXAMPLE,), made=()):
    model = FakeModel(*replies, *[ModelUnavailable("bad_output")] * 40)
    events = list(make(topics, PAGES, {}, model, count=count, level=level, seed=seed, made=made))
    return events, model


def questions(events):
    return [e["question"] for e in events if e["type"] == "question"]


def reasons(events):
    return [e["reason"] for e in events if e["type"] == "rejected"]


def test_a_calculation_both_readings_agree_on():
    events, model = run(CALC, SECOND)
    (question,) = questions(events)
    assert question.answer == "0,5311"
    assert len(set(question.options)) == 4
    assert question.answer in question.options
    assert [step["value"] for step in question.steps] == ["0,25", "0,2231", "0,5311"]
    assert set(question.notes) <= set(question.options) - {question.answer}
    assert (question.level, question.sort) == ("medium", "calc")
    assert events[-1] == {"type": "done", "made": 1, "asked": 1}
    # The second reading gets the question alone, without the first solution.
    assert "exp(-lambda*6)" not in model.prompts[1][1]


def test_a_second_reading_with_another_result_rejects():
    other = {"steps": [{"say": "", "name": "", "expression": "exp(-6/4)"}]}
    events, _ = run(CALC, other, other)
    assert reasons(events)[0] == "second_solution_differs"


def test_a_number_the_question_does_not_give_rejects():
    steps = [{"say": "", "name": "", "expression": "exp(-7/4)"}]
    events, _ = run({**CALC, "steps": steps})
    assert reasons(events)[0] == "stray_number"


def test_a_step_that_is_not_arithmetic_rejects():
    steps = [{"say": "", "name": "", "expression": "integral(f)"}]
    events, _ = run({**CALC, "steps": steps})
    assert reasons(events)[0] == "not_computable"


def test_a_prompt_that_points_at_the_note_rejects():
    events, _ = run({**CALC, "question": "Örnek 1'deki vananın olasılığı kaçtır?"})
    assert reasons(events)[0] == "refers_to_source"


def test_every_reason_is_listed():
    assert {"bad_output", "duplicate", "solver_disagrees"} <= set(REASONS)


CHOICE = {
    "question": "Bir araştırmacı iki arıza arasındaki süreyi inceliyor. Hangi dağılım uygundur?",
    "answer": "Süreyi veren üstel dağılım",
    "wrong": [
        "Sayıyı veren Poisson dağılımı",
        "Tek denemeli Bernoulli dağılımı",
        "Sabit denemeli binom dağılımı",
    ],
    "why": "Süre ölçülüyor.",
    "quote": "Bir sulama vanasının arızasız süresi 4 ay ortalamalı üstel dağılımlıdır.",
}
CONCEPT = Topic(1, "Üstel Dağılım", "concept", (Segment(1, 0, len(TEXT)),))


def picks(system, user):
    """Marks the option that names the exponential distribution."""
    listed = user.split("⟦OPTIONS⟧")[1].split("⟦/OPTIONS⟧")[0].strip().splitlines()
    return {line[0]: "üstel" in line for line in listed}


def test_a_concept_question_the_second_reading_confirms():
    events, _ = run(CHOICE, picks, level="easy", topics=(CONCEPT,))
    (question,) = questions(events)
    assert question.answer == "Süreyi veren üstel dağılım"
    assert question.evidence.page == 1
    assert question.explanation == "Süre ölçülüyor."


def test_two_right_options_reject():
    events, _ = run(
        CHOICE, {"A": True, "B": True, "C": False, "D": False}, level="easy", topics=(CONCEPT,)
    )
    assert reasons(events)[0] == "solver_disagrees"


def test_a_question_already_in_the_exam_is_not_asked_again():
    first, _ = run(CALC, SECOND)
    events, _ = run(CALC, count=2, made=questions(first))
    assert reasons(events)[0] == "duplicate"


def test_hard_plans_mix_calculations_with_questions_built_from_them():
    slots = plan([EXAMPLE, CONCEPT], "hard", random.Random(0))
    sorts = [next(slots).sort for _ in range(12)]
    assert set(sorts) == {"calc", "find_error", "what_if"}


def built(sort, seed=0):
    material = materials([EXAMPLE], PAGES, {}, "Turkish")[0]
    model = FakeModel(CALC, SECOND)
    return _attempt(material, sort, model, "hard", [], random.Random(seed), 0)


def test_a_digit_that_belongs_to_a_name_is_not_a_number_of_the_question():
    named = "P3 süreci 4 birim bekliyor. Toplam süre nedir?"
    for seed in range(8):
        material = materials([EXAMPLE], PAGES, {}, "Turkish")[0]
        steps = solve([{"say": "topla", "expression": "4 + 3"}])
        calculation = Calculation(named, steps, [])
        question = _what_if(material, calculation, "hard", [], random.Random(seed))
        assert question is None or "Sorudaki 4 " in question.prompt


def test_find_the_mistake_is_built_from_a_checked_calculation():
    question = built("find_error")
    assert question.answer in question.options
    assert question.options == ("1. adım", "2. adım", "3. adım")
    at = question.options.index(question.answer)
    assert question.shown[at]["tree"] != question.steps[at]["tree"]
    assert question.explanation
    assert question.prompt.startswith(PROMPT)


def test_what_would_change_is_worked_out_by_the_code():
    for seed in range(8):
        question = built("what_if", seed)
        assert question.sort == "what_if"
        assert question.answer in ("Artar", "Azalır", "Değişmez")
        number = question.prompt.split("Sorudaki ")[1].split()[0]
        # Doubling the mean or the time changes the odds one way, more pumps the other.
        assert question.answer == {"4": "Artar", "6": "Azalır", "3": "Artar"}[number]


@pytest.mark.parametrize(
    "prompt",
    [
        "Bir cihaz 4 yıl dayanıyor. A) 2 yıl sonra? B) 6 yıl sonra bozulma olasılığı nedir?",
        "Ortalama bekleme kaç dakikadır? 5 dakikayı aşma olasılığı nedir?",
    ],
)
def test_a_question_that_asks_two_things_is_rejected(prompt):
    with pytest.raises(_Rejected) as rejected:
        _check_wording(prompt, [])
    assert rejected.value.reason == "two_questions"


def test_the_question_under_a_lesson_is_a_checked_calculation():
    found = materials((EXAMPLE,), PAGES, {}, "Turkish")[0]
    check = check_question(found, FakeModel(CALC, SECOND), computed=True)
    assert (check["question"], check["answer"], check["options"]) == (PROMPT, "0,5311", None)
    assert [step["value"] for step in check["steps"]] == ["0,25", "0,2231", "0,5311"]
    # A later step is shown with the numbers of the earlier ones, not with their names.
    assert "lambda" not in str(check["steps"]) and "'0,25'" in str(check["steps"][1]["tree"])


def test_a_topic_without_numbers_gets_a_checked_question_about_the_idea_or_none():
    found = materials((CONCEPT,), PAGES, {}, "Turkish")[1]
    check = check_question(found, FakeModel(CHOICE, picks), computed=False)
    assert check["answer"] in check["options"] and len(check["options"]) == 4
    assert check["why"] and check["steps"] is None
    nothing = [ModelUnavailable("bad_output")] * 8
    assert check_question(found, FakeModel(*nothing), computed=False) is None


def test_a_doubled_word_is_a_slip_and_the_usual_reduplications_are_not():
    with pytest.raises(quiz._Rejected):
        quiz._check_wording("Ortalama ortalama kaç istek beklenir?", [])
    quiz._check_wording("Parçalar tek tek sınanırsa kaç tanesi çalışır?", [])


@pytest.mark.parametrize("expression", ["exp(-2.5)", "1 - exp(-1.25)"])
def test_a_probability_is_never_offered_beside_zero_or_one(expression):
    steps = solve([{"say": "", "name": "p", "expression": expression}])
    stated = [("0", "a"), ("1", "b")]
    others = [value for value, _ in quiz._other_values(quiz.Calculation("Soru?", steps, stated))]
    assert len(others) == 3 and not {"0", "1"} & set(others)


def test_one_relationship_written_from_both_ends_is_not_a_choice():
    with pytest.raises(quiz._Rejected):
        quiz._check_options(["Birden-çoğa (1-n)", "Bir-bir (1-1)", "Çoklu (n-n)", "Ters (n-1)"])
    quiz._check_options(["Birden-çoğa (1-n)", "Bir-bir (1-1)", "Çoktan-çoğa (n-m)", "Yok"])


@pytest.mark.parametrize(
    ("prompt", "expressions", "answer", "simple"),
    [
        ("Süreler 10, 15 ve 7 birimdir.", ["10 + 15", "a + 7", "b + 0"], 32, True),
        ("Süreler 10, 15 ve 7 birimdir.", ["10 + 15", "a + 7"], 32, True),
        ("Süreler 10, 15 ve 7 birimdir.", ["10 - 1", "15 - 10", "(a + b + 7) / 3"], 7, False),
    ],
)
def test_a_plain_total_does_not_count_as_hard(prompt, expressions, answer, simple):
    steps = [{"expression": e} for e in expressions]
    assert quiz._too_simple(prompt, steps, answer) is simple


SCHEDULING = [
    Page(
        1,
        "Round Robin ile her süreç sırayla bir zaman dilimi çalışır, süre dolunca kuyruğa döner.",
        "text",
    )
]
ROUND_ROBIN = Topic(0, "Round Robin", "concept", (Segment(1, 0, len(SCHEDULING[0].text)),))


@pytest.mark.parametrize("level", ["medium", "hard"])
def test_a_known_method_gets_its_questions_from_code(methods, level):
    methods()
    model = FakeModel()  # has no reply prepared: asking it anything would fail
    events = list(make([ROUND_ROBIN], SCHEDULING, {}, model, count=2, level=level, seed=4))
    made = [e["question"] for e in events if e["type"] == "question"]
    assert [q.sort for q in made] == ["family", "family"]
    assert made[0].prompt != made[1].prompt
    assert all(q.answer in q.options and q.steps and q.level == level for q in made)
    assert model.prompts == []


def test_questions_about_ideas_are_at_most_a_third_and_code_fills_the_gap(methods):
    methods()
    model = FakeModel(*[ModelUnavailable("bad_output")] * 12)  # every try of the model fails
    events = list(make([ROUND_ROBIN], SCHEDULING, {}, model, count=6, level="hard", seed=4))
    made = [e["question"] for e in events if e["type"] == "question"]
    assert len(made) == 6 and {q.sort for q in made} == {"family"}
    assert len(model.prompts) == 2 * quiz.IDEA_ATTEMPTS


def test_the_question_under_a_lesson_comes_from_code_for_a_known_method(methods):
    methods()
    material = materials([ROUND_ROBIN], SCHEDULING, {}, "Turkish")[0]
    check = check_question(material, FakeModel(), computed=False)
    assert check["answer"] in check["options"] and check["steps"]


@pytest.mark.parametrize("level", ["medium", "hard"])
def test_an_exam_on_one_method_does_not_repeat_one_sentence(methods, level):
    methods()
    model = FakeModel(*[ModelUnavailable("bad_output")] * 20)
    for seed in range(20):
        model.replies = [ModelUnavailable("bad_output")] * 20
        events = list(make([ROUND_ROBIN], SCHEDULING, {}, model, count=10, level=level, seed=seed))
        made = [e["question"] for e in events if e["type"] == "question"]
        asked = [_question_of(q) for q in made]
        assert len(made) == 10, seed
        assert max(Counter(asked).values()) <= quiz.SAME_KIND, asked
        assert all(a != b for a, b in itertools.pairwise(asked)), asked


def _question_of(question) -> str:
    """The sentence that asks, with its numbers taken out."""
    return re.sub(r"\d+(,\d+)?|P\d", "#", question.prompt.split("\n\n")[-1])


def test_an_exam_is_shorter_rather_than_repetitive_when_a_method_has_few_kinds(methods):
    methods()
    page = Page(1, "Binom dağılımı n denemede başarı sayısını verir.", "text")
    topic = Topic(0, "Binom Dağılımı", "concept", (Segment(1, 0, len(page.text)),))
    model = FakeModel(*[ModelUnavailable("bad_output")] * 20)
    events = list(make([topic], [page], {}, model, count=10, level="hard", seed=1))
    made = [e["question"] for e in events if e["type"] == "question"]
    assert len(made) == 2 * len(BY_KEY["binomial"].hard)
    assert events[-1]["type"] == "done"


def test_without_the_model_code_still_writes_the_exam(methods):
    methods()
    model = FakeModel(ModelUnavailable("not_running"))
    events = list(make([ROUND_ROBIN], SCHEDULING, {}, model, count=6, level="medium", seed=2))
    made = [e["question"] for e in events if e["type"] == "question"]
    assert len(made) == 6 and {q.sort for q in made} == {"family"}
    assert len(model.prompts) == 1  # it was not asked again
    assert events[-1]["type"] == "done"


def test_a_neighbours_method_read_from_the_slide_picture_is_not_this_topics():
    words = "Beklenen değer her değerin yoğunlukla ağırlıklandırılıp toplanmasıdır, "
    page = Page(1, "Beklenen değer\n\n" + words * 2, "text")
    topic = Topic(0, "Beklenen değer", "concept", (Segment(page.number, 0, len(page.text)),))
    readings = {page.number: "Üstel dağılım: f(x) = λ e^(−λx)"}
    about = materials([topic], [page], readings, "Turkish")[0]
    assert "Üstel" in about.note  # the model is still shown the formulas
    assert not families_of(topic.title, about.own())
    bare = materials([topic], [Page(1, "Beklenen değer", "text")], readings, "Turkish")[0]
    assert "Üstel" in bare.own()  # a slide that is only a picture still says what it is about


def test_a_question_about_an_idea_may_not_hide_a_sum():
    asked = "0 ile 10 arasında yoğunluk x/200 ise 5'ten küçük olma olasılığı hangi yolla bulunur?"
    model = FakeModel({"question": asked, "answer": "Alanların oranı alınır",
                       "wrong": ["Uçlar toplanır", "Orta nokta alınır", "Yoğunluk okunur"],
                       "why": "", "quote": ""})  # fmt: skip
    with pytest.raises(_Rejected) as rejected:
        quiz._choice(materials([ROUND_ROBIN], SCHEDULING, {}, "Turkish")[0], model, "hard", [],
                     random.Random(1), 1)  # fmt: skip
    assert rejected.value.reason == "unchecked_sum"


def test_a_second_question_of_the_same_knowledge_waits_for_the_others():
    computed = [(materials([EXAMPLE], PAGES, {}, "Turkish")[0], "density")]
    for seed in range(20):
        made = quiz._from_code(computed, "medium", random.Random(seed), "Turkish")
        first, second = next(made), next(made)
        asked = sorted("E[X] kaçtır?" in q.prompt for q in (first, second))
        assert asked == [False, True], (first.prompt, second.prompt)
