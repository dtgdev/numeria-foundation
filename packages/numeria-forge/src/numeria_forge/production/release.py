"""`numeria_forge.production.release` -- Numeria Production Pipeline
(v5.0.0).

The PRD's "Release Ceremony": a creator decides a Book is ready, names
a version, and a governed write records that decision on the
Production entity itself. Deliberately narrow, per this release's own
scope decisions (see docs/architecture/PRODUCTION_PIPELINE.md,
"Declined, with reasons"):

- No separate `ProductionRelease`/`ReleaseManager` entity type -- a
  `release` block (current) plus a `release_history` list (every past
  release, oldest first) lives directly on the Production entity,
  mirroring the "roll-up lives on the thing it's about" shape this
  package already uses (`ResolvedProduction` rolls up onto a
  Production id, not a new entity).
- No auto-incrementing semver -- the creator supplies `version`
  (a plain string, e.g. `"1.0"`); `release_book()` only refuses a
  version that exactly repeats one already in the Production's own
  history, so accidental double-releases under the same label are
  still caught deterministically.
- Real wall-clock `released_at`, unlike the field-edit provenance
  decision in HERO_IDENTITY.md (git history stands in for *authored
  content* provenance). A release is a governed state *transition* --
  the same category of event `production.assets.approve_asset()`/
  `mark_verified()` already timestamp with `_utc_now_iso()` -- not an
  authored field a diff already tells the whole story of.

## The three gates

1. **Story** -- always required. Every Scene belonging to the
   Production's Book must have `story: READY` (a non-empty `draft`).
   A Book can't be released with unwritten chapters, full stop.
2. **Artwork** -- required only if illustration has been *started*
   for this Book (`DepartmentSummary.started`, i.e. at least one
   `SceneArtwork` record exists for at least one Scene). A pure-
   manuscript Book that has never had illustration work begun is not
   penalized for a department nobody has touched -- see the PRD's own
   "Every creative asset has a lifecycle" framed as governing assets
   that *exist*, not demanding every department be populated before
   any release is possible.
3. **Voice** -- the same "required only if started" rule, mirrored
   for Narration/VoiceLine/VoiceTake.
4. **Canon-valid** -- no ERROR-severity diagnostic among the Book's
   own per-Scene production diagnostics (`BookDepartmentProgress.
   diagnostics`). Deliberately *not* a full `CanonValidatorRegistry`
   sweep -- that would couple a Book-scoped release decision to
   unrelated Canon-wide findings the PRD never asked this gate to
   police; `ProductionPipelineValidator` (this same release) is the
   right place for whole-Canon governance checks, run separately by
   `forge validate`.

`release_book()` re-evaluates all four gates itself, immediately
before writing -- it never trusts a caller's own prior readiness
check, the same "always re-resolve fresh right before an action runs"
discipline `production.worker.revalidate_and_run()` already
established for job execution.
"""

from __future__ import annotations

from numeria_forge.attribution import current_identity

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import yaml

from numeria_forge.integrity import assert_unambiguous, open_canon_write
from numeria_forge.integrity.writer import knowledge_root_of
from numeria_forge.knowledge.query import KnowledgeQuery
from numeria_forge.production.scene_pipeline import (
    resolve_book_department_progress,
)


class ReleaseError(Exception):
    """Raised for any `release_book()` precondition failure: an
    unknown `production_id`, a Production whose `book` pointer doesn't
    resolve, a readiness gate that hasn't passed, or a `version` that
    repeats one already in this Production's own release history."""


def _pointer_id(value: object) -> str | None:
    if isinstance(value, dict):
        pointer_id = value.get("id")
        return str(pointer_id) if pointer_id else None
    return None


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _render_yaml(data: dict) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=88)


@dataclass(frozen=True, slots=True)
class ReleaseGate:
    name: str
    required: bool
    passed: bool
    reason: str


@dataclass(frozen=True, slots=True)
class ReleaseReadiness:
    production_id: str
    book_id: str
    gates: tuple[ReleaseGate, ...]
    #: v8.0.0 -- "Creative Story Studio". Every past `release_record`
    #: already written to this Production's own `release_history`
    #: (oldest first), read straight off the entity -- never
    #: recomputed. `()` for a Production that has never been released.
    #: Purely informational: nothing here participates in gate
    #: evaluation, `ready`, or any write.
    release_history: tuple[dict, ...] = ()

    @property
    def ready(self) -> bool:
        return all(gate.passed for gate in self.gates if gate.required)


