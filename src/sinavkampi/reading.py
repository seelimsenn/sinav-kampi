"""Reads a PDF into cleaned page text and maps every stretch of that text back to the page.

PDFium gives characters with positions. Lines and paragraphs are rebuilt from those positions,
and each output character remembers the PDFium index it came from.
"""

import ctypes
import io
import math
import re
import threading
import unicodedata
from array import array
from bisect import insort
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

from sinavkampi.repair import LOOSE_ACCENTS, is_mojibake, repair
from sinavkampi.textnorm import lower
from sinavkampi.types import Page, PageStatus, Rect

VERSION = 2  # raise it when a change here would give a stored document other text
MAX_PAGES = 600
MAX_PAGE_CHARS = 50_000  # a dense printed page holds about a tenth of this
MAX_DOCUMENT_CHARS = 3_000_000
MIN_WIDTH, MAX_WIDTH = 200, 2400
MAX_HEIGHT = 10_000  # a crafted page can be thousands of times taller than it is wide

_MIN_LETTERS = 10
_A4_RATIO = 0.7071  # stands in for a page whose size is unknown
_DEVICE_SCALE = 100  # PDFium maps to whole device units, so ask for hundredths of a point
_MARGIN = 0.12  # share of the page height where running headers and footers live
_RUNNING_LENGTH = 200  # a longer line is not a running header
_NUMBER = re.compile(r"(?<!\d)\d{1,4}(?!\d)")
_PAGE_LABEL = re.compile(
    r"[\s\-–—|(\[]*(?:(?:sayfa|slayt|page|slide|s|p)\b[\s.:]*)?\d+"
    r"(?:\s*(?:/|\||of|-|–)\s*\d+)?[\s\-–—|)\].]*"
)
_LINE_SHIFT = 0.6  # a baseline move above this share of the font size starts a new line
_SIZE_JUMP = 1.18
_GAP_FACTOR = 1.25
_HEADING_GAP_FACTOR = 1.1  # a short opening line needs less extra space to stand alone
_SCRIPT_SIZE = 0.85  # raised or lowered text is at most this share of the size beside it
_RAISE = 0.2  # and a power sits at least this share of that size above the baseline
_SCRIPT_GAP = 0.15  # PDFium may report a space before a script that is not on the page
_NOT_RAISED, _RAISED, _SUPERSCRIPT_CHAR = 0, 1, 2
# Some equation fonts give their small glyphs the wrong code points, so that "x²" arrives as "x(".
# These characters give that away: the first ones no equation uses, the others none as a script.
_NEVER_IN_AN_EQUATION = frozenset('$&#"@')
_NEVER_A_SCRIPT = frozenset("!%*")
_GARBLE_SIGNS = 2  # on a page, before it is called garbled
_POWER_CHARS = frozenset("0123456789+−=()abcdefghijklmnopqrstuvwxyz")
_NOT_POWERS = frozenset("ªº™℠®©")  # raised by design
_ORDINALS = ("st", "nd", "rd", "th")
_LONG_WORD = re.compile(r"[^\W\d_]{4}$")  # digits raised after one are a footnote mark
_HYPHENS = ("-", "\u00ad", "\u2010")
_ENDINGS = (".", "!", "?", ":")
_LIST_ITEM = re.compile(r"(?:[•▪◦‣]|[-–—*] |\d{1,2}[.)] |[a-zA-Z]\) )")

# PDFium is not thread-safe: every call into it happens while holding this lock.
_LOCK = threading.RLock()
_CACHE_LOCK = threading.Lock()
_CACHE: dict[tuple, "_Layout"] = {}
_CACHE_SIZE = 2


class UnreadablePdf(ValueError):
    """The file cannot be used.

    `reason` is "not_pdf", "encrypted", "too_many_pages", "too_much_text" or "no_text" (not one
    page can be opened).
    """

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class _DamagedPage(UnreadablePdf):
    """This page cannot be opened or has no area; the others may be fine."""

    def __init__(self):
        super().__init__("no_text")


