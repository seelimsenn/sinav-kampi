import io
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import process_time
from types import SimpleNamespace

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
import pytest
from pdf_fixtures import (
    cropped_copy,
    encrypted_pdf,
    image_pdf,
    plain_pdf,
    rotated_copy,
    typst_pdf,
)
from PIL import Image

from sinavkampi import reading
from sinavkampi.reading import UnreadablePdf, highlight_rects, page_ratios, read_pdf, render_page

LESSON = r"""
#set text(hyphenate: true)
= Koşullu Olasılık

Koşullu olasılık çalışmalarında olasılıkların hesaplanması, örneklendirilmesi ve
değerlendirilmesi önemlidir. Efficient office staff find fluffy waffles affordable.

Şiir ığdır ÇÖĞÜŞ İstanbul. Değişkenlerin bağımsızlığı araştırılmaktadır ve sonuçlar
karşılaştırılmaktadır. Son cümle burada biter.
"""


@pytest.fixture
def lesson(tmp_path):
    return typst_pdf(tmp_path, LESSON, width=220)


def raw_chars(path):
    """What PDFium itself reports: the text and the tight box of every character."""
    document = pdfium.PdfDocument(path)
    page = document[0]
    textpage = page.get_textpage()
    count = textpage.count_chars()
    text = "".join(chr(pdfium_c.FPDFText_GetUnicode(textpage, i)) for i in range(count))
    boxes = [textpage.get_charbox(i) for i in range(count)]
    media = page.get_mediabox()
    crop = page.get_cropbox()
    rotation = page.get_rotation()
    document.close()
    return text, boxes, (crop if crop else media), rotation


def displayed(point, box, rotation):
    """User-space point to page fractions, worked out independently of the code under test."""
    left, bottom, right, top = box
    fx = (point[0] - left) / (right - left)
    fy = (point[1] - bottom) / (top - bottom)
    return {0: (fx, 1 - fy), 90: (fy, fx), 180: (1 - fx, fy), 270: (1 - fy, 1 - fx)}[rotation]


def centres(path, start, length):
    _, boxes, box, rotation = raw_chars(path)
    out = []
    for left, bottom, right, top in boxes[start : start + length]:
        if right > left:
            out.append(displayed(((left + right) / 2, (bottom + top) / 2), box, rotation))
    return out


def inside(point, rects):
    return any(r.x <= point[0] <= r.x + r.w and r.y <= point[1] <= r.y + r.h for r in rects)


def find(page, phrase):
    start = page.text.index(phrase)
    return start, start + len(phrase)


def assert_covers(path, page, phrase, raw_phrase=None, outside=None):
    rects = highlight_rects(path, page.number, *find(page, phrase))
    raw = raw_chars(path)[0]
    raw_phrase = raw_phrase or phrase
    points = centres(path, raw.index(raw_phrase), len(raw_phrase))
    assert points
    assert all(inside(p, rects) for p in points), (phrase, rects)
    if outside:
        assert not any(inside(p, rects) for p in centres(path, raw.index(outside), len(outside)))
    return rects


def test_text_is_clean(lesson):
    [page] = read_pdf(lesson)
    assert page.status == "text"
    assert page.text.startswith("Koşullu Olasılık\n\nKoşullu olasılık çalışmalarında olasılıkların")
    assert "örneklendirilmesi ve değerlendirilmesi önemlidir." in page.text
    assert "Efficient office staff find fluffy waffles affordable." in page.text
    assert "\n\nŞiir ığdır ÇÖĞÜŞ İstanbul." in page.text
    assert not set(page.text) & {"\x02", "\r", "\xad", "\ufffe"}
    assert "\n" not in page.text.replace("\n\n", "")


def test_lesson_really_has_hyphenated_lines(lesson):
    assert "\x02" in raw_chars(lesson)[0]


@pytest.mark.parametrize("phrase", ["Koşullu Olasılık", "office", "ÇÖĞÜŞ", "waffles", "cümle"])
def test_highlight_covers_the_characters(lesson, phrase):
    [page] = read_pdf(lesson)
    assert_covers(lesson, page, phrase)


