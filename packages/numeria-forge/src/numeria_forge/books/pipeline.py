"""`compile_book()` -- the single high-level entry point both
`CompileBooksStage` (the real compiler pipeline) and the `forge book`
CLI commands call: resolve -> compose -> render (html/pdf) -> write to
disk -> return a result carrying every diagnostic and every file
actually written. Mirrors `numeria_forge.artwork.pipeline`'s own
"one pipeline module, multiple callers" shape.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from numeria_forge.books.composer import compose_book
from numeria_forge.books.models import BookCompositionError, CompiledBook
from numeria_forge.books.pdf import build_book_pdf
from numeria_forge.books.renderer import render_book_html
from numeria_forge.books.resolver import resolve_book
from numeria_forge.diagnostics import Diagnostic
from numeria_forge.knowledge.query import KnowledgeQuery

DEFAULT_FORMATS: frozenset[str] = frozenset({"html", "pdf"})


@dataclass(frozen=True, slots=True)
class BookCompilationResult:
    book_id: str
    success: bool
    diagnostics: tuple[Diagnostic, ...]
    written_paths: tuple[Path, ...] = field(default_factory=tuple)


def _build_manifest(compiled: CompiledBook) -> dict:
    """Every published page's full traceability back to its source
    Canon entities and media hash -- deliberately no wall-clock
    timestamp field, so two compiles of the same unchanged Canon
    produce byte-identical JSON."""

    return {
        "book_id": compiled.book_id,
        "title": compiled.title,
        "page_count": len(compiled.pages),
        "pages": [
            {
                "page_id": page.page_id,
                "page_number": page.page_number,
                "scene_id": page.scene_id,
                "scene_artwork_id": page.scene_artwork_id,
                "narration_id": page.narration_id,
                "layout_id": page.layout_id,
                "artwork_take_id": page.artwork_take_id,
                "artwork_sha256": page.artwork_sha256,
                "artwork_width": page.artwork_width,
                "artwork_height": page.artwork_height,
                "character_ids": list(page.character_ids),
            }
            for page in compiled.pages
        ],
    }


def compile_book(
    *,
    query: KnowledgeQuery,
    book_id: str,
    output_root: Path,
    formats: frozenset[str] = DEFAULT_FORMATS,
) -> BookCompilationResult:
    resolved = resolve_book(book_id, query)  # raises BookCompositionError

    if not CompiledBook(
        book_id=resolved.book.id, title="", pages=(), diagnostics=resolved.diagnostics
    ).success:
        return BookCompilationResult(
            book_id=book_id, success=False, diagnostics=resolved.diagnostics
        )

    pages = compose_book(resolved)
    compiled = CompiledBook(
        book_id=resolved.book.id,
        title=resolved.book.get("title") or resolved.book.get("name") or book_id,
        pages=pages,
        diagnostics=resolved.diagnostics,
    )

    book_output_root = output_root / book_id
    written: list[Path] = []

    if "html" in formats:
        for relative_path, content in render_book_html(compiled).items():
            destination = book_output_root / relative_path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(content, encoding="utf-8")
            written.append(destination)

        assets_dir = book_output_root / "assets" / "scene-artwork"
        assets_dir.mkdir(parents=True, exist_ok=True)
        for page in compiled.pages:
            asset_destination = assets_dir / f"{page.artwork_take_id}.png"
            asset_destination.write_bytes(page.artwork_image_path.read_bytes())
            written.append(asset_destination)

    if "pdf" in formats:
        pdf_bytes = build_book_pdf(compiled.pages)
        pdf_destination = book_output_root / "book.pdf"
        pdf_destination.parent.mkdir(parents=True, exist_ok=True)
        pdf_destination.write_bytes(pdf_bytes)
        written.append(pdf_destination)

    manifest_destination = book_output_root / "manifest.json"
    manifest_destination.parent.mkdir(parents=True, exist_ok=True)
    manifest_destination.write_text(
        json.dumps(_build_manifest(compiled), indent=2, sort_keys=False) + "\n",
        encoding="utf-8",
    )
    written.append(manifest_destination)

    return BookCompilationResult(
        book_id=book_id,
        success=True,
        diagnostics=compiled.diagnostics,
        written_paths=tuple(written),
    )
