"""`resolve_reel()` -- ResolveReelStage + ValidateReelCompositionStage
combined into one function, the same "resolution and validation are
the same walk" shape `books.resolver.resolve_book()` established (a
frame's validity is entirely a function of whether its references
resolve to publishable Canon state, so a separate validation pass
would find nothing resolution doesn't already discover).

    ResolveReelStage responsibilities (checked here):
      - load the requested Reel
      - resolve its `book` pointer to a real Book
      - confirm the formal HAS_REEL edge actually exists from that
        Book to this Reel (not just the embedded pointer -- same
        "pointer plus formal edge, both checked" convention
        `resolve_book()` applies to a BookPage's `HAS_BOOK_PAGE` edge)
      - delegate every page's resolution to `books.resolver.resolve_book()`
        directly rather than re-walking the same graph a second way --
        a Reel's pages are exactly a Book's pages, always

    ValidateReelCompositionStage responsibilities (checked here, on
    top of whatever `resolve_book()` itself already found):
      - for each resolved page's Narration, optionally resolve
        MAY_HAVE_VOICE_LINE -> VoiceLine -> the one published
        VoiceTake, if any exist (mirrors
        `storyReelProfile.ts`'s `resolveReels()` exactly, server-side
        instead of client-side -- no new resolution rule, just the
        existing frontend one made canonical)

A Book-level ERROR (broken scene/artwork/narration reference) always
means the whole Reel cannot be compiled, since a Reel has nothing of
its own to compile without a valid underlying Book -- "no orphan
reels allowed," applied here exactly as `resolve_book()` applies "no
orphan books allowed" to book pages. A missing narration voice
take is never an ERROR: `MAY_HAVE_VOICE_LINE` is optional by design
(a Reel can exist for a book with no read-along audio yet -- its
frames just fall back to `FALLBACK_FRAME_DURATION_MS` pacing, exactly
as `PlayMode.tsx` does live).
"""

from __future__ import annotations

from dataclasses import dataclass

from numeria_forge.books.resolver import ResolvedPage, resolve_book
from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.knowledge.query import KnowledgeQuery
from numeria_forge.reel.models import ReelCompositionError


@dataclass(frozen=True, slots=True)
class ResolvedReelPage:
    """One page's Book-level resolution (`resolve_book()`'s own
    `ResolvedPage`), decorated with the reel-specific narration voice
    resolution `resolve_book()` has no reason to know about."""

    page: ResolvedPage
    narration_voice_line: CanonEntity | None
    voice_take: CanonEntity | None


@dataclass(frozen=True, slots=True)
class ResolvedReel:
    reel: CanonEntity
    book: CanonEntity
    pages: tuple[ResolvedReelPage, ...]
    diagnostics: tuple[Diagnostic, ...]


def _err(code: str, message: str) -> Diagnostic:
    return Diagnostic(severity=Severity.ERROR, code=code, message=message)


def resolve_reel(reel_id: str, query: KnowledgeQuery) -> ResolvedReel:
    reel = query.get(reel_id)

    if reel is None or reel.type != "Reel":
        raise ReelCompositionError(f"no Reel found with id '{reel_id}'")

    book_pointer = reel.get("book") or {}
    book_id = book_pointer.get("id") if isinstance(book_pointer, dict) else None

    if not book_id:
        raise ReelCompositionError(
            f"Reel '{reel_id}' has no 'book' pointer -- nothing to time"
        )

    book = query.get(book_id)
    if book is None or book.type != "Book":
        raise ReelCompositionError(
            f"Reel '{reel_id}' points at book '{book_id}', which does "
            "not resolve to a Book entity"
        )

    diagnostics: list[Diagnostic] = []

    owning_books = query.related(reel.id, "HAS_REEL", direction="incoming")
    if not any(owner.id == book_id for owner in owning_books):
        diagnostics.append(
            _err(
                "reel.book-reel-mismatch",
                f"Reel '{reel_id}' points at Book '{book_id}' via its "
                "'book' field, but has no HAS_REEL edge from that book",
            )
        )

    resolved_book = resolve_book(book_id, query)
    diagnostics.extend(resolved_book.diagnostics)

    resolved_pages: list[ResolvedReelPage] = []
    for resolved_page in resolved_book.pages:
        narration_voice_line: CanonEntity | None = None
        voice_take: CanonEntity | None = None

        if resolved_page.narration is not None:
            voice_lines = query.related(
                resolved_page.narration.id, "MAY_HAVE_VOICE_LINE"
            )
            narration_voice_line = voice_lines[0] if voice_lines else None

            if narration_voice_line is not None:
                takes = query.related(narration_voice_line.id, "HAS_VOICE_TAKE")
                published_takes = [t for t in takes if t.get("published")]
                voice_take = published_takes[0] if published_takes else None

        resolved_pages.append(
            ResolvedReelPage(
                page=resolved_page,
                narration_voice_line=narration_voice_line,
                voice_take=voice_take,
            )
        )

    return ResolvedReel(
        reel=reel,
        book=book,
        pages=tuple(resolved_pages),
        diagnostics=tuple(diagnostics),
    )
