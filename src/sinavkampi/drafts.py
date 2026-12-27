"""What every family of calculation questions is made of."""

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from sinavkampi.solution import drawn


@dataclass(frozen=True)
class Problem:
    family: str
    prompt: str
    solved: list[dict]  # as solve() returns them
    answer: str
    options: tuple[str, ...]
    notes: dict[str, str]  # wrong option -> the mistake that leads to it
    form: str  # which of the family's kinds of question this is

    @property
    def steps(self) -> list[dict]:
        return drawn(self.solved)


@dataclass(frozen=True)
class Draft:
    prompt: str
    steps: list[tuple[str, str, str]]  # (sentence, name, expression)
    mistakes: list[tuple[float, str]]  # (the value it leads to, the mistake)
    probability: bool = False
    gantt: dict[int, list] = field(default_factory=dict)  # step -> the schedule drawn above it
    # for a question answered by a name: (the right one, [(a wrong one, why it is wrong)])
    choice: tuple[str, list[tuple[str, str]]] | None = None


@dataclass(frozen=True)
class Family:
    key: str
    pattern: re.Pattern  # of folded text: what a topic must say to get this family
    medium: dict[str, Callable]  # kind of question -> its maker
    hard: dict[str, Callable]
    shows: tuple[str, str]  # the level and kind shown as an example under a lesson

    def forms(self, level: str) -> dict[str, Callable]:
        return self.hard if level == "hard" else self.medium


def number_text(value: float, tr: bool) -> str:
    """A number as the question states it."""
    text = f"{round(value, 6):g}"
    return text.replace(".", ",") if tr else text


def percent(value: float, tr: bool) -> str:
    return f"%{number_text(value * 100, tr)}" if tr else f"{number_text(value * 100, tr)}%"


def listed_names(items: list[str], tr: bool) -> str:
    return ", ".join(items[:-1]) + (" ve " if tr else " and ") + items[-1]


def capital(text: str) -> str:
    return text[:1].upper() + text[1:]
