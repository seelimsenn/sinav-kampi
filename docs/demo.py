"""Writes what the opening page shows: real output of the app on its sample note.

Needs a running Ollama. Nothing here is typed in by hand:
    uv run python docs/demo.py [--keep FOLDER]

`--keep` leaves the document and its lesson in FOLDER, to be looked at in the app.
"""

import argparse
import json
import tempfile
from dataclasses import asdict, replace
from pathlib import Path

from sinavkampi.config import load_settings
from sinavkampi.library import Library
from sinavkampi.ollama import Ollama
from sinavkampi.outline import text_of
from sinavkampi.quiz import make
from sinavkampi.reading import highlight_rects, page_ratios, render_page
from sinavkampi.store import Store
from sinavkampi.studio import Studio
from sinavkampi.tutor import formulas

ROOT = Path(__file__).parents[1]
SAMPLE = ROOT / "sample" / "olasiligin-temelleri.pdf"
OUT = ROOT / "src" / "sinavkampi" / "web" / "demo"
TOPIC = "Toplam olasılık"  # a topic of the sample with formulas and a worked example
PAGE_WIDTH = 1000


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep", type=Path, help="data folder to leave behind")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        folder = args.keep or temporary
        settings = replace(load_settings(), data_dir=Path(folder))
        llm = Ollama(settings.ollama_url, settings.chat_model, settings.embed_model)
        store = Store(settings.data_dir / "sinav-kampi.db")
        library = Library(settings, store, None)
        doc_id = library.add_pdf(SAMPLE.read_bytes(), SAMPLE.name, "Olasılığın Temelleri")
        library.prepare(doc_id)
        studio = Studio(store, library, llm, background=False)
        topics = studio.topics(doc_id)
        topic = next(t for t in topics if t.title.startswith(TOPIC))
        studio.write_lesson(doc_id, topic.id, llm)
        lesson = store.get_lesson(doc_id, topic.id)
        print(json.dumps(lesson, ensure_ascii=False, indent=1))
        path = library.file_path(doc_id)
        pages = library.pages(doc_id)

        def picture(number: int) -> str:
            name = f"page-{number}.png"
            (OUT / name).write_bytes(render_page(path, number, PAGE_WIDTH))
            return f"/demo/{name}"

        def boxes(number: int, start: int, end: int) -> list[dict]:
            return [asdict(rect) for rect in highlight_rects(path, number, start, end)]

        noted = next(s for s in lesson["sentences"] if s["page"] is not None)
        added = next(s for s in lesson["sentences"] if s["page"] is None)
        shown = next((f for f in lesson["formulas"] if f["tree"] and f["symbols"]), None)
        if shown is None or lesson["solution"] is None:
            raise SystemExit("this run has no drawable formula or no solution; run it again")
        question = None
        for event in make(
            [topic], pages, store.get_readings(doc_id), llm, count=3, level="medium", seed=1
        ):
            print(event)
            if event["type"] == "question" and event["question"].notes:
                question = event["question"]
                break
        if question is None:
            raise SystemExit("no question with a named mistake came out; run it again")
        picked = next(option for option in question.options if option in question.notes)
        worked = next((p for _, p in text_of(topic, pages) if p.startswith("Örnek")), topic.title)
        demo = {
            "model": llm.chat_model,
            "title": "Olasılığın Temelleri",
            "ratio": round(page_ratios(path)[0], 5),
            "pages": len(pages),
            "topics": [t.title for t in topics],
            "page": {"src": picture(topic.pages[0])},
            "sentence": {
                "src": picture(noted["page"]),
                "number": noted["page"],
                "text": noted["text"],
                "rects": boxes(noted["page"], noted["start"], noted["end"]),
            },
            "added": {"text": added["text"]},
            "formula": formulas(
                [
                    {
                        **shown,
                        "symbols": [
                            {"symbol": s["latex"], "meaning": s["meaning"]}
                            for s in shown["symbols"]
                        ],
                    }
                ]
            )[0],
            "problem": " ".join(worked.split()),
            "steps": lesson["solution"]["steps"],
            "question": {
                "prompt": question.prompt,
                "options": list(question.options),
                "answer": question.answer,
                "picked": picked,
                "why": question.notes[picked],
            },
        }
        store.close()
    (OUT / "demo.json").write_text(
        json.dumps(demo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    print(f"wrote {OUT / 'demo.json'} with {llm.chat_model}")


if __name__ == "__main__":
    main()
