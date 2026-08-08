"""Manuscript Book Compile (v4.40.0) -- the "Draft to Production"
bridge.

The v0.70 picture-book pipeline (`resolver.py`/`composer.py`) compiles
Books built from `page_ids` -> `BookPage` entities, where every page
requires a published artwork take, narration, and layout. Books
authored through the Story Architect have a different shape: the Book
points at Scenes, and the prose lives in each Scene's `draft` field
(the Chapter Writing Workspace's manuscript state). Before this
module, those books had no path out of Draft at all -- text-complete
stories simply could not be compiled.

This module is that path: a deterministic, all-or-nothing manuscript
compile. Chapters are the Book's Scenes in id order; a chapter's text
is the Scene's real `draft`, split into paragraphs on blank lines
(single line breaks inside a paragraph are preserved -- children's
prose uses them deliberately). A Book with any unwritten Scene
compiles to *nothing*, with one ERROR diagnostic per unwritten Scene
naming exactly what to finish -- a manuscript with a missing chapter
is worse than no manuscript (the same convention `CompiledBook`
established).

Outputs (build/books/<book_id>/): `manuscript.html`,
`manuscript.pdf`, `manuscript.manifest.json`. Deliberately distinct
filenames from the picture-book pipeline's `index.html`/`book.pdf`,
so the two production forms of one Book can coexist: the manuscript
is the *text-first* production artifact available the moment writing
finishes; the picture book remains the fully-illustrated final form.

Determinism: no timestamps, no absolute paths, stable ordering
(scenes sorted by id), and the PDF is built with the same
stdlib-only `_PdfWriter` the picture-book pipeline proved
byte-stable in v0.70.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.books.pdf import (
    BODY_FONT_SIZE,
    LINE_HEIGHT_PT,
    MARGIN_PT,
    PAGE_HEIGHT_PT,
    PAGE_WIDTH_PT,
    TITLE_FONT_SIZE,
    _PdfWriter,
    _pdf_escape,
    _wrap_text,
)

import html as html_lib


def _err(code: str, message: str) -> Diagnostic:
    return Diagnostic(severity=Severity.ERROR, code=code, message=message)


@dataclass(frozen=True, slots=True)
class ManuscriptChapter:
    """One chapter, fully resolved from one Scene's real Canon."""

    scene_id: str
    number: int
    title: str
    paragraphs: tuple[str, ...]
    draft_sha256: str
    word_count: int


@dataclass(frozen=True, slots=True)
class CompiledManuscript:
    book_id: str
    title: str
    story_hook: str
    chapters: tuple[ManuscriptChapter, ...]
    diagnostics: tuple[Diagnostic, ...] = field(default_factory=tuple)

    @property
    def success(self) -> bool:
        return not any(
            d.severity == Severity.ERROR for d in self.diagnostics
        )


def _split_paragraphs(draft: str) -> tuple[str, ...]:
    """Blank-line-separated blocks; single line breaks inside a block
    are preserved (rendered as soft breaks). Trailing/leading
    whitespace normalized per line -- nothing else touched."""

    blocks: list[str] = []
    current: list[str] = []

    for raw_line in draft.splitlines():
        line = raw_line.strip()
        if line:
            current.append(line)
        elif current:
            blocks.append("\n".join(current))
            current = []

    if current:
        blocks.append("\n".join(current))

    return tuple(blocks)


def resolve_manuscript(
    book_id: str, query
) -> CompiledManuscript:
    """Resolve a Scene-draft Book into chapters. All-or-nothing: any
    unwritten Scene empties `chapters` and reports exactly which
    Scenes still need writing."""

    book = query.get(book_id)

    if book is None or book.type != "Book":
        return CompiledManuscript(
            book_id=book_id,
            title=book_id,
            story_hook="",
            chapters=(),
            diagnostics=(
                _err(
                    "manuscript.unknown-book",
                    f"no Book found with id '{book_id}'",
                ),
            ),
        )

    title = book.get("title") or book.get("name") or book_id
    story_hook = (book.get("story_hook") or "").strip()

    scenes = sorted(
        (
            entity
            for entity in query.entities_of_type("Scene")
            if isinstance(entity.get("book"), dict)
            and entity.get("book").get("id") == book_id
        ),
        key=lambda entity: entity.id,
    )

    diagnostics: list[Diagnostic] = []

    if not scenes:
        diagnostics.append(
            _err(
                "manuscript.no-scenes",
                f"Book '{book_id}' has no Scenes pointing at it -- "
                "nothing to compile into a manuscript",
            )
        )

    chapters: list[ManuscriptChapter] = []

    for number, scene in enumerate(scenes, start=1):
        draft = (scene.get("draft") or "").strip()

        if not draft:
            diagnostics.append(
                _err(
                    "manuscript.unwritten-scene",
                    f"Scene '{scene.id}' "
                    f"({scene.get('name') or 'untitled'}) has no "
                    "draft -- finish writing it in the Chapter "
                    "Writing Workspace before compiling",
                )
            )
            continue

        chapters.append(
            ManuscriptChapter(
                scene_id=scene.id,
                number=number,
                title=scene.get("name") or scene.id,
                paragraphs=_split_paragraphs(draft),
                draft_sha256=hashlib.sha256(
                    draft.encode("utf-8")
                ).hexdigest(),
                word_count=len(draft.split()),
            )
        )

    has_errors = any(
        d.severity == Severity.ERROR for d in diagnostics
    )

    return CompiledManuscript(
        book_id=book_id,
        title=title,
        story_hook=story_hook,
        chapters=() if has_errors else tuple(chapters),
        diagnostics=tuple(diagnostics),
    )


