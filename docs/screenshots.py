"""Takes the README's pictures from the real app, the real model and the sample note.

Needs Google Chrome and a running Ollama. A run takes several minutes: lessons and questions are
written while the script waits.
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
TOPIC = "Toplam olasılık"
FOLLOW_UP = "Bunu anlamadım, bir örnek daha verir misin?"
DESK = {"width": 1440, "height": 900}
SIDE = {"width": 830, "height": 900}  # a narrow window beside other work
PHONE = {"width": 390, "height": 844}
MODEL_TIMEOUT = 1_800_000
FRAME_MS = 80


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
    problems: list[str] = []
    desk = browser.new_page(viewport=DESK, locale="tr-TR")
    desk.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
    desk.on("pageerror", lambda error: problems.append(str(error)))
    desk.goto(URL)
    desk.wait_for_timeout(1500)
    save(desk, "home")
    desk.goto(f"{URL}/#/tour")
    desk.wait_for_selector(".story .scene")
    record_story(desk, "story")
    desk.goto(URL)
    desk.wait_for_timeout(1000)
    desk.get_by_role("button", name="Örnek notla dene").click()
    desk.wait_for_selector(".study.overview .topics a")
    address = desk.url

    # The lesson of one topic: opening it moves it to the front of the queue.
    link = desk.locator(".topics a", has_text=TOPIC)
    link.click()
    desk.wait_for_selector(".lesson h1")
    started = time.monotonic()
    desk.wait_for_selector(".draft p, .lesson .part", timeout=MODEL_TIMEOUT)
    print(f"first sentence after {time.monotonic() - started:.0f} s")
    desk.wait_for_selector(".lesson > .plain", timeout=MODEL_TIMEOUT)
    print(f"lesson ready after {time.monotonic() - started:.0f} s")
    desk.wait_for_timeout(2000)
    # The sentence pointed at lights the place of the page it comes from.
    desk.locator(".lesson .part.note .said").first.hover()
    desk.wait_for_timeout(600)
    save(desk, "lesson")
    topic_address = desk.url

    record_opening(browser, address, topic_address)

    desk.locator(".ask input").fill(FOLLOW_UP)
    desk.keyboard.press("Enter")
    desk.wait_for_selector(".talk .turn")
    desk.wait_for_selector(".ask .button:text-is('Sor')", timeout=MODEL_TIMEOUT)
    desk.wait_for_timeout(1500)
    desk.locator(".talk .turn").last.scroll_into_view_if_needed()
    save(desk, "ask")

    desk.get_by_role("link", name="Kendini dene").click()
    desk.locator(".setup label", has_text="5").first.click()
    desk.get_by_role("button", name="Sınavı başlat").click()
    desk.wait_for_selector("form.question", timeout=MODEL_TIMEOUT)
    desk.locator("form.question .option").first.click()
    desk.get_by_role("button", name="Kontrol et").click()
    desk.wait_for_selector(".after", timeout=MODEL_TIMEOUT)
    desk.wait_for_timeout(800)
    save(desk, "exam")
    if desk.locator(".verdict-line.bad").count():
        desk.get_by_role("link", name="Yanlışların").click()
        desk.wait_for_selector(".missed-list .question")
        desk.wait_for_timeout(800)
        save(desk, "missed")

    # The desk with what was really done above, and the lesson, at three widths and in both views.
    for width, size in (("1440", DESK), ("830", SIDE), ("390", PHONE)):
        for view in ("light", "dark"):
            page = browser.new_page(
                viewport=size,
                locale="tr-TR",
                color_scheme=view,
                is_mobile=width == "390",
                has_touch=width == "390",
                device_scale_factor=2 if width == "390" else 1,
            )
            page.on("pageerror", lambda error: problems.append(str(error)))
            suffix = f"{width}{'-dark' if view == 'dark' else ''}"
            page.goto(URL)
            page.wait_for_selector(".desk .now")
            page.wait_for_timeout(1500)
            save(page, f"desk-{suffix}")
            page.goto(topic_address)
            page.wait_for_selector(".lesson .part")
            page.wait_for_timeout(2000)
            save(page, f"lesson-{suffix}")
            page.close()
    phone = browser.new_page(viewport=PHONE, locale="tr-TR", is_mobile=True, has_touch=True)
    phone.on("pageerror", lambda error: problems.append(str(error)))
    phone.goto(f"{URL}/#/tour")
    phone.wait_for_selector(".story .scene")
    record_story(phone, "phone-story")
    if problems:
        raise SystemExit(f"console errors: {problems}")


def save(page: Page, name: str) -> None:
    page.screenshot(path=IMAGES / f"{name}.png")
    print(f"docs/images/{name}.png")


def record_story(page: Page, name: str) -> None:
    """One picture of each scene of the opening, however long it is."""
    for number, scene in enumerate(page.locator(".story .scene").all(), start=1):
        scene.scroll_into_view_if_needed()
        page.wait_for_timeout(1500)
        scene.screenshot(path=IMAGES / f"{name}-{number}.png")
        print(f"docs/images/{name}-{number}.png")
    page.evaluate("scrollTo(0, 0)")


def record_opening(browser, overview: str, topic_address: str) -> None:
    """Films the lines of the page going to their place in the lesson and back."""
    page = browser.new_page(viewport=DESK, locale="tr-TR")
    page.goto(topic_address)
    page.wait_for_selector(".lesson .part")
    page.goto(overview)
    page.wait_for_selector(".study.overview .stage img")
    page.wait_for_timeout(1500)
    frames: list[tuple[Image.Image, int]] = []

    def film(seconds: float) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            started = time.monotonic()
            shot = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
            page.wait_for_timeout(max(1, FRAME_MS - (time.monotonic() - started) * 1000))
            took = round((time.monotonic() - started) * 1000)
            if frames and not ImageChops.difference(frames[-1][0], shot).getbbox():
                last, shown = frames[-1]
                frames[-1] = (last, shown + took)
            else:
                frames.append((shot, took))

    film(0.8)
    page.locator(".topics a", has_text=TOPIC).click()
    film(2.2)
    page.go_back()
    film(2.0)
    frames[-1] = (frames[-1][0], 1800)
    small = [shot.resize((960, 600), Image.Resampling.LANCZOS) for shot, _ in frames]
    palette = small[len(small) // 2].quantize(128)
    first, *rest = [shot.quantize(palette=palette, dither=Image.Dither.NONE) for shot in small]
    first.save(
        IMAGES / "open-topic.gif",
        save_all=True,
        append_images=rest,
        duration=[shown for _, shown in frames],
        loop=0,
        optimize=True,
    )
    print("docs/images/open-topic.gif")
    page.close()


if __name__ == "__main__":
    main()
