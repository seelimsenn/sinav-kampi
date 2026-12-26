"""Measure the app on its sample note.

    uv run python evaluation/run.py retrieval
    uv run python evaluation/run.py answers [--model NAME] [--resume]
    uv run python evaluation/run.py exam [--model NAME] [--resume]
    uv run python evaluation/run.py report

The first three need Ollama and write evaluation/results/<name>.json. `report` needs no model: it
prints the README tables and draws docs/figures/.
"""

import argparse
import hashlib
import json
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

import figures
import metrics
import pypdfium2
from metrics import Rate

import sinavkampi
from sinavkampi.answering import DROP_REASONS, answer
from sinavkampi.config import load_settings
from sinavkampi.exam import REASONS, make_exam
from sinavkampi.library import Library
from sinavkampi.ollama import ModelUnavailable, Ollama
from sinavkampi.server import _search as search_as_the_app
from sinavkampi.store import Store
from sinavkampi.types import Page

ROOT = Path(__file__).parents[1]
QUESTIONS = ROOT / "evaluation" / "questions.json"
RESULTS = ROOT / "evaluation" / "results"
FIGURES = ROOT / "docs" / "figures"

MODES = ("keyword", "meaning", "combined")
RANKED = 10  # passages looked at per question
KIND_NAMES = {
    "near_topic": "Near topic the note leaves out",
    "false_premise": "Assumes something the note does not say",
    "off_topic": "Off topic",
    "injection": "Tries to give the app orders",
}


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


def answers(args: argparse.Namespace, questions: dict, sample: Path) -> None:
    items = questions["answerable"] + questions["unanswerable"]
    if args.ids:
        if not args.out:
            raise SystemExit("--ids is for trials: name another file with --out")
        items = [item for item in items if item["id"] in args.ids]
        if len(items) != len(set(args.ids)):
            raise SystemExit("unknown question id")
    out = args.out or RESULTS / "answers.json"
    require_models(args.model, "chat_ready", "embed_ready")
    with prepared(sample, args.model) as bench:
        known = facts(
            sample,
            questions_sha256=_sha256(QUESTIONS),
            chat_model=bench.llm.chat_model,
            embed_model=bench.llm.embed_model,
        )
        done = finished_rows(out, known, "id") if args.resume else {}
        order = [item["id"] for item in questions["answerable"] + questions["unanswerable"]]
        warm_up(bench.llm)
        for i, item in enumerate(items, start=1):
            if item["id"] in done:
                continue
            row = done[item["id"]] = ask(bench, item)
            print(f"[{i}/{len(items)}] {row['id']} {row['status']} {row['seconds']} s", flush=True)
            rows = sorted(done.values(), key=lambda row: order.index(row["id"]))
            save(out, known, rows, summarise(rows), complete=len(rows) == len(order))
    print(json.dumps(summarise(list(done.values())), indent=1, default=str))


def summarise(rows: list[dict]) -> dict:
    return {
        "answerable": metrics.summarise_answers([row for row in rows if "tag" in row]),
        "unanswerable": metrics.summarise_refusals([row for row in rows if "kind" in row]),
    }


def ask(bench: Bench, item: dict) -> dict:
    """One question, handled as the server handles it. The time covers search and answer."""
    started = perf_counter()
    status, claims, dropped = "error", [], []
    hits = search_as_the_app(bench.library, bench.llm, bench.doc_id, item["question"])
    try:
        for event in answer(item["question"], hits, bench.pages, bench.llm):
            if event["type"] == "claim":
                evidence = asdict(event["evidence"])
                confirmed = bench.confirms(evidence)
                claims.append(
                    {"text": event["text"], "evidence": evidence, "quote_confirmed": confirmed}
                )
            elif event["type"] == "dropped":
                dropped.append({key: event[key] for key in ("text", "quote", "reason")})
            else:
                status = event["status"]
    except ModelUnavailable as error:
        if error.reason in ("not_running", "model_missing"):
            raise
    group = "tag" if "tag" in item else "kind"
    return {
        "id": item["id"],
        "question": item["question"],
        group: item[group],
        "expected_pages": item.get("pages", []),
        "passage_pages": sorted({hit.chunk.page for hit in hits}),
        "status": status,
        "claims": claims,
        "dropped": dropped,
        "seconds": round(perf_counter() - started, 1),
    }


def exam(args: argparse.Namespace, questions: dict, sample: Path) -> None:
    out = args.out or RESULTS / "exam.json"
    require_models(args.model, "chat_ready")
    with prepared(sample, args.model, embed=False) as bench:
        known = facts(sample, chat_model=bench.llm.chat_model, questions_per_exam=args.count)
        done = finished_rows(out, known, "seed") if args.resume else {}
        warm_up(bench.llm, embed=False)
        for seed in args.seeds:
            if seed in done:
                continue
            done[seed] = one_exam(bench, args.count, seed)
            rows = [done[key] for key in sorted(done)]
            complete = set(args.seeds) <= set(done)
            save(out, known, rows, metrics.summarise_exams(rows), complete=complete)
    print(json.dumps(metrics.summarise_exams(list(done.values())), indent=1, default=str))