# ------------------------------------------------------------- HTML


_STYLE = """
body { margin: 0; background: #f5f2ec; color: #23211c;
  font-family: Georgia, 'Times New Roman', serif; }
main.manuscript { max-width: 44rem; margin: 0 auto;
  padding: 4rem 2rem 6rem; }
header.manuscript-cover { text-align: center;
  padding: 4rem 0 3rem; border-bottom: 1px solid #d8d2c4; }
header.manuscript-cover h1 { font-size: 2.4rem; margin: 0; }
p.manuscript-hook { font-style: italic; color: #5f594c;
  margin-top: 1rem; }
section.manuscript-chapter { margin-top: 3.5rem; }
section.manuscript-chapter h2 { font-size: 1.5rem;
  border-bottom: 1px solid #e2ddd1; padding-bottom: 0.4rem; }
section.manuscript-chapter p { line-height: 1.7;
  margin: 1rem 0; }
footer.manuscript-provenance { margin-top: 1.5rem;
  font-family: ui-monospace, Menlo, monospace;
  font-size: 0.7rem; color: #8a8272; }
"""


def render_manuscript_html(
    manuscript: CompiledManuscript,
) -> dict[str, str]:
    """{relative_path: content} -- mirrors `render_book_html`'s
    contract so `compile_manuscript` writes files the same way."""

    chapters_html: list[str] = []

    for chapter in manuscript.chapters:
        paragraphs = "\n".join(
            "    <p>"
            + html_lib.escape(paragraph).replace("\n", "<br>")
            + "</p>"
            for paragraph in chapter.paragraphs
        )
        chapters_html.append(
            f'''  <section class="manuscript-chapter" data-scene-id="{chapter.scene_id}">
    <h2>Chapter {chapter.number} &mdash; {html_lib.escape(chapter.title)}</h2>
{paragraphs}
    <footer class="manuscript-provenance">
      scene <code>{chapter.scene_id}</code> &middot;
      draft sha256 <code>{chapter.draft_sha256[:12]}&hellip;</code> &middot;
      {chapter.word_count} words
    </footer>
  </section>'''
        )

    hook_html = (
        f'  <p class="manuscript-hook">{html_lib.escape(manuscript.story_hook)}</p>\n'
        if manuscript.story_hook
        else ""
    )

    body = "\n".join(chapters_html)
    total_words = sum(c.word_count for c in manuscript.chapters)

    html = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{html_lib.escape(manuscript.title)}</title>
