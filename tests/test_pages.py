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
from test_server import BODY, FakeOllama, maker, wait_for

from sinavkampi import examroom, server, studio
from sinavkampi.config import Settings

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
