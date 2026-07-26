"""View models for the Book Composition Pipeline (v0.70.0).

`ComposedBookPage` is deliberately the one place resolved values are
allowed to live -- it's *generated output*, produced fresh on every
compile from live Canon data (mirrors `numeria_forge.lessons`'
`CompiledLesson`: the source Canon entity (`BookPage`) stays
reference-only forever; the compiler's own in-memory view model is
where resolution results land). Both `renderer.py` (HTML) and
`pdf.py` (PDF) consume the exact same `ComposedBookPage` tuple, so
HTML and PDF are guaranteed to agree on every page's content -- one
composition source, two output formats, not two independently
authored renderers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from numeria_forge.diagnostics import Diagnostic


class BookCompositionError(Exception):
    """Raised for a precondition failure that prevents even attempting
    resolution: an unknown Book id, or a Book with no `page_ids` at
    all. Distinct from a `Diagnostic` (which represents "this book was
    inspected and found to have a problem") -- this is "this book
    could not be inspected in the first place." Mirrors
    `ArtworkPipelineError`/`VoicePipelineError`'s own single-flat-
    exception-type convention."""


@dataclass(frozen=True, slots=True)
class ComposedBookPage:
    """One page's fully-resolved composition -- everything the HTML
    and PDF renderers need, with nothing left to look up. Built by
    `composer.compose_book()` from a `resolve_book()` result."""

    page_id: str
    page_number: int
    title: str
    scene_id: str
    scene_artwork_id: str
    narration_id: str
    narration_text: str
    layout_id: str
    layout_template: str
    layout_regions: dict
    artwork_take_id: str
    artwork_image_path: Path
    artwork_width: int
    artwork_height: int
    artwork_sha256: str
    character_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class CompiledBook:
    """The full result of resolving+composing one Book -- `pages` is
    empty (not partially populated) whenever any ERROR-severity
    diagnostic exists, the same "no orphan lessons allowed" all-or-
    nothing convention `CompiledLesson.success` established: a book
    with a broken reference never produces a partially-composed
    output, since a print book with a missing page is worse than no
    book at all."""

    book_id: str
    title: str
    pages: tuple[ComposedBookPage, ...]
    diagnostics: tuple[Diagnostic, ...] = field(default_factory=tuple)

    @property
    def success(self) -> bool:
        from numeria_forge.diagnostics import Severity

        return not any(d.severity == Severity.ERROR for d in self.diagnostics)
