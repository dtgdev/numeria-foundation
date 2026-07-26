"""`compose_book()` -- ComposeBookPagesStage: turns a `ResolvedBook`
(raw Canon entity references, possibly incomplete if resolution found
problems) into an immutable tuple of `ComposedBookPage` view models
(fully resolved, nothing left to look up). Only called when
`resolved.diagnostics` contains no ERROR -- see `CompiledBook.success`;
`pipeline.py` is what enforces that gate, this module assumes it
already holds.
"""

from __future__ import annotations

import hashlib

from numeria_forge.books.models import ComposedBookPage
from numeria_forge.books.resolver import ResolvedBook


def compose_book(resolved: ResolvedBook) -> tuple[ComposedBookPage, ...]:
    pages: list[ComposedBookPage] = []

    for page in sorted(resolved.pages, key=lambda p: p.page_number or 0):
        scene = page.scene
        narration = page.narration
        layout = page.layout
        artwork_take = page.artwork_take

        assert scene is not None
        assert narration is not None
        assert layout is not None
        assert artwork_take is not None
        assert page.scene_artwork is not None

        image = artwork_take.get("image") or {}
        image_format = image.get("format") or "png"
        take_directory = artwork_take.source_path.parent
        image_path = take_directory / f"image.{image_format}"
        image_bytes = image_path.read_bytes()

        character_ids = tuple(scene.get("participants") or ())

        pages.append(
            ComposedBookPage(
                page_id=page.book_page.id,
                page_number=int(page.page_number),
                title=scene.get("name") or scene.id,
                scene_id=scene.id,
                scene_artwork_id=page.scene_artwork.id,
                narration_id=narration.id,
                narration_text=(narration.get("text") or "").strip(),
                layout_id=layout.id,
                layout_template=layout.get("template") or "",
                layout_regions=layout.get("regions") or {},
                artwork_take_id=artwork_take.id,
                artwork_image_path=image_path,
                artwork_width=int(image.get("width") or 0),
                artwork_height=int(image.get("height") or 0),
                artwork_sha256=hashlib.sha256(image_bytes).hexdigest(),
                character_ids=character_ids,
            )
        )

    return tuple(pages)
