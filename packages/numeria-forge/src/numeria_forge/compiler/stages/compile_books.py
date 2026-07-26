"""Compiler stage: compile every Book entity that has a `page_ids`
list into a real HTML + PDF book under `build/books/<book_id>/`
(v0.70.0 -- "Book Composition Pipeline").

    Canon
      |
      v
    LoadCanonStage / ValidateCanonStage / ... / BuildKnowledgeModelStage
      |
      v
    CompileBooksStage  <- this stage
      |
      +-- for each Book entity with a non-empty `page_ids`:
      |     numeria_forge.books.pipeline.compile_book(query, book_id,
      |       output_root=context.build_directory / "books")
      |       -> resolves every page's Scene/SceneArtwork/
      |          ArtworkTake/Narration/PageLayout, composes immutable
      |          ComposedBookPage view models, renders book.html +
      |          pages/page-NNN.html + book.pdf + manifest.json,
      |          writes them directly to disk (not queued through
      |          context.generated_assets -- that path is text-only,
      |          and a compiled book's PDF and copied PNG assets are
      |          binary, the same reasoning
      |          `numeria_forge.artwork.pipeline.generate_take()`
      |          writes its image bytes directly rather than through
      |          the artifact queue).
      |     always: extend context.diagnostics with every diagnostic
      |       resolve_book() found -- an ERROR (broken reference,
      |       unpublished artwork, unapproved narration, ...) fails
      |       the build and skips writing that book's output
      |       ("no orphan books allowed", the same "no orphan lessons
      |       allowed" convention CompileLessonsStage applies).
      v
    PublishGeneratedAssetsStage (unaffected -- this stage writes its
      own output directly, nothing queued for it to publish)

A Book with no `page_ids` at all is skipped silently, not flagged --
most of the real Canon's Book entities (3 of 4, as of v0.70.0) predate
this release and are not yet composed as print books, which is a fact
about how far authoring has gotten, not a defect.
"""

from __future__ import annotations

from pathlib import Path

from numeria_forge.books.models import BookCompositionError
from numeria_forge.books.pipeline import compile_book
from numeria_forge.compiler.context import CompilerContext
from numeria_forge.compiler.stage import CompilerStage
from numeria_forge.diagnostics import Diagnostic, Severity

BOOKS_BUCKET = "books"


class CompileBooksStage(CompilerStage):
    @property
    def name(self) -> str:
        return "compile-books"

    def execute(self, context: CompilerContext) -> CompilerContext:
        if context.knowledge_model is None:
            raise RuntimeError(
                "CompileBooksStage requires BuildKnowledgeModelStage to "
                "run first."
            )

        if context.build_directory is None:
            raise RuntimeError(
                "CompileBooksStage requires context.build_directory to be set."
            )

        query = context.knowledge_model.query
        output_root = context.build_directory / BOOKS_BUCKET

        books_considered = 0
        books_compiled = 0
        books_skipped_no_pages = 0
        books_failed = 0
        pages_compiled = 0

        for book in query.entities_of_type("Book"):
            if not book.get("page_ids"):
                books_skipped_no_pages += 1
                continue

            books_considered += 1

            try:
                result = compile_book(
                    query=query, book_id=book.id, output_root=output_root
                )
            except BookCompositionError as error:
                # Defensive only -- in practice unreachable from this
                # loop (book.id always resolves and page_ids was just
                # checked truthy), but a broken precondition should
                # become a diagnostic and move on to the next book,
                # never crash the whole compile.
                context.diagnostics.append(
                    Diagnostic(
                        severity=Severity.ERROR,
                        code="books.composition-error",
                        message=str(error),
                    )
                )
                books_failed += 1
                continue

            context.diagnostics.extend(result.diagnostics)

            if result.success:
                books_compiled += 1
                pages_compiled += len(book.get("page_ids") or ())
            else:
                books_failed += 1

        context.last_stage_metrics.update(
            {
                "books_considered": books_considered,
                "books_compiled": books_compiled,
                "books_skipped_no_pages": books_skipped_no_pages,
                "books_failed": books_failed,
                "pages_compiled": pages_compiled,
            }
        )

        return context
