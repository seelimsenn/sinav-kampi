from dataclasses import replace

import numpy as np
import pytest
from pdf_fixtures import typst_pdf

from sinavkampi.config import load_settings
from sinavkampi.library import Library
from sinavkampi.store import Store


class FakeEmbed:
    def __init__(self):
        self.batches = []
        self.error = None

    def __call__(self, texts):
        if self.error:
            raise self.error
        self.batches.append(len(texts))
        return np.ones((len(texts), 4), dtype=np.float32) / 2


@pytest.fixture
def pdf_bytes(tmp_path):
    page = "Zar atma deneyinde olasılık hesaplanır ve sonuç yorumlanır. " * 8
    return typst_pdf(tmp_path, "#pagebreak()\n".join([page] * 20)).read_bytes()


@pytest.fixture
def make(tmp_path):
    settings = load_settings({"SINAV_KAMPI_DATA": str(tmp_path / "data")})
    stores = []

    def build(embed):
        stores.append(Store(settings.data_dir / "db.sqlite"))
        return Library(settings, stores[-1], embed)

    yield build
    for store in stores:
        store.close()


def test_add_then_prepare(make, pdf_bytes):
    embed = FakeEmbed()
    library = make(embed)
    doc = library.add_pdf(pdf_bytes, "../../Ders Notu.pdf")
    document = library.store.get_document(doc)
    assert (document.status, document.title) == ("preparing", "Ders Notu")
    path = library.file_path(doc)
    assert path == library.files_dir / f"{doc}.pdf" and path.read_bytes() == pdf_bytes

    library.prepare(doc)
    document = library.store.get_document(doc)
    assert (document.status, document.progress, document.page_count) == ("ready", 1.0, 20)
    assert document.embedded
    assert embed.batches == [16, 4]
    assert len(library.pages(doc)) == 20
    index = library.index(doc)
    assert index is library.index(doc)
    assert index.meaning(np.ones(4, dtype=np.float32), 3)


def test_progress_rises_while_embedding(make, pdf_bytes):
    seen = []

    def embed(texts):
        seen.append(library.store.get_document(doc).progress)
        return np.ones((len(texts), 4), dtype=np.float32)

    library = make(embed)
    doc = library.add_pdf(pdf_bytes, "a.pdf")
    library.prepare(doc)
    assert 0 < seen[0] < seen[1] < 1


def test_same_file_gives_the_same_document(make, pdf_bytes):
    library = make(None)
    first = library.add_pdf(pdf_bytes, "a.pdf")
    assert library.add_pdf(pdf_bytes, "b.pdf") == first
    assert len(list(library.files_dir.iterdir())) == 1


def test_missing_model_leaves_keyword_search_and_can_be_finished_later(make, pdf_bytes):
    embed = FakeEmbed()
    embed.error = RuntimeError("model server is not running")
    library = make(embed)
    doc = library.add_pdf(pdf_bytes, "a.pdf")
    library.prepare(doc)
    document = library.store.get_document(doc)
    assert (document.status, document.embedded, document.progress) == ("ready", False, 1.0)
    assert library.index(doc).keyword("zar", 3)
    assert library.index(doc).meaning(np.ones(4, dtype=np.float32), 3) == []
    assert library.embed_missing(doc) is False

    embed.error = None
    assert library.embed_missing(doc) is True
    assert library.store.get_document(doc).embedded
    assert library.index(doc).meaning(np.ones(4, dtype=np.float32), 3)


@pytest.mark.parametrize(
    ("data", "reason"), [(b"not a pdf", "not_pdf"), (b"%PDF-1.4 truncated", "not_pdf")]
)
def test_bad_file_marks_the_document_failed(make, data, reason):
    library = make(None)
    doc = library.add_pdf(data, "kotu.pdf")
    library.prepare(doc)
    document = library.store.get_document(doc)
    assert (document.status, document.error) == ("failed", reason)


def test_unexpected_error_marks_the_document_failed(make, pdf_bytes):
    def broken(texts):
        raise KeyError("bug")

    library = make(broken)
    doc = library.add_pdf(pdf_bytes, "a.pdf")
    library.prepare(doc)
    assert library.store.get_document(doc).error == "unexpected"


def test_delete_removes_file_rows_and_cache(make, pdf_bytes):
    library = make(FakeEmbed())
    doc = library.add_pdf(pdf_bytes, "a.pdf")
    library.prepare(doc)
    path = library.file_path(doc)
    library.index(doc)
    library.delete(doc)
    assert not path.exists() and library.store.get_document(doc) is None
    for call in (library.index, library.pages, library.file_path):
        with pytest.raises(KeyError):
            call(doc)
    library.prepare(doc)  # a queued job for a deleted document does nothing


def test_deleting_during_preparation_is_harmless(make, pdf_bytes):
    def embed(texts):
        library.delete(doc)
        return np.ones((len(texts), 4), dtype=np.float32)

    library = make(embed)
    doc = library.add_pdf(pdf_bytes, "a.pdf")
    library.prepare(doc)
    assert library.store.list_documents() == []
    assert list(library.files_dir.iterdir()) == []


def test_a_title_can_be_given(make, pdf_bytes):
    library = make(None)
    doc = library.add_pdf(pdf_bytes, "ornek.pdf", title="Olasılığın Temelleri")
    assert library.store.get_document(doc).title == "Olasılığın Temelleri"


def test_another_embedding_model_makes_old_vectors_unusable(make, pdf_bytes):
    first = make(FakeEmbed())
    doc = first.add_pdf(pdf_bytes, "a.pdf")
    first.prepare(doc)
    assert make(FakeEmbed()).store.get_document(doc).embedded

    first.settings = replace(first.settings, embed_model="another")
    second = Library(first.settings, first.store, FakeEmbed())
    assert second.store.get_document(doc).embedded is False
    assert second.embed_missing(doc) is True
    assert second.store.get_document(doc).embedded
    assert second.index(doc).meaning(np.ones(4, dtype=np.float32), 3)


def test_going_back_to_the_earlier_model_uses_its_vectors_again(make, pdf_bytes):
    first = make(FakeEmbed())
    doc = first.add_pdf(pdf_bytes, "a.pdf")
    first.prepare(doc)
    mine = first.settings.embed_model
    Library(replace(first.settings, embed_model="another"), first.store, None)  # never opened

    embed = FakeEmbed()
    again = Library(replace(first.settings, embed_model=mine), first.store, embed)
    assert again.embed_missing(doc) is True
    assert again.store.get_document(doc).embedded
    assert embed.batches == []


def test_a_document_read_by_an_older_reader_is_read_again(make, pdf_bytes):
    library = make(FakeEmbed())
    doc = library.add_pdf(pdf_bytes, "not.pdf")
    library.prepare(doc)
    library.store.save_reading(doc, 1, "x = 1", "model")
    library.reread_if_reader_changed()  # read by this reader before versions were noted
    assert library.store.get_document(doc).status == "preparing"
    assert library.store.get_readings(doc) == {}

    library.prepare(doc)
    library.reread_if_reader_changed()
    assert library.store.get_document(doc).status == "ready"
