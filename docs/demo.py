"""Writes what the opening page shows: real output of the app on its sample note.

Needs a running Ollama. The app is asked the way the browser asks it, and nothing here is
typed in by hand:
    uv run python docs/demo.py [--keep FOLDER]

`--keep` leaves the document, its lesson and its exam in FOLDER, to be looked at in the app.
"""

import argparse
import json
import tempfile
import time
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

from sinavkampi import server
from sinavkampi.config import load_settings
from sinavkampi.reading import page_ratios, render_page
from sinavkampi.studio import Studio

ROOT = Path(__file__).parents[1]
SAMPLE = ROOT / "sample" / "olasiligin-temelleri.pdf"
OUT = ROOT / "src" / "sinavkampi" / "web" / "demo"
TOPIC = "Toplam olasılık"  # a topic of the sample with formulas and a worked example
QUESTION = "Toplam olasılık kuralı ne işe yarar?"
FOLLOW_UP = "daha ayrıntılı açıkla"
PAGE_WIDTH = 1000


def wait(client: TestClient, url: str, done, seconds: float = 1800) -> dict | list:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = client.get(url).json()
        if done(value):
            return value
        time.sleep(1)
    raise SystemExit(f"gave up waiting for {url}")


def ask(client: TestClient, doc_id: str, topic: int, question: str) -> dict:
    """The reply as the app keeps it, with the sources of its sentences."""
    response = client.post(f"/api/docs/{doc_id}/ask", json={"question": question, "topic": topic})
    print(response.text)
    turns = client.get(f"/api/docs/{doc_id}/turns").json()
    if not turns or turns[-1]["question"] != question or not turns[-1]["reply"]["sentences"]:
        raise SystemExit(f"no reply to “{question}”; run it again")
    return {"question": question, "reply": turns[-1]["reply"]}


def exam(client: TestClient, doc_id: str) -> tuple[dict, dict]:
    """One hard question with its steps, and one whose wrong option names a mistake."""
    made = client.post(f"/api/docs/{doc_id}/exams", json={"count": 6, "level": "hard"})
    url = f"/api/exams/{made.json()['id']}"
    view = wait(client, url, lambda v: v["status"] != "making")
    for question in view["questions"]:
        given = question["options"][0] if question["options"] else "0"
        view = client.post(
            f"{url}/responses/{question['position']}/check", json={"given": given}
        ).json()
    print(json.dumps(view["questions"], ensure_ascii=False, indent=1))
    solved = [q for q in view["questions"] if q.get("steps") and not q.get("shown")]
    missed = [
        (q, option)
        for q in view["questions"]
        for option in q["options"]
        if option != q["answer"] and option in q.get("notes", {})
    ]
    if not solved or not missed:
        raise SystemExit("no solved question, or none with a named mistake; run it again")
    wrong, picked = next((m for m in missed if m[0] != solved[0]), missed[0])
    keep = ("prompt", "options", "answer", "prompt_parts", "options_parts")
    hard = {key: solved[0][key] for key in (*keep, "steps", "sort")}
    lost = {key: wrong[key] for key in (*keep, "sort")} | {
        "picked": picked,
        "why": wrong["notes"][picked],
    }
    return hard, lost


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep", type=Path, help="data folder to leave behind")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    # Only what is shown is written: not the lessons of every topic.
    Studio.prepare = lambda self, doc_id: None
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(args.keep or temporary)
        settings = replace(load_settings(), data_dir=folder)
        client = TestClient(server.create_app(settings), base_url="http://127.0.0.1")
        doc_id = client.post("/api/docs/sample").json()["id"]
        wait(client, "/api/docs", lambda docs: docs[0]["status"] != "preparing")
        document = client.get(f"/api/docs/{doc_id}").json()
        topic = next(t for t in document["topics"] if t["title"].startswith(TOPIC))
        url = f"/api/docs/{doc_id}/topics/{topic['id']}"
        found = wait(
            client,
            url,
            lambda r: r["state"] == "failed" or (r["state"] == "ready" and not r["checking"]),
        )
        if found["state"] == "failed":
            raise SystemExit(f"the lesson failed: {found['error']}")
        lesson = found["lesson"]
        print(json.dumps(lesson, ensure_ascii=False, indent=1))
        asked = ask(client, doc_id, topic["id"], QUESTION)
        more = ask(client, doc_id, topic["id"], FOLLOW_UP)
        hard, missed = exam(client, doc_id)

        sentences = [
            s for section in lesson["sections"] for k in ("why", "what", "how") for s in section[k]
        ]
        sentences += asked["reply"]["sentences"] + more["reply"]["sentences"]
        path = folder / "files" / f"{doc_id}.pdf"
        sheets = {}
        for number in sorted({lesson["pages"][0], *(s["page"] for s in sentences if s["page"])}):
            name = f"page-{number}.png"
            (OUT / name).write_bytes(render_page(path, number, PAGE_WIDTH))
            sheets[str(number)] = f"/demo/{name}"
        demo = {
            "model": settings.chat_model,
            "title": document["title"],
            "ratio": round(page_ratios(path)[0], 5),
            "pages": document["page_count"],
            "topics": [t["title"] for t in document["topics"]],
            "page": {"src": sheets[str(lesson["pages"][0])]},
            "sheets": sheets,
            "lesson": lesson,
            "ask": asked,
            "more": more,
            "hard": hard,
            "missed": missed,
        }
    (OUT / "demo.json").write_text(
        json.dumps(demo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    print(f"wrote {OUT / 'demo.json'} with {demo['model']}")


if __name__ == "__main__":
    main()
