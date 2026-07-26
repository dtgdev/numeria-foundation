"""`resolve_book()` -- ResolveBookStage + ValidateBookCompositionStage
combined into one function (mirrors `numeria_forge.lessons.resolve_lesson`'s
own resolve-and-validate-together shape, rather than the user-facing
spec's fully separated stage list: a page's validity is entirely a
function of whether its references resolve to publishable Canon state,
so there is nothing a separate validation pass would find that
resolution doesn't already discover while walking the graph).

    ResolveBookStage responsibilities (checked here):
      - load the requested Book
      - resolve ordered page_ids
      - detect missing pages
      - reject duplicate page numbers
      - verify every page belongs to this book

    ValidateBookCompositionStage responsibilities (checked here):
      - every page has a resolvable Scene, Narration, PageLayout,
        SceneArtwork
      - the Narration is approved
      - the SceneArtwork's ArtworkTake is approved AND published
      - no dangling Canon references

An ERROR-severity diagnostic always means "this page/book cannot be
compiled" (Compiler Law: no orphan lessons allowed, applied here to
book pages); a WARNING never blocks compilation.
"""

from __future__ import annotations

from dataclasses import dataclass

from numeria_forge.books.models import BookCompositionError
from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.knowledge.query import KnowledgeQuery


@dataclass(frozen=True, slots=True)
class ResolvedPage:
    """Raw entity references for one BookPage -- `None` for any field
    that failed to resolve (a corresponding ERROR diagnostic always
    accompanies a `None` here, so `composer.py` never has to guess
    *why* a field is missing)."""

    book_page: CanonEntity
    page_number: int | None
    scene: CanonEntity | None
    scene_artwork: CanonEntity | None
    artwork_take: CanonEntity | None
    narration: CanonEntity | None
    layout: CanonEntity | None


@dataclass(frozen=True, slots=True)
class ResolvedBook:
    book: CanonEntity
    pages: tuple[ResolvedPage, ...]
    diagnostics: tuple[Diagnostic, ...]


def _err(code: str, message: str) -> Diagnostic:
    return Diagnostic(severity=Severity.ERROR, code=code, message=message)


def _warn(code: str, message: str) -> Diagnostic:
    return Diagnostic(severity=Severity.WARNING, code=code, message=message)