def test_highlight_does_not_spill_onto_neighbours(lesson):
    [page] = read_pdf(lesson)
    assert_covers(lesson, page, "ığdır", outside="İstanbul")


def test_highlight_across_a_hyphenated_break(lesson):
    [page] = read_pdf(lesson)
    raw = raw_chars(lesson)[0]
    split = raw.index("\x02")
    left = raw[:split].split()[-1]
    right = raw[split + 1 :].split()[0]
    rects = highlight_rects(lesson, 1, *find(page, left + right))
    assert len(rects) == 2
    points = centres(lesson, raw.index(left + "\x02"), len(left))
    points += centres(lesson, split + 1, len(right))
    assert all(inside(p, rects) for p in points)
    assert rects[0].y < rects[1].y


def test_highlight_of_a_sentence_has_one_box_per_line(lesson):
    [page] = read_pdf(lesson)
    start, end = find(page, "Değişkenlerin bağımsızlığı araştırılmaktadır ve sonuçlar")
    rects = highlight_rects(lesson, 1, start, end)
    assert len(rects) >= 2
    assert [r.y for r in rects] == sorted(r.y for r in rects)


def dark_pixels(path, width=600):
    image = Image.open(io.BytesIO(render_page(path, 1, width))).convert("L")
    w, h = image.size
    pixels = image.load()
    return [
        ((x + 0.5) / w, (y + 0.5) / h) for y in range(h) for x in range(w) if pixels[x, y] < 128
    ]


@pytest.mark.parametrize("variant", ["plain", 90, 180, 270, "crop", "crop-rotated"])
def test_highlighting_everything_covers_the_ink(lesson, variant):
    path = lesson
    if variant in ("crop", "crop-rotated"):
        path = cropped_copy(path, (15, 20, 205, 385))
    if variant == "crop-rotated":
        path = rotated_copy(path, 90)
    elif isinstance(variant, int):
        path = rotated_copy(path, variant)
    [page] = read_pdf(path)
    assert page.text == read_pdf(lesson)[0].text
    rects = highlight_rects(path, 1, 0, len(page.text))
    ink = dark_pixels(path)
    # hyphens dropped from the text are the only ink allowed outside the boxes
    assert sum(inside(p, rects) for p in ink) / len(ink) > 0.985
    assert_covers(path, page, "waffles", outside="staff")


def test_sideways_drawn_text_shown_upright_by_rotation(tmp_path):
    body = (
        "#place(center + horizon, rotate(-90deg, reflow: true, block(width: 160pt)["
        "Yan sayfada ilk paragraf olasılıkların hesaplanmasını anlatır ve devam eder.]))\n"
    )
    path = rotated_copy(typst_pdf(tmp_path, body), 90)
    [page] = read_pdf(path)
    assert page.text == (
        "Yan sayfada ilk paragraf olasılıkların hesaplanmasını anlatır ve devam eder."
    )
    rects = assert_covers(path, page, "paragraf", outside="Yan")
    assert all(r.w > r.h for r in rects)


def test_math_letters_become_plain_letters(tmp_path):
    path = typst_pdf(tmp_path, "Toplam $x + y = z$ olarak yazılır ve sonra devam eder.\n")
    [page] = read_pdf(path)
    assert "x + y = z olarak" in page.text
    rects = highlight_rects(path, 1, *find(page, "y = z"))
    assert len(rects) == 1 and rects[0].w > 0


def test_loose_accents_and_mojibake_keep_the_map(tmp_path):
    path = typst_pdf(
        tmp_path,
        "Bu c¸ok g¨uzel bir örnek metindir.\n\n"
        "Olasýlýk hesabý için þu kural kullanýlýr ve baðýmsýz olaylarýn çarpýmý alýnýr.\n",
    )
    [page] = read_pdf(path)
    assert "çok güzel" in page.text
    assert "Olasılık hesabı için şu kural" in page.text
    assert "bağımsız" in page.text
    assert_covers(path, page, "kural", outside="Bu")


