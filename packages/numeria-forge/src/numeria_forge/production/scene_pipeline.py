"""`numeria_forge.production.scene_pipeline` -- Numeria Production
Pipeline (v5.0.0).

`resolver.resolve_production()` (v0.85.0) already rolls up Story/
Artwork/Voice by calling `resolve_book()`, which only resolves at all
for a picture-book Book (one with `page_ids` -> `BookPage` entities --
see `books/resolver.py`). A Story-Architect / manuscript Book (no
`page_ids`, its Scenes carry their own `draft` text directly -- see
`books/manuscript.py`, v4.40.0) makes `resolve_book()` raise
`BookCompositionError`, which `resolver._resolve_story_and_artwork()`
already catches -- but the result is Story/Artwork/Voice permanently
stuck at `NOT_STARTED` for every manuscript Book, even a fully-written
one like "Vector: Finding the Way Home." That's not a bug in
`resolve_production()` (it faithfully reports what `resolve_book()`
told it); it's a gap in what `resolve_book()` can see at all --
`BookPage` isn't the only shape a Book's production state can be read
from.

Two other pipelines already carry a *direct* pointer from their own
records back to the Scene that owns them, independent of any Book/
BookPage structure:

    SceneArtwork.scene: {id}       (v1.6.6 -- "Scene Illustration")
    Narration.scene: {id}          (v0.73.0 -- "Narrated Reel")

This module reads Story straight off `Scene.draft` (the same field
`books/manuscript.py` already treats as ground truth for "is this
Scene written"), and reads Artwork/Voice through those two direct
pointers -- never through `resolve_book()`/`BookPage` at all. The same
three-state `StageState` vocabulary `production.models` already
established is reused verbatim: this module invents no new roll-up
vocabulary, only a new (book-shape-agnostic) way of computing it.

Nothing here generates anything or calls an AI provider -- exactly the
same "orchestrate what already exists" boundary `resolver.py` itself
documents. `resolve_book_department_progress()`'s percentages are
`ready_scene_count / total_scene_count` for each department, computed
from real per-Scene status -- never a fabricated or estimated figure
(see docs/architecture/PRODUCTION_PIPELINE.md, "No Fabricated
Percentages").

This module is deliberately independent of `resolver.py`/
`resolve_production()` -- it does not replace the Book-Composition-
pipeline-aware Story/Artwork/Voice stages `resolve_production()`
computes for a picture-book Production (those already correctly
reflect page/layout/narration-approval concerns `resolve_book()` alone
knows about). `release.py` (this same release) is what actually
consumes this module's output for the release-readiness gate, so a
Production rooted at *either* Book shape gets a real answer.
"""

from __future__ import annotations

from dataclasses import dataclass

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.knowledge.query import KnowledgeQuery
from numeria_forge.production.models import StageState

#: The three departments this module resolves per Scene. Deliberately
#: a subset of `production.models.STAGE_ORDER` (no "scenes" -- Scene
#: Planning is a Book-level pipeline stage, not a per-Scene department
#: -- and no "animation", which remains Book/Reel-level only; see
#: PRODUCTION_PIPELINE.md's "Animation stays Book-level" decline).
DEPARTMENTS: tuple[str, ...] = ("story", "artwork", "voice")


def _pointer_id(value: object) -> str | None:
    if isinstance(value, dict):
        pointer_id = value.get("id")
        return str(pointer_id) if pointer_id else None
    return None


def _err(code: str, message: str) -> Diagnostic:
    return Diagnostic(severity=Severity.ERROR, code=code, message=message)


def _warn(code: str, message: str) -> Diagnostic:
    return Diagnostic(severity=Severity.WARNING, code=code, message=message)


@dataclass(frozen=True, slots=True)
class SceneProductionStatus:
    """One Scene's Story/Artwork/Voice status, resolved directly from
    Canon -- never through a Book/BookPage. `title` is carried along
    for display so a caller never has to re-look the Scene up."""

    scene_id: str
    book_id: str
    title: str
    story: StageState
    artwork: StageState
    voice: StageState
    diagnostics: tuple[Diagnostic, ...]
    #: v8.0.0 -- "Creative Story Studio". True when at least one
    #: published `SceneArtwork` for this Scene was generated from an
    #: earlier `content_revision` than the Scene carries right now --
    #: i.e. the Scene's narrative/atmosphere/location changed *after*
    #: the artwork that's currently live was made. Deliberately never
    #: downgrades `artwork` out of `StageState.READY` (spec's own
    #: "statuses shall not unnecessarily block creator actions" --
    #: republishing is a creator choice, never a forced gate), it is
    #: a second, independent signal a caller renders alongside it.
    artwork_stale: bool = False

    def department(self, name: str) -> StageState:
        if name == "story":
            return self.story
        if name == "artwork":
            return self.artwork
        if name == "voice":
            return self.voice
        raise ValueError(f"unknown department '{name}' -- expected one of {DEPARTMENTS}")


