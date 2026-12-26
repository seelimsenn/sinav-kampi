"""Measure the app on its sample note.

    uv run python evaluation/run.py retrieval
    uv run python evaluation/run.py report

`retrieval` needs Ollama and writes evaluation/results/<name>.json. `report` needs no model: it
prints the README tables and draws docs/figures/.
"""

import argparse
import hashlib
import json
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

import figures
import metrics
import pypdfium2
from metrics import Rate

import sinavkampi
from sinavkampi.config import load_settings
from sinavkampi.library import Library
from sinavkampi.ollama import ModelUnavailable, Ollama
from sinavkampi.store import Store
from sinavkampi.types import Page

ROOT = Path(__file__).parents[1]
QUESTIONS = ROOT / "evaluation" / "questions.json"
RESULTS = ROOT / "evaluation" / "results"
FIGURES = ROOT / "docs" / "figures"

MODES = ("keyword", "meaning", "combined")
RANKED = 10  # passages looked at per question


@dataclass(frozen=True)
class Bench:
    """The sample note, prepared by the app's own library."""

    library: Library
    llm: Ollama
    doc_id: str
    pages: list[Page]
    raw: dict[int, str]  # page number -> text straight from PDFium

    def confirms(self, evidence: dict) -> bool:
        return metrics.quote_on_page(evidence, {p.number: p.text for p in self.pages}, self.raw)


@contextmanager
def prepared(sample: Path, model: str | None = None, *, embed: bool = True) -> Iterator[Bench]:
    """The app's own pipeline in a temporary data directory."""
    with tempfile.TemporaryDirectory() as folder:
        settings = replace(load_settings(), data_dir=Path(folder))
        llm = Ollama(settings.ollama_url, model or settings.chat_model, settings.embed_model)
        store = Store(settings.data_dir / "sinav-kampi.db")
        try:
            library = Library(settings, store, llm.embed_documents if embed else None)
            doc_id = library.add_pdf(sample.read_bytes(), sample.name)
            library.prepare(doc_id)
            document = store.get_document(doc_id)
            if document.status != "ready":
                raise SystemExit(f"the sample could not be prepared: {document.error}")
            yield Bench(library, llm, doc_id, library.pages(doc_id), raw_text(sample))
        finally:
            store.close()


def raw_text(path: Path) -> dict[int, str]:
    with pypdfium2.PdfDocument(path) as document:
        return {
            number: page.get_textpage().get_text_bounded()
            for number, page in enumerate(document, start=1)
        }


# Result files


def _sha256(*paths: Path) -> str:
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.read_bytes())
    return digest.hexdigest()


def facts(sample: Path, **more) -> dict:
    """What a result depends on. A run can only be resumed while all of it is unchanged."""
    return {
        "document": sample.relative_to(ROOT).as_posix(),
        "document_sha256": _sha256(sample),
        "code_sha256": _sha256(*sorted(Path(sinavkampi.__file__).parent.glob("*.py"))),
        **more,
    }