def _book_id_for_production(production_id: str, query: KnowledgeQuery) -> str:
    production = query.get(production_id)
    if production is None or production.type != "Production":
        raise ReleaseError(f"no Production found with id '{production_id}'")

    book_id = _pointer_id(production.get("book"))
    if not book_id:
        raise ReleaseError(f"Production '{production_id}' has no 'book' pointer.")

    book = query.get(book_id)
    if book is None or book.type != "Book":
        raise ReleaseError(
            f"Production '{production_id}''s book pointer '{book_id}' does not "
            "resolve to a Book."
        )
    return book_id


def evaluate_release_readiness(
    production_id: str, *, query: KnowledgeQuery
) -> ReleaseReadiness:
    """Evaluate the three governed gates (Story always-required,
    Artwork/Voice required-only-if-started) plus the Canon-valid gate,
    for the Book this Production is rooted at."""

    book_id = _book_id_for_production(production_id, query)
    progress = resolve_book_department_progress(book_id, query=query)

    gates: list[ReleaseGate] = []

    story = progress.department("story")
    story_ready = story is not None and story.ready
    gates.append(
        ReleaseGate(
            name="story",
            required=True,
            passed=story_ready,
            reason=(
                "Every Scene has been written."
                if story_ready
                else f"{(story.total_count - story.ready_count) if story else '?'} "
                "Scene(s) still have no draft text."
            ),
        )
    )

    for name in ("artwork", "voice"):
        summary = progress.department(name)
        started = summary is not None and summary.started
        department_ready = summary is not None and summary.ready
        gates.append(
            ReleaseGate(
                name=name,
                required=started,
                passed=department_ready if started else True,
                reason=(
                    "Not started -- no work authored yet for this Book, so this "
                    "gate is skipped."
                    if not started
                    else (
                        f"All {summary.total_count} Scene(s) published."
                        if department_ready
                        else f"{summary.total_count - summary.ready_count} of "
                        f"{summary.total_count} Scene(s) not yet published."
                    )
                ),
            )
        )

    has_errors = any(d.severity.value == "error" for d in progress.diagnostics)
    gates.append(
        ReleaseGate(
            name="canon-valid",
            required=True,
            passed=not has_errors,
            reason=(
                "No blocking production diagnostics."
                if not has_errors
                else "This Book's own Scene production diagnostics include at "
                "least one error."
            ),
        )
    )

    production = query.get(production_id)
    history: tuple[dict, ...] = (
        tuple(production.get("release_history") or ())
        if production is not None
        else ()
    )

    return ReleaseReadiness(
        production_id=production_id,
        book_id=book_id,
        gates=tuple(gates),
        release_history=history,
    )


def release_book(
    production_id: str,
    version: str,
    *,
    released_by: str,
    query: KnowledgeQuery,
) -> ReleaseReadiness:
    """Governed write: re-evaluates readiness fresh, refuses if any
    required gate hasn't passed or `version` repeats a prior release,
    then rewrites the Production's own `entity.yaml` in place with a
    `release` block (current) and an appended `release_history` entry
    -- the identical read/mutate/write-in-place shape `production.
    assets._rewrite_state()` already established. Returns the
    readiness snapshot that was used to approve the write, so a caller
    never has to re-fetch it separately.

    `query` must be freshly loaded -- this function trusts the
    `production.data` it reads from `query`, it never re-reads the
    file from disk itself. Both real call sites already guarantee this
    (`forge production release` builds a brand-new `KnowledgeQuery`
    per invocation; the Studio backend rebuilds its `GraphService`-
    cached graph fresh after every prior Canon write, per the
    platform's standing cache-invalidation contract -- see
    docs/architecture/STORY_ARCHITECT.md's v4.39.1 entry). Reusing one
    `KnowledgeQuery` snapshot across two `release_book()` calls in the
    same process (as opposed to two separate CLI invocations or Studio
    requests) will not detect a duplicate version, because the second
    call still sees the pre-first-write `release_history` -- this is
    the same "a query is a point-in-time snapshot" constraint every
    other resolver in this package already carries, not unique to
    this function.
    """

    version = version.strip()
    if not version:
        raise ReleaseError("release_book() requires a non-empty version")

    if not released_by:
        raise ReleaseError("release_book() requires a non-empty released_by")

    # A4: the whole release runs inside one CanonWrite. Access setup is
    # checked first (canon_access_not_configured before anything else),
    # and readiness, the duplicate-version check and the rewrite all
    # happen under the Canon write lock.
    source = query.get(production_id)
    if source is None:
        evaluate_release_readiness(production_id, query=query)  # raises the usual ReleaseError
        raise ReleaseError(f"no Production found with id '{production_id}'")
    with open_canon_write(knowledge_root_of(Path(source.source_path))) as canon_write:
        return _release_locked(production_id, version, released_by, query, canon_write)


