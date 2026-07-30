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
                # v1.9.1 -- "Published Scene Artwork Propagation
                # Fix". `SceneArtwork.published_take` (an `{id: ...}`
                # pointer `artwork.pipeline.publish_take()` now writes
                # atomically alongside the take's own `published: true`
                # flip -- see that function's own v1.9.1 docstring) is
                # the live parent entity's own authoritative answer to
                # "which take is published right now": always prefer
                # it over any positional/graph-search fallback when it
                # names a take that actually resolves. This is what
                # "resolve_book() must always resolve the published
                # take from the live parent entity" means in practice
                # -- no amount of stale graph data can override a
                # valid published pointer.
                published_take_id = (
                    scene_artwork.get("published_take") or {}
                ).get("id")
                pointed_take = (
                    query.get(published_take_id) if published_take_id else None
                )

                # v1.6.6 -- "Scene Illustration Generation". A
                # SceneArtwork can accumulate more than one
                # `USES_ARTWORK_TAKE` edge over its lifetime -- every
                # `generate_scene_take()` call records a fresh one for
                # its own new take, none of them ever removed (the
                # take history is deliberately append-only, mirroring
                # the Character `Artwork` slot's own take history).
                # Blindly taking the first related take here would
                # resolve whichever attempt the graph happens to
                # return first -- not necessarily the one actually
                # approved and published -- so a Book could fail to
                # compile (or compile with a stale image) even right
                # after a real publish. This graph-search only ever
                # runs now as a fallback for a SceneArtwork whose
                # `published_take` pointer is missing or dangling (an
                # older record predating v1.9.1, or one that has never
                # had any take published at all) -- prefer the one
                # take that is actually published, matching `artwork.
                # pipeline.publish_take()`'s own single-published-take-
                # per-slot exclusivity; fall back to the first related
                # take only when none is published yet, preserving
                # this function's existing "books.artwork-not-
                # published" diagnostic for that case.
                if pointed_take is not None:
                    artwork_take = pointed_take
                else:
                    takes = query.related(scene_artwork.id, "USES_ARTWORK_TAKE")
                    published_take = next(
                        (take for take in takes if take.get("published")), None
                    )
                    artwork_take = published_take or (takes[0] if takes else None)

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


def find_book_ids_for_scene(scene_id: str, query: KnowledgeQuery) -> tuple[str, ...]:
    """v1.6.6 -- "Scene Illustration Generation". Every Book id whose
    own `page_ids` compose `scene_id` -- what Studio's own
    publish-a-scene-illustration-take flow calls to know which
    compiled Book(s) need a fresh `compile_book()` run after a
    SceneArtwork's take changes, since a compiled `build/books/
    <book_id>/` snapshot never updates itself. Reads `BookPage`'s own
    direct `scene: {id: ...}`/`book: {id: ...}` pointer fields
    (present on every BookPage since v0.70.0) rather than walking the
    `COMPOSES_SCENE`/`HAS_BOOK_PAGE` relationship graph -- a plain
    entity scan, the same "no relationship traversal needed when a
    direct pointer field already exists" convention `resolve_book()`'s
    own `scene_artwork`/`artwork_take` resolution above does not
    follow (those *do* need the graph, since a SceneArtwork's fulfilling
    take is discovered via `USES_ARTWORK_TAKE`, not a stored pointer),
    but `BookPage -> Scene`/`BookPage -> Book` are both already stored
    pointers, so a scan is simpler and just as correct here.

    A Scene not yet composed into any Book page returns an empty
    tuple -- not an error: Scenes are frequently authored well before
    their Book placement is."""

    book_ids: set[str] = set()

    for page in query.entities_of_type("BookPage"):
        if (page.get("scene") or {}).get("id") != scene_id:
            continue
        book_id = (page.get("book") or {}).get("id")
        if book_id:
            book_ids.add(book_id)

    return tuple(sorted(book_ids))
