"""`resolve_scene_plan()` / `resolve_story_timeline()` -- turn one (or
every) `ScenePlan` Canon entity belonging to a Book into normalized,
production-facing values (v1.6.0 -- "Scene Planning Foundation").

A `ScenePlan` is the production-orchestration layer above the
pre-existing, richly-authored `Scene` type (`NUM-SCN`, 19 real records
carrying `summary`/`emotional_beat`/`dialogue_objective`/
`visual_action`/`narrative_beat`/`atmosphere`/`participants`/
`location`/`learning_objectives`/`concepts` -- see
`knowledge/scenes/*/entity.yaml`). Rather than duplicating that
content, a ScenePlan optionally points at one Scene (`scene: {id:
...}`) and this resolver folds the Scene's own narrative fields in as
a *fallback* wherever the ScenePlan's own equivalent field is absent
-- the same "governed in exactly one place, never copied" rule
`numeria_forge.books` already established for `BookPage`'s own
Scene/Narration/PageLayout pointers. Only `purpose` has no Scene-side
fallback (it is a production-specific field Scene itself has no
equivalent for), which is exactly why it -- alone among ScenePlan's
narrative fields -- is required at the schema level (see
`domain/canon/prefixes.py`'s own `REQUIRED_FIELDS_BY_TYPE["ScenePlan"]`
comment).

Structural-floor-only, mirrors every prior Bible/reference resolver in
this Foundation: this module never enforces vocabulary/semantic rules
(is `transition` a recognized value? does `required_outputs` contain
an unrecognized entry? are there zero `characters` at all, Scene-
fallback included?) -- that is `ScenePlanValidator`'s job, opt-in and
WARNING-severity. This resolver only refuses to produce a value at
all when a pointer is flatly broken: an unresolvable `book`, an
unresolvable `scene` (when one is given), or an unresolvable pointer
inside `characters`/`location`/`educational_objectives`/`concepts`
(when those are given directly on the ScenePlan rather than falling
back to a linked Scene's own already-validated pointers).
"""

from __future__ import annotations

from dataclasses import dataclass

from numeria_forge.domain.canon.canon import Canon

#: Bumped whenever this module's own normalization *shape* changes --
#: not whenever a ScenePlan's own content changes. Mirrors
#: `REFERENCE_RESOLVER_VERSION`'s own reasoning, recorded alongside
#: `scene_plan_id` wherever a resolved scene plan flows into
#: provenance (an ArtworkTake/VoiceTake's own `generation.
#: scene_plan_version`).
SCENE_PLAN_RESOLVER_VERSION = "1.0"

#: The closed vocabulary `required_outputs` entries are checked
#: against -- the pipelines this Foundation can actually produce
#: governed output through as of v1.6.0. `animation` is included even
#: though Animation Studio (v0.84.0) is a Reel-level, not Scene-level,
#: concept today -- a ScenePlan can still *declare* the intent, for a
#: future release to wire up, the same "declare now, wire later"
#: latitude `ArtworkQualityProfile`'s own vocabulary fields allow.
REQUIRED_OUTPUT_KINDS: tuple[str, ...] = ("artwork", "voice", "reel", "animation")

#: The closed vocabulary `transition` is checked against -- how a
#: ScenePlan connects to the next one in its Book's Story Timeline.
TRANSITION_KINDS: tuple[str, ...] = ("cut", "fade", "match_cut", "dissolve", "hold")


class ScenePlanResolutionError(Exception):
    """Raised when a `scene_plan_id` doesn't resolve to a real, CANON
    `ScenePlan` entity with a resolvable `book` (and, if given, a
    resolvable `scene`/`characters`/`location`/`educational_objectives`/
    `concepts`), or when `resolve_story_timeline()` finds two ScenePlans
    for the same Book sharing one `sequence` value -- both structural
    problems, never vocabulary/semantic ones (an unrecognized
    `transition`, an empty `required_outputs`, zero `characters` even
    after the Scene fallback, ...), which is `ScenePlanValidator`'s job
    to flag as a WARNING instead."""


