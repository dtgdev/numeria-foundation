"""`resolve_production()` -- Production Foundation (v0.85.0), extended
by v1.6.0 -- "Scene Planning Foundation".

Rolls up five *already governed* pipelines' own existing readiness
signals into one Scenes/Story/Artwork/Voice/Animation status board:

    Scenes            <- resolve_story_timeline()  (Scene Planning, v1.6.0)
    Story / Artwork  <- resolve_book()             (Book Composition, v0.70.0)
    Voice             <- narration VoiceLine/VoiceTake  (Voice Generation
                          v0.64.0 / Narrated Reel v0.73.0)
    Animation         <- resolve_animation()        (Animation Studio, v0.84.0)

This module generates nothing and calls no AI provider. It reads
Canon, calls four existing resolvers, and buckets their diagnostics
-- the same "orchestrate what already exists" boundary `animation.
resolver` itself established one layer down for Reel/AnimationDirection
("the exporter never re-resolves the Book graph"): here, Production
never re-derives Scenes/Story/Artwork/Voice/Animation readiness
itself, it only asks the pipeline that already owns each answer.

Deliberately excluded from this release (see docs/architecture/
PRODUCTION_FOUNDATION.md for the full list): an AI Producer that
decides what to run next, a job queue, cost accounting, and any stage
beyond these five (Music/Captions/Publishing are named in the
long-term roadmap but not resolved here).
"""

from __future__ import annotations

from pathlib import Path

from numeria_forge.animation import AnimationResolutionError, resolve_animation
from numeria_forge.books import BookCompositionError
from numeria_forge.books.resolver import ResolvedPage, resolve_book
from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.knowledge.query import KnowledgeQuery
from numeria_forge.production.models import (
    ProductionResolutionError,
    ProductionStage,
    ResolvedProduction,
    STAGE_ORDER,
    StageState,
)
from numeria_forge.scene_plan import ScenePlanResolutionError, resolve_story_timeline

#: `resolve_book()`'s own diagnostic codes that are about the
#: SceneArtwork -> ArtworkTake chain specifically -- everything else
#: `resolve_book()` reports (missing pages, unresolved scenes/layouts,
#: unapproved/empty narration) is a Story-stage concern. Kept as a
#: literal set, not a prefix check, so a future `resolve_book()` code
#: this module hasn't seen yet defaults to the Story bucket rather
#: than silently vanishing from both.
_ARTWORK_CODES = frozenset(
    {
        "books.unresolved-scene-artwork",
        "books.unresolved-artwork-take",
        "books.artwork-not-published",
        "books.artwork-not-approved",
    }
)


def _err(code: str, message: str) -> Diagnostic:
    return Diagnostic(severity=Severity.ERROR, code=code, message=message)


def _warn(code: str, message: str) -> Diagnostic:
    return Diagnostic(severity=Severity.WARNING, code=code, message=message)


def _pointer_id(value: object) -> str | None:
    if isinstance(value, dict):
        pointer_id = value.get("id")
        return str(pointer_id) if pointer_id else None
    return None


