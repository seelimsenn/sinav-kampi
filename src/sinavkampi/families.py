"""Calculation questions that are built by code, without the model.

A family knows one standard method. It picks its numbers from a seed, states the question, works
the answer out step by step with the calculator, and computes the wrong options from mistakes
students really make. It asks in several ways, so that an exam does not repeat one sentence. A
topic gets a family only when its own text names the method, so a note about something else gets
none.
"""

import math
import random
import re

from sinavkampi.calc import show
from sinavkampi.drafts import Draft, Family, Problem
from sinavkampi.probability import PROBABILITY
from sinavkampi.scheduling import scheduling
from sinavkampi.solution import solve
from sinavkampi.textnorm import fold


def _family(key: str, pattern: str, medium: dict, hard: dict, shows: tuple[str, str]) -> Family:
    return Family(key, re.compile(pattern), medium, hard, shows)


def _sched(key: str, pattern: str) -> Family:
    return _family(key, pattern, *scheduling(key), ("medium", "wait"))


SCHEDULING = ("fcfs", "sjf", "srtf", "priority", "rr")

FAMILIES: tuple[Family, ...] = (
    _sched("fcfs", r"\bfcfs\b|first.come|ilk gelen"),
    _sched("sjf", r"\bsjf\b|shortest.job|en kisa is\b|en kisa is once"),
    _sched("srtf", r"\bsrtf\b|shortest.remaining|en kisa kalan|preemptive sjf"),
    _sched(
        "priority",
        r"priority scheduling|oncelikli (cizelgele|siralama|planlama|zamanlama)|oncelik tabanli",
    ),
    _sched("rr", r"round.robin|cevrimsel sirali|dongusel sirali"),
    *(_family(*entry) for entry in PROBABILITY),
)
BY_KEY = {family.key: family for family in FAMILIES}


# A title that names a subject of its own with no family: what its text merely mentions (the
# binomial that a normal distribution approximates) is not what it is about.
_OTHER_SUBJECT = re.compile(
    r"\bnormal\b|geometri|geometric|gamma|weibull|moment|markov|chebyshev|cebisev|"
    r"merkezi limit|central limit|negati[fv]"
)


def families_of(title: str, note: str) -> list[Family]:
    """The methods a topic is about: those its title names, or else those its text names."""
    named = [f for f in FAMILIES if f.pattern.search(fold(title))]
    if named or _OTHER_SUBJECT.search(fold(title)):
        return named
    body = fold(note)
    return [f for f in FAMILIES if f.pattern.search(body)]


def build(
    key: str, level: str, seed: int, language: str = "Turkish", form: str | None = None
) -> Problem:
    """A problem of the family, the same one for the same seed."""
    makers = BY_KEY[key].forms(level)
    form = form or random.Random(f"{key}:{level}:{seed}").choice(list(makers))
    rng = random.Random(f"{key}:{level}:{form}:{seed}")
    tr = language == "Turkish"
    for _ in range(500):
        draft = makers[form](rng, tr)
        if draft is None:
            continue
        steps = [{"say": say, "name": name, "expression": e} for say, name, e in draft.steps]
        solved = _worked_out(steps)
        if solved is None:
            continue
        for at, segments in draft.gantt.items():
            solved[at]["gantt"] = [list(segment) for segment in segments]
        if draft.choice:
            return _named(key, form, draft, solved, rng)
        if problem := _options(key, form, draft, solved, solved[-1]["value"], rng):
            return problem
    raise RuntimeError(f"no {level} {form} problem of {key} for seed {seed}")


def _worked_out(steps: list[dict]) -> list[dict] | None:
    """solve(), letting a step that only says something stand without a calculation."""
    if all(step["expression"] for step in steps):
        return solve(steps)
    return [{**step, "value": None} for step in steps]


def _named(key: str, form: str, draft: Draft, solved, rng) -> Problem:
    right, wrong = draft.choice
    options = [right, *(name for name, _ in wrong)]
    rng.shuffle(options)
    return Problem(key, draft.prompt, solved, right, tuple(options), dict(wrong), form)


def _options(key, form, draft: Draft, solved, value: float, rng) -> Problem | None:
    right = show(value)
    if draft.probability and not 0.01 <= value <= 0.99:
        return None
    chosen: list[tuple[float, str, str]] = []
    for wrong, why in draft.mistakes:
        text = show(wrong)
        apart = 0.02 * max(abs(value), 0.05 if draft.probability else 0.5)
        if draft.probability and not 0.001 <= wrong <= 1:  # nobody would pick these
            continue
        if not math.isfinite(wrong) or (wrong < 0 <= value):
            continue
        if any(abs(wrong - other) < apart for other in (value, *(w for w, _, _ in chosen))):
            continue
        if text != right:
            chosen.append((wrong, text, why))
        if len(chosen) == 3:
            break
    if len(chosen) < 3:
        return None
    options = [right, *(text for _, text, _ in chosen)]
    rng.shuffle(options)
    notes = {t: why for _, t, why in chosen}
    return Problem(key, draft.prompt, solved, right, tuple(options), notes, form)