@dataclass
class _Line:
    direction: tuple[float, float]  # unit vector of the text on the displayed page
    baseline: float  # position across the text direction, growing downwards
    start: float  # position along the text direction
    end: float
    y: float  # height on the displayed page, 0 at the top
    sizes: list[float] = field(default_factory=list)  # sorted, so the median is always at hand
    last_size: float = 0.0
    chars: list[str] = field(default_factory=list)
    sources: list[int] = field(default_factory=list)  # PDFium index, -1 for an added space
    raised: list[int] = field(default_factory=list)  # per character, whether it is a power
    base: tuple[float, float] | None = None  # baseline and size of the last full-sized character

    @property
    def size(self) -> float:
        middle = len(self.sizes) // 2
        return (self.sizes[middle] + self.sizes[-middle - 1]) / 2

    @property
    def text(self) -> str:
        return "".join(self.chars)


@dataclass
class _RawPage:
    lines: list[_Line]
    boxes: dict[int, tuple[float, float, float, float]]  # by PDFium index, as page fractions
    has_image: bool
    ratio: float  # width / height as displayed
    char_count: int = 0
    damaged: bool = False


@dataclass
class _Layout:
    pages: list[Page]
    sources: list[array]  # per page, the PDFium index of every character of Page.text
    ratios: list[float]


# --- opening -------------------------------------------------------------------------------


@contextmanager
def _document(path: Path):
    """An open PdfDocument. Every further use of it must hold the lock."""
    with _LOCK:
        try:
            document = pdfium.PdfDocument(path)
        except pdfium.PdfiumError as error:
            locked = error.err_code in (pdfium_c.FPDF_ERR_PASSWORD, pdfium_c.FPDF_ERR_SECURITY)
            raise UnreadablePdf("encrypted" if locked else "not_pdf") from error
    try:
        yield document
    finally:
        with _LOCK:
            document.close()


@contextmanager
def _page(document, page_number: int):
    """One page, with the lock held while it is in use."""
    with _LOCK:
        if not 1 <= page_number <= len(document):
            raise IndexError(f"no page {page_number}")
        try:
            page = document[page_number - 1]
            try:
                if min(page.get_size()) <= 0:  # for example a crop box outside the page
                    raise _DamagedPage
                yield page
            finally:
                page.close()
        except pdfium.PdfiumError as error:
            raise _DamagedPage from error


# --- brackets drawn as shapes ---------------------------------------------------------------
# Office writes the tall brackets of its equations as filled outlines, not as characters, so
# "P(X ≥ 2)" would be read as "P X ≥ 2" and "(1 − p)^n" would change its meaning. Such an
# outline is recognised by its shape, and only together with the bracket that closes it.

_BRACKET_SEGMENTS = 200  # an outline of one or two brackets has far fewer
_PAIRS = {")": "(", "]": "["}


def _outlines(obj) -> list[tuple[bool, list[tuple[float, float]]]]:
    """(has curves, points) for every closed part of a path, in page space."""
    count = pdfium_c.FPDFPath_CountSegments(obj)
    if not 0 < count <= _BRACKET_SEGMENTS:
        return []
    matrix = obj.get_matrix()
    found: list[tuple[bool, list[tuple[float, float]]]] = []
    for i in range(count):
        segment = pdfium_c.FPDFPath_GetPathSegment(obj, i)
        x, y = ctypes.c_float(), ctypes.c_float()
        pdfium_c.FPDFPathSegment_GetPoint(segment, x, y)
        kind = pdfium_c.FPDFPathSegment_GetType(segment)
        if kind == pdfium_c.FPDF_SEGMENT_MOVETO or not found:
            found.append((False, []))
        curved, points = found[-1]
        points.append(matrix.on_point(x.value, y.value))
        found[-1] = (curved or kind == pdfium_c.FPDF_SEGMENT_BEZIERTO, points)
    return found