@dataclass(frozen=True, slots=True)
class DepartmentSummary:
    """One department's roll-up across every Scene in a Book: real
    counts, a real percentage (`ready_count / total_count`, rounded --
    the same coarse-but-honest rounding `ResolvedProduction.
    overall_percent` already uses), and whether the department has
    been started at all (any Scene beyond NOT_STARTED)."""

    name: str
    ready_count: int
    total_count: int
    started: bool

    @property
    def percent(self) -> int:
        if self.total_count == 0:
            return 0
        return round(100 * self.ready_count / self.total_count)

    @property
    def ready(self) -> bool:
        return self.total_count > 0 and self.ready_count == self.total_count


@dataclass(frozen=True, slots=True)
class BookDepartmentProgress:
    book_id: str
    scenes: tuple[SceneProductionStatus, ...]
    departments: tuple[DepartmentSummary, ...]

    def department(self, name: str) -> DepartmentSummary | None:
        return next((d for d in self.departments if d.name == name), None)

    @property
    def diagnostics(self) -> tuple[Diagnostic, ...]:
        collected: list[Diagnostic] = []
        for scene in self.scenes:
            collected.extend(scene.diagnostics)
        return tuple(collected)


def resolve_scene_production(scene_id: str, *, query: KnowledgeQuery) -> SceneProductionStatus:
    """Resolve one Scene's Story/Artwork/Voice status directly --
    never through `resolve_book()`. Raises `ValueError` if `scene_id`
    doesn't resolve to a real `Scene` (the same "precondition failure"
    boundary `ProductionResolutionError` establishes one layer up,
    kept as a plain `ValueError` here since this is a pure Scene-level
    query, not a Production-rooted resolution)."""

    scene = query.get(scene_id)
    if scene is None or scene.type != "Scene":
        raise ValueError(f"no Scene found with id '{scene_id}'")

    book_id = _pointer_id(scene.get("book")) or ""
    title = str(scene.get("name") or scene_id)
    diagnostics: list[Diagnostic] = []

    # -- Story: two real signals, either of which counts as "written."
    # A manuscript Scene (Story Architect, no page_ids -- see
    # `books/manuscript.py`) carries its own `draft` field directly.
    # A picture-book Scene (`page_ids` Book, v0.70.0) never gets a
    # `draft` -- its narrative text lives on the Narration entity
    # pointed at it instead (`Narration.text`, v0.73.0), authored
    # through the Narrated Reel pipeline, not the Story Architect.
    # Checking `draft` alone (as an earlier version of this module
    # did) reported a fully-written, fully-illustrated, fully-voiced
    # picture book like "The Adventures of Detective Derivative" as
    # 0% Story -- confirmed against real Canon during this release's
    # own verification pass. Both are real, authored text; neither is
    # more canonical than the other.
    narrations = [
        entity
        for entity in query.entities_of_type("Narration")
        if _pointer_id(entity.get("scene")) == scene_id
    ]
    draft = str(scene.get("draft") or "").strip()
    narration_text = "".join(
        str(n.get("text") or "").strip() for n in narrations
    )
    written = bool(draft) or bool(narration_text)
    story = StageState.READY if written else StageState.NOT_STARTED
    if not written:
        diagnostics.append(
            _warn(
                "production.scene-story-not-written",
                f"Scene '{scene_id}' has no draft text and no narration "
                "text yet.",
            )
        )

    # -- Artwork: every SceneArtwork whose `scene.id` points at this
    # Scene. NOT_STARTED if none exist yet (illustration is opt-in per
    # Scene -- most manuscript-only Books have none). IN_PROGRESS if
    # at least one exists but not all have a `published_take`. READY
    # only once every SceneArtwork for this Scene is published.
    scene_artworks = [
        entity
        for entity in query.entities_of_type("SceneArtwork")
        if _pointer_id(entity.get("scene")) == scene_id
    ]
    artwork_stale = False
    if not scene_artworks:
        artwork = StageState.NOT_STARTED
    else:
        published = [a for a in scene_artworks if _pointer_id(a.get("published_take"))]
        if len(published) == len(scene_artworks):
            artwork = StageState.READY
        elif published:
            artwork = StageState.IN_PROGRESS
        else:
            artwork = StageState.IN_PROGRESS
            diagnostics.append(
                _warn(
                    "production.scene-artwork-not-published",
                    f"Scene '{scene_id}' has {len(scene_artworks)} SceneArtwork "
                    "record(s) authored but none published yet.",
                )
            )

        # v8.0.0 -- "Creative Story Studio". Compare each published
        # take's recorded `source_scene_revision` (stamped at
        # generation time by `generate_scene_take()`) against the
        # Scene's *current* `content_revision`. A take generated
        # before this release has no `source_scene_revision` at all
        # -- treated as revision 1, same as an unedited Scene, so a
        # pre-v8.0.0 take is never spuriously flagged stale against a
        # Scene nobody has touched since.
        current_revision = int(scene.get("content_revision") or 1)
        for scene_artwork in published:
            take_id = _pointer_id(scene_artwork.get("published_take"))
            take = query.get(take_id) if take_id else None
            if take is None:
                continue
            source_revision = int(
                (take.get("generation") or {}).get("source_scene_revision") or 1
            )
            if source_revision < current_revision:
                artwork_stale = True
                diagnostics.append(
                    _warn(
                        "production.scene-artwork-stale",
                        f"Scene '{scene_id}' changed (content revision "
                        f"{current_revision}) since its published artwork "
                        f"'{take_id}' was generated (revision "
                        f"{source_revision}) -- consider generating a new "
                        "take.",
                    )
                )

    # -- Voice: every Narration whose `scene.id` points at this Scene,
    # resolved through its own VoiceLine -> VoiceTake chain (the same
    # "published take" signal `resolver._resolve_voice()` already uses
    # at the Book-rollup level, applied per Scene here instead of per
    # Book page).
    narrations = [
        entity
        for entity in query.entities_of_type("Narration")
        if _pointer_id(entity.get("scene")) == scene_id
    ]
    if not narrations:
        voice = StageState.NOT_STARTED
    else:
        narration_ids = {n.id for n in narrations}
        voice_lines = [
            line
            for line in query.entities_of_type("VoiceLine")
            if _pointer_id(line.get("narration")) in narration_ids
        ]
        if not voice_lines:
            voice = StageState.IN_PROGRESS
            diagnostics.append(
                _warn(
                    "production.scene-voice-missing-line",
                    f"Scene '{scene_id}' has narration but no VoiceLine "
                    "authored for it yet.",
                )
            )
        else:
            all_takes = query.entities_of_type("VoiceTake")
            published_line_ids = {
                _pointer_id(t.get("voice_line"))
                for t in all_takes
                if t.get("published")
            }
            published_lines = [
                line for line in voice_lines if line.id in published_line_ids
            ]
            if len(published_lines) == len(voice_lines):
                voice = StageState.READY
            elif published_lines:
                voice = StageState.IN_PROGRESS
            else:
                voice = StageState.IN_PROGRESS
                diagnostics.append(
                    _warn(
                        "production.scene-voice-not-published",
                        f"Scene '{scene_id}' has {len(voice_lines)} VoiceLine(s) "
                        "authored but no published VoiceTake yet.",
                    )
                )

    return SceneProductionStatus(
        scene_id=scene_id,
        book_id=book_id,
        title=title,
        story=story,
        artwork=artwork,
        voice=voice,
        diagnostics=tuple(diagnostics),
        artwork_stale=artwork_stale,
    )


