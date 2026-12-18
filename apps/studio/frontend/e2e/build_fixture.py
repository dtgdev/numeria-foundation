"""Build the synthetic foundation used by the Playwright e2e suite.

Usage: python build_fixture.py <root>

Reuses the backend tests' synthetic foundation (invented FIX records plus
the repository's ontology schema files) and adds e2e cases: a book whose
ID is declared by two files, and two books with the same title. Refuses
any root outside the OS temp folder or inside a knowledge/ directory.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import yaml

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[2] / "backend" / "tests"))

import synthetic_foundation  # noqa: E402


def main() -> None:
    root = Path(sys.argv[1]).resolve()
    temp = Path(tempfile.gettempdir()).resolve()
    if temp not in root.parents or "knowledge" in root.parts:
        raise SystemExit(f"refusing e2e root outside {temp} or inside knowledge/: {root}")
    if root.exists():
        raise SystemExit(f"e2e root already exists: {root}")
    synthetic_foundation.build(root, with_git=False)

    books = root / "knowledge" / "books"

    def book(folder: str, book_id: str, title: str) -> None:
        path = books / folder / "entity.yaml"
        path.parent.mkdir(parents=True)
        path.write_text(
            yaml.safe_dump(
                {"id": book_id, "type": "Book", "status": "CANON", "version": "1.0.0", "title": title, "name": title},
                sort_keys=False,
            ),
            encoding="utf-8",
        )

    # Duplicate ID: two files declare NUM-BOOK-000003.
    book("NUM-BOOK-000003-fix-twin-a", "NUM-BOOK-000003", "FIX Twin A")
    book("NUM-BOOK-000003-fix-twin-b", "NUM-BOOK-000003", "FIX Twin B")
    # Similar titles, distinct IDs.
    book("NUM-BOOK-000004-fix-echo", "NUM-BOOK-000004", "FIX Echo")
    book("NUM-BOOK-000005-fix-echo-again", "NUM-BOOK-000005", "FIX Echo")
    print(root)


if __name__ == "__main__":
    main()