def test_two_columns_read_one_after_the_other(tmp_path):
    path = typst_pdf(
        tmp_path,
        "#set page(columns: 2)\n"
        "Birinci sütun cümlesi burada başlar ve burada biter.\n#colbreak()\n"
        "İkinci sütun cümlesi ayrı okunur ve karışmaz.\n",
    )
    [page] = read_pdf(path)
    assert "burada başlar ve burada biter." in page.text
    assert page.text.index("Birinci") < page.text.index("biter.") < page.text.index("İkinci")
    rects = highlight_rects(path, 1, *find(page, "burada biter."))
    assert all(r.x + r.w < 0.5 for r in rects)


def test_repeated_headers_footers_and_page_numbers_are_removed(tmp_path):
    body = (
        "#set page(header: [Olasılık Ders Notları], "
        "footer: context [Sayfa #counter(page).display()])\n"
        + "#pagebreak()\n".join(
            f"Bu sayfanın kendi konusu {word} üzerinedir.\n"
            for word in ["kümeler", "sayma", "bayes", "varyans"]
        )
    )
    pages = read_pdf(typst_pdf(tmp_path, body))
    assert [p.text for p in pages][1] == "Bu sayfanın kendi konusu sayma üzerinedir."
    assert not any("Sayfa " in p.text or "Ders Notları" in p.text for p in pages)


def test_picture_page_is_scanned_and_blank_page_is_empty(tmp_path):
    assert read_pdf(image_pdf(tmp_path))[0].status == "scanned"
    blank = read_pdf(typst_pdf(tmp_path, "#v(1pt)\n"))[0]
    assert (blank.status, blank.text) == ("empty", "")


@pytest.mark.parametrize(
    ("make", "reason"),
    [
        (lambda tmp: encrypted_pdf(tmp), "encrypted"),
        (lambda tmp: _write(tmp, b"this is not a pdf"), "not_pdf"),
        (lambda tmp: _write(tmp, b""), "not_pdf"),
        (lambda tmp: _many_pages(tmp, 601), "too_many_pages"),
    ],
)
def test_unreadable_files_say_why(tmp_path, make, reason):
    with pytest.raises(UnreadablePdf) as error:
        read_pdf(make(tmp_path))
    assert error.value.reason == reason


def _write(tmp_path, data):
    path = tmp_path / "bad.pdf"
    path.write_bytes(data)
    return path


def _many_pages(tmp_path, count):
    document = pdfium.PdfDocument.new()
    for _ in range(count):
        document.new_page(100, 100)
    path = tmp_path / "long.pdf"
    document.save(path)
    document.close()
    return path


@pytest.mark.parametrize(("asked", "given"), [(50, 200), (600, 600), (9000, 2400)])
def test_render_width_is_clamped(lesson, asked, given):
    png = render_page(lesson, 1, asked)
    assert Image.open(io.BytesIO(png)).width == given


def test_render_of_an_absurdly_tall_page_is_bounded(tmp_path):
    path = typst_pdf(tmp_path, "uzun\n", width=70, height=14000)
    assert Image.open(io.BytesIO(render_page(path, 1, 2400))).height <= 10000


def test_missing_page_is_an_index_error(lesson):
    with pytest.raises(IndexError):
        render_page(lesson, 2, 600)
    with pytest.raises(IndexError):
        highlight_rects(lesson, 0, 0, 5)


def test_calls_from_many_threads_agree(lesson):
    expected = read_pdf(lesson)
    with ThreadPoolExecutor(4) as pool:
        assert all(r == expected for r in pool.map(read_pdf, [lesson] * 8))
        assert all(pool.map(lambda _: render_page(lesson, 1, 300), range(8)))


def test_other_calls_get_their_turn_while_a_long_file_is_read(tmp_path, lesson, monkeypatch):
    body = "#pagebreak()\n".join(["Uzun belgenin bir sayfası burada durur."] * 30)
    long = typst_pdf(tmp_path, body, name="long")
    reading_one_page = reading._read_lines
    started, rendered = Event(), Event()

    def slow(page):
        started.set()
        rendered.wait(0.05)  # lets the other thread ask for the lock between two pages
        return reading_one_page(page)

    monkeypatch.setattr(reading, "_read_lines", slow)
    with ThreadPoolExecutor(2) as pool:
        job = pool.submit(read_pdf, long)
        started.wait(5)
        assert render_page(lesson, 1, 300)
        rendered.set()
        assert not job.done()
        assert len(job.result()) == 30