def _resolve_scenes_stage(book_id: str, query: KnowledgeQuery) -> ProductionStage:
    """The Scenes stage (v1.6.0 -- "Scene Planning Foundation"): rolls
    up a Book's ScenePlan sequence into the same three-state readout
    every other stage produces. `NOT_STARTED` if the Book has no
    ScenePlan records at all yet -- Scene Planning is opt-in, most
    Books predate v1.6.0 and were produced without ever having one.
    `IN_PROGRESS` if the Story Timeline itself fails to resolve
    (a duplicate `sequence`, an unresolvable `book`/`scene`/pointer --
    see `ScenePlanResolutionError`), or if any ScenePlan for this Book
    is still DRAFT (not yet part of the resolved Timeline, since
    `resolve_story_timeline()` only ever considers CANON records).
    `READY` once every ScenePlan for the Book is CANON and the Timeline
    resolves cleanly. Never calls `resolve_scene_plan()` itself --
    exactly the same "ask the pipeline that already owns the answer"
    boundary every other stage in this module follows."""

    scene_plans_for_book = [
        entity
        for entity in query.entities_of_type("ScenePlan")
        if _pointer_id(entity.get("book")) == book_id
    ]
    if not scene_plans_for_book:
        return ProductionStage("scenes", StageState.NOT_STARTED, ())

    try:
        resolve_story_timeline(book_id, canon=query.canon)
    except ScenePlanResolutionError as error:
        return ProductionStage(
            "scenes",
            StageState.IN_PROGRESS,
            (
                _err(
                    "production.scene-plan-not-resolved",
                    f"This Book's Story Timeline does not resolve: {error}",
                ),
            ),
        )

    draft_count = sum(
        1 for entity in scene_plans_for_book if entity.get("status") != "CANON"
    )
    if draft_count:
        return ProductionStage(
            "scenes",
            StageState.IN_PROGRESS,
            (
                _warn(
                    "production.scene-plan-draft",
                    f"{draft_count} of {len(scene_plans_for_book)} Scene Plan(s) "
                    "for this Book are still DRAFT -- not yet part of the "
                    "resolved Story Timeline.",
                ),
            ),
        )

    return ProductionStage("scenes", StageState.READY, ())


def _resolve_story_and_artwork(
    book_id: str, query: KnowledgeQuery
) -> tuple[ProductionStage, ProductionStage, tuple[ResolvedPage, ...]]:
    try:
        resolved_book = resolve_book(book_id, query)
    except BookCompositionError:
        # No page_ids yet (or the Book itself doesn't resolve --
        # already caught by the caller before this is reached) --
        # nothing has been composed, not "composed with errors."
        empty = ProductionStage("story", StageState.NOT_STARTED, ())
        return empty, ProductionStage("artwork", StageState.NOT_STARTED, ()), ()

    story_diagnostics = tuple(
        d for d in resolved_book.diagnostics if d.code not in _ARTWORK_CODES
    )
    artwork_diagnostics = tuple(
        d for d in resolved_book.diagnostics if d.code in _ARTWORK_CODES
    )

    story_state = (
        StageState.READY
        if not any(d.severity == Severity.ERROR for d in story_diagnostics)
        else StageState.IN_PROGRESS
    )

    any_artwork_resolved = any(page.artwork_take is not None for page in resolved_book.pages)
    if not any_artwork_resolved and artwork_diagnostics:
        artwork_state = StageState.NOT_STARTED
    elif any(d.severity == Severity.ERROR for d in artwork_diagnostics):
        artwork_state = StageState.IN_PROGRESS
    else:
        artwork_state = StageState.READY

    return (
        ProductionStage("story", story_state, story_diagnostics),
        ProductionStage("artwork", artwork_state, artwork_diagnostics),
        resolved_book.pages,
    )


def _resolve_voice(pages: tuple[ResolvedPage, ...], query: KnowledgeQuery) -> ProductionStage:
    narration_ids = tuple(
        sorted({page.narration.id for page in pages if page.narration is not None})
    )
    if not narration_ids:
        # No pages, or no page has a resolvable Narration yet --
        # Voice is a downstream concern of Story, so "not started"
        # rather than "in progress with errors."
        return ProductionStage("voice", StageState.NOT_STARTED, ())

    voice_lines = [
        line
        for line in query.entities_of_type("VoiceLine")
        if _pointer_id(line.get("narration")) in narration_ids
    ]
    if not voice_lines:
        return ProductionStage(
            "voice",
            StageState.NOT_STARTED,
            (
                _warn(
                    "production.missing-voice-line",
                    "No narration VoiceLine authored yet for this Production's "
                    "Story pages.",
                ),
            ),
        )

    all_takes = query.entities_of_type("VoiceTake")
    diagnostics: list[Diagnostic] = []
    any_published = False

    for narration_id in narration_ids:
        lines_for_narration = [
            line for line in voice_lines if _pointer_id(line.get("narration")) == narration_id
        ]
        if not lines_for_narration:
            diagnostics.append(
                _err(
                    "production.missing-voice-line",
                    f"Narration '{narration_id}' has no narration VoiceLine "
                    "pointing at it.",
                )
            )
            continue

        published_for_this_narration = False
        for line in lines_for_narration:
            takes = [t for t in all_takes if _pointer_id(t.get("voice_line")) == line.id]
            if any(t.get("published") for t in takes):
                published_for_this_narration = True
                any_published = True

        if not published_for_this_narration:
            diagnostics.append(
                _err(
                    "production.voice-not-published",
                    f"Narration '{narration_id}' has no published VoiceTake.",
                )
            )

    has_errors = any(d.severity == Severity.ERROR for d in diagnostics)
    if not has_errors:
        state = StageState.READY
    elif any_published:
        state = StageState.IN_PROGRESS
    else:
        state = StageState.NOT_STARTED

    return ProductionStage("voice", state, tuple(diagnostics))