def _bracket(curved: bool, points: list[tuple[float, float]]) -> str:
    """Which bracket an outline draws, or "". `points` are as displayed."""
    xs, ys = [x for x, _ in points], [y for _, y in points]
    left, top, width, height = min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
    if not (width >= 1 and height >= 6 and 2.2 * width <= height <= 14 * width):
        return ""  # a letter, a rule or the border of a table
    if not curved:  # "[": the two arms end on the right, the back is one edge on the left
        if not 8 <= len(points) <= 10:
            return ""
        at_left = sum(x - left < 0.1 * width for x in xs)
        at_right = sum(left + width - x < 0.1 * width for x in xs)
        return "[" if at_right > at_left else "]" if at_left > at_right else ""
    middle = [x for x, y in points if abs((y - top) / height - 0.5) < 0.15]
    ends = [x for x, y in points if abs((y - top) / height - 0.5) > 0.38]
    if not middle or not ends:
        return ""
    if min(ends) - min(middle) > 0.3 * width:
        return "("
    return ")" if max(middle) - max(ends) > 0.3 * width else ""


def _brackets(page, transform) -> list[tuple[str, float, float]]:
    """(character, x, y of its middle) for every pair of brackets drawn on the page."""
    found = []
    for obj in page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_PATH], max_depth=1):
        fill, stroke = ctypes.c_int(), ctypes.c_int()
        if not pdfium_c.FPDFPath_GetDrawMode(obj, fill, stroke) or not fill.value or stroke.value:
            continue
        for curved, points in _outlines(obj):
            shown = [transform(x, y) for x, y in points]
            if kind := _bracket(curved, shown):
                xs, ys = [x for x, _ in shown], [y for _, y in shown]
                found.append(((min(xs) + max(xs)) / 2, min(ys), max(ys), kind))
    pairs, open_ = [], []
    for x, top, bottom, kind in sorted(found):
        if kind not in _PAIRS:
            open_.append((x, top, bottom, kind))
            continue
        for at in range(len(open_) - 1, -1, -1):
            left, high, low, opening = open_[at]
            if opening == _PAIRS[kind] and abs(high - top) < 1.5 and abs(low - bottom) < 1.5:
                pairs += [(opening, left, (top + bottom) / 2), (kind, x, (top + bottom) / 2)]
                del open_[at]
                break
    return pairs


def _write_brackets(
    lines: list["_Line"], boxes: dict, brackets, width: float, height: float
) -> None:
    """Put each bracket into the line it is drawn on, between the characters around it."""
    # From the right, so that brackets with nothing between them keep their order.
    for char, x, y in sorted(brackets, key=lambda bracket: -bracket[1]):
        near = [
            line
            for line in lines
            if line.direction[0] > 0.9 and abs(line.y * height - y) <= line.size
        ]
        if not near:
            continue
        # Two columns share their heights: take the line the bracket is on or beside.
        line = min(
            near,
            key=lambda line: (max(line.start - x, x - line.end, 0), abs(line.y * height - y)),
        )
        at = 0
        for i, source in enumerate(line.sources):
            if source in boxes and (boxes[source][0] + boxes[source][2]) / 2 * width < x:
                at = i + 1
        if char in "([" and 0 < at < len(line.chars) and line.chars[at] == " ":
            if line.chars[at - 1].isalnum():  # "P (X)" is one thing
                del line.chars[at], line.sources[at], line.raised[at]
            else:
                at += 1
        line.chars.insert(at, char)
        line.sources.insert(at, -1)
        line.raised.insert(at, _NOT_RAISED)


# --- characters and lines ------------------------------------------------------------------


def _device_transform(page, width: float, height: float):
    """A function from PDF user space to the displayed page (points, origin top left).

    PDFium applies the page rotation and crop box, so none of that is repeated here.
    """

    def probe(x, y):
        device_x, device_y = ctypes.c_int(), ctypes.c_int()
        size = (round(width * _DEVICE_SCALE), round(height * _DEVICE_SCALE))
        pdfium_c.FPDF_PageToDevice(page, 0, 0, *size, 0, x, y, device_x, device_y)
        return device_x.value / _DEVICE_SCALE, device_y.value / _DEVICE_SCALE

    origin, along_x, along_y = probe(0, 0), probe(1000, 0), probe(0, 1000)
    ax, ay = (along_x[0] - origin[0]) / 1000, (along_x[1] - origin[1]) / 1000
    bx, by = (along_y[0] - origin[0]) / 1000, (along_y[1] - origin[1]) / 1000

    def transform(x, y):
        return origin[0] + ax * x + bx * y, origin[1] + ay * x + by * y

    return transform