@dataclass(frozen=True)
class ResolvedScenePlan:
    """One normalized Scene Plan -- exactly what the Scene Planning
    Studio's Resolved Specification panel renders, what
    `resolve_story_timeline()` returns in `sequence` order, and what
    the artwork/voice pipelines read when a caller supplies a
    `scene_plan_id`. Every field here traces to either the ScenePlan
    entity's own Canon field, or -- when the ScenePlan omits it and a
    `scene` is linked -- the linked Scene's own equivalent field."""

    scene_plan_id: str
    book_id: str
    sequence: int
    name: str
    purpose: str
    summary: str
    scene_id: str | None
    characters: tuple[str, ...]
    location_id: str | None
    educational_objectives: tuple[str, ...]
    concepts: tuple[str, ...]
    narrative_beat: str | None
    required_outputs: tuple[str, ...]
    transition: str | None
    estimated_duration_seconds: int | None
    notes: str
    version: str = SCENE_PLAN_RESOLVER_VERSION


def _pointer_id(value: object) -> str:
    return str(value.get("id") or "").strip() if isinstance(value, dict) else ""


def _string_list(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(str(item).strip() for item in value if str(item).strip())


def resolve_scene_plan(scene_plan_id: str, *, canon: Canon) -> ResolvedScenePlan:
    """Resolve one `ScenePlan` by id into a `ResolvedScenePlan`. Raises
    `ScenePlanResolutionError` if `scene_plan_id` doesn't resolve to a
    `ScenePlan` entity, that entity's `status` isn't `CANON`, `book.id`
    is missing or doesn't resolve to a real `Book`, `sequence` isn't an
    integer, `purpose` is empty, or any directly-given `scene`/
    `characters`/`location`/`educational_objectives`/`concepts` pointer
    doesn't resolve to a real entity of the expected type."""

    entity = canon.entities.get(scene_plan_id)
    if entity is None or entity.type != "ScenePlan":
        raise ScenePlanResolutionError(
            f"no ScenePlan found with id '{scene_plan_id}'"
        )

    if entity.get("status") != "CANON":
        raise ScenePlanResolutionError(
            f"ScenePlan '{scene_plan_id}' has status {entity.get('status')!r}, "
            "not 'CANON' -- only an already-reviewed scene plan can "
            "participate in a Story Timeline or govern generation."
        )

    book_id = _pointer_id(entity.get("book"))
    if not book_id:
        raise ScenePlanResolutionError(
            f"ScenePlan '{scene_plan_id}' has no `book.id` to resolve."
        )
    book_entity = canon.entities.get(book_id)
    if book_entity is None or book_entity.type != "Book":
        raise ScenePlanResolutionError(
            f"ScenePlan '{scene_plan_id}' points at book '{book_id}', but "
            "no such Book exists in the Canon."
        )

    sequence = entity.get("sequence")
    if not isinstance(sequence, int) or isinstance(sequence, bool):
        raise ScenePlanResolutionError(
            f"ScenePlan '{scene_plan_id}' has a non-integer `sequence` "
            f"({sequence!r}) -- a Story Timeline can't order it."
        )

    purpose = str(entity.get("purpose") or "").strip()
    if not purpose:
        raise ScenePlanResolutionError(
            f"ScenePlan '{scene_plan_id}' has no `purpose`."
        )

    scene_pointer_id = _pointer_id(entity.get("scene"))
    scene_entity = None
    if scene_pointer_id:
        scene_entity = canon.entities.get(scene_pointer_id)
        if scene_entity is None or scene_entity.type != "Scene":
            raise ScenePlanResolutionError(
                f"ScenePlan '{scene_plan_id}' points at scene "
                f"'{scene_pointer_id}', but no such Scene exists in the "
                "Canon."
            )

    def _resolved_pointer_ids(
        field: str, expected_type: str, scene_fallback_field: str
    ) -> tuple[str, ...]:
        own = _string_list(entity.get(field))
        if not own and isinstance(entity.get(field), dict):
            single = _pointer_id(entity.get(field))
            own = (single,) if single else ()
        if own:
            for pointer_id in own:
                target = canon.entities.get(pointer_id)
                if target is None or target.type != expected_type:
                    raise ScenePlanResolutionError(
                        f"ScenePlan '{scene_plan_id}' references "
                        f"'{pointer_id}' in `{field}`, but no such "
                        f"{expected_type} exists in the Canon."
                    )
            return own
        if scene_entity is not None:
            fallback = scene_entity.get(scene_fallback_field)
            if isinstance(fallback, dict):
                single = _pointer_id(fallback)
                return (single,) if single else ()
            return _string_list(fallback)
        return ()

    characters = _resolved_pointer_ids("characters", "Character", "participants")
    educational_objectives = _resolved_pointer_ids(
        "educational_objectives", "LearningObjective", "learning_objectives"
    )
    concepts = _resolved_pointer_ids("concepts", "Concept", "concepts")

    location_ids = _resolved_pointer_ids("location", "Location", "location")
    location_id = location_ids[0] if location_ids else None

    summary = str(entity.get("summary") or "").strip()
    if not summary and scene_entity is not None:
        summary = str(scene_entity.get("summary") or "").strip()

    narrative_beat: str | None = None
    if scene_entity is not None:
        raw_beat = scene_entity.get("narrative_beat")
        narrative_beat = str(raw_beat).strip() if raw_beat else None

    required_outputs = _string_list(entity.get("required_outputs"))

    transition_raw = entity.get("transition")
    transition = str(transition_raw).strip() if transition_raw else None

    duration_raw = entity.get("estimated_duration_seconds")
    estimated_duration_seconds = (
        duration_raw
        if isinstance(duration_raw, int) and not isinstance(duration_raw, bool)
        else None
    )

    notes = str(entity.get("notes") or "").strip()

    return ResolvedScenePlan(
        scene_plan_id=entity.id,
        book_id=book_id,
        sequence=sequence,
        name=str(entity.get("name") or entity.id),
        purpose=purpose,
        summary=summary,
        scene_id=scene_pointer_id or None,
        characters=characters,
        location_id=location_id,
        educational_objectives=educational_objectives,
        concepts=concepts,
        narrative_beat=narrative_beat,
        required_outputs=required_outputs,
        transition=transition,
        estimated_duration_seconds=estimated_duration_seconds,
        notes=notes,
    )


def resolve_story_timeline(
    book_id: str, *, canon: Canon
) -> tuple[ResolvedScenePlan, ...]:
    """Every CANON `ScenePlan` whose `book.id` points at `book_id`,
    resolved and ordered by `sequence` ascending -- a Book's Story
    Timeline. Raises `ScenePlanResolutionError` if two or more
    ScenePlans for the same Book share one `sequence` value (an
    ambiguous ordering the Studio's Timeline view can't render);
    `ScenePlanValidator`'s own `DUPLICATE_SEQUENCE_CODE` additionally
    flags the same problem for visibility during authoring, before
    anyone tries to actually build a timeline from it."""

    candidates = tuple(
        candidate
        for candidate in canon.by_type("ScenePlan")
        if candidate.get("status") == "CANON"
        and _pointer_id(candidate.get("book")) == book_id
    )

    seen_sequences: dict[int, str] = {}
    for candidate in candidates:
        sequence = candidate.get("sequence")
        if isinstance(sequence, int) and not isinstance(sequence, bool):
            if sequence in seen_sequences:
                raise ScenePlanResolutionError(
                    f"ScenePlans '{seen_sequences[sequence]}' and "
                    f"'{candidate.id}' both claim sequence {sequence} for "
                    f"book '{book_id}' -- a Story Timeline can't order "
                    "them unambiguously."
                )
            seen_sequences[sequence] = candidate.id

    resolved = tuple(
        resolve_scene_plan(candidate.id, canon=canon) for candidate in candidates
    )
    return tuple(sorted(resolved, key=lambda plan: plan.sequence))