<style>{_STYLE}</style>
</head>
<body>
<main class="manuscript" data-book-id="{manuscript.book_id}">
<header class="manuscript-cover">
  <h1>{html_lib.escape(manuscript.title)}</h1>
{hook_html}  <p class="manuscript-hook">{len(manuscript.chapters)} chapters &middot; {total_words} words</p>
</header>
{body}
</main>
</body>
</html>
'''

    return {"manuscript.html": html}


# -------------------------------------------------------------- PDF


CHAPTER_FONT_SIZE = 16.0


def build_manuscript_pdf(
    manuscript: CompiledManuscript,
) -> bytes:
    """Text-flow PDF built on the same stdlib `_PdfWriter` the
    picture-book pipeline proved deterministic in v0.70. Pages break
    when the text cursor reaches the bottom margin; every content
    page carries a page number."""

    text_width = PAGE_WIDTH_PT - 2 * MARGIN_PT
    top_y = PAGE_HEIGHT_PT - MARGIN_PT
    bottom_y = MARGIN_PT + LINE_HEIGHT_PT

    # Each page = list of (font_size, x, y, text) draw ops.
    pages: list[list[tuple[float, float, float, str]]] = []
    current: list[tuple[float, float, float, str]] = []
    y = top_y

    def new_page() -> None:
        nonlocal current, y
        if current:
            pages.append(current)
        current = []
        y = top_y

    def emit(text: str, size: float, *, gap: float = 0.0) -> None:
        nonlocal y
        if y - gap < bottom_y:
            new_page()
        else:
            y -= gap
        for line in _wrap_text(
            text, max_width_pt=text_width, font_size=size
        ):
            if y < bottom_y:
                new_page()
            current.append((size, MARGIN_PT, y, line))
            y -= LINE_HEIGHT_PT

    # Title page.
    y = top_y - 200
    emit(manuscript.title, TITLE_FONT_SIZE)
    if manuscript.story_hook:
        emit(manuscript.story_hook, BODY_FONT_SIZE, gap=24)
    new_page()

    for chapter in manuscript.chapters:
        emit(
            f"Chapter {chapter.number} -- {chapter.title}",
            CHAPTER_FONT_SIZE,
            gap=12,
        )
        for paragraph in chapter.paragraphs:
            first = True
            for line in paragraph.split("\n"):
                emit(
                    line,
                    BODY_FONT_SIZE,
                    gap=10 if first else 0,
                )
                first = False
        y -= 8

    new_page()  # flush the final page

    writer = _PdfWriter()
    font_number = writer.add(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    )
    pages_placeholder_number = writer.add(b"")
    page_refs: list[int] = []

    for index, ops in enumerate(pages, start=1):
        content_lines: list[str] = []
        for size, x, y_pos, text in ops:
            content_lines.extend(
                [
                    "BT",
                    f"/F1 {size:.0f} Tf",
                    f"{x:.2f} {y_pos:.2f} Td",
                    f"({_pdf_escape(text)}) Tj",
                    "ET",
                ]
            )
        # Page number, skipped on the title page.
        if index > 1:
            content_lines.extend(
                [
                    "BT",
                    "/F1 10 Tf",
                    f"{PAGE_WIDTH_PT / 2 - 8:.2f} {MARGIN_PT / 2:.2f} Td",
                    f"({index - 1}) Tj",
                    "ET",
                ]
            )

        content_bytes = (
            "\n".join(content_lines) + "\n"
        ).encode("latin-1", "replace")

        content_number = writer.add(
            f"<< /Length {len(content_bytes)} >>\nstream\n".encode(
                "ascii"
            )
            + content_bytes
            + b"\nendstream"
        )

        page_number = writer.add(b"")
        page_refs.append(page_number)
        writer.patch(
            page_number,
            (
                f"<< /Type /Page /Parent {pages_placeholder_number} 0 R "
                f"/MediaBox [0 0 {PAGE_WIDTH_PT:.0f} {PAGE_HEIGHT_PT:.0f}] "
                f"/Resources << /Font << /F1 {font_number} 0 R >> >> "
                f"/Contents {content_number} 0 R >>"
            ).encode("ascii"),
        )

    kids = " ".join(f"{ref} 0 R" for ref in page_refs)
    writer.patch(
        pages_placeholder_number,
        f"<< /Type /Pages /Kids [{kids}] /Count {len(page_refs)} >>".encode(
            "ascii"
        ),
    )
    catalog_number = writer.add(
        f"<< /Type /Catalog /Pages {pages_placeholder_number} 0 R >>".encode(
            "ascii"
        )
    )
    return writer.render(root_object_number=catalog_number)


# --------------------------------------------------------- pipeline


def is_manuscript_book(book) -> bool:
    """The routing predicate `forge book compile` and Book Studio
    share: a Book with `page_ids` is a picture book (v0.70 path);
    a Book without them is a Scene-draft manuscript book."""

    return not (book.get("page_ids") or ())


def compile_manuscript(
    *,
    query,
    book_id: str,
    output_root: Path,
):
    from numeria_forge.books.pipeline import BookCompilationResult

    manuscript = resolve_manuscript(book_id, query)

    if not manuscript.success:
        return BookCompilationResult(
            book_id=book_id,
            success=False,
            diagnostics=manuscript.diagnostics,
        )

    book_output_root = output_root / book_id
    written: list[Path] = []

    for relative_path, content in render_manuscript_html(
        manuscript
    ).items():
        destination = book_output_root / relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(content, encoding="utf-8")
        written.append(destination)

    pdf_destination = book_output_root / "manuscript.pdf"
    pdf_destination.parent.mkdir(parents=True, exist_ok=True)
    pdf_destination.write_bytes(build_manuscript_pdf(manuscript))
    written.append(pdf_destination)

    manifest = {
        "book_id": manuscript.book_id,
        "kind": "manuscript",
        "title": manuscript.title,
        "chapter_count": len(manuscript.chapters),
        "word_count": sum(
            c.word_count for c in manuscript.chapters
        ),
        "chapters": [
            {
                "scene_id": c.scene_id,
                "number": c.number,
                "title": c.title,
                "word_count": c.word_count,
                "draft_sha256": c.draft_sha256,
            }
            for c in manuscript.chapters
        ],
    }
    manifest_destination = (
        book_output_root / "manuscript.manifest.json"
    )
    manifest_destination.write_text(
        json.dumps(manifest, indent=2, sort_keys=False) + "\n",
        encoding="utf-8",
    )
    written.append(manifest_destination)

    return BookCompilationResult(
        book_id=book_id,
        success=True,
        diagnostics=manuscript.diagnostics,
        written_paths=tuple(written),
    )