def _turned_round(codes: list[int]) -> bool:
    """Whether PDFium has given a line back to front. It does so when an equation font maps a
    large sign to a code point among the right-to-left scripts, and it then splits every math
    letter's surrogate pair the wrong way about."""
    return any(
        (0xDC00 <= code < 0xE000 and not (at and 0xD800 <= codes[at - 1] < 0xDC00))
        or (0x590 <= code < 0x900 and unicodedata.category(chr(code)) == "Cn")
        for at, code in enumerate(codes)
    )


def _in_reading_order(codes: list[int]):
    """The indices of the characters, with every turned line put back the right way."""
    start = 0
    for end in range(len(codes) + 1):
        if end == len(codes) or codes[end] in (0x0A, 0x0D):
            line = range(start, end)
            yield from reversed(line) if _turned_round(codes[start:end]) else line
            if end < len(codes):
                yield end
            start = end + 1


def _code_points(textpage):
    """(index, character) for every PDFium character, with surrogate pairs joined."""
    codes = [pdfium_c.FPDFText_GetUnicode(textpage, i) for i in range(textpage.count_chars())]
    order = list(_in_reading_order(codes))
    at = 0
    while at < len(order):
        index = order[at]
        code, width = codes[index], 1
        if 0xD800 <= code < 0xDC00 and at + 1 < len(order):
            low = codes[order[at + 1]]
            if 0xDC00 <= low < 0xE000:
                code = 0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00)
                width = 2
        if code in (0x02, 0xFFFE):  # PDFium's markers for a hyphen at the end of a line
            code = ord("-")
        yield index, chr(code)
        at += width


def _clean(char: str) -> str:
    """NFKC for one character; "" for control characters and unpaired surrogates."""
    if char.isspace():
        return " "
    if char != "\u00ad" and unicodedata.category(char).startswith("C"):
        return ""
    if char in LOOSE_ACCENTS:
        return char
    normal = unicodedata.normalize("NFKC", char)
    # Spacing accents decompose into "space + mark"; keep those as they are.
    return char if normal.startswith(" ") else normal


def _displayed_box(transform, left, bottom, right, top):
    first, second = transform(left, bottom), transform(right, top)
    return (
        min(first[0], second[0]),
        min(first[1], second[1]),
        max(first[0], second[0]),
        max(first[1], second[1]),
    )


def _glyph(textpage, index: int, transform):
    """Box, ink box, baseline origin, direction and size of a character, as displayed."""
    rect = pdfium_c.FS_RECTF()
    matrix = pdfium_c.FS_MATRIX()
    x, y = ctypes.c_double(), ctypes.c_double()
    left, right, bottom, top = (ctypes.c_double() for _ in range(4))
    if not (
        pdfium_c.FPDFText_GetLooseCharBox(textpage, index, rect)
        and pdfium_c.FPDFText_GetMatrix(textpage, index, matrix)
        and pdfium_c.FPDFText_GetCharOrigin(textpage, index, x, y)
        and pdfium_c.FPDFText_GetCharBox(textpage, index, left, right, bottom, top)
    ):
        return None
    box = _displayed_box(transform, rect.left, rect.bottom, rect.right, rect.top)
    ink = _displayed_box(transform, left.value, bottom.value, right.value, top.value)
    origin = transform(x.value, y.value)
    ahead = transform(x.value + matrix.a, y.value + matrix.b)
    length = math.dist(origin, ahead) or 1.0
    direction = ((ahead[0] - origin[0]) / length, (ahead[1] - origin[1]) / length)
    scale = math.hypot(matrix.c, matrix.d) or 1.0
    size = pdfium_c.FPDFText_GetFontSize(textpage, index) * scale
    return box, ink, origin, direction, abs(size) or 1.0