def _resolve_animation_stage(
    production,
    query: KnowledgeQuery,
    compiled_root: Path,
    music_root: Path | None,
) -> ProductionStage:
    direction_id = _pointer_id(production.get("animation_direction"))
    if not direction_id:
        return ProductionStage("animation", StageState.NOT_STARTED, ())

    try:
        resolved = resolve_animation(
            direction_id,
            query=query,
            compiled_root=compiled_root,
            music_root=music_root,
        )
    except AnimationResolutionError as error:
        return ProductionStage(
            "animation",
            StageState.IN_PROGRESS,
            (_err("production.animation-not-resolved", str(error)),),
        )

    state = StageState.READY if resolved.ready else StageState.IN_PROGRESS
    return ProductionStage("animation", state, resolved.readiness)


def resolve_production(
    production_id: str,
    *,
    query: KnowledgeQuery,
    compiled_root: Path,
    music_root: Path | None = None,
) -> ResolvedProduction:
    """Resolve `production_id` into a `ResolvedProduction`: the
    deterministic Story -> Artwork -> Voice -> Animation Timeline plus
    each stage's roll-up state and underlying diagnostics.

    `compiled_root`/`music_root` are passed straight through to
    `resolve_animation()` for the Animation stage -- this function
    never computes a default itself, the same "resolver takes
    explicit parameters, caller computes defaults" convention `forge
    animation export`/Animation Studio's backend already established
    for `resolve_animation()` one layer down.
    """

    production = query.get(production_id)
    if production is None or production.type != "Production":
        raise ProductionResolutionError(
            f"no Production found with id '{production_id}'"
        )

    book_id = _pointer_id(production.get("book"))
    if not book_id:
        raise ProductionResolutionError(
            f"Production '{production_id}' has no 'book' pointer."
        )

    book = query.get(book_id)
    if book is None or book.type != "Book":
        raise ProductionResolutionError(
            f"Production '{production_id}''s book pointer '{book_id}' does not "
            "resolve to a Book."
        )

    graph_diagnostics: list[Diagnostic] = []
    owners = query.related(production_id, "HAS_PRODUCTION", direction="incoming")
    if not any(owner.id == book_id for owner in owners):
        graph_diagnostics.append(
            _err(
                "production.book-mismatch",
                f"Production '{production_id}' points at Book '{book_id}' but "
                "has no HAS_PRODUCTION edge from that Book.",
            )
        )

    name = str(
        production.get("name") or book.get("title") or book.get("name") or book_id
    )

    scenes_stage = _resolve_scenes_stage(book_id, query)
    story_stage, artwork_stage, pages = _resolve_story_and_artwork(book_id, query)
    voice_stage = _resolve_voice(pages, query)
    animation_stage = _resolve_animation_stage(production, query, compiled_root, music_root)

    stages = (scenes_stage, story_stage, artwork_stage, voice_stage, animation_stage)
    assert tuple(stage.name for stage in stages) == STAGE_ORDER

    return ResolvedProduction(
        production_id=production_id,
        book_id=book_id,
        name=name,
        stages=stages,
        graph_diagnostics=tuple(graph_diagnostics),
    )