def resolve_book_department_progress(
    book_id: str, *, query: KnowledgeQuery
) -> BookDepartmentProgress:
    """Roll every Scene belonging to `book_id` up into per-department
    real counts/percentages. Works for *any* Book shape -- picture-
    book (`page_ids`) or manuscript (Scene-native `draft`) -- since it
    never touches `page_ids`/`BookPage` at all, only `Scene.book`.
    Scenes are ordered by id, the same deterministic order `books/
    manuscript.py`'s own chapter ordering already uses."""

    book = query.get(book_id)
    if book is None or book.type != "Book":
        raise ValueError(f"no Book found with id '{book_id}'")

    scenes = sorted(
        (
            entity
            for entity in query.entities_of_type("Scene")
            if _pointer_id(entity.get("book")) == book_id
        ),
        key=lambda entity: entity.id,
    )

    statuses = tuple(
        resolve_scene_production(scene.id, query=query) for scene in scenes
    )

    departments: list[DepartmentSummary] = []
    for name in DEPARTMENTS:
        states = [status.department(name) for status in statuses]
        ready_count = sum(1 for s in states if s == StageState.READY)
        started = any(s != StageState.NOT_STARTED for s in states)
        departments.append(
            DepartmentSummary(
                name=name,
                ready_count=ready_count,
                total_count=len(states),
                started=started,
            )
        )

    return BookDepartmentProgress(
        book_id=book_id,
        scenes=statuses,
        departments=tuple(departments),
    )