def _span(box, axis) -> tuple[float, float]:
    """The lowest and highest position of a box along an axis."""
    corners = [(box[i], box[j]) for i in (0, 2) for j in (1, 3)]
    values = [x * axis[0] + y * axis[1] for x, y in corners]
    return min(values), max(values)


def _script(line: _Line, baseline, size, ink, direction, letter_or_digit) -> tuple[bool, bool]:
    """Whether a character is set as a script, and whether it is raised like a power."""
    if line.base is None:
        return False, False  # nothing on this line yet for it to be a power of
    base_line, base_size = line.base
    small = size <= _SCRIPT_SIZE * base_size
    shift = base_line - baseline
    if small and abs(shift) >= 0.15 * base_size:
        return True, shift >= _RAISE * base_size
    # Some fonts have ready-made superscript glyphs: full size on paper, but floating and short.
    top, bottom = _span(ink, (-direction[1], direction[0]))
    floating = base_line - bottom >= _RAISE * base_size and bottom - top <= 0.65 * base_size
    return floating and letter_or_digit, floating and letter_or_digit


def _is_superscript_char(char: str, cleaned: str) -> bool:
    """Characters such as ² and ⁿ, which NFKC would turn into ordinary ones."""
    return (
        char not in _NOT_POWERS
        and unicodedata.decomposition(char).startswith("<super>")
        and set(cleaned) <= _POWER_CHARS
    )


def _continues(line: _Line, direction, baseline: float, start: float, size: float) -> bool:
    same_way = line.direction[0] * direction[0] + line.direction[1] * direction[1] > 0.9
    reach = max(size, line.size)
    return (
        same_way
        and abs(baseline - line.baseline) <= _LINE_SHIFT * reach
        and start >= line.end - reach  # further back means a new column or a wrapped line
    )


def _read_lines(page) -> _RawPage:
    width, height = page.get_size()
    transform = _device_transform(page, width, height)
    # PDFium orders characters by the displayed page, which scrambles some rotated pages.
    # Read them unrotated; the transform above already holds the real rotation.
    page.set_rotation(0)
    textpage = page.get_textpage()
    lines: list[_Line] = []
    boxes = {}
    space = False
    try:
        char_count = textpage.count_chars()
        if char_count > MAX_PAGE_CHARS:
            raise UnreadablePdf("too_much_text")
        for index, char in _code_points(textpage):
            cleaned = _clean(char)
            if cleaned == " ":
                space = True
                continue
            glyph = _glyph(textpage, index, transform) if cleaned else None
            if glyph is None:
                continue
            box, ink, origin, direction, size = glyph
            centre = ((box[0] + box[2]) / 2 / width, (box[1] + box[3]) / 2 / height)
            if not (0 <= centre[0] <= 1 and 0 <= centre[1] <= 1):
                continue  # cropped away, so nobody can see it
            boxes[index] = (box[0] / width, box[1] / height, box[2] / width, box[3] / height)
            baseline = origin[1] * direction[0] - origin[0] * direction[1]
            start, end = _span(box, direction)
            if not lines or not _continues(lines[-1], direction, baseline, start, size):
                lines.append(_Line(direction, baseline, start, end, centre[1]))
                space = False
            line = lines[-1]
            script, raised = _script(line, baseline, size, ink, direction, cleaned.isalnum())
            beside_script = script or (line.base is not None and line.last_size < line.base[1])
            if space and not (beside_script and start - line.end < _SCRIPT_GAP * size):
                line.chars.append(" ")
                line.sources.append(-1)
                line.raised.append(_NOT_RAISED)
            space = False
            if not script:
                line.base = (baseline, size)
            if _is_superscript_char(char, cleaned):
                kind = _SUPERSCRIPT_CHAR
            else:
                kind = _RAISED if raised and char not in _NOT_POWERS else _NOT_RAISED
            line.raised.extend([kind] * len(cleaned))
            line.end = end
            insort(line.sizes, size)
            line.last_size = size
            line.chars.extend(cleaned)
            line.sources.extend([index] * len(cleaned))
    finally:
        textpage.close()
    _write_brackets(lines, boxes, _brackets(page, transform), width, height)
    images = page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_IMAGE])
    has_image = next(images, None) is not None
    return _RawPage(lines, boxes, has_image, width / height, char_count)