def test_first_line_indent_separates_paragraphs(tmp_path):
    body = (
        "#set par(first-line-indent: (amount: 1.5em, all: true), spacing: 0.65em)\n"
        "İlk paragraf birkaç satır sürecek kadar uzun tutulmuştur ve noktayla biter.\n\n"
        "İkinci paragraf girinti ile başlar ve o da birkaç satır boyunca devam eder.\n"
    )
    [page] = read_pdf(typst_pdf(tmp_path, body, width=220))
    assert "noktayla biter.\n\nİkinci paragraf" in page.text


def test_page_ratios_are_of_the_page_as_displayed(tmp_path, lesson):
    assert page_ratios(lesson) == [pytest.approx(220 / 400)]
    assert page_ratios(rotated_copy(lesson, 90)) == [pytest.approx(400 / 220)]
    cropped = cropped_copy(lesson, (10, 0, 210, 100))
    assert page_ratios(cropped) == [pytest.approx(2.0)]
    assert page_ratios(rotated_copy(cropped, 270)) == [pytest.approx(0.5)]


def test_a_subheading_in_nearly_body_size_stays_on_its_own(tmp_path):
    body = (
        "#set par(leading: 0.65em, spacing: 1.2em)\n"
        "Bu paragraf gövde satır aralığını belli edecek kadar uzundur ve birkaç satıra yayılır, "
        "böylece olağan satır aralığı ölçülebilir ve sonraki başlıkla karıştırılmaz.\n\n"
        "#block(below: 0.85em, text(size: 10.4pt)[Sıralı seçim])\n"
        "Birbirinden farklı nesneler bir sıraya pek çok farklı biçimde dizilebilir ve sayılır.\n"
    )
    [page] = read_pdf(typst_pdf(tmp_path, body, width=220))
    assert "\n\nSıralı seçim\n\nBirbirinden" in page.text


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("Toplam $2^n$ olay vardır.", "Toplam 2^n olay vardır."),
        ("Sonuç $(1-p)^(n-k)$ olarak kalır.", "p)^(n−k) olarak"),
        ("Alan $x^2$ ile bulunur.", "Alan x^2 ile"),
        ("Alan 5 m² kadar ve 2ⁿ olay, pᵏ⁻¹ çarpanı.", "5 m^2 kadar ve 2^n olay, p^(k−1) çarpanı."),
        ("Burada 2#super[n] olay vardır.", "Burada 2^n olay"),
        ("Burada 2#super(typographic: false)[n+1] olay vardır.", "Burada 2^(n+1) olay"),
        ("İndis $x_1$ burada değişmez kalır.", "İndis x1 burada"),
    ],
)
def test_powers_are_written_with_a_caret(tmp_path, source, expected):
    [page] = read_pdf(typst_pdf(tmp_path, source + "\n"))
    assert expected in page.text


@pytest.mark.parametrize(
    "source",
    [
        "#super[1] Dipnot satır başında durur.",
        "¹ Dipnot satır başında durur.",
        "Bu bir olasılık#super[1] tanımıdır.",
        "Bu cümle burada biter.#super[2]",
        "The 1#super[st] and 4#super[th] items.",
        "Tümleyen $A'$ olayı ve 25º açı, Marka™ adı.",
    ],
)
def test_footnotes_ordinals_and_primes_are_not_powers(tmp_path, source):
    [page] = read_pdf(typst_pdf(tmp_path, source + "\n"))
    assert "^" not in page.text


