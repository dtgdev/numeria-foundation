"""Content-hash-based change detection for incremental compilation
(v0.27.0 -- "Incremental Compilation").

The one genuinely unbuilt gap identified in
`docs/architecture/ROADMAP_GAP_ANALYSIS.md`'s v0.27 section: nothing
under `numeria_forge` cached anything or detected what changed between
compiles -- every `forge compile` regenerated every artifact from
scratch. The graph traversal needed to do this well already existed
(`SemanticGraph`, and as of v0.26.0, `KnowledgeQuery.ancestors()`);
the missing piece was purely content-hash-based change detection plus
a persisted last-build-state to diff against. This module is that
piece, deliberately kept independent of any one compiler stage.

Algorithm, in one pass:

1. Hash every entity's source file (`CanonEntity.source_path`) with
   SHA-256 -- the most faithful "did this change" signal, since it
   reflects the actual bytes on disk rather than a derived
   serialization of `CanonEntity.data` that could drift from what a
   byte-for-byte diff would show. v0.40.0 -- "Hash Unification":
   originally this meant `compute_state` reading and hashing every
   file itself, a second time, independently of `CanonLoader`'s own
   read moments earlier in the same compile. `CanonLoader` has
   computed this exact SHA-256 unconditionally since v0.37.0/v0.38.0
   (for cache lookups, whether or not caching is actually enabled);
   `_hash_entity` now reuses `CanonEntity.content_hash` when it's
   populated instead of reading the file again -- see that function's
   docstring and `docs/architecture/LOAD_CACHE.md`'s "What's
   deferred" entry this closes.
2. Diff those hashes against the previous compile's persisted state:
   added / changed / removed entity ids.
3. A relationship entity (`REQUIRES`, `TEACHES_CONCEPT`, ...) has no
   rendered output of its own -- what's actually affected by adding,
   changing, or removing one is its *endpoints* (the two real Canon
   entities it connects), not the relationship entity's own id. Added
   /changed relationships resolve their *current* endpoints; removed
   relationships resolve their *previous* endpoints (the only place
   they're still recorded, via `IncrementalState.relationship_endpoints`)
   -- this is why that field is persisted alongside the hashes.
4. Every directly-changed entity id is expanded outward via
   `KnowledgeQuery.ancestors()` (v0.26.0 -- "Unified Semantic API"):
   everything that transitively points at a changed entity could have
   embedded that entity's data in its own rendered output (e.g. a
   Lesson's rendered `lesson.md` embeds its taught Concept's name), so
   it needs regenerating too, even though its own source file didn't
   change.

What this does *not* handle (deliberately, matching this session's
"scoped core, document the boundary" pattern): a removed
*non-relationship* entity has no further effect traced here -- nothing
depends on regenerating an entity that no longer exists, and anything
that referenced it must have had the connecting relationship entity
also removed in the same edit, which step 3 above already accounts
for via that relationship's previous endpoints.

v0.34.0 -- "Incremental Compilation Completion" closes the "stale
`build/` output for a removed entity is not deleted" gap this
docstring used to end on. `IncrementalState` now also persists
`entity_destinations` (entity id -> the build/-relative destination
paths that entity's own artifacts were written to) and
`grade_bands` (the set of grade bands discovered among Lesson entities
this compile -- see `CompileCurriculumStage`, whose curriculum plan
artifacts belong to a whole band rather than one entity, and are
tracked under a synthetic `__grade_band__:<band>` pseudo-id in
`entity_destinations` for exactly this reason). `plan_incremental_compile`
now also returns `stale_destinations`: every destination path
`FoundationCompiler` should delete this run -- one entity's former
artifacts for each entity in `removed`, plus one grade band's former
curriculum artifacts for each band that has disappeared entirely
(every Lesson that used to declare it was removed or changed away
from it).

Still deliberately scoped, not fully general: a *rename* (an entity
whose id stays the same but whose `slug`/`title` changes, changing its
own destination folder name) is not detected as needing invalidation
of its *old* folder -- the new state's `entity_destinations` simply
overwrites that entity's entry with its freshly-rendered destinations,
so the old folder is orphaned exactly like it always has been.
Likewise, removing one Lesson from a grade band that still has other
Lessons remaining does not retrigger that band's regeneration unless
one of the *surviving* Lessons also happens to be independently
affected -- true band-membership-diff tracking (not just "did the
band disappear entirely") is real, valuable future work, but a
heavier mechanism than this version's scoped core. Both boundaries are
the direct descendants of this same module's original, narrower
"stale output for a removed entity is not deleted" gap -- extending
the explanation to cover them is the same reasoning applied
consistently, not a new exception.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.knowledge.query import KnowledgeQuery

#: Persisted alongside `context.build_directory` -- see module
#: docstring and `plan_incremental_compile` for why: tying the cache's
#: location to `build/`'s means wiping `build/` (a common, deliberate
#: "give me a clean rebuild" action) also wipes the cache, so an
#: incremental compile can never think an entity is unchanged while
#: its `build/` output is actually missing.
STATE_FILENAME = ".forge-incremental-state.json"

STATE_SCHEMA = "numeria.incremental-state.v1"


#: Prefix marking a synthetic pseudo-id in `IncrementalState.entity_destinations`
#: for artifacts that belong to a whole grade band (CompileCurriculumStage's
#: curriculum-plan.md/.yaml) rather than to any single entity -- see
#: the module docstring's v0.34.0 section.
GRADE_BAND_PSEUDO_ID_PREFIX = "__grade_band__:"


@dataclass(frozen=True, slots=True)
class IncrementalState:
    """One compile's worth of change-detection state, persisted to
    `STATE_FILENAME` after every successful incremental compile."""

    forge_version: str
    entity_hashes: dict[str, str]
    #: Only populated for relationship entities: entity id ->
    #: (source_id, target_id). Kept so a *removed* relationship can
    #: still resolve which two entities it used to connect -- that
    #: information only exists in the previous state, not the current
    #: Canon.
    relationship_endpoints: dict[str, tuple[str, str]] = field(default_factory=dict)
    #: v0.34.0 -- "Incremental Compilation Completion". Entity id (or
    #: a `GRADE_BAND_PSEUDO_ID_PREFIX`-prefixed band name) -> the
    #: build/-relative destination paths its artifacts were written to
    #: as of this compile. The one piece of state that makes artifact
    #: invalidation possible: when an entity/band disappears, this is
    #: the only place its former destinations are still recorded.
    entity_destinations: dict[str, tuple[str, ...]] = field(default_factory=dict)
    #: v0.34.0. Every grade band discovered among Lesson entities this
    #: compile -- diffed against the previous compile's set to detect
    #: a band that has disappeared entirely (every Lesson that used to
    #: declare it was removed or changed away from it).
    grade_bands: frozenset[str] = field(default_factory=frozenset)

    def to_dict(self) -> dict:
        return {
            "schema": STATE_SCHEMA,
            "forge_version": self.forge_version,
            "entity_hashes": dict(sorted(self.entity_hashes.items())),
            "relationship_endpoints": {
                rel_id: list(endpoints)
                for rel_id, endpoints in sorted(self.relationship_endpoints.items())
            },
            "entity_destinations": {
                entity_id: sorted(destinations)
                for entity_id, destinations in sorted(self.entity_destinations.items())
            },
            "grade_bands": sorted(self.grade_bands),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "IncrementalState":
        return cls(
            forge_version=data["forge_version"],
            entity_hashes=dict(data["entity_hashes"]),
            relationship_endpoints={
                rel_id: (endpoints[0], endpoints[1])
                for rel_id, endpoints in data.get("relationship_endpoints", {}).items()
            },
            entity_destinations={
                entity_id: tuple(destinations)
                for entity_id, destinations in data.get(
                    "entity_destinations", {}
                ).items()
            },
            grade_bands=frozenset(data.get("grade_bands", ())),
        )


@dataclass(frozen=True, slots=True)
class IncrementalPlan:
    """What one incremental compile decided to do."""

    #: True only when a previous, version-matching state was actually
    #: found and diffed against. False on the first-ever incremental
    #: compile (nothing to diff against yet) or a forge_version
    #: mismatch -- in both cases every entity is generated this run,
    #: exactly like a non-incremental compile, so the *next*
    #: incremental run has a real baseline.
    is_incremental: bool

    #: None means "no filtering" (generate everything). A frozenset
    #: means "only these entity ids need regenerating."
    affected_entity_ids: frozenset[str] | None

    added_count: int = 0
    changed_count: int = 0
    removed_count: int = 0

    #: v0.34.0. The actual removed entity ids (previously only exposed
    #: as `removed_count`) -- `FoundationCompiler` needs these to look
    #: up each removed entity's former destinations in `previous_state`
    #: for artifact invalidation.
    removed_entity_ids: frozenset[str] = field(default_factory=frozenset)

    #: This run's freshly-computed state -- always present, so the
    #: caller can persist it after a successful compile regardless of
    #: whether this run itself was able to filter anything. Note this
    #: is the *pre-generation* snapshot (hashes + grade_bands only,
    #: computed before any stage renders anything) -- `entity_destinations`
    #: is always empty here; see `finalize_incremental_state`, which
    #: `FoundationCompiler` calls after generation to build the state
    #: that actually gets persisted.
    current_state: IncrementalState | None = None

    #: v0.34.0. The previous compile's state, if one was found and
    #: trusted (None on the first-ever incremental compile or a
    #: forge_version mismatch, matching `is_incremental`) -- kept so
    #: `finalize_incremental_state` doesn't need to reload it from disk
    #: a second time.
    previous_state: IncrementalState | None = None

    #: v0.34.0. build/-relative destination paths `FoundationCompiler`
    #: should delete this run -- computed from `previous_state`, so
    #: this is populated even though generation (which would actually
    #: create fresh files at some of these same-looking paths for
    #: entities that still exist) hasn't run yet.
    stale_destinations: tuple[str, ...] = ()


def _hash_entity(entity: CanonEntity) -> str:
    """SHA-256 of the entity's source file, exactly as written on
    disk -- never a hash of `entity.data`, which is deliberate:
    `CanonEntity.data` is a parsed, already-lossy view (comments, key
    order, formatting are gone) -- hashing the real bytes is the only
    signal that can't disagree with what a human diffing the file
    would see changed.

    v0.40.0 -- "Hash Unification": prefers `entity.content_hash`,
    computed once by `CanonLoader` while loading (unconditionally,
    cache enabled or not -- see `domain.canon.loader`'s module
    docstring), over reading the file again here. Every entity loaded
    through a real compile already carries this field; the read+hash
    fallback below exists only for a `CanonEntity` built some other
    way (most test fixtures construct one directly against a real
    file on disk without going through `CanonLoader`), so this
    function's behavior -- and its result -- is unchanged for any
    caller that never sees a populated `content_hash`.
    """

    if entity.content_hash is not None:
        return entity.content_hash

    return hashlib.sha256(entity.source_path.read_bytes()).hexdigest()


def compute_state(canon: Canon, forge_version: str) -> IncrementalState:
    """This compile's content-hash snapshot of every entity in `canon`
    (relationships included -- see module docstring for why their
    endpoints, not their own hash, are what matters downstream).

    `entity_destinations` is deliberately left empty here -- this
    function runs *before* generation, so this compile's actual
    destinations don't exist yet. `grade_bands` (v0.34.0), unlike
    destinations, needs no generation step to know -- it's a plain
    read of each Lesson's own `grade_band` field, same as
    `CompileCurriculumStage`'s own `_discover_grade_bands`.
    """

    entity_hashes: dict[str, str] = {}
    relationship_endpoints: dict[str, tuple[str, str]] = {}
    grade_bands: set[str] = set()

    for entity in canon.entities.values():
        entity_hashes[entity.id] = _hash_entity(entity)

        if entity.is_relationship:
            endpoints = _relationship_endpoints(entity)
            if endpoints is not None:
                relationship_endpoints[entity.id] = endpoints
        elif entity.type == "Lesson":
            grade_band = entity.get("grade_band")
            if isinstance(grade_band, str) and grade_band:
                grade_bands.add(grade_band)

    return IncrementalState(
        forge_version=forge_version,
        entity_hashes=entity_hashes,
        relationship_endpoints=relationship_endpoints,
        grade_bands=frozenset(grade_bands),
    )


def _relationship_endpoints(entity: CanonEntity) -> tuple[str, str] | None:
    source = entity.get("source")
    target = entity.get("target")

    source_id = source.get("id") if isinstance(source, dict) else None
    target_id = target.get("id") if isinstance(target, dict) else None

    if source_id is None or target_id is None:
        return None

    return (source_id, target_id)


def load_state(path: Path) -> IncrementalState | None:
    """The previous compile's persisted state, or None if there isn't
    one -- missing file, unreadable, malformed JSON, or a schema this
    version doesn't recognize. Fail-open, matching every other
    "missing optional input" pattern in this pipeline (missing
    ontology, missing grade-band catalog, ...): a caller that can't
    load a baseline just treats this compile as the new baseline,
    rather than failing the build over a cache file.
    """

    if not path.is_file():
        return None

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None

    if not isinstance(data, dict) or data.get("schema") != STATE_SCHEMA:
        return None

    try:
        return IncrementalState.from_dict(data)
    except (KeyError, TypeError, ValueError, IndexError):
        return None


def save_state(path: Path, state: IncrementalState) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(state.to_dict(), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def diff_entity_hashes(
    previous: dict[str, str], current: dict[str, str]
) -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
    """(added, changed, removed) entity ids between two hash
    snapshots."""

    previous_ids = set(previous)
    current_ids = set(current)

    added = frozenset(current_ids - previous_ids)
    removed = frozenset(previous_ids - current_ids)
    changed = frozenset(
        entity_id
        for entity_id in (current_ids & previous_ids)
        if previous[entity_id] != current[entity_id]
    )

    return added, changed, removed


def _directly_changed_ids(
    *,
    added: frozenset[str],
    changed: frozenset[str],
    removed: frozenset[str],
    canon: Canon,
    previous_relationship_endpoints: dict[str, tuple[str, str]],
) -> frozenset[str]:
    """Every entity id whose own rendered output could differ because
    of this diff, before graph expansion -- see the module docstring's
    step 3 for the relationship-endpoint substitution this performs.
    """

    directly_changed: set[str] = set()

    for entity_id in added | changed:
        entity = canon.entities.get(entity_id)

        if entity is None:
            continue

        if entity.is_relationship:
            endpoints = _relationship_endpoints(entity)
            if endpoints is not None:
                directly_changed.update(endpoints)
        else:
            directly_changed.add(entity_id)

    for entity_id in removed:
        endpoints = previous_relationship_endpoints.get(entity_id)
        if endpoints is not None:
            directly_changed.update(endpoints)
        # A removed non-relationship entity contributes nothing
        # further -- see module docstring's "what this does not
        # handle."

    return frozenset(directly_changed)


def expand_affected(
    directly_changed: frozenset[str], query: KnowledgeQuery
) -> frozenset[str]:
    """`directly_changed`, plus everything that transitively points at
    any of those entities (`KnowledgeQuery.ancestors()`, v0.26.0) --
    every relationship type, not just `REQUIRES`, since any of them
    (`TEACHES_CONCEPT`, `USES_SCENE`, ...) can mean a changed entity's
    data is embedded in another entity's rendered output.
    """

    affected: set[str] = set(directly_changed)

    for entity_id in directly_changed:
        affected.update(entity.id for entity in query.ancestors(entity_id))

    return frozenset(affected)


def plan_incremental_compile(
    *,
    canon: Canon,
    query: KnowledgeQuery,
    state_path: Path,
    forge_version: str,
) -> IncrementalPlan:
    """The full change-detection pipeline for one compile: load the
    previous state (if any and if it's still trustworthy), diff
    against this compile's fresh snapshot, and expand the result
    through the dependency graph.

    A `forge_version` mismatch is treated exactly like "no previous
    state": Compiler Law #1 only guarantees identical output for the
    *same* compiler version, so a cache built by a different version
    can't be trusted to describe which entities are actually
    unaffected under this version's rendering logic.
    """

    current_state = compute_state(canon, forge_version)
    previous_state = load_state(state_path)

    if previous_state is None or previous_state.forge_version != forge_version:
        return IncrementalPlan(
            is_incremental=False,
            affected_entity_ids=None,
            current_state=current_state,
        )

    added, changed, removed = diff_entity_hashes(
        previous_state.entity_hashes, current_state.entity_hashes
    )

    directly_changed = _directly_changed_ids(
        added=added,
        changed=changed,
        removed=removed,
        canon=canon,
        previous_relationship_endpoints=previous_state.relationship_endpoints,
    )

    affected = expand_affected(directly_changed, query)

    stale_destinations = _stale_destinations(
        previous_state=previous_state,
        current_grade_bands=current_state.grade_bands,
        removed_entity_ids=removed,
    )

    return IncrementalPlan(
        is_incremental=True,
        affected_entity_ids=affected,
        added_count=len(added),
        changed_count=len(changed),
        removed_count=len(removed),
        removed_entity_ids=removed,
        current_state=current_state,
        previous_state=previous_state,
        stale_destinations=stale_destinations,
    )


def _stale_destinations(
    *,
    previous_state: IncrementalState,
    current_grade_bands: frozenset[str],
    removed_entity_ids: frozenset[str],
) -> tuple[str, ...]:
    """build/-relative destination paths that no longer have an owner
    as of this compile (v0.34.0 -- "Incremental Compilation
    Completion"): every destination a now-removed entity used to own,
    plus every destination a now-vanished grade band's curriculum plan
    used to own (see `GRADE_BAND_PSEUDO_ID_PREFIX`). Both are looked
    up in `previous_state` -- the only place this information still
    exists, since the removed entity/band is gone from the current
    Canon by definition.
    """

    stale: set[str] = set()

    for entity_id in removed_entity_ids:
        stale.update(previous_state.entity_destinations.get(entity_id, ()))

    vanished_bands = previous_state.grade_bands - current_grade_bands

    for grade_band in vanished_bands:
        pseudo_id = f"{GRADE_BAND_PSEUDO_ID_PREFIX}{grade_band}"
        stale.update(previous_state.entity_destinations.get(pseudo_id, ()))

    return tuple(sorted(stale))


def finalize_incremental_state(
    plan: IncrementalPlan, entity_destinations: dict[str, list[str]]
) -> IncrementalState:
    """The state to actually persist after a successful compile
    (v0.34.0). `plan.current_state` is only a pre-generation snapshot
    (hashes + grade_bands, no destinations -- generation hasn't run
    yet when `plan_incremental_compile` builds it). This merges in
    what generation actually produced: every entity/band regenerated
    this run gets `entity_destinations`' fresh entry; everything else
    carries its destinations forward unchanged from `plan.previous_state`
    (their files are still sitting on disk, untouched, exactly where
    the previous compile left them); anything removed this run (entity
    or vanished grade band) is dropped, since `stale_destinations`
    already deleted those files.
    """

    base = plan.current_state

    if base is None:
        raise ValueError(
            "finalize_incremental_state requires plan.current_state "
            "(always set by plan_incremental_compile)."
        )

    if plan.previous_state is None:
        merged = {
            entity_id: tuple(destinations)
            for entity_id, destinations in entity_destinations.items()
        }
    else:
        merged = dict(plan.previous_state.entity_destinations)

        for entity_id in plan.removed_entity_ids:
            merged.pop(entity_id, None)

        for grade_band in plan.previous_state.grade_bands - base.grade_bands:
            merged.pop(f"{GRADE_BAND_PSEUDO_ID_PREFIX}{grade_band}", None)

        for entity_id, destinations in entity_destinations.items():
            merged[entity_id] = tuple(destinations)

    return IncrementalState(
        forge_version=base.forge_version,
        entity_hashes=base.entity_hashes,
        relationship_endpoints=base.relationship_endpoints,
        entity_destinations=merged,
        grade_bands=base.grade_bands,
    )