# --- document-wide decisions ---------------------------------------------------------------


def _running_keys(line: _Line, page_number: int, body_size: float) -> set[str]:
    """What a margin line has in common with its copies on other pages.

    Only a page number may differ: a label such as "3 / 12", or one number that moves in step
    with the pages. "Örnek 1: P(A) = 0,3" and "Örnek 2: P(A) = 0,5" are two titles.
    """
    if _MARGIN <= line.y <= 1 - _MARGIN or len(line.chars) > _RUNNING_LENGTH:
        return set()
    text = lower(line.text).strip()
    if _PAGE_LABEL.fullmatch(text):
        return {re.sub(r"\d+", "#", text)}
    keys = {text}
    if line.size <= _SIZE_JUMP * body_size:  # larger text is a title, such as "Örnek 3"
        for match in _NUMBER.finditer(text):
            if text.startswith(":", match.end()):
                continue  # "Örnek 3:" names an example, not a page
            offset = int(match.group()) - page_number
            keys.add(f"{text[: match.start()]}#{offset}{text[match.end() :]}")
    return keys


def _drop_running_lines(pages: list[_RawPage]) -> None:
    """Remove margin lines that repeat, apart from the page number, on many pages."""
    sizes = [line.size for page in pages for line in page.lines]
    if not sizes:
        return
    body_size = median(sizes)
    keys = [
        [_running_keys(line, number, body_size) for line in page.lines]
        for number, page in enumerate(pages, start=1)
    ]
    seen = Counter(key for page_keys in keys for key in set().union(*page_keys))
    needed = max(3, math.ceil(0.3 * len(pages)))
    for page, page_keys in zip(pages, keys, strict=True):
        page.lines = [
            line
            for line, own in zip(page.lines, page_keys, strict=True)
            if all(seen[key] < needed for key in own)
        ]


def _pitch(previous: _Line, line: _Line) -> float:
    """Distance between two baselines, in font sizes. Negative when the text moves up."""
    return (line.baseline - previous.baseline) / max(previous.size, line.size)


def _paragraph_gap(pages: list[_RawPage]) -> float:
    """The pitch above which two lines belong to different paragraphs."""
    pitches = [
        pitch
        for page in pages
        for previous, line in zip(page.lines, page.lines[1:], strict=False)
        if 0 < (pitch := _pitch(previous, line)) < 4
    ]
    if not pitches:
        return 1.75
    typical = median(pitches)
    if len(pitches) < 5:
        typical = min(typical, 1.4)  # too few lines to tell line spacing from paragraph spacing
    return typical * _GAP_FACTOR


def _new_paragraph(previous: _Line, line: _Line, gap: float, opening: bool) -> bool:
    """`opening` says that `previous` is the first line of its paragraph."""
    small, large = sorted((previous.size, line.size))
    if large > small * _SIZE_JUMP or _LIST_ITEM.match(line.text):
        return True
    finished = previous.text.endswith(_ENDINGS)
    pitch = _pitch(previous, line)
    if pitch <= 0:
        return finished  # a new column continues the sentence unless it had ended
    indented = line.start > previous.start + 0.8 * line.size
    short = previous.end - previous.start < 0.8 * (line.end - line.start)
    if opening and short and not finished:  # a heading in about the body's size
        gap *= _HEADING_GAP_FACTOR / _GAP_FACTOR
    return pitch > gap or (finished and indented)


# --- page text -----------------------------------------------------------------------------


