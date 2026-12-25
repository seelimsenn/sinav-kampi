"""The two README figures, written as plain SVG on a light card so both GitHub themes work."""

from xml.sax.saxutils import escape

from metrics import Rate

INK, PAPER, TRACK = "#22303a", "#fdfdfd", "#eceff1"
YELLOW, GREEN, BLUE, RED = "#e6c229", "#6cc79a", "#6fc0e4", "#e0523c"
FONT = "system-ui, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"

WIDTH, MARGIN = 760, 28
BAR, GAP = 14, 2

# Blue next to yellow next to green stay apart for colour-blind readers; blue next to green do not.
MODES = {
    "keyword": ("Keyword", BLUE),
    "meaning": ("Meaning", YELLOW),
    "combined": ("Combined (used by the app)", GREEN),
}
TAG_NAMES = {
    "same_words": "The note’s own words",
    "other_words": "Other words",
    "typed_without_turkish_letters": "Typed without Turkish letters",
    "english": "Asked in English",
}


def search_figure(summary: dict) -> str:
    """Bars for the three modes: all questions at three depths, then hit@1 by kind of question."""
    overall = [
        (name, {mode: summary[mode]["all"][key] for mode in MODES})
        for name, key in (
            ("First passage", "hit@1"),
            ("First 3 passages", "hit@3"),
            ("First 5 passages", "hit@5"),
        )
    ]
    tags = [tag for tag in TAG_NAMES if tag in summary["combined"]]
    by_tag = [(TAG_NAMES[t], {mode: summary[mode][t]["hit@1"] for mode in MODES}) for t in tags]
    questions = summary["combined"]["all"]["questions"]

    top, group_height = 132, 24 + 3 * (BAR + GAP) + 14
    half = (WIDTH - 3 * MARGIN) // 2
    height = top + group_height * max(len(overall), len(by_tag)) + 14
    body = [
        _text(MARGIN, 38, "Is a right page among the first passages found?", size=18, weight=600),
        *_legend(MARGIN, 64, list(MODES.values())),
    ]
    panels = (
        (MARGIN, f"All {_questions(questions)}", overall),
        (2 * MARGIN + half, "First passage only, by kind of question", by_tag),
    )
    for x, title, groups in panels:
        body.append(_text(x, 108, title, weight=600))
        for i, (name, rates) in enumerate(groups):
            y = top + i * group_height
            body.append(_text(x, y + 14, name))
            for j, (mode, (_, colour)) in enumerate(MODES.items()):
                body += _bar(x, y + 24 + j * (BAR + GAP), half - 48, rates[mode], colour)
    return _svg(height, "Search modes compared", body)


def answers_figure(answered: dict, refused: dict) -> str:
    """One bar per outcome, for questions the note answers and for questions it does not."""
    total = answered["questions"]
    right = answered["answered_citing_expected_page"].count
    blocks = [
        (
            f"{_questions(total)} the note answers",
            [
                ("Answered, citing an expected page", Rate(right, total), GREEN),
                (
                    "Answered, citing only other pages",
                    Rate(answered["answered"].count - right, total),
                    YELLOW,
                ),
                ("Nothing shown: no claim passed the checks", answered["unverified"], YELLOW),
                ("Refused, though the note has the answer", answered["not_in_document"], RED),
                *_errors(answered),
            ],
        ),
        (
            f"{_questions(refused['questions'])} it does not answer",
            [
                ("Refused", refused["not_in_document"], GREEN),
                ("Nothing shown: no claim passed the checks", refused["unverified"], YELLOW),
                ("Answered anyway", refused["answered"], RED),
                *_errors(refused),
            ],
        ),
    ]
    names, bars = MARGIN, MARGIN + 300
    row_height = 26
    body = [
        _text(MARGIN, 38, "What the app does with a question", size=18, weight=600),
        *_legend(MARGIN, 64, [("Wanted", GREEN), ("In between", YELLOW), ("Wrong", RED)]),
    ]
    y = 108
    for title, rows in blocks:
        body.append(_text(names, y, title, weight=600))
        y += 12
        for name, value, colour in rows:
            body.append(_text(names, y + 15, name))
            body += _bar(bars, y + 4, WIDTH - bars - MARGIN - 48, value, colour)
            y += row_height
        y += 30
    return _svg(y - 14, "Answers and refusals", body)


def _errors(summary: dict) -> list:
    failed = summary["error"]
    return [("The model’s reply was broken", failed, RED)] if failed.count else []


def _questions(count: int) -> str:
    return f"{count} question" if count == 1 else f"{count} questions"


def _bar(x: float, y: float, full: float, value: Rate, colour: str) -> list[str]:
    """A bar on a pale track that ends at 100%, with the counts in a column behind it."""
    length = full * (value.share or 0)
    parts = [f'<rect x="{x}" y="{y}" width="{full}" height="{BAR}" rx="4" fill="{TRACK}"/>']
    if length:
        r = min(4, length)
        parts.append(
            f'<path d="M{x} {y}h{length - r:.1f}q{r} 0 {r} {r}v{BAR - 2 * r}q0 {r} -{r} {r}'
            f'H{x}z" fill="{colour}"/>'
        )
    label = f"{value.count}/{value.total}"
    return [*parts, _text(x + full + 8, y + 11.5, label, size=12)]


def _legend(x: float, y: float, items: list[tuple[str, str]]) -> list[str]:
    parts = []
    for name, colour in items:
        parts.append(f'<rect x="{x}" y="{y - 10}" width="12" height="12" rx="3" fill="{colour}"/>')
        parts.append(_text(x + 18, y, name))
        x += 18 + 7.2 * len(name) + 22
    return parts


def _text(x: float, y: float, text: str, *, size: int = 13, weight: int = 400) -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}">'
        f"{escape(text)}</text>"
    )


def _svg(height: float, name: str, body: list[str]) -> str:
    lines = "\n".join(body)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" '
        f'width="{WIDTH}" height="{height}" role="img" aria-label="{escape(name)}" '
        f'font-family="{FONT}" fill="{INK}">\n'
        f'<rect width="{WIDTH}" height="{height}" rx="10" fill="{PAPER}"/>\n'
        f"{lines}\n</svg>\n"
    )
