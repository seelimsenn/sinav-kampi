"""Takes the README's pictures from the real app, the real model and the sample note.

Needs Google Chrome and a running Ollama:
    uv run --with playwright python docs/screenshots.py
"""

import io
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from PIL import Image, ImageChops
from playwright.sync_api import Page, sync_playwright

PORT = 8791
URL = f"http://127.0.0.1:{PORT}"
IMAGES = Path(__file__).with_name("images")
QUESTIONS = [
    "İki olayın bağımsız olması ne demek?",
    "Koşullu olasılık formülü nedir?",
]
UNKNOWN = "Merkezi limit teoremi ne söyler?"
ANSWER_TIMEOUT, EXAM_TIMEOUT = 120_000, 600_000
FRAME_MS = 100
LONGEST_STILL_MS = 1200  # a wait longer than this is shortened in the GIF


def main() -> None:
    IMAGES.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as data:
        command = [sys.executable, "-m", "sinavkampi", "--no-browser", "--port", str(PORT)]
        server = subprocess.Popen(command, env={**os.environ, "SINAV_KAMPI_DATA": data})
        try:
            wait_for_server()
            with sync_playwright() as playwright:
                take_all(playwright.chromium.launch(channel="chrome"))
        finally:
            server.terminate()
            server.wait()


def wait_for_server() -> None:
    for _ in range(100):
        try:
            urllib.request.urlopen(f"{URL}/api/status").close()
            return
        except OSError:
            time.sleep(0.2)
    raise SystemExit("the app did not start")


def take_all(browser) -> None:
    desk = browser.new_page(viewport={"width": 1440, "height": 900}, locale="tr-TR")
    problems: list[str] = []
    desk.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
    desk.on("pageerror", lambda error: problems.append(str(error)))
    desk.goto(URL)
    desk.wait_for_timeout(1200)
    save(desk, "library")
    desk.get_by_role("button", name="Örnek ders notunu aç").click()
    desk.wait_for_selector(".study", timeout=ANSWER_TIMEOUT)
    desk.wait_for_timeout(800)
    record_answer(desk, QUESTIONS[0])
    ask(desk, QUESTIONS[1])
    save(desk, "study")
    ask(desk, UNKNOWN)
    save(desk, "not-in-document")
    document = desk.url
    take_exam(desk)

    phone = browser.new_page(
        viewport={"width": 390, "height": 844},
        locale="tr-TR",
        device_scale_factor=2,
        is_mobile=True,
        has_touch=True,
    )
    phone.goto(document)
    phone.locator(".index .marks").first.click()
    phone.wait_for_timeout(1200)
    save(phone, "phone-study")

    dark = browser.new_page(
        viewport={"width": 1440, "height": 900}, locale="en-US", color_scheme="dark"
    )
    dark.goto(document)
    dark.get_by_role("button", name="Switch to English").click()
    dark.locator(".index .marks").first.click()
    dark.wait_for_timeout(1200)
    save(dark, "study-dark-english")
    if problems:
        raise SystemExit(f"console errors: {problems}")


def save(page: Page, name: str) -> None:
    page.screenshot(path=IMAGES / f"{name}.png")
    print(f"docs/images/{name}.png")


def ask(page: Page, question: str) -> None:
    page.locator("#question").fill(question)
    page.keyboard.press("Enter")
    page.wait_for_selector(".stage-line, .note")
    page.wait_for_selector(".ask .act:text-is('Sor')", timeout=ANSWER_TIMEOUT)
    page.wait_for_timeout(1200)


def record_answer(page: Page, question: str) -> None:
    """Films one question from typing to the flag on the page."""
    frames: list[tuple[Image.Image, int]] = []

    def film(until, seconds: float) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end and not until():
            started = time.monotonic()
            shot = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
            page.wait_for_timeout(max(1, FRAME_MS - (time.monotonic() - started) * 1000))
            took = round((time.monotonic() - started) * 1000)
            if frames and not ImageChops.difference(frames[-1][0], shot).getbbox():
                last, shown = frames[-1]
                frames[-1] = (last, min(shown + took, LONGEST_STILL_MS))
            else:
                frames.append((shot, took))

    field = page.locator("#question")
    for end in range(4, len(question) + 4, 4):
        field.fill(question[:end])
        film(lambda: False, 0.05)
    page.keyboard.press("Enter")
    film(lambda: page.locator(".checked").count(), ANSWER_TIMEOUT / 1000)
    film(lambda: False, 1.5)
    if page.locator(".note").count() > 1:
        page.locator(".note button").nth(1).click()
        film(lambda: False, 2)
    frames[-1] = (frames[-1][0], 2500)
    small = [shot.resize((960, 600), Image.Resampling.LANCZOS) for shot, _ in frames]
    palette = small[-1].quantize(128)
    first, *rest = [shot.quantize(palette=palette, dither=Image.Dither.NONE) for shot in small]
    first.save(
        IMAGES / "ask.gif",
        save_all=True,
        append_images=rest,
        duration=[shown for _, shown in frames],
        loop=0,
        optimize=True,
    )
    print("docs/images/ask.gif")


def take_exam(page: Page) -> None:
    """Sits a five-question exam and marks option A or "bilmiyorum", so some answers are wrong."""
    page.get_by_role("link", name="Sınav", exact=True).click()
    page.get_by_role("button", name="Sınavı hazırla").click()
    page.wait_for_selector("text=Sınavı bitir", timeout=EXAM_TIMEOUT)
    count = page.locator(".go-list li").count()
    pictured = False
    for number in range(count):
        if page.locator(".options").count():
            page.keyboard.press("a")
            if not pictured:
                page.wait_for_timeout(400)
                save(page, "exam-question")
                pictured = True
        else:
            page.locator("#short-answer").fill("bilmiyorum")
            page.keyboard.press("Tab")
        if number < count - 1:
            page.get_by_role("button", name="Sonraki soru").click()
            page.wait_for_timeout(500)
    page.get_by_role("button", name="Sınavı bitir").click()
    page.wait_for_selector(".result", timeout=ANSWER_TIMEOUT)
    page.wait_for_timeout(1000)
    save(page, "exam-result")
    if page.locator(".turn-back").count():
        page.locator(".turn-back").first.click()
        page.wait_for_selector(".film")
        page.wait_for_timeout(1200)
        save(page, "missed-question")


if __name__ == "__main__":
    main()
