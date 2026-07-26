"""`render_book_html()` -- RenderBookHtmlStage: turns a composed
book (`tuple[ComposedBookPage, ...]`) into the HTML half of the output
package. Deterministic by construction: no wall-clock timestamps, no
absolute filesystem paths, stable page ordering (already guaranteed by
`compose_book()`'s sort), and every asset reference is a stable
relative path (`assets/scene-artwork/<take_id>.png`) rather than an
environment-dependent one.

`RenderBookPdfStage` (`pdf.py`) is a *separate module* but consumes
the exact same `ComposedBookPage` tuple this module does -- one
composition source, two output formats. Neither module reads from the
other; `pipeline.py` is what calls both against the same input.
"""

from __future__ import annotations

import html as html_lib

from numeria_forge.books.models import CompiledBook, ComposedBookPage


def _region_style(region: dict) -> str:
    x = region.get("x", 0)
    y = region.get("y", 0)
    width = region.get("width", 100)
    height = region.get("height", 100)
    return (
        f"left:{x}%;top:{y}%;width:{width}%;height:{height}%;"
    )


def _asset_path(page: ComposedBookPage) -> str:
    return f"assets/scene-artwork/{page.artwork_take_id}.png"


def _page_body(page: ComposedBookPage, *, asset_prefix: str = "") -> str:
    regions = page.layout_regions or {}
    artwork_region = regions.get("artwork") or {"x": 0, "y": 0, "width": 100, "height": 78}
    narration_region = regions.get("narration") or {"x": 8, "y": 80, "width": 84, "height": 16}

    title = html_lib.escape(page.title)
    narration_text = html_lib.escape(page.narration_text)
    asset_path = asset_prefix + _asset_path(page)

    return f'''<section class="book-page" data-page-id="{page.page_id}" data-page-number="{page.page_number}">
  <h2 class="book-page-title">{title}</h2>
  <div class="book-page-canvas" data-layout="{html_lib.escape(page.layout_template)}">
    <img class="book-page-artwork" style="{_region_style(artwork_region)}" src="{asset_path}" width="{page.artwork_width}" height="{page.artwork_height}" alt="{title}">
    <p class="book-page-narration" style="{_region_style(narration_region)}">{narration_text}</p>
  </div>
  <footer class="book-page-provenance">
    scene <code>{page.scene_id}</code> &middot;
    narration <code>{page.narration_id}</code> &middot;
    artwork take <code>{page.artwork_take_id}</code> &middot;
    sha256 <code>{page.artwork_sha256[:12]}&hellip;</code>
  </footer>
</section>'''


_STYLE = """
body { font-family: Georgia, serif; margin: 0; background: #f4f4f5; }
.book-page { page-break-after: always; box-sizing: border-box; padding: 24px; max-width: 900px; margin: 24px auto; background: #fff; border: 1px solid #d8dce3; border-radius: 8px; }
.book-page-title { font-size: 1rem; text-transform: uppercase; letter-spacing: 0.05em; color: #6b7280; margin: 0 0 16px; }
.book-page-canvas { position: relative; width: 100%; aspect-ratio: 4 / 3; background: #111; border-radius: 6px; overflow: hidden; }
.book-page-artwork { position: absolute; object-fit: cover; }
.book-page-narration { position: absolute; margin: 0; background: rgba(255,255,255,0.92); padding: 8px 12px; border-radius: 4px; font-size: 1rem; line-height: 1.4; overflow: auto; }
.book-page-provenance { margin-top: 12px; font-size: 0.7rem; color: #9ca3af; font-family: monospace; }
.book-nav { text-align: center; padding: 12px; font-family: sans-serif; font-size: 0.85rem; }
"""


def render_book_html(compiled: CompiledBook) -> dict[str, str]:
    """Returns `{relative_path: text_content}` -- `pipeline.py` writes
    each entry to disk under `build/books/<book_id>/`. Produces both a
    single assembled `book.html` (every page in reading order, for
    print/PDF-adjacent browsing) and one `pages/page-NNN.html` per
    page (for individual-page linking), built from the exact same
    `_page_body()` so the two never diverge."""

    files: dict[str, str] = {}

    all_bodies = "\n".join(_page_body(page) for page in compiled.pages)
    files["book.html"] = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{html_lib.escape(compiled.title)}</title>
<style>{_STYLE}</style>
</head>
<body>
<main>
{all_bodies}
</main>
</body>
</html>
'''

    for index, page in enumerate(compiled.pages):
        prev_link = (
            f'<a href="page-{compiled.pages[index - 1].page_number:03d}.html">&larr; Previous</a>'
            if index > 0
            else "<span></span>"
        )
        next_link = (
            f'<a href="page-{compiled.pages[index + 1].page_number:03d}.html">Next &rarr;</a>'
            if index < len(compiled.pages) - 1
            else "<span></span>"
        )

        files[f"pages/page-{page.page_number:03d}.html"] = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{html_lib.escape(compiled.title)} -- Page {page.page_number}</title>
<style>{_STYLE}</style>
</head>
<body>
<main>
{_page_body(page, asset_prefix="../")}
</main>
<nav class="book-nav">{prev_link} &nbsp;|&nbsp; {next_link}</nav>
</body>
</html>
'''

    return files
