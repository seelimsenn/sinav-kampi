"""Measure the app.

    uv run python evaluation/run.py retrieval
    uv run python evaluation/run.py lessons [--resume]
    uv run python evaluation/run.py tutor
    uv run python evaluation/run.py exams [--resume]
    uv run python evaluation/run.py checks
    uv run python evaluation/run.py tidy FILE
    uv run python evaluation/run.py report [--results FOLDER]

The first four need Ollama and write evaluation/results/<name>.json. `lessons`, `tutor` and
`exams` drive the app through its own web interface on the document named in heldout.json.
`checks` hands the two second readings the cases of review_cases.json: labelled sentences, which
it counts, and formulas, whose new sentences are read by hand against the right ones.
`tidy` applies the two repairs of a written lesson (sinavkampi/tidy.py) to a saved lessons file,
for a run made before the app applied them itself, and says so in the file. It needs no model.
`report` needs no model: it counts the results with the hand verdicts in results/verdicts.json,
by the rules in criteria.md. With --results it does the same for another folder of results, such
as the second run in results/after-fixes.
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
from time import perf_counter, sleep

import figures
import metrics
import pypdfium2
from fastapi.testclient import TestClient
from metrics import Rate

import sinavkampi
from sinavkampi import server
from sinavkampi.config import load_settings
from sinavkampi.library import Library
from sinavkampi.ollama import ModelUnavailable, Ollama
from sinavkampi.outline import Segment, Topic
from sinavkampi.solution import solve
from sinavkampi.store import Store
from sinavkampi.tidy import tidy as lesson_tidy
from sinavkampi.tutor import Material, review, reword
from sinavkampi.types import Page

ROOT = Path(__file__).parents[1]
QUESTIONS = ROOT / "evaluation" / "questions.json"
HELD_OUT = ROOT / "evaluation" / "heldout.json"
CASES = ROOT / "evaluation" / "review_cases.json"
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
        # A trial run may name a file outside the repository; only its name is recorded then.
        "document": sample.relative_to(ROOT).as_posix()
        if sample.is_relative_to(ROOT)
        else sample.name,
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


def require_models(*needed: str) -> None:
    settings = load_settings()
    status = Ollama(settings.ollama_url, settings.chat_model, settings.embed_model).status()
    if missing := [name for name in needed if not status[name]]:
        raise SystemExit(f"Ollama is not ready ({', '.join(missing)}); nothing was measured")


@contextmanager
def app(sample: Path) -> Iterator[tuple[TestClient, str]]:
    """The app itself on a fresh data directory, with nothing written before it is asked for."""
    require_models("chat_ready", "embed_ready")
    with tempfile.TemporaryDirectory() as folder:
        settings = replace(load_settings(), data_dir=Path(folder))
        client = TestClient(server.create_app(settings, prepare=False), base_url="http://127.0.0.1")
        with sample.open("rb") as file:
            doc_id = client.post("/api/docs", files={"file": (sample.name, file)}).json()["id"]
        wait(client, "/api/docs", lambda docs: docs[0]["status"] != "preparing")
        yield client, doc_id


def wait(client: TestClient, url: str, done, seconds: float = 3600):
    deadline = perf_counter() + seconds
    while perf_counter() < deadline:
        value = client.get(url).json()
        if done(value):
            return value
        sleep(0.5)
    raise SystemExit(f"gave up waiting for {url}")


def _known(sample: Path, **more) -> dict:
    settings = load_settings()
    return facts(sample, chat_model=settings.chat_model, embed_model=settings.embed_model, **more)


def lessons(args: argparse.Namespace, held: dict, sample: Path) -> None:
    out = args.out or RESULTS / "lessons.json"
    known = _known(sample)
    done = finished_rows(out, known, "topic") if args.resume else {}
    with app(sample) as (client, doc_id):
        topics = client.get(f"/api/docs/{doc_id}").json()["topics"]
        for number in held["lesson_topics"]:
            if number in done:
                continue
            url = f"/api/docs/{doc_id}/topics/{number}"
            started = perf_counter()
            found = wait(
                client, url, lambda reply: reply["state"] != "making" and not reply.get("checking")
            )
            done[number] = {
                "topic": number,
                "title": topics[number]["title"],
                "pages": topics[number]["pages"],
                "seconds": round(perf_counter() - started, 1),
                **found,
            }
            print(f"{topics[number]['title']}: {found['state']}, {done[number]['seconds']} s")
            rows = [done[key] for key in sorted(done)]
            save(out, known, rows, {}, complete=set(held["lesson_topics"]) <= set(done))


def tutor(args: argparse.Namespace, held: dict, sample: Path) -> None:
    out = args.out or RESULTS / "tutor.json"
    with app(sample) as (client, doc_id):
        rows = []
        for question in held["tutor"]:
            started = perf_counter()
            reply = client.post(f"/api/docs/{doc_id}/ask", json={"question": question})
            events = [json.loads(line) for line in reply.text.splitlines()]
            turns = client.get(f"/api/docs/{doc_id}/turns").json()
            saved = turns[-1] if turns and turns[-1]["question"] == question else None
            rows.append(
                {
                    "question": question,
                    "seconds": round(perf_counter() - started, 1),
                    "events": [event["type"] for event in events],
                    "turn": saved,
                }
            )
            print(f"{question}: {events[-1].get('status', events[-1])}, {rows[-1]['seconds']} s")
        save(out, _known(sample), rows, {}, complete=True)


def exams(args: argparse.Namespace, held: dict, sample: Path) -> None:
    out = args.out or RESULTS / "exams.json"
    known = _known(sample, asked=held["exam_size"])
    done = finished_rows(out, known, "level") if args.resume else {}
    with app(sample) as (client, doc_id):
        for level in ("medium", "hard"):
            if level in done:
                continue
            body = {"count": held["exam_size"], "level": level}
            started = perf_counter()
            exam_id = client.post(f"/api/docs/{doc_id}/exams", json=body).json()["id"]
            url = f"/api/exams/{exam_id}"
            wait(client, url, lambda exam: exam["status"] != "making", 7200)
            client.post(f"{url}/finish")
            exam = client.get(url).json()
            done[level] = {
                "level": level,
                "seconds": round(perf_counter() - started, 1),
                "rejected": exam["rejected_by"],
                "questions": exam["questions"],
            }
            print(
                f"{level}: {len(exam['questions'])}/{held['exam_size']}, {done[level]['seconds']} s"
            )
            save(out, known, list(done.values()), {}, complete=len(done) == 2)


# Report


def tidy(args: argparse.Namespace) -> None:
    saved = json.loads(args.file.read_text(encoding="utf-8"))
    for row in saved["rows"]:
        row["lesson"] = lesson_tidy(row["lesson"], "Turkish")  # the measured note's language
    saved["repaired_afterwards"] = "evaluation/run.py tidy"
    args.file.write_text(json.dumps(saved, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def report(args: argparse.Namespace, held: dict, sample: Path) -> None:
    parts = []
    folder = args.results or RESULTS
    document = ROOT / json.loads(QUESTIONS.read_text("utf-8"))["document"]
    if folder == RESULTS and (found := _load("retrieval", document)):
        summary = metrics.summarise_retrieval(found["rows"])
        parts.append(search_table(found, summary))
        _draw("search-modes.svg", figures.search_figure(summary))
    verdicts_file = folder / "verdicts.json"
    verdicts = json.loads(verdicts_file.read_text("utf-8")) if verdicts_file.exists() else {}
    for name, table in (("lessons", lessons_table), ("tutor", tutor_table), ("exams", exams_table)):
        if found := _load(name, sample, folder):
            judged = verdicts.get(name, {})
            if judged.get("of") != _sha256(folder / f"{name}.json"):
                print(f"warning: no hand verdicts for this {name}.json", file=sys.stderr)
                judged = {}
            parts.append(table(found, judged.get("rows", {})))
    print("\n\n".join(parts) if parts else "No results yet.")


def lessons_table(saved: dict, verdicts: dict) -> str:
    rows = [
        [
            row["title"],
            f"{row['seconds']:.0f}",
            verdicts.get(str(row["topic"]), {}).get("verdict", "not judged"),
            verdicts.get(str(row["topic"]), {}).get("note", ""),
        ]
        for row in saved["rows"]
    ]
    flawless = sum(row[2] == "flawless" for row in rows)
    return "\n\n".join(
        (
            f"### Lessons ({saved['chat_model']}, {saved['date'][:10]})",
            f"{flawless} of {len(rows)} lessons are flawless by the rules in criteria.md.",
            _table(["Topic", "Seconds", "Verdict", "Why"], rows),
        )
    )


def tutor_table(saved: dict, verdicts: dict) -> str:
    rows = [
        [
            row["question"],
            f"{row['seconds']:.0f}",
            verdicts.get(str(i), {}).get("verdict", "not judged"),
            verdicts.get(str(i), {}).get("note", ""),
        ]
        for i, row in enumerate(saved["rows"])
    ]
    passed = sum(row[2] == "pass" for row in rows)
    return "\n\n".join(
        (
            f"### Questions to the tutor ({saved['chat_model']}, {saved['date'][:10]})",
            f"{passed} of {len(rows)} pass. They were asked in this order in one conversation.",
            _table(["Question", "Seconds", "Verdict", "Why"], rows),
        )
    )


def exams_table(saved: dict, verdicts: dict) -> str:
    rows = []
    for exam in saved["rows"]:
        marks = [verdicts.get(f"{exam['level']}:{q['position']}", {}) for q in exam["questions"]]
        counts = [
            sum(m.get("verdict") == v for m in marks) for v in ("flawless", "flawed", "wrong")
        ]
        rows.append(
            [
                exam["level"],
                f"{len(exam['questions'])}/{saved['asked']}",
                *counts,
                len(marks) - sum(counts),
                sum(exam["rejected"].values()),
                f"{exam['seconds'] / 60:.0f}",
            ]
        )
    return "\n\n".join(
        (
            f"### Exams ({saved['chat_model']}, {saved['date'][:10]})",
            "Every delivered question was solved by hand. Targets: at least 9 of 10 delivered "
            "and at least 85 % of them flawless.",
            _table(
                [
                    "Level",
                    "Delivered",
                    "Flawless",
                    "Flawed",
                    "Wrong",
                    "Not judged",
                    "Rejected drafts",
                    "Minutes",
                ],
                rows,
            ),
        )
    )


def checks(args: argparse.Namespace, cases: dict, sample: Path) -> None:
    """How often the two second readings catch a false sentence, and drop a true one."""
    note = cases["note"]
    topic = Topic(0, cases["title"], "concept", (Segment(1, 0, len(note)),))
    material = Material([topic], [Page(1, note, "text")], {}, "Turkish")
    settings = load_settings()
    llm = Ollama(settings.ollama_url, settings.chat_model, settings.embed_model)

    started = perf_counter()
    texts = [c["text"] for c in cases["sentences"]]
    dropped = review(texts, material.prompt(), llm, material.language)
    rows = [
        {"check": "sentence", "text": c["text"], "false": c["false"], "stopped": stopped}
        for c, stopped in zip(cases["sentences"], dropped, strict=True)
    ]
    steps = solve(
        [
            {"say": s["wrong"], "name": s["name"], "expression": s["expression"]}
            for s in cases["steps"]
        ]
    )
    reworded = reword(steps, material.prompt(), material.language, llm)
    rows += [
        {"check": "step", "text": new["say"], "event": case["right"]}
        for case, new in zip(cases["steps"], reworded, strict=True)
    ]
    seconds = round(perf_counter() - started, 1)

    summary = {"seconds": seconds}
    for false, name in ((True, "false_stopped"), (False, "true_stopped")):
        chosen = [r["stopped"] for r in rows if r["check"] == "sentence" and r["false"] is false]
        summary[f"sentence_{name}"] = Rate(sum(chosen), len(chosen))
    out = args.out or RESULTS / "checks.json"
    known = {"model": settings.chat_model, "cases_sha256": _sha256(CASES)}
    save(out, known, rows, summary)
    for row in rows:
        if row["check"] == "step":
            print("step, to read by hand:", row["event"], "->", row["text"])
        elif row["stopped"] is not row["false"]:
            print("missed " if row["false"] else "stopped though true ", row["text"])
    print(json.dumps(summary, default=_plain))


def _load(name: str, sample: Path, folder: Path = RESULTS) -> dict | None:
    path = folder / f"{name}.json"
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
    parser = argparse.ArgumentParser(description="Measure the app.")
    commands = parser.add_subparsers(dest="command", required=True)
    for command in (retrieval, lessons, tutor, exams, checks, report):
        sub = commands.add_parser(command.__name__)
        sub.set_defaults(run=command)
        if command is report:
            sub.add_argument("--results", type=Path, help="folder of results and verdicts")
        else:
            sub.add_argument("--out", type=Path, help="result file, for trial runs")
        if command in (lessons, exams):
            sub.add_argument("--resume", action="store_true", help="go on with an earlier run")
        if command in (lessons, tutor, exams):
            sub.add_argument("--heldout", type=Path, default=HELD_OUT, help="what to measure")
    repair = commands.add_parser("tidy")
    repair.set_defaults(run=None)
    repair.add_argument("file", type=Path, help="a saved lessons result")
    args = parser.parse_args()
    if args.command == "tidy":
        return tidy(args)
    if args.command in ("retrieval", "checks"):
        data = json.loads((QUESTIONS if args.command == "retrieval" else CASES).read_text("utf-8"))
    else:
        path = getattr(args, "heldout", HELD_OUT)
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    sample = ROOT / data.get("document", "sample/missing.pdf")
    try:
        args.run(args, data, sample)
    except ModelUnavailable as error:
        raise SystemExit(f"stopped: {error}. Finished rows are saved; use --resume.") from error


if __name__ == "__main__":
    main()
