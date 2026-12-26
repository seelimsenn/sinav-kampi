"""Build the sample lecture note: uv run python sample/build.py

Uses only the fonts bundled with the typst package, so the result is the same on
every computer and needs no network. The document date is fixed in the source.
"""

from datetime import UTC, datetime
from pathlib import Path

import typst

NOTES = {  # name -> the document date fixed in its source
    "olasiligin-temelleri": datetime(2026, 12, 25, tzinfo=UTC),
    "surekli-degiskenler": datetime(2026, 12, 26, tzinfo=UTC),
}


def build() -> None:
    for name, date in NOTES.items():
        source = Path(__file__).with_name(f"{name}.typ")
        pdf = typst.compile(source, format="pdf", ignore_system_fonts=True, timestamp=date)
        source.with_suffix(".pdf").write_bytes(pdf)
        print(f"{name}.pdf written")


if __name__ == "__main__":
    build()