def test_highlight_of_a_formula_covers_the_raised_characters(tmp_path):
    path = typst_pdf(tmp_path, "Toplam $2^n$ olay vardır.\n")
    [page] = read_pdf(path)
    rects = highlight_rects(path, 1, *find(page, "2^n"))
    raw = raw_chars(path)[0]
    exponent = max(i for i, c in enumerate(raw) if c == "\udc5b")  # low half of math italic n
    points = centres(path, raw.index("2"), 1) + centres(path, exponent - 1, 1)
    assert len(rects) == 1 and len(points) == 2
    assert all(inside(p, rects) for p in points)


# damaged and oversized files


def test_a_page_without_any_area_is_left_out(tmp_path, lesson):
    path = _with_first_page_cropped_away(tmp_path, lesson)
    damaged, good = read_pdf(path)
    assert (damaged.text, damaged.status) == ("", "scanned")
    assert "Koşullu" in good.text
    assert all(ratio > 0 for ratio in page_ratios(path))
    with pytest.raises(UnreadablePdf):
        render_page(path, 1, 600)
    assert render_page(path, 2, 600)


def _with_first_page_cropped_away(tmp_path, lesson):
    source = pdfium.PdfDocument(lesson)
    document = pdfium.PdfDocument.new()
    document.import_pages(source)
    document.import_pages(source)
    document[0].set_cropbox(1000, 1000, 1100, 1100)
    path = tmp_path / "cropped-away.pdf"
    document.save(path)
    document.close()
    source.close()
    return path


def test_a_page_that_cannot_be_opened_does_not_lose_the_others(tmp_path):
    pages = read_pdf(plain_pdf(tmp_path, declared_pages=3))
    assert [page.number for page in pages] == [1, 2, 3]
    assert [page.status for page in pages] == ["text", "scanned", "scanned"]
    assert "Merhaba" in pages[0].text


def test_a_file_without_one_usable_page_says_so(tmp_path):
    path = plain_pdf(tmp_path, page_extra="/CropBox [1000 1000 1100 1100]")
    with pytest.raises(UnreadablePdf) as error:
        read_pdf(path)
    assert error.value.reason == "no_text"


def test_a_very_long_line_is_read_in_linear_time(tmp_path):
    def seconds(length):
        content = f"BT /F1 0.02 Tf 1 100 Td ({'olasi' * (length // 5)}) Tj ET"
        path = plain_pdf(tmp_path, content, media="0 0 2000 200", name=f"line{length}")
        start = process_time()
        [page] = read_pdf(path)
        assert len(page.text) == length
        return process_time() - start

    seconds(100)  # warm up
    assert seconds(16_000) < 9 * seconds(4_000)  # quadratic work would need about 16 times


@pytest.mark.parametrize(
    ("limit", "pages", "fits"),
    [("MAX_PAGE_CHARS", 1, 60), ("MAX_DOCUMENT_CHARS", 2, 120)],
)
def test_too_much_text_is_refused(tmp_path, monkeypatch, limit, pages, fits):
    body = "#pagebreak()\n".join(["abcdefghij" * 6] * pages)
    path = typst_pdf(tmp_path, body, width=600)
    monkeypatch.setattr(reading, limit, fits)
    assert len(read_pdf(path)) == pages
    reading._CACHE.clear()
    monkeypatch.setattr(reading, limit, fits - 1)
    with pytest.raises(UnreadablePdf) as error:
        read_pdf(path)
    assert error.value.reason == "too_much_text"


# running headers


def _slides(tmp_path, titles, top="", size="10pt"):
    body = "#pagebreak()\n".join(
        f"#place(top, dy: -20pt, text(size: {size})[{title}])\n#v(80pt)\n"
        f"Bu sayfa {word} konusunu birkaç kelimeyle anlatır ve biter.\n"
        for title, word in zip(titles, ["zar", "para", "kart", "torba", "çark"], strict=False)
    )
    return [page.text for page in read_pdf(typst_pdf(tmp_path, top + body))]


def test_titles_that_differ_only_in_numbers_are_kept(tmp_path):
    titles = [f"Örnek {n}: P(A) = 0,{7 - n}" for n in range(1, 6)]
    texts = _slides(tmp_path, titles)
    assert all(title in text for title, text in zip(titles, texts, strict=True))


