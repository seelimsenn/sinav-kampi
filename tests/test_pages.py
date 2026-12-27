"""The pages in a real browser: what only a layout engine can tell. Skipped without Playwright:

uv run --with playwright pytest tests/test_pages.py
"""

import socket
import threading
import time
from types import SimpleNamespace

import httpx
import pytest
import uvicorn
from pdf_fixtures import typst_pdf
from test_server import BODY, FakeOllama, Silent, chain_example, maker, wait_for

from sinavkampi import examroom, server, studio
from sinavkampi.config import Settings
from sinavkampi.store import Store

sync_api = pytest.importorskip("playwright.sync_api")

WIDTHS = [(1440, 900), (830, 1000), (390, 844)]


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as playwright:
        try:
            found = playwright.chromium.launch(channel="chrome")
        except sync_api.Error as error:
            pytest.skip(f"no Chrome to test with: {error.message.splitlines()[0]}")
        yield found
        found.close()


@pytest.fixture
def app(tmp_path, monkeypatch):
    """The app on a port of its own, with no model."""
    monkeypatch.setattr(studio, "check_question", lambda *a, **k: None)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    settings = Settings(tmp_path / "data", "small", "embed", "http://127.0.0.1:1", 0)
    made = server.create_app(settings, FakeOllama(), prepare=False)
    running = uvicorn.Server(uvicorn.Config(made, port=port, log_level="warning"))
    thread = threading.Thread(target=running.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 20
    while not running.started:
        assert time.monotonic() < deadline, "the server did not start"
        time.sleep(0.02)
    url = f"http://127.0.0.1:{port}"
    with httpx.Client(base_url=url) as client:
        yield SimpleNamespace(url=url, client=client, tmp=tmp_path)
    running.should_exit = True
    thread.join(10)


def shown(browser, app, path, width, height):
    page = browser.new_page(viewport={"width": width, "height": height}, locale="tr-TR")
    page.emulate_media(reduced_motion="reduce")
    page.goto(f"{app.url}/#{path}")
    return page


def overflow(page):
    return page.evaluate("document.documentElement.scrollWidth - innerWidth")


@pytest.mark.parametrize("width,height", WIDTHS)
def test_an_empty_desk_shows_the_app_and_where_to_start(browser, app, width, height):
    page = shown(browser, app, "/", width, height)
    button = page.get_by_role("button", name="PDF seç").first
    button.wait_for()
    assert button.bounding_box()["y"] + button.bounding_box()["height"] < height
    sample = page.locator(".welcome-show .sheet")
    assert sample.bounding_box()["y"] < height, "the sample page is not on the first screen"
    assert page.locator(".welcome-show .hl.on").count() > 0
    assert page.locator(".story .scene").count() > 3
    assert overflow(page) <= 0
    page.close()


@pytest.mark.parametrize("width,height", WIDTHS)
def test_nothing_of_the_tour_touches_the_edges(browser, app, width, height):
    page = shown(browser, app, "/tour", width, height)
    page.locator(".scene").first.wait_for()
    for heading in page.locator(".scene > h2").all():
        assert heading.bounding_box()["x"] > 12, heading.inner_text()
    for number in page.locator(".scene-number .figure").all():
        box = number.bounding_box()
        assert box["x"] + box["width"] < width - 12, number.inner_text()
    assert overflow(page) <= 0
    page.close()


def add(app):
    path = typst_pdf(app.tmp, BODY)
    with path.open("rb") as file:
        sent = app.client.post("/api/docs", files={"file": ("ders.pdf", file)})
    assert sent.is_success, sent.text
    doc_id = sent.json()["id"]
    read = lambda: app.client.get("/api/docs").json()[0]  # noqa: E731
    wait_for(read, lambda doc: doc["status"] == "ready")
    return doc_id


def make_exam(app, monkeypatch, doc_id, count):
    monkeypatch.setattr(examroom, "make", maker(*["choice"] * count))
    body = {"count": count, "level": "medium"}
    exam_id = app.client.post(f"/api/docs/{doc_id}/exams", json=body).json()["id"]
    url = f"/api/exams/{exam_id}"
    wait_for(lambda: app.client.get(url).json(), lambda e: e["status"] == "open")
    return exam_id


def test_fifteen_dots_stay_on_one_line_of_a_phone(browser, app, monkeypatch):
    doc_id = add(app)
    exam_id = make_exam(app, monkeypatch, doc_id, 15)
    page = shown(browser, app, f"/d/{doc_id}/test/{exam_id}", 390, 844)
    page.locator(".dot").nth(14).wait_for()
    assert len({round(dot.bounding_box()["y"]) for dot in page.locator(".dot").all()}) == 1
    page.get_by_role("radio").first.check()
    page.get_by_role("button", name="Kontrol et").click()
    page.get_by_role("button", name="Sınavı bitir").wait_for()
    assert page.locator(".foot").bounding_box()["height"] <= 100
    assert overflow(page) <= 0
    page.close()


def test_the_count_of_mistakes_falls_as_soon_as_one_is_put_right(browser, app, monkeypatch):
    doc_id = add(app)
    exam_id = make_exam(app, monkeypatch, doc_id, 2)
    question = app.client.get(f"/api/exams/{exam_id}").json()["questions"][0]
    right = "isabet"
    wrong = next(option for option in question["options"] if option != right)
    for position in (0, 1):
        url = f"/api/exams/{exam_id}/responses/{position}/check"
        assert app.client.post(url, json={"given": wrong}).status_code == 200
    app.client.post(f"/api/exams/{exam_id}/finish")
    page = shown(browser, app, f"/d/{doc_id}/missed", 1200, 900)
    count = page.locator("nav.flow sup")
    count.wait_for()
    before = int(count.inner_text())
    page.locator("article").first.get_by_role("radio", name=right).check()
    page.wait_for_function(
        "n => Number(document.querySelector('nav.flow sup')?.textContent ?? 0) === n",
        arg=before - 1,
    )
    page.close()


@pytest.mark.parametrize("place", ["/t/0", "/test", "/missed", ""])
def test_a_note_still_being_read_says_so_and_then_opens_by_itself(browser, app, place):
    """As after an update that reads the notes again, with a page of one of them open."""
    doc_id = add(app)
    store = Store(app.tmp / "data" / "sinav-kampi.db")
    store.update_document(doc_id, status="preparing", progress=0.4)
    page = shown(browser, app, f"/d/{doc_id}{place}", 1200, 900)
    page.get_by_role("heading", name="Belge hâlâ hazırlanıyor").wait_for()
    percent = page.get_by_text("Hazırlanıyor, %40")
    heading = page.get_by_role("heading", name="Belge hâlâ hazırlanıyor")
    for width, height in ((1200, 900), (390, 844)):
        page.set_viewport_size({"width": width, "height": height})
        bar = page.get_by_role("progressbar").bounding_box()
        assert heading.bounding_box()["y"] < percent.bounding_box()["y"] < bar["y"]
        assert bar["width"] > 200 and overflow(page) <= 0
    store.update_document(doc_id, progress=0.75)
    page.get_by_text("Hazırlanıyor, %75").wait_for()
    store.update_document(doc_id, status="ready", progress=1.0)
    drawn = {"/t/0": ".study .center h1", "/test": ".setup h1", "/missed": ".missed-list h1"}
    page.locator(drawn.get(place, ".study.overview")).wait_for()
    assert page.locator("#notices").inner_text() == ""
    assert page.evaluate("location.hash") == f"#/d/{doc_id}{place}"
    page.close()


@pytest.mark.parametrize("width,height", WIDTHS)
def test_a_step_names_the_line_of_the_note_and_opens_its_page(
    browser, app, width, height, monkeypatch
):
    monkeypatch.setattr(FakeOllama, "stream_json", Silent.stream_json)
    settings = SimpleNamespace(data_dir=app.tmp / "data")
    doc_id, topic = chain_example(app.client, settings, app.tmp)
    app.client.post(f"/api/docs/{doc_id}/ask", json={"question": "Örnek 1 nasıl çözülür?"})
    page = shown(browser, app, f"/d/{doc_id}/t/{topic}", width, height)
    for place in (".lesson", ".talk"):  # the lesson's solution, and the answer's
        lines = page.locator(f"{place} .came-from")
        lines.first.wait_for()
        assert [" ".join(line.inner_text().split()) for line in lines.all()] == [
            "0,14 = 0,2 · 0,7 (s. 1)",
            "0,22 = 0,2 · 0,7 + 0,8 · 0,1 (s. 1)",
        ]
    assert overflow(page) <= 0
    page.locator(".lesson .came-from button").first.click()
    page.locator(".side .sheet .hl").first.wait_for()
    assert page.locator(".side").get_by_text("Sayfa 1", exact=True).first.is_visible()
    if width > 1080:
        page.locator(".tools button[lang=en]").click()
        english = page.locator(".lesson .came-from").first
        page.wait_for_function("document.querySelector('.came-from').innerText.includes('p. 1')")
        assert "(p. 1)" in english.inner_text()
    page.close()