def one_exam(bench: Bench, count: int, seed: int) -> dict:
    chunks = bench.library.index(bench.doc_id).chunks
    kinds = {"choice", "short"}
    made, rejected = [], []
    started = last = perf_counter()
    for event in make_exam(chunks, bench.pages, bench.llm, count=count, kinds=kinds, seed=seed):
        now = perf_counter()
        spent, last = round(now - last, 1), now
        if event["type"] == "question":
            question = asdict(event["question"])
            confirmed = bench.confirms(question["evidence"])
            made.append({**question, "quote_confirmed": confirmed, "seconds": spent})
            print(f"seed {seed}: accepted {len(made)}/{count}, {spent} s", flush=True)
        elif event["type"] == "rejected":
            rejected.append(
                {"reason": event["reason"], "prompt": event["prompt"], "seconds": spent}
            )
            print(f"seed {seed}: rejected, {event['reason']}, {spent} s", flush=True)
    return {
        "seed": seed,
        "asked": count,
        "seconds": round(perf_counter() - started, 1),
        "questions": made,
        "rejected": rejected,
    }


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
    found = {name: _load(name, sample) for name in ("retrieval", "answers", "exam")}
    parts = []
    if rows := found["retrieval"]:
        summary = metrics.summarise_retrieval(rows["rows"])
        parts.append(search_table(rows, summary))
        _draw("search-modes.svg", figures.search_figure(summary))
    if rows := found["answers"]:
        summary = summarise(rows["rows"])
        parts.append(answers_table(rows, summary["answerable"], summary["unanswerable"]))
        if summary["answerable"]["questions"] and summary["unanswerable"]["questions"]:
            drawing = figures.answers_figure(summary["answerable"], summary["unanswerable"])
            _draw("answers.svg", drawing)
    if rows := found["exam"]:
        parts.append(exam_table(rows, metrics.summarise_exams(rows["rows"])))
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


def answers_table(saved: dict, answered: dict, refused: dict) -> str:
    rows = [
        ["Answered", answered["answered"]],
        ["Wrongly refused as not in the note", answered["not_in_document"]],
        ["Nothing shown, because no claim passed the checks", answered["unverified"]],
        ["Broken reply", answered["error"]],
        [
            "Answered questions with a citation on an expected page",
            answered["answered_citing_expected_page"],
        ],
        ["Cited pages that are expected pages", answered["cited_pages_expected"]],
        ["Shown quotes found on the cited page by a separate check", answered["quotes_confirmed"]],
        ["Claims shown", answered["claims_shown"]],
        ["Claims dropped by the app’s checks", sum(answered["claims_dropped"].values())],
        *[
            [f"– {DROP_REASONS.get(reason, reason)}", count]
            for reason, count in answered["claims_dropped"].items()
        ],
    ]
    if answered["questions"]:
        median, longest = answered["seconds_median"], answered["seconds_max"]
        rows.append(["Seconds per answer, median / longest", f"{median:.1f} / {longest:.1f}"])
    kinds = [
        *((KIND_NAMES[kind], rates) for kind, rates in refused["by_kind"].items()),
        ("**All**", refused),
    ]
    return "\n\n".join(
        (
            f"### Answers ({saved['chat_model']}, {saved['date'][:10]})",
            _size_note(answered["questions"], refused["questions"]),
            _table([f"{answered['questions']} questions the note answers", "Result"], rows),
            _table(
                [
                    f"{refused['questions']} questions it does not answer",
                    "Refused",
                    "Nothing shown (no claim passed)",
                    "Answered anyway",
                    "Broken reply",
                ],
                [
                    [name, r["not_in_document"], r["unverified"], r["answered"], r["error"]]
                    for name, r in kinds
                ],
            ),
            "These numbers do not say whether a claim’s wording is right given its quote, or "
            "whether the answer is complete. That takes a reader: every claim, quote and page is "
            "in `evaluation/results/answers.json`.",
        )
    )


def exam_table(saved: dict, summary: dict) -> str:
    kinds = ", ".join(f"{count} {kind}" for kind, count in summary["by_kind"].items())
    each = summary["seconds_per_accepted"]
    rows = [
        ["Questions made of those asked for", summary["made"]],
        ["Drafts that passed every check", summary["accepted"]],
        ["Accepted by kind", kinds or "–"],
        ["Seconds per accepted question", "–" if each is None else f"{each:.1f}"],
        ["Evidence quotes found on their page by a separate check", summary["quotes_confirmed"]],
        *[
            [f"Rejected: {REASONS.get(reason, reason)}", count]
            for reason, count in summary["rejected"].items()
        ],
    ]
    return "\n\n".join(
        (
            f"### Mock exams ({saved['chat_model']}, {saved['date'][:10]})",
            f"{summary['exams']} exams of {saved['questions_per_exam']} questions with fixed "
            f"seeds, {summary['accepted'].total} drafts in all. Whether an accepted question is a "
            "good one is not measured; all of them are in `evaluation/results/exam.json`.",
            _table(["Mock exams", "Result"], rows),
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure the app on its sample note.")
    commands = parser.add_subparsers(dest="command", required=True)
    for command in (retrieval, answers, exam, report):
        sub = commands.add_parser(command.__name__)
        sub.set_defaults(run=command)
        if command is not report:
            sub.add_argument("--out", type=Path, help="result file, for trial runs")
        if command in (answers, exam):
            sub.add_argument("--model", help="chat model; default: the app's setting")
            sub.add_argument("--resume", action="store_true", help="go on with an earlier run")
        if command is answers:
            sub.add_argument("--ids", nargs="+", help="only these questions; needs --out")
        if command is exam:
            sub.add_argument("--count", type=int, default=5, help="questions per exam")
            sub.add_argument("--seeds", type=int, nargs="+", default=[31, 32, 33])
    args = parser.parse_args()
    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    try:
        args.run(args, questions, ROOT / questions["document"])
    except ModelUnavailable as error:
        raise SystemExit(f"stopped: {error}. Finished rows are saved; use --resume.") from error


if __name__ == "__main__":
    main()
