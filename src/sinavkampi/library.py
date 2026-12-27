"""The user's documents: stored files, preparation for search, and cached search indexes."""

import hashlib
import logging
import secrets
import sqlite3
import threading
import unicodedata
from collections.abc import Callable
from pathlib import Path, PurePosixPath

import numpy as np

from sinavkampi.chunking import chunk_pages
from sinavkampi.config import Settings
from sinavkampi.reading import VERSION, UnreadablePdf, garbled_pages, read_pdf
from sinavkampi.search import SearchIndex
from sinavkampi.store import Document, Store
from sinavkampi.types import Chunk, Page

BATCH_SIZE = 16
_READ, _CHUNKED = 0.2, 0.3  # progress after each step; embedding fills the rest
_TITLE_LENGTH = 200

_log = logging.getLogger(__name__)


def _clean_name(file_name: str) -> str:
    """The last path component without control characters, only ever shown to the user."""
    name = PurePosixPath(file_name.replace("\\", "/")).name
    name = "".join(c for c in name if not unicodedata.category(c).startswith("C"))
    return name.strip()[:_TITLE_LENGTH]


def _passage(chunk: Chunk) -> str:
    if chunk.heading and chunk.heading not in chunk.text:
        return f"{chunk.heading}\n{chunk.text}"
    return chunk.text


class Library:
    """`embed` turns passages into vectors; it raises RuntimeError or OSError without a model."""

    def __init__(
        self,
        settings: Settings,
        store: Store,
        embed: Callable[[list[str]], np.ndarray] | None,
    ):
        self.settings = settings
        self.store = store
        self.embed = embed
        self.files_dir = Path(settings.data_dir) / "files"
        self.files_dir.mkdir(parents=True, exist_ok=True)
        store.drop_other_embeddings(settings.embed_model)
        self._indexes: dict[str, SearchIndex] = {}
        self._garbled: dict[str, list[int]] = {}
        self._indexes_lock = threading.Lock()
        self._preparing = threading.Lock()  # one heavy job at a time keeps memory low

    def reread_if_reader_changed(self) -> None:
        """Put documents an older reader read back into preparation. What was written from their
        old text goes; exams and conversations stay."""
        if self.store.get_setting("reading", 1) == VERSION:
            return
        for document in self.store.list_documents():
            if document.status == "ready":
                self.store.forget_derived(document.id)
                self.store.update_document(document.id, status="preparing", progress=0.0)
        self.store.set_setting("reading", VERSION)

    def add_pdf(self, source: bytes, file_name: str, title: str | None = None) -> str:
        """Store the file and return the document id; the same content gives the same id."""
        digest = hashlib.sha256(source).hexdigest()
        known = self.store.find_by_sha(digest)
        if known:
            return known.id
        name = _clean_name(file_name)
        title = title or Path(name).stem or "PDF"
        doc_id = secrets.token_hex(16)
        path = self.files_dir / f"{doc_id}.pdf"
        path.write_bytes(source)
        try:
            self.store.add_document(title, name, digest, doc_id)
        except sqlite3.IntegrityError:  # another thread added the same file first
            path.unlink()
            return self.store.find_by_sha(digest).id
        return doc_id

    def prepare(self, doc_id: str) -> None:
        """Read, cut and embed a document. Failures are recorded on the document, not raised."""
        with self._preparing:
            document = self.store.get_document(doc_id)
            if document is None or document.status == "ready":
                return
            try:
                self._prepare(doc_id)
            except Exception as error:
                if self.store.get_document(doc_id) is None:
                    return  # deleted while we were working
                reason = error.reason if isinstance(error, UnreadablePdf) else "unexpected"
                if reason == "unexpected":
                    _log.exception("preparing document %s failed", doc_id)
                self.store.update_document(doc_id, status="failed", error=reason)

    def _prepare(self, doc_id: str) -> None:
        self.store.update_document(doc_id, status="preparing", progress=0.0, error="")
        pages = read_pdf(self.files_dir / f"{doc_id}.pdf")
        self.store.update_document(doc_id, progress=_READ, page_count=len(pages))
        self.store.save_pages(doc_id, pages)
        self.store.save_chunks(doc_id, chunk_pages(pages))
        self.store.update_document(doc_id, progress=_CHUNKED)
        embedded = self._embed(doc_id)
        self._forget(doc_id)
        self.store.update_document(doc_id, status="ready", progress=1.0, embedded=embedded)

    def _embed(self, doc_id: str) -> bool:
        """Vectors for all chunks. False when there is no model to make them."""
        if self.embed is None:
            return False
        chunks = self.store.get_chunks(doc_id)
        for at in range(0, len(chunks), BATCH_SIZE):
            batch = chunks[at : at + BATCH_SIZE]
            try:
                vectors = self.embed([_passage(c) for c in batch])
            except (RuntimeError, OSError) as error:
                _log.warning("no embeddings for document %s: %s", doc_id, error)
                return False
            self.store.save_embeddings(
                doc_id, [c.id for c in batch], vectors, self.settings.embed_model
            )
            done = (at + len(batch)) / len(chunks)
            if self._require(doc_id).status == "preparing":
                self.store.update_document(doc_id, progress=_CHUNKED + (1 - _CHUNKED) * done)
        return True

    def embed_missing(self, doc_id: str) -> bool:
        """Embed a ready document that has no usable vectors yet. True when it has them."""
        with self._preparing:
            if self._require(doc_id).status != "ready":
                return False
            if self.store.get_embeddings(doc_id, self.settings.embed_model) is not None:
                # Another model was in use for a while and these vectors were never replaced.
                self.store.update_document(doc_id, embedded=True)
                return True
            embedded = self._embed(doc_id)
            self.store.update_document(doc_id, embedded=embedded)
            self._forget(doc_id)
            return embedded

    def index(self, doc_id: str) -> SearchIndex:
        with self._indexes_lock:
            if doc_id in self._indexes:
                return self._indexes[doc_id]
            ready = self._require(doc_id).status == "ready"
            vectors = self.store.get_embeddings(doc_id, self.settings.embed_model)
            index = SearchIndex(self.store.get_chunks(doc_id), vectors)
            if ready:
                self._indexes[doc_id] = index
            return index

    def pages(self, doc_id: str) -> list[Page]:
        self._require(doc_id)
        return self.store.get_pages(doc_id)

    def garbled(self, doc_id: str) -> list[int]:
        """The pages whose formulas are not to be trusted."""
        if (found := self._garbled.get(doc_id)) is None:
            found = self._garbled[doc_id] = garbled_pages(self.file_path(doc_id))
        return found

    def file_path(self, doc_id: str) -> Path:
        # Only ids found in the store become paths.
        return self.files_dir / f"{self._require(doc_id).id}.pdf"

    def delete(self, doc_id: str) -> None:
        path = self.file_path(doc_id)
        self.store.delete_document(doc_id)
        self._forget(doc_id)
        path.unlink(missing_ok=True)

    def _require(self, doc_id: str) -> Document:
        document = self.store.get_document(doc_id)
        if document is None:
            raise KeyError(doc_id)
        return document

    def _forget(self, doc_id: str) -> None:
        with self._indexes_lock:
            self._indexes.pop(doc_id, None)