def save(out: Path, known: dict, rows: list[dict], summary: dict, *, complete: bool = True) -> None:
    result = {
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
        **known,
        "complete": complete,
        "summary": summary,
        "rows": rows,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    partial = out.with_suffix(".tmp")
    partial.write_text(
        json.dumps(result, ensure_ascii=False, indent=1, default=_plain) + "\n", encoding="utf-8"
    )
    partial.replace(out)


def _plain(value: object) -> dict:
    if isinstance(value, Rate):
        share = None if value.share is None else round(value.share, 4)
        return {"count": value.count, "total": value.total, "share": share}
    raise TypeError(f"cannot save {type(value).__name__}")


def finished_rows(out: Path, known: dict, key: str) -> dict:
    """Rows of an earlier run by `key`, for --resume."""
    if not out.exists():
        return {}
    saved = json.loads(out.read_text(encoding="utf-8"))
    changed = [name for name, value in known.items() if saved.get(name) != value]
    if changed:
        raise SystemExit(f"cannot resume {out.name}: {', '.join(changed)} changed; start anew")
    return {row[key]: row for row in saved["rows"]}


# Commands


def retrieval(args: argparse.Namespace, questions: dict, sample: Path) -> None:
    with prepared(sample) as bench:
        index = bench.library.index(bench.doc_id)
        modes = MODES if index.vectors is not None else ("keyword",)
        rows = []
        for item in questions["answerable"]:
            text = item["question"]
            vector = bench.llm.embed_query(text) if len(modes) > 1 else None
            ranked = {mode: index.search(text, mode, RANKED, vector) for mode in modes}
            passages = {m: [(h.chunk.page, h.chunk.text) for h in ranked[m]] for m in modes}
            pages = {mode: [page for page, _ in passages[mode]] for mode in modes}
            rows.append(
                {
                    "id": item["id"],
                    "question": text,
                    "tag": item["tag"],
                    "expected_pages": item["pages"],
                    "first_hit": {m: metrics.first_hit(pages[m], item["pages"]) for m in modes},
                    "first_evidence": {
                        m: metrics.first_evidence(passages[m], item["evidence"]) for m in modes
                    },
                    "ranked_pages": pages,
                    "ranked_passages": {m: [hit.chunk.id for hit in ranked[m]] for m in modes},
                }
            )
        summary = metrics.summarise_retrieval(rows)
        for mode in modes:
            print(mode, {key: str(value) for key, value in summary[mode]["all"].items()})
        if modes != MODES:
            raise SystemExit("no embedding model: only keyword search was measured, nothing saved")
        known = facts(
            sample,
            questions_sha256=_sha256(QUESTIONS),
            embed_model=bench.llm.embed_model,
            passages=len(index.chunks),
        )
        save(args.out or RESULTS / "retrieval.json", known, rows, summary)


def require_models(model: str | None, *needed: str) -> None:
    settings = load_settings()
    status = Ollama(
        settings.ollama_url, model or settings.chat_model, settings.embed_model
    ).status()
    if missing := [name for name in needed if not status[name]]:
        raise SystemExit(f"Ollama is not ready ({', '.join(missing)}); nothing was measured")


def warm_up(llm: Ollama, *, embed: bool = True) -> None:
    """Load the models first, so that loading is not counted as the first answer's time."""
    if embed:
        llm.embed_query("hazır mısın")
    try:
        list(llm.stream_json("Return JSON.", "{}", {"type": "object"}, max_tokens=2))
    except ModelUnavailable as error:
        if error.reason != "bad_output":  # two tokens are meant to cut the reply off
            raise


# Report


def report(args: argparse.Namespace, questions: dict, sample: Path) -> None:
    found = {name: _load(name, sample) for name in ("retrieval",)}
    parts = []
    if rows := found["retrieval"]:
        summary = metrics.summarise_retrieval(rows["rows"])
        parts.append(search_table(rows, summary))
        _draw("search-modes.svg", figures.search_figure(summary))
    print("\n\n".join(parts) if parts else "No results yet.")


def _load(name: str, sample: Path) -> dict | None:
    path = RESULTS / f"{name}.json"
    if not path.exists():
        print(f"no {path.name} yet", file=sys.stderr)
        return None
    saved = json.loads(path.read_text(encoding="utf-8"))
    current = {"document_sha256": _sha256(sample), "questions_sha256": _sha256(QUESTIONS)}
    for key, value in current.items():
        if key in saved and saved[key] != value:
            print(f"warning: {path.name} was measured with another {key}", file=sys.stderr)
    if not saved["complete"]:
        print(f"warning: {path.name} is not a complete run", file=sys.stderr)
    return saved


def _draw(name: str, svg: str) -> None:
    FIGURES.mkdir(parents=True, exist_ok=True)
    (FIGURES / name).write_text(svg, encoding="utf-8")


def _table(head: list[str], rows: list[list[object]]) -> str:
    lines = [head, ["---"] * len(head), *rows]
    return "\n".join(f"| {' | '.join(map(str, line))} |" for line in lines)


def _size_note(*counts: int) -> str:
    sizes = " and ".join(map(str, counts))
    points = " and ".join(f"{100 / count:.1f}" for count in counts if count)
    return (
        f"The set is small: {sizes} questions on one {_pages()}-page note. One question moves a "
        f"rate by {points} points, so small differences mean nothing."
    )


def _pages() -> int:
    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    with pypdfium2.PdfDocument(ROOT / questions["document"]) as document:
        return len(document)


def search_table(saved: dict, summary: dict) -> str:
    given = metrics.GIVEN
    keys = [*(f"hit@{k}" for k in metrics.CUTS), "mrr@10", f"evidence@{given}"]
    names = {"all": "All questions", **figures.TAG_NAMES}
    rows = [
        [f"{names[group]} ({scores['questions']})", figures.MODES[mode][0].split(" (")[0]]
        + [f"{scores[key]:.3f}" if key == "mrr@10" else scores[key] for key in keys]
        for group in names
        for mode in MODES
        if (scores := summary[mode].get(group))
    ]
    count = summary["combined"]["all"]["questions"]
    return "\n\n".join(
        (
            f"### Search ({saved['embed_model']}, {saved['date'][:10]})",
            f"hit@k: a passage from an expected page is among the first k of {saved['passages']}. "
            f"evidence@{given} is stricter: the very passage that holds the expected sentence is "
            f"among the first {given}. The app gives the model the first {given} of combined "
            f"search. {_size_note(count)}",
            _table(["Questions", "Search", *(key.replace("mrr", "MRR") for key in keys)], rows),
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure the app on its sample note.")
    commands = parser.add_subparsers(dest="command", required=True)
    for command in (retrieval, report):
        sub = commands.add_parser(command.__name__)
        sub.set_defaults(run=command)
        if command is not report:
            sub.add_argument("--out", type=Path, help="result file, for trial runs")
    args = parser.parse_args()
    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    try:
        args.run(args, questions, ROOT / questions["document"])
    except ModelUnavailable as error:
        raise SystemExit(f"stopped: {error}. Finished rows are saved; use --resume.") from error


if __name__ == "__main__":
    main()
