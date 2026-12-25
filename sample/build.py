"""Build the sample lecture note: uv run python sample/build.py

Uses only the fonts bundled with the typst package, so the result is the same on
every computer and needs no network. The document date is fixed in the source.
"""

from datetime import UTC, datetime
from pathlib import Path

import typst

SOURCE = Path(__file__).with_name("olasiligin-temelleri.typ")
TARGET = SOURCE.with_suffix(".pdf")
FIXED_DATE = datetime(2026, 12, 25, tzinfo=UTC)


def build() -> None:
    pdf = typst.compile(SOURCE, format="pdf", ignore_system_fonts=True, timestamp=FIXED_DATE)
    TARGET.write_bytes(pdf)


if __name__ == "__main__":
    build()
    print(f"{TARGET.name} written")