def _is_power(before: str, run: str, kind: int) -> bool:
    if not before or not (before[-1].isalnum() or before[-1] in ")]}′"):
        return False  # line start, or a footnote mark after punctuation
    if not any(c.isalnum() for c in run):
        return False  # primes and the like
    if run.lower() in _ORDINALS and before[-1].isdigit():
        return False
    return kind == _SUPERSCRIPT_CHAR or not (run.isdigit() and _LONG_WORD.search(before[-4:]))


def _mark_powers(line: _Line) -> tuple[str, list[int]]:
    """The line's text with "^" before powers: "2^n", "p^(n−k)". Added characters map to -1."""
    text, sources = "", []
    at = 0
    while at < len(line.chars):
        end = at + 1
        if line.raised[at]:
            while end < len(line.chars) and (line.raised[end] or line.chars[end] == " "):
                end += 1
            while line.chars[end - 1] == " ":
                end -= 1
        run, index = "".join(line.chars[at:end]), line.sources[at:end]
        if line.raised[at] and _is_power(text, run, line.raised[at]):
            if len(run) > 1 and not (run.startswith("(") and run.endswith(")")):
                run, index = f"({run})", [-1, *index, -1]
            run, index = f"^{run}", [-1, *index]
        text += run
        sources += index
        at = end
    return text, sources


def _splits_word(text: list[str], following: str) -> bool:
    return (
        len(text) > 1
        and text[-1] in _HYPHENS
        and text[-2].isalpha()
        and following[:1].isalpha()
        and following[0] == lower(following[0])
    )


def _join_lines(lines: list[_Line], gap: float, mojibake: bool) -> tuple[str, array]:
    text: list[str] = []
    sources: list[int] = []
    previous = None
    opening = True
    for line in lines:
        fixed, index = repair(*_mark_powers(line), mojibake=mojibake)
        if previous is not None:
            opening = _new_paragraph(previous, line, gap, opening)
            if opening:
                text += "\n\n"
                sources += [-1, -1]
            elif _splits_word(text, fixed):
                del text[-1], sources[-1]
            elif not (text and text[-1] in _HYPHENS):
                text.append(" ")
                sources.append(-1)
        text += fixed
        sources += index
        previous = line
    # Soft hyphens that did not end a line are invisible and only get in the way.
    kept = [(c, s) for c, s in zip(text, sources, strict=True) if c != "\u00ad"]
    return "".join(c for c, _ in kept), array("i", (s for _, s in kept))


def _status(text: str, page: _RawPage) -> PageStatus:
    if sum(c.isalpha() for c in text) >= _MIN_LETTERS:
        return "text"
    # A damaged page is reported like a scanned one: it exists, but its text cannot be read.
    return "scanned" if page.has_image or page.damaged else "empty"


def _read_page(document, number: int) -> _RawPage:
    try:
        with _page(document, number) as page:
            raw = _read_lines(page)
    except _DamagedPage:
        return _RawPage([], {}, has_image=False, ratio=_A4_RATIO, damaged=True)
    raw.boxes.clear()  # only highlighting needs them, and they are large
    return raw


def _build_layout(path: Path) -> _Layout:
    raw = []
    with _document(path) as document:
        with _LOCK:
            count = len(document)
        if count > MAX_PAGES:
            raise UnreadablePdf("too_many_pages")
        # One page at a time, so rendering another document does not wait for all of this one.
        for number in range(1, count + 1):
            raw.append(_read_page(document, number))
            if sum(page.char_count for page in raw) > MAX_DOCUMENT_CHARS:
                raise UnreadablePdf("too_much_text")
    if all(page.damaged for page in raw):
        raise UnreadablePdf("no_text")
    _drop_running_lines(raw)
    gap = _paragraph_gap(raw)
    mojibake = is_mojibake("\n".join(line.text for page in raw for line in page.lines))
    layout = _Layout([], [], [page.ratio for page in raw])
    for number, page in enumerate(raw, start=1):
        text, sources = _join_lines(page.lines, gap, mojibake)
        layout.pages.append(Page(number, text, _status(text, page)))
        layout.sources.append(sources)
    return layout