def _release_locked(
    production_id: str, version: str, released_by: str, query: KnowledgeQuery, canon_write
) -> ReleaseReadiness:
    readiness = evaluate_release_readiness(production_id, query=query)
    if not readiness.ready:
        failing = ", ".join(g.name for g in readiness.gates if g.required and not g.passed)
        raise ReleaseError(
            f"Production '{production_id}' is not ready to release -- failing "
            f"gate(s): {failing}"
        )

    production = query.get(production_id)
    assert production is not None  # _book_id_for_production already validated this

    history = list(production.get("release_history") or [])
    if any(entry.get("version") == version for entry in history):
        raise ReleaseError(
            f"Production '{production_id}' already has a release recorded for "
            f"version '{version}'."
        )

    # v8.0.0 -- "Creative Story Studio". A per-Scene snapshot pinning
    # exactly what was live at the moment of this release: the
    # Scene's own `content_revision` (absent means revision 1, the
    # same convention `scene_pipeline.py`'s staleness check already
    # uses) and, if illustrated, which published `ArtworkTake`
    # fulfilled it. Re-resolved fresh here (not reused from the
    # `readiness` snapshot above, which never carried scene-level
    # detail) via the same `resolve_book_department_progress()` this
    # module already calls for the gates themselves -- one extra,
    # cheap read, no new resolution logic. This is deliberately a
    # reference snapshot, not a content snapshot: it lets a later
    # reader answer "what Scene revision and what Artwork Take was
    # live for release X" precisely, without duplicating the Scene's
    # actual prose or the artwork's image bytes into every release
    # record.
    book_id = readiness.book_id
    progress = resolve_book_department_progress(book_id, query=query)
    scene_snapshots: list[dict] = []
    for scene_status in progress.scenes:
        scene = query.get(scene_status.scene_id)
        content_revision = int((scene.get("content_revision") if scene else None) or 1)
        published_take_id = None
        for scene_artwork in query.entities_of_type("SceneArtwork"):
            if _pointer_id(scene_artwork.get("scene")) != scene_status.scene_id:
                continue
            take_id = _pointer_id(scene_artwork.get("published_take"))
            if take_id:
                published_take_id = take_id
                break
        scene_snapshots.append(
            {
                "scene_id": scene_status.scene_id,
                "title": scene_status.title,
                "content_revision": content_revision,
                "published_take_id": published_take_id,
            }
        )

    release_record = {
        "version": version,
        "released_at": _utc_now_iso(),
        "released_by": released_by,
        **({"released_by_identity": _identity} if (_identity := current_identity()) else {}),
        "gates": [
            {"name": gate.name, "required": gate.required, "passed": gate.passed}
            for gate in readiness.gates
        ],
        "scenes": scene_snapshots,
    }

    # A4: the Production record is rewritten inside a CanonWrite (lock,
    # validation, the ambiguous-ID refusal and crash recovery). Under the
    # lock the record is re-read from disk, so a release recorded since
    # `query` was loaded is seen and a repeated version is still refused.
    record_path = Path(production.source_path)
    knowledge_root = knowledge_root_of(record_path)
    assert_unambiguous(knowledge_root, production_id, record_path)
    current = record_path.read_bytes()
    on_disk = yaml.safe_load(current.decode("utf-8")) or {}
    if not isinstance(on_disk, dict) or on_disk.get("id") != production_id:
        raise ReleaseError(
            f"Production '{production_id}' changed on disk while releasing; reload and try again."
        )
    on_disk_history = list(on_disk.get("release_history") or [])
    if any(isinstance(entry, dict) and entry.get("version") == version for entry in on_disk_history):
        raise ReleaseError(
            f"Production '{production_id}' already has a release recorded for "
            f"version '{version}'."
        )
    data = dict(on_disk)
    data["release"] = release_record
    data["release_history"] = [*on_disk_history, release_record]
    canon_write.update_file(record_path, _render_yaml(data), expected=current)

    return readiness
