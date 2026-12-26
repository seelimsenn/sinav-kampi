"""The background queue: what goes first, and what gives way."""

import threading
import time

import pytest
from pdf_fixtures import typst_pdf

from sinavkampi import studio as module
from sinavkampi.config import Settings
from sinavkampi.library import Library
from sinavkampi.ollama import ModelUnavailable
from sinavkampi.store import Store
from sinavkampi.studio import Studio

BODY = """
= Birinci konu
Önbellek, işlemcinin sık kullandığı verileri yakında tutan küçük ve hızlı bir bellektir.
#pagebreak()
= İkinci konu
Geri yazma yönteminde değişen blok ancak önbellekten atılırken ana belleğe yazılır.
#pagebreak()
= Üçüncü konu
Doğrudan eşlemede her ana bellek bloğu önbellekte yalnızca tek bir satıra gidebilir.
"""


class Model:
    chat_model = "small"

    def __init__(self):
        self.stopping = None

    def stopped_by(self, event):
        self.stopping = event
        return self


@pytest.fixture
def parts(tmp_path, monkeypatch):
    settings = Settings(tmp_path / "data", "small", "embed", "http://127.0.0.1:1", 0)
    store = Store(settings.data_dir / "sinav-kampi.db")
    library = Library(settings, store, None)
    doc_id = library.add_pdf(typst_pdf(tmp_path, BODY).read_bytes(), "not.pdf")
    library.prepare(doc_id)
    monkeypatch.setattr(module, "make", lambda *a, **k: iter(()))
    monkeypatch.setattr(module, "check_question", lambda *a, **k: None)
    studio = Studio(store, library, Model())
    yield studio, store, doc_id
    studio.close()


def wait_for(done, seconds=10):
    deadline = time.monotonic() + seconds
    while not done():
        assert time.monotonic() < deadline, "still waiting"
        time.sleep(0.01)


def writer(order, hold=None):
    def lesson(material, llm, seed=0, show=None):
        title = material.topics[0].title
        order.append(title)
        if hold and title == hold[0]:
            hold[1].wait(10)
            if llm.stopping.is_set():
                raise ModelUnavailable("stopped")
        return {"title": title, "sentences": []}

    return lesson


def test_every_topic_gets_a_lesson(parts, monkeypatch):
    studio, store, doc_id = parts
    order = []
    monkeypatch.setattr(module, "lesson", writer(order))
    studio.prepare(doc_id)
    wait_for(lambda: len(store.lesson_topics(doc_id)) == 3)
    assert order == ["Birinci konu", "İkinci konu", "Üçüncü konu"]


def test_the_opened_topic_goes_first_and_the_interrupted_one_is_done_later(parts, monkeypatch):
    studio, store, doc_id = parts
    order, release = [], threading.Event()
    monkeypatch.setattr(module, "lesson", writer(order, ("Birinci konu", release)))
    studio.prepare(doc_id)
    wait_for(lambda: order)
    assert studio.want_lesson(doc_id, 2) == "making"
    release.set()
    wait_for(lambda: len(store.lesson_topics(doc_id)) == 3)
    assert order[:3] == ["Birinci konu", "Üçüncü konu", "Birinci konu"]


def test_nothing_is_written_while_the_student_waits(parts, monkeypatch):
    studio, store, doc_id = parts
    order = []
    monkeypatch.setattr(module, "lesson", writer(order))
    with studio.foreground():
        studio.prepare(doc_id)
        time.sleep(0.2)
        assert order == []
    wait_for(lambda: len(store.lesson_topics(doc_id)) == 3)


def test_a_reading_with_numbers_the_page_does_not_have_is_not_kept(parts, monkeypatch):
    studio, store, doc_id = parts

    class Reader(Model):
        def chat_json(self, *args, **kwargs):
            return {"text": "$P = 17/23 + 41 - 58 + 66 - 91$"}

    page = studio.library.pages(doc_id)[0]
    monkeypatch.setattr(module, "_has_formulas", lambda text: True)
    monkeypatch.setattr(module, "render_page", lambda *a: b"")
    studio.read_pages(doc_id, [page.number], Reader())
    assert store.get_readings(doc_id) == {page.number: ""}


def test_the_question_under_a_lesson_is_written_after_it_and_said_to_be(parts, monkeypatch):
    studio, store, doc_id = parts
    checked = {"question": "Kaç eder?", "answer": "4", "options": None, "steps": []}
    seen = []

    def check(material, llm, *, computed):
        saved = store.get_lesson(doc_id, material.topic.id)
        seen.append((computed, studio.checking(doc_id, material.topic.id), saved is not None))
        return checked if material.topic.id == 1 else None

    monkeypatch.setattr(module, "lesson", writer([]))
    monkeypatch.setattr(module, "check_question", check)
    monkeypatch.setattr(module, "numbers", lambda text: {1, 2, 3} if "Geri" in text else set())
    studio.prepare(doc_id)
    wait_for(lambda: len(seen) == 3)
    wait_for(lambda: not studio.checking(doc_id, 2))
    # The lesson can be read while its question is written; only topics with numbers compute.
    assert sorted(seen) == [(False, True, True), (False, True, True), (True, True, True)]
    assert store.get_lesson(doc_id, 1)["check"] == checked
    assert "check" not in store.get_lesson(doc_id, 0)
