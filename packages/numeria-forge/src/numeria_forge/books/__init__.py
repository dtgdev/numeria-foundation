"""`numeria_forge.books` -- the Book Composition Pipeline (v0.70.0).

    Canon (Book/BookPage/Scene/SceneArtwork/Narration/PageLayout)
        |
        v
    resolve_book()      (resolver.py -- resolution + validation,
        |                 mirrors numeria_forge.lessons.resolve_lesson)
        v
    compose_book()       (composer.py -- immutable ComposedBookPage
        |                 view models)
        v
    render_book_html()   (renderer.py)      build_book_pdf()  (pdf.py)
        |                                        |
        v                                        v
    build/books/<book_id>/{book.html,pages/*.html,manifest.json,book.pdf}

A book page is composition, not duplicated content: `BookPage` entities
reference the Scene/PageLayout/Narration/SceneArtwork entities that
already exist in the Canon rather than copying their prose, images, or
markup. See docs/architecture/BOOK_COMPOSITION_PIPELINE.md.
"""

from numeria_forge.books.models import (
    BookCompositionError,
    ComposedBookPage,
    CompiledBook,
)
from numeria_forge.books.resolver import resolve_book, find_book_ids_for_scene
from numeria_forge.books.composer import compose_book
from numeria_forge.books.pipeline import compile_book, BookCompilationResult

__all__ = [
    "BookCompositionError",
    "ComposedBookPage",
    "CompiledBook",
    "resolve_book",
    "find_book_ids_for_scene",
    "compose_book",
    "compile_book",
    "BookCompilationResult",
]