def resolve_book(book_id: str, query: KnowledgeQuery) -> ResolvedBook:
    book = query.get(book_id)

    if book is None or book.type != "Book":
        raise BookCompositionError(f"no Book found with id '{book_id}'")

    page_ids = tuple(book.get("page_ids") or ())

    if not page_ids:
        raise BookCompositionError(
            f"Book '{book_id}' has no page_ids -- nothing to compile"
        )

    diagnostics: list[Diagnostic] = []
    resolved_pages: list[ResolvedPage] = []
    seen_page_numbers: dict[int, str] = {}

    for page_id in page_ids:
        page = query.get(page_id)

        if page is None or page.type != "BookPage":
            diagnostics.append(
                _err(
                    "books.missing-page",
                    f"Book '{book_id}' references page_id '{page_id}', "
                    "which does not resolve to a BookPage entity",
                )
            )
            continue

        # Every page must actually belong to this book -- checked via
        # the formal HAS_BOOK_PAGE edge, not just presence in
        # page_ids, so a BookPage accidentally shared between two
        # books' page_ids lists is caught.
        owning_books = query.related(page.id, "HAS_BOOK_PAGE", direction="incoming")
        if not any(owner.id == book_id for owner in owning_books):
            diagnostics.append(
                _err(
                    "books.page-book-mismatch",
                    f"BookPage '{page.id}' is listed in Book '{book_id}'s "
                    "page_ids but has no HAS_BOOK_PAGE edge from that book",
                )
            )

        page_number = page.get("page_number")
        if page_number is None:
            diagnostics.append(
                _err(
                    "books.missing-page-number",
                    f"BookPage '{page.id}' has no page_number",
                )
            )
        elif page_number in seen_page_numbers:
            diagnostics.append(
                _err(
                    "books.duplicate-page-number",
                    f"BookPage '{page.id}' and "
                    f"'{seen_page_numbers[page_number]}' both claim "
                    f"page_number {page_number}",
                )
            )
        else:
            seen_page_numbers[page_number] = page.id

        scenes = query.related(page.id, "COMPOSES_SCENE")
        scene = scenes[0] if scenes else None
        if scene is None:
            diagnostics.append(
                _err(
                    "books.unresolved-scene",
                    f"BookPage '{page.id}' has no COMPOSES_SCENE edge "
                    "to a Scene",
                )
            )

        layouts = query.related(page.id, "USES_LAYOUT")
        layout = layouts[0] if layouts else None
        if layout is None:
            diagnostics.append(
                _err(
                    "books.unresolved-layout",
                    f"BookPage '{page.id}' has no USES_LAYOUT edge to "
                    "a PageLayout",
                )
            )

        narrations = query.related(page.id, "USES_NARRATION")
        narration = narrations[0] if narrations else None
        if narration is None:
            diagnostics.append(
                _err(
                    "books.unresolved-narration",
                    f"BookPage '{page.id}' has no USES_NARRATION edge "
                    "to a Narration",
                )
            )
        else:
            approval_status = narration.get("approval_status")
            if approval_status != "approved":
                diagnostics.append(
                    _err(
                        "books.narration-not-approved",
                        f"Narration '{narration.id}' (used by BookPage "
                        f"'{page.id}') has approval_status "
                        f"'{approval_status}', not 'approved'",
                    )
                )
            if not (narration.get("text") or "").strip():
                diagnostics.append(
                    _err(
                        "books.narration-empty-text",
                        f"Narration '{narration.id}' has empty text",
                    )
                )

        scene_artwork = None
        artwork_take = None
        if scene is not None:
            scene_artworks = query.related(scene.id, "HAS_SCENE_ARTWORK")
            scene_artwork = scene_artworks[0] if scene_artworks else None

            if scene_artwork is None:
                diagnostics.append(
                    _err(
                        "books.unresolved-scene-artwork",
                        f"Scene '{scene.id}' (used by BookPage "
                        f"'{page.id}') has no HAS_SCENE_ARTWORK edge "
                        "to a SceneArtwork",
                    )
                )
            else:
                takes = query.related(scene_artwork.id, "USES_ARTWORK_TAKE")
                artwork_take = takes[0] if takes else None

                if artwork_take is None:
                    diagnostics.append(
                        _err(
                            "books.unresolved-artwork-take",
                            f"SceneArtwork '{scene_artwork.id}' has no "
                            "USES_ARTWORK_TAKE edge to an ArtworkTake",
                        )
                    )
                else:
                    if not artwork_take.get("published"):
                        diagnostics.append(
                            _err(
                                "books.artwork-not-published",
                                f"ArtworkTake '{artwork_take.id}' (used "
                                f"by SceneArtwork '{scene_artwork.id}') "
                                "is not published -- only a published "
                                "take may enter a compiled book",
                            )
                        )
                    if artwork_take.get("approval_status") != "approved":
                        diagnostics.append(
                            _err(
                                "books.artwork-not-approved",
                                f"ArtworkTake '{artwork_take.id}' has "
                                f"approval_status "
                                f"'{artwork_take.get('approval_status')}', "
                                "not 'approved'",
                            )
                        )

        resolved_pages.append(
            ResolvedPage(
                book_page=page,
                page_number=page_number,
                scene=scene,
                scene_artwork=scene_artwork,
                artwork_take=artwork_take,
                narration=narration,
                layout=layout,
            )
        )

    return ResolvedBook(
        book=book, pages=tuple(resolved_pages), diagnostics=tuple(diagnostics)
    )