def _layout(path: Path) -> _Layout:
    """The layout of a file, kept for the last few files because highlighting needs it often."""
    stat = Path(path).stat()
    key = (str(path), stat.st_mtime_ns, stat.st_size)
    with _CACHE_LOCK:
        cached = _CACHE.get(key)
    layout = cached or _build_layout(path)
    with _CACHE_LOCK:
        _CACHE.pop(key, None)  # re-inserting keeps the dict in order of last use
        _CACHE[key] = layout
        while len(_CACHE) > _CACHE_SIZE:
            del _CACHE[next(iter(_CACHE))]
        return layout


# --- public --------------------------------------------------------------------------------


def read_pdf(path: Path) -> list[Page]:
    """Cleaned text of every page. Raises UnreadablePdf."""
    return list(_layout(path).pages)


def page_ratios(path: Path) -> list[float]:
    """Width divided by height of every page as displayed, rotation and crop box applied."""
    return list(_layout(path).ratios)


def highlight_rects(path: Path, page_number: int, start: int, end: int) -> list[Rect]:
    """One box per printed line covering page.text[start:end] on the displayed page."""
    layout = _layout(path)
    if not 1 <= page_number <= len(layout.pages):
        raise IndexError(f"no page {page_number}")
    wanted = {s for s in layout.sources[page_number - 1][max(start, 0) : max(end, 0)] if s >= 0}
    with _document(path) as document, _page(document, page_number) as page:
        raw = _read_lines(page)
    rects = []
    for line in raw.lines:
        boxes = [raw.boxes[s] for s in dict.fromkeys(line.sources) if s in wanted]
        if boxes:
            left, top = (max(min(b[i] for b in boxes), 0.0) for i in (0, 1))
            right, bottom = (min(max(b[i] for b in boxes), 1.0) for i in (2, 3))
            rects.append(Rect(left, top, right - left, bottom - top))
    return rects


def render_page(path: Path, page_number: int, width: int) -> bytes:
    """The page as a PNG, `width` pixels wide (clamped to 200..2400)."""
    width = min(max(width, MIN_WIDTH), MAX_WIDTH)
    with _document(path) as document, _page(document, page_number) as page:
        page_width, page_height = page.get_size()
        # PDFium rounds pixel sizes up, so aim just under the requested width.
        scale = min((width - 0.001) / page_width, MAX_HEIGHT / page_height)
        bitmap = page.render(scale=scale)
        image = bitmap.to_pil().convert("RGB")
        bitmap.close()
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


# --- equations that cannot be trusted -----------------------------------------------------


def garbled_pages(path: Path) -> list[int]:
    """The pages on which some superscripts and subscripts are wrong in the file itself. Nothing
    can put them right, so whoever reads a formula from such a page has to be told."""
    found = []
    with _document(path) as document:
        with _LOCK:
            count = len(document)
        for number in range(1, count + 1):
            try:
                with _page(document, number) as page:
                    if _garble_signs(page) >= _GARBLE_SIGNS:
                        found.append(number)
            except _DamagedPage:
                continue
    return found


def _garble_signs(page) -> int:
    textpage = page.get_textpage()
    try:
        if textpage.count_chars() > MAX_PAGE_CHARS:
            return 0
        chars = []  # (character, size) of everything set in an equation font
        font, flags = ctypes.create_string_buffer(128), ctypes.c_int()
        for index, char in _code_points(textpage):
            if char.isspace():
                continue
            pdfium_c.FPDFText_GetFontInfo(textpage, index, font, len(font), flags)
            if b"Math" not in font.value:
                continue
            matrix = pdfium_c.FS_MATRIX()
            pdfium_c.FPDFText_GetMatrix(textpage, index, matrix)
            scale = math.hypot(matrix.c, matrix.d) or 1.0
            chars.append((char, pdfium_c.FPDFText_GetFontSize(textpage, index) * scale))
    finally:
        textpage.close()
    full = max((size for _, size in chars), default=0)
    return sum(
        char in _NEVER_IN_AN_EQUATION or (char in _NEVER_A_SCRIPT and size <= _SCRIPT_SIZE * full)
        for char, size in chars
    )