def test_a_number_followed_by_a_colon_is_not_a_page_number(tmp_path):
    titles = [f"Örnek {n}: P(A) = 0,3" for n in range(1, 6)]  # in the body's size
    texts = _slides(tmp_path, titles)
    assert all(title in text for title, text in zip(titles, texts, strict=True))


def test_numbered_titles_in_step_with_the_pages_are_kept(tmp_path):
    texts = _slides(tmp_path, [f"Örnek {n}" for n in range(1, 6)], size="16pt")
    assert [f"Örnek {n}" in text for n, text in enumerate(texts, start=1)] == [True] * 5


@pytest.mark.parametrize(
    "titles",
    [
        [f"Olasılık Ders Notları {n + 11}" for n in range(1, 6)],
        [f"Hafta 3, sayfa {n}" for n in range(1, 6)],
        ["1 / 9", "1 / 9", "2 / 9", "4 / 9", "4 / 9"],  # overlays repeat a slide number
        [f"Sayfa {n}" for n in (3, 3, 4, 8, 9)],
    ],
)
def test_page_numbers_in_running_lines_are_removed(tmp_path, titles):
    texts = _slides(tmp_path, titles)
    assert all(text.startswith("Bu sayfa") for text in texts)


def bracket_shape(x, towards):
    """A filled outline like the tall brackets of an equation: `towards` -1 is "(", 1 is ")"."""

    def at(dx):
        return x + towards * dx

    return (
        f"{at(0)} 112 m {at(2)} 110 {at(3)} 107 {at(3)} 104 c {at(3)} 101 {at(2)} 98 {at(0)} 96 c "
        f"{at(-1)} 96 l {at(1)} 99 {at(1.5)} 101 {at(1.5)} 104 c "
        f"{at(1.5)} 107 {at(1)} 109 {at(-1)} 112 c f "
    )


def line_of(tmp_path, *shapes, name):
    words = "BT /F1 12 Tf 20 100 Td (P) Tj ET BT /F1 12 Tf 38 100 Td (x) Tj ET "
    [page] = read_pdf(plain_pdf(tmp_path, words + "".join(shapes), name=name))
    return page.text


def test_brackets_drawn_as_shapes_are_read(tmp_path):
    both = (bracket_shape(33, -1), bracket_shape(48, 1))
    assert line_of(tmp_path, *both, name="pair") == "P(x)"
    # Alone, such a shape may be anything; a rule is no bracket at all.
    assert line_of(tmp_path, bracket_shape(33, -1), name="single") == "P x"
    rules = "30 96 0.5 16 re f 48 96 0.5 16 re f "
    assert line_of(tmp_path, rules, name="rules") == "P x"


@pytest.mark.parametrize(
    "codes",
    [
        [0x66, 0x28, 0xD835, 0xDC65, 0xD835, 0xDC66, 0x0D, 0x0A, 0x41],
        # The first line as PDFium gives it when it has turned it round.
        [0xDC66, 0xD835, 0xDC65, 0xD835, 0x28, 0x66, 0x0D, 0x0A, 0x41],
    ],
)
def test_a_line_that_comes_back_to_front_is_put_right(monkeypatch, codes):
    monkeypatch.setattr(reading.pdfium_c, "FPDFText_GetUnicode", lambda _, i: codes[i])
    page = SimpleNamespace(count_chars=lambda: len(codes))
    text = "".join(char for _, char in reading._code_points(page))
    assert text == "f(\U0001d465\U0001d466\r\nA"


@pytest.mark.parametrize(
    ("small", "font", "pages"),
    [
        ("$&", "CambriaMath", [1]),  # no equation is written with these
        ("!%", "CambriaMath", [1]),  # nor are these ever a superscript
        ("23", "CambriaMath", []),
        ("$&", "Helvetica", []),  # prices in running text are fine
    ],
)
def test_pages_with_wrongly_coded_superscripts_are_named(tmp_path, small, font, pages):
    content = f"BT /F1 12 Tf 20 100 Td (x) Tj /F1 7 Tf 8 5 Td ({small}) Tj ET"
    path = plain_pdf(tmp_path, content, font=font)
    assert reading.garbled_pages(path) == pages
