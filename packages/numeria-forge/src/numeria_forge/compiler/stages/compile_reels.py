"""Compiler stage: compile every Reel entity into a real, timed
HTML output + manifest.json under `build/reels/<reel_id>/` (v0.75.0
-- "Reel Composition Pipeline"). Mirrors `CompileBooksStage` exactly,
one stage over.

    Canon
      |
      v
    ... / BuildKnowledgeModelStage
      |
      v
    CompileBooksStage        <- composes Books into build/books/
      |
      v
    CompileReelsStage  <- this stage
      |
      +-- for each Reel entity:
      |     numeria_forge.reel.pipeline.compile_reel(query, reel_id,
      |       output_root=context.build_directory / "reels")
      |       -> resolves the Reel's Book (reusing
      |          books.resolver.resolve_book() rather than
      |          re-walking the same graph), resolves each page's
      |          optional narration voice take, computes real
      |          per-frame durations + cumulative start times,
      |          renders reel.html + manifest.json, copies artwork/
      |          voice assets, writes them directly to disk (same
      |          "binary assets bypass the text-only artifact queue"
      |          reasoning CompileBooksStage documents for its own
      |          PNG/PDF output).
      |     always: extend context.diagnostics with every diagnostic
      |       resolve_reel() found -- an ERROR (the underlying Book
      |       itself fails to resolve/compose) fails the build and
      |       skips writing that reel's output ("no orphan reels
      |       allowed").
      v
    PublishGeneratedAssetsStage (unaffected -- this stage writes its
      own output directly, nothing queued for it to publish)

Placed immediately after CompileBooksStage in the stage list: a Reel
always resolves through the exact same Book/BookPage/Scene graph
Book Composition already walks, so running right after it keeps every
book-shaped compilation concern in one place, even though
`resolve_reel()` calls `resolve_book()` itself rather than depending
on `CompileBooksStage`'s own output (the two stages don't actually
share state -- this is purely about keeping the stage list readable).
"""

from __future__ import annotations

from numeria_forge.compiler.context import CompilerContext
from numeria_forge.compiler.stage import CompilerStage
from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.reel.models import ReelCompositionError
from numeria_forge.reel.pipeline import compile_reel

REELS_BUCKET = "reels"


class CompileReelsStage(CompilerStage):
    @property
    def name(self) -> str:
        return "compile-reels"

    def execute(self, context: CompilerContext) -> CompilerContext:
        if context.knowledge_model is None:
            raise RuntimeError(
                "CompileReelsStage requires BuildKnowledgeModelStage to "
                "run first."
            )

        if context.build_directory is None:
            raise RuntimeError(
                "CompileReelsStage requires context.build_directory to be set."
            )

        query = context.knowledge_model.query
        output_root = context.build_directory / REELS_BUCKET

        reels_considered = 0
        reels_compiled = 0
        reels_failed = 0
        frames_compiled = 0

        for reel in query.entities_of_type("Reel"):
            reels_considered += 1

            try:
                result = compile_reel(
                    query=query, reel_id=reel.id, output_root=output_root
                )
            except ReelCompositionError as error:
                context.diagnostics.append(
                    Diagnostic(
                        severity=Severity.ERROR,
                        code="reel.composition-error",
                        message=str(error),
                    )
                )
                reels_failed += 1
                continue

            context.diagnostics.extend(result.diagnostics)

            if result.success:
                reels_compiled += 1
                frames_compiled += result.frame_count
            else:
                reels_failed += 1

        context.last_stage_metrics.update(
            {
                "reels_considered": reels_considered,
                "reels_compiled": reels_compiled,
                "reels_failed": reels_failed,
                "frames_compiled": frames_compiled,
            }
        )

        return context
