"""`numeria_forge.production.assets` -- Governed Production Assets
(v0.94.0).

    export_reel / artwork.generate / voice.generate / review_animation
              |
              v
      a real file on disk (MP4 / PNG / WAV / JSON report)
              |
              v
      HandlerResult.artifact_paths  <-- v0.89-92.0: known only here,
              |                          discarded once the job record
              v                          ages out
       (nothing governed)

    After v0.94.0:

      export_reel / artwork.generate / voice.generate / review_animation
              |
              v
      a real file on disk (unchanged -- still written exactly where
      it always was: build/reels/<reel>/animations/..., knowledge/
      artwork-takes/<id>/image.png, ...)
              |
              v
      record_asset()  -- verifies the file exists, hashes it, writes
              |            a ProductionAsset entity.yaml describing it
              v
      ProductionAsset  -- linked to its Production (HAS_PRODUCTION_ASSET),
                           its governing source entity (DERIVED_FROM),
                           and -- if it replaces an existing current
                           asset of the same asset_kind -- the one it
                           supersedes (SUPERSEDES)

A `ProductionAsset` never contains the artifact's own bytes -- `path`
is a pointer to a file that already exists, written by the pipeline
that always wrote it; this module only ever reads that file (to hash
and size it), never moves or copies it.

## Why this module, not a fourth copy of artwork/pipeline.py's pattern

`artwork/pipeline.py` and `voice/pipeline.py` each maintain their own
private `_next_take_id`/`_slugify`/direct `.mkdir()`+`.write_text()`
implementation, because neither existed at a point where a shared
helper was available to import without a layering concern. That
shared helper exists today: `commands._workspace_shared` (built for
`forge workspace`/`forge project`, later reused by `commands/
production.py`'s own `create_command`) is pure, dependency-light
id-assignment/directory-writing logic with no `typer`/CLI coupling of
its own. This module imports it directly rather than writing a third
near-identical copy -- an explicit, documented deviation from the
artwork/voice precedent, not an oversight.

## Why GENERATED_FROM_JOB is a field, not a graph edge

Every relationship type in `knowledge/ontology/relationship-types.yaml`
connects two Canon entity types. A `ProductionJob` is deliberately
*not* Canon (`production/jobs.py` writes it to the operational store
under `var/`, never `knowledge/`) -- so there is no Canon node a
`GENERATED_FROM_JOB` edge could ever point at. Provenance is recorded
instead as a plain `source_job_id` string field on `ProductionAsset`
itself: enough to look the job up in the operational store while it
still exists, without requiring it to exist forever, and without
inventing a Canon record for something this Foundation has
consistently treated as operational, not canonical, since v0.87.0.

## v0.95.0 -- Asset Versioning & Lifecycle

`record_asset()`'s automatic supersession (every asset kind has at
most one `current` record per Production, prior ones flip to
`superseded`) already existed as of v0.94.0. This release adds the
rest of the lifecycle spec's own five states -- `generated ->
verified -> approved -> superseded -> archived` -- as *governed*
transitions, each its own function, each refusing an invalid jump
rather than silently allowing one:

- `mark_verified()` -- `generated`/`verified`/`approved` -> re-hashes
  the file and, if it still matches, records the check
  (`verified_at`/`verified_by`) and (only the first time) advances
  `generated` -> `verified`. Refuses on a `superseded`/`archived`
  asset -- a retired revision isn't a meaningful target for "is this
  still current" questions -- and refuses if the checksum no longer
  matches, the same integrity gate `ProductionAssetValidator` already
  enforces read-only.
- `approve_asset()` -- `verified` -> `approved` only; refuses an
  asset that hasn't been verified yet, the same "approval requires a
  prior gate" shape `artwork.pipeline.approve_take()` already
  enforces via `validation.passed`.
- `archive_asset()` -- `superseded` -> `archived` only; refuses a
  still-`current` asset regardless of its lifecycle stage, since
  archiving is for retired revisions, not the live one.

`record_asset()`'s own automatic supersession is unchanged and still
fires from *any* prior lifecycle stage (a `generated`, `verified`, or
`approved` asset can all be superseded by a new one of the same
kind) -- being replaced by a newer revision doesn't depend on whether
the old one was ever verified or approved.

`asset_history()` is new: the ordered revision chain for one
`(production_id, asset_kind)` pair, each entry carrying its own
`revision` number (1-indexed, oldest first) and `superseded_by`
(recorded on the *old* asset at supersession time, not just inferred
from a `SUPERSEDES` edge) -- a real answer to "show me this asset's
full history", not just `list_assets()` filtering left to the caller.
"""

from __future__ import annotations

from numeria_forge.attribution import mark

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import yaml

from numeria_forge.commands._workspace_shared import (
    next_entity_id,
    next_relationship_id,
    slugify,
    write_entity,
)
from numeria_forge.integrity import open_canon_write, update_record_file
from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.domain.canon.loader import CanonLoader

ENTITY_TYPE = "ProductionAsset"
ASSET_DIRECTORY_NAME = "production-assets"
RELATIONSHIPS_DIRECTORY_NAME = "relationships"

#: Required, v1 -- the spec's own "start narrowly" instruction. Each
#: corresponds to exactly one governed handler in `production/
#: handlers.py`; see GOVERNED_PRODUCTION_ASSETS.md for the optional
#: kinds (book-render, production-report, thumbnail, subtitle-file)
#: deliberately left unimplemented this release.
REEL_EXPORT = "reel-export"
ANIMATION_READINESS_REPORT = "animation-readiness-report"
ARTWORK_TAKE_OUTPUT = "artwork-take-output"
VOICE_TAKE_OUTPUT = "voice-take-output"

SUPPORTED_ASSET_KINDS = (
    REEL_EXPORT,
    ANIMATION_READINESS_REPORT,
    ARTWORK_TAKE_OUTPUT,
    VOICE_TAKE_OUTPUT,
)

#: `asset_kind` -> the `DERIVED_FROM` target entity type each one
#: naturally has. Not enforced against the ontology's own (deliberately
#: wider) `DERIVED_FROM` target list -- this is just what
#: `record_asset()`'s callers actually pass, kept here as one place
#: documenting the pairing rather than scattered across four handler
#: call sites.
ASSET_KIND_DERIVED_FROM_TYPE = {
    REEL_EXPORT: "AnimationDirection",
    ANIMATION_READINESS_REPORT: "AnimationDirection",
    ARTWORK_TAKE_OUTPUT: "ArtworkTake",
    VOICE_TAKE_OUTPUT: "VoiceTake",
}

#: The v0.95.0 lifecycle, in order. `record_asset()` always starts a
#: new asset at LIFECYCLE_GENERATED; `_mark_superseded()` can move any
#: of GENERATED/VERIFIED/APPROVED straight to SUPERSEDED (being
#: replaced doesn't require having been verified or approved first).
#: VERIFIED/APPROVED/ARCHIVED are only ever reached through their own
#: governed transition function below.
LIFECYCLE_GENERATED = "generated"
LIFECYCLE_VERIFIED = "verified"
LIFECYCLE_APPROVED = "approved"
LIFECYCLE_SUPERSEDED = "superseded"
LIFECYCLE_ARCHIVED = "archived"


class ProductionAssetError(Exception):
    """Raised for any `record_asset()` precondition failure: an
    unsupported `asset_kind`, a `production_id` that doesn't resolve
    to a real `Production`, or -- the one that should never actually
    be reachable from a real handler, since every caller already
    wrote the file being recorded -- a `absolute_path` that doesn't
    exist on disk. A `ProductionAsset` must describe a *verified*
    artifact; this module refuses to create one for a file it can't
    read and hash."""


@dataclass(frozen=True, slots=True)
class RecordedAsset:
    """What `record_asset()` hands back: the new asset's id and where
    its `entity.yaml` landed, plus the id of whatever same-kind asset
    it just superseded (`None` if this is the first asset of its kind
    recorded for this Production)."""

    asset_id: str
    entity_path: Path
    sha256: str
    size_bytes: int
    superseded_asset_id: str | None


def _sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _repo_relative_path(knowledge_root: Path, absolute_path: Path) -> str:
    """`path` is stored relative to the repository root (the parent
    of `knowledge_root`) rather than to `knowledge_root` itself --
    every real asset this release records lives under `build/` or
    `knowledge/`, siblings of each other, not nested inside one
    another, so a `knowledge_root`-relative path could never express
    a `build/...` location. Falls back to the absolute path if the
    file genuinely lives outside the repository (a defensive case,
    not one any real caller in this release hits)."""

    repo_root = knowledge_root.parent
    try:
        return str(absolute_path.resolve().relative_to(repo_root.resolve()))
    except ValueError:
        return str(absolute_path.resolve())


def _render_yaml(data: dict) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _load_canon(knowledge_root: Path) -> Canon:
    return CanonLoader().load(knowledge_root)


def _current_assets_of_kind(
    canon: Canon, *, production_id: str, asset_kind: str
) -> tuple[CanonEntity, ...]:
    """Every `ProductionAsset` currently marked `state.current: true`
    for this exact `(production_id, asset_kind)` pair -- the set
    `record_asset()` is about to supersede. Ordinarily zero or one
    (the invariant `ProductionAssetValidator` checks); this scans
    defensively for more than one rather than assuming the invariant
    always held."""

    matches = []
    for entity in canon.by_type(ENTITY_TYPE):
        if (entity.get("production") or {}).get("id") != production_id:
            continue
        if entity.get("asset_kind") != asset_kind:
            continue
        if (entity.get("state") or {}).get("current"):
            matches.append(entity)
    return tuple(sorted(matches, key=lambda entity: entity.id))


def _rewrite_state(entity: CanonEntity, state_updates: dict) -> None:
    """Rewrites `entity`'s own `entity.yaml` in place, merging
    `state_updates` into its existing `state` block -- the identical
    read/mutate/write-in-place shape `artwork.pipeline._rewrite_take()`/
    `voice.pipeline._rewrite_take()` already established for flipping
    `approval_status`/`published` in place, generalized here so every
    v0.95.0 governed transition (`mark_verified`/`approve_asset`/
    `archive_asset`) shares one implementation instead of four
    near-identical copies."""

    data = dict(entity.data)
    state = dict(data.get("state") or {})
    state.update(state_updates)
    data["state"] = state
    update_record_file(entity.source_path, _render_yaml(data), canon_id=entity.id)


def _mark_superseded(entity: CanonEntity, *, superseded_by: str) -> None:
    """Flips `state.current` to `false` and `state.lifecycle` to
    `"superseded"`, and records `state.superseded_by` (the id of the
    new asset that replaced it) plus `state.superseded_at` -- both new
    in v0.95.0, so `asset_history()` can report the full chain without
    re-deriving it from `SUPERSEDES` relationship files."""

    _rewrite_state(
        entity,
        {
            "current": False,
            "lifecycle": LIFECYCLE_SUPERSEDED,
            "superseded_by": superseded_by,
            "superseded_at": _utc_now_iso(),
        },
    )


def _write_relationship(
    knowledge_root: Path,
    *,
    relationship_type: str,
    source_id: str,
    source_type: str,
    source_name: str,
    target_id: str,
    target_type: str,
    target_name: str,
    slug_suffix: str,
) -> Path:
    relationship_id = next_relationship_id(knowledge_root)
    data: dict = {
        "id": relationship_id,
        "type": relationship_type,
        "status": "CANON",
        "version": "1.0.0",
        "source": {"id": source_id, "type": source_type, "name": source_name},
        "target": {"id": target_id, "type": target_type, "name": target_name},
    }
    return write_entity(
        knowledge_root,
        collection=RELATIONSHIPS_DIRECTORY_NAME,
        entity_id=relationship_id,
        slug=f"{relationship_type.lower()}-{slug_suffix}",
        yaml_body=_render_yaml(data),
    )


def record_asset(
    knowledge_root: Path,
    *,
    production_id: str,
    asset_kind: str,
    name: str,
    media_type: str,
    absolute_path: Path,
    source_action: str,
    source_job_id: str | None = None,
    created_by: str | None = None,
    derived_from_id: str | None = None,
    derived_from_type: str | None = None,
    duration_seconds: float | None = None,
) -> RecordedAsset:
    """Record `absolute_path` (a file that must already exist -- this
    function never generates one) as a new, current `ProductionAsset`
    for `production_id`. Verifies the file, computes its sha256/size,
    writes the asset's own `entity.yaml` plus its `HAS_PRODUCTION_ASSET`
    edge (always) and `DERIVED_FROM` edge (when `derived_from_id` is
    given), then supersedes -- flips `state.current` to `false` and
    records a `SUPERSEDES` edge for -- every other `ProductionAsset`
    already `current` for this exact `(production_id, asset_kind)`
    pair, so at most one asset of a given kind is ever current per
    Production. Raises `ProductionAssetError` for any precondition
    failure; never partially writes a malformed asset."""

    if asset_kind not in SUPPORTED_ASSET_KINDS:
        raise ProductionAssetError(
            f"unsupported asset_kind '{asset_kind}' -- must be one of "
            f"{', '.join(SUPPORTED_ASSET_KINDS)}"
        )

    if not absolute_path.exists() or not absolute_path.is_file():
        raise ProductionAssetError(
            f"no file exists at '{absolute_path}' -- a ProductionAsset must "
            "describe an already-verified artifact, not a promise of one"
        )

    canon = _load_canon(knowledge_root)

    production = canon.entities.get(production_id)
    if production is None or production.type != "Production":
        raise ProductionAssetError(f"no Production found with id '{production_id}'")

    if derived_from_id is not None:
        derived_entity = canon.entities.get(derived_from_id)
        if derived_entity is None:
            raise ProductionAssetError(
                f"derived_from_id '{derived_from_id}' does not resolve to any Canon entity"
            )
        derived_from_type = derived_from_type or derived_entity.type
        derived_from_name = derived_entity.get("name") or derived_from_id
    else:
        derived_from_name = None

    sha256 = _sha256_of(absolute_path)
    size_bytes = absolute_path.stat().st_size
    relative_path = _repo_relative_path(knowledge_root, absolute_path)

    prior_current = _current_assets_of_kind(
        canon, production_id=production_id, asset_kind=asset_kind
    )

    with open_canon_write(knowledge_root):
        asset_id = next_entity_id(knowledge_root, ENTITY_TYPE)
        slug = slugify(name)

        data: dict = {
            "id": asset_id,
            "name": name,
            "type": ENTITY_TYPE,
            "status": "CANON",
            "version": "1.0.0",
            "slug": slug,
            "asset_kind": asset_kind,
            "media_type": media_type,
            "path": relative_path,
            "sha256": sha256,
            "size_bytes": size_bytes,
            "production": {"id": production_id},
            "source_action": source_action,
            "source_job_id": source_job_id,
            "created_at": _utc_now_iso(),
            "created_by": created_by,
            "state": {"lifecycle": LIFECYCLE_GENERATED, "current": True},
        }
        if duration_seconds is not None:
            data["duration_seconds"] = duration_seconds
        if derived_from_id is not None:
            data["derived_from"] = {"id": derived_from_id, "type": derived_from_type}

        entity_path = write_entity(
            knowledge_root,
            collection=ASSET_DIRECTORY_NAME,
            entity_id=asset_id,
            slug=slug,
            yaml_body=_render_yaml(data),
        )

        production_name = production.get("name") or production_id
        _write_relationship(
            knowledge_root,
            relationship_type="HAS_PRODUCTION_ASSET",
            source_id=production_id,
            source_type="Production",
            source_name=production_name,
            target_id=asset_id,
            target_type=ENTITY_TYPE,
            target_name=name,
            slug_suffix=slug,
        )

        if derived_from_id is not None:
            _write_relationship(
                knowledge_root,
                relationship_type="DERIVED_FROM",
                source_id=asset_id,
                source_type=ENTITY_TYPE,
                source_name=name,
                target_id=derived_from_id,
                target_type=derived_from_type,
                target_name=derived_from_name,
                slug_suffix=slug,
            )

        superseded_asset_id: str | None = None
        for prior in prior_current:
            _mark_superseded(prior, superseded_by=asset_id)
            _write_relationship(
                knowledge_root,
                relationship_type="SUPERSEDES",
                source_id=asset_id,
                source_type=ENTITY_TYPE,
                source_name=name,
                target_id=prior.id,
                target_type=ENTITY_TYPE,
                target_name=prior.get("name") or prior.id,
                slug_suffix=f"{slug}-supersedes-{prior.id.lower()}",
            )
            superseded_asset_id = prior.id

    return RecordedAsset(
        asset_id=asset_id,
        entity_path=entity_path,
        sha256=sha256,
        size_bytes=size_bytes,
        superseded_asset_id=superseded_asset_id,
    )


def list_assets(
    knowledge_root: Path,
    *,
    production_id: str,
    asset_kind: str | None = None,
    current_only: bool = False,
) -> tuple[CanonEntity, ...]:
    """Every `ProductionAsset` recorded for `production_id`, optionally
    narrowed to one `asset_kind` and/or only the currently-live ones --
    the read path `forge production asset list` and the Studio's own
    asset panel both use. Sorted by id, oldest first (ids are assigned
    sequentially, so this also reads as chronological order)."""

    canon = _load_canon(knowledge_root)
    matches = []
    for entity in canon.by_type(ENTITY_TYPE):
        if (entity.get("production") or {}).get("id") != production_id:
            continue
        if asset_kind is not None and entity.get("asset_kind") != asset_kind:
            continue
        if current_only and not (entity.get("state") or {}).get("current"):
            continue
        matches.append(entity)
    return tuple(sorted(matches, key=lambda entity: entity.id))


def get_asset(knowledge_root: Path, asset_id: str) -> CanonEntity | None:
    canon = _load_canon(knowledge_root)
    entity = canon.entities.get(asset_id)
    if entity is None or entity.type != ENTITY_TYPE:
        return None
    return entity


def verify_asset(knowledge_root: Path, asset_id: str) -> bool:
    """`True` iff `asset_id`'s recorded `sha256` still matches the
    real file at its recorded `path`, and that file still exists --
    what `forge production asset inspect --verify` and
    `ProductionAssetValidator` both check. Read-only; never repairs a
    mismatch, only reports one, and never changes `state.lifecycle`
    -- that's what `mark_verified()` below is for. Callable on an
    asset in any lifecycle stage; integrity revalidation isn't gated
    the way the governed transitions below are."""

    entity = get_asset(knowledge_root, asset_id)
    if entity is None:
        return False

    repo_root = knowledge_root.parent
    absolute_path = repo_root / entity.get("path", "")
    if not absolute_path.exists():
        return False

    return _sha256_of(absolute_path) == entity.get("sha256")


def mark_verified(knowledge_root: Path, asset_id: str, *, verified_by: str | None = None) -> CanonEntity:
    """Governed transition: `generated` -> `verified`. Re-hashes the
    file at the asset's recorded `path` (via `verify_asset()`) and
    refuses the transition outright if it no longer matches -- a
    `verified` asset is an explicit claim "this file still is what it
    says it is", not a rubber stamp. Idempotent on an already-
    `verified`/`approved` asset (each call re-confirms integrity and
    refreshes `verified_at`/`verified_by` without regressing
    `state.lifecycle`), but refuses on a `superseded`/`archived`
    asset -- both are retired revisions, past the point where
    "is this still current" is a meaningful question. Raises
    `ProductionAssetError` for any unknown asset id, a checksum
    mismatch, or an asset in a terminal/retired state."""

    entity = get_asset(knowledge_root, asset_id)
    if entity is None:
        raise ProductionAssetError(f"no ProductionAsset found with id '{asset_id}'")

    state = entity.get("state") or {}
    lifecycle = state.get("lifecycle", LIFECYCLE_GENERATED)

    if lifecycle in (LIFECYCLE_SUPERSEDED, LIFECYCLE_ARCHIVED):
        raise ProductionAssetError(
            f"cannot verify '{asset_id}' -- it is already '{lifecycle}', a "
            "retired revision, not the current artifact"
        )

    if not verify_asset(knowledge_root, asset_id):
        raise ProductionAssetError(
            f"cannot verify '{asset_id}' -- its recorded sha256 no longer "
            "matches the file on disk, or the file is missing"
        )

    updates: dict = {"verified_at": _utc_now_iso(), "verified_by": verified_by}
    if lifecycle == LIFECYCLE_GENERATED:
        updates["lifecycle"] = LIFECYCLE_VERIFIED
    _rewrite_state(entity, updates)

    refreshed = get_asset(knowledge_root, asset_id)
    assert refreshed is not None
    return refreshed


def approve_asset(
    knowledge_root: Path, asset_id: str, *, approved_by: str, note: str | None = None
) -> CanonEntity:
    """Governed transition: `verified` -> `approved`. Refuses an asset
    that hasn't been verified yet -- the same "approval requires a
    prior gate" shape `artwork.pipeline.approve_take()` already
    enforces via `validation.passed` -- and refuses a
    `superseded`/`archived` asset, since approving a retired revision
    after the fact would misrepresent it as the production's current
    sign-off. Idempotent no-op if the asset is already `approved`.
    Raises `ProductionAssetError` for any unknown asset id, a missing
    `approved_by`, or an invalid source state."""

    entity = get_asset(knowledge_root, asset_id)
    if entity is None:
        raise ProductionAssetError(f"no ProductionAsset found with id '{asset_id}'")

    if not approved_by:
        raise ProductionAssetError("approve_asset() requires a non-empty approved_by")

    state = entity.get("state") or {}
    lifecycle = state.get("lifecycle", LIFECYCLE_GENERATED)

    if lifecycle == LIFECYCLE_APPROVED:
        return entity

    if lifecycle != LIFECYCLE_VERIFIED:
        raise ProductionAssetError(
            f"cannot approve '{asset_id}' -- it is '{lifecycle}', not "
            "'verified'; call mark_verified() first"
        )

    updates: dict = {
        "lifecycle": LIFECYCLE_APPROVED,
        "approved_at": _utc_now_iso(),
        "approved_by": approved_by,
    }
    mark(updates, "approved_by")  # A7
    if note is not None:
        updates["approval_note"] = note
    _rewrite_state(entity, updates)

    refreshed = get_asset(knowledge_root, asset_id)
    assert refreshed is not None
    return refreshed


def archive_asset(knowledge_root: Path, asset_id: str, *, archived_by: str | None = None) -> CanonEntity:
    """Governed transition: `superseded` -> `archived`, the lifecycle's
    own terminal state. Refuses any asset that is still `current`
    (whatever its lifecycle stage) or hasn't been superseded yet --
    archiving is for retired revisions only, never the live one.
    Idempotent no-op if already `archived`. Raises
    `ProductionAssetError` for any unknown asset id or invalid source
    state."""

    entity = get_asset(knowledge_root, asset_id)
    if entity is None:
        raise ProductionAssetError(f"no ProductionAsset found with id '{asset_id}'")

    state = entity.get("state") or {}
    lifecycle = state.get("lifecycle", LIFECYCLE_GENERATED)

    if lifecycle == LIFECYCLE_ARCHIVED:
        return entity

    if lifecycle != LIFECYCLE_SUPERSEDED:
        raise ProductionAssetError(
            f"cannot archive '{asset_id}' -- it is '{lifecycle}', not "
            "'superseded'; only a retired revision can be archived"
        )

    updates: dict = {"lifecycle": LIFECYCLE_ARCHIVED, "archived_at": _utc_now_iso(), "archived_by": archived_by}
    _rewrite_state(entity, updates)

    refreshed = get_asset(knowledge_root, asset_id)
    assert refreshed is not None
    return refreshed


@dataclass(frozen=True, slots=True)
class AssetHistoryEntry:
    """One revision in `asset_history()`'s ordered chain -- richer
    than a bare `CanonEntity`, since it also carries the entry's
    1-indexed `revision` number and the full set of lifecycle
    timestamps, exactly what a "revision browser" (the v0.96.0 Studio
    spec's own term) needs without re-deriving it from `state` on the
    caller's side."""

    asset_id: str
    revision: int
    lifecycle: str
    current: bool
    created_at: str | None
    verified_at: str | None
    approved_at: str | None
    superseded_at: str | None
    superseded_by: str | None
    archived_at: str | None


def asset_history(
    knowledge_root: Path, *, production_id: str, asset_kind: str
) -> tuple[AssetHistoryEntry, ...]:
    """The full, ordered revision chain for one `(production_id,
    asset_kind)` pair -- oldest first, each entry numbered `revision`
    1, 2, 3, ... At most one entry has `current: True` (the same
    invariant `record_asset()`/`ProductionAssetValidator` enforce);
    every other entry's `superseded_by` names the asset that replaced
    it, recorded at supersession time rather than inferred from a
    `SUPERSEDES` relationship file. `list_assets()` already returns
    the same underlying entities filtered the same way; this is the
    dedicated read shape for "show me this asset's history",
    acceptance-criterion language straight from the v0.95.0 spec."""

    assets = list_assets(knowledge_root, production_id=production_id, asset_kind=asset_kind)
    entries = []
    for revision, asset in enumerate(assets, start=1):
        state = asset.get("state") or {}
        entries.append(
            AssetHistoryEntry(
                asset_id=asset.id,
                revision=revision,
                lifecycle=state.get("lifecycle", LIFECYCLE_GENERATED),
                current=bool(state.get("current")),
                created_at=asset.get("created_at"),
                verified_at=state.get("verified_at"),
                approved_at=state.get("approved_at"),
                superseded_at=state.get("superseded_at"),
                superseded_by=state.get("superseded_by"),
                archived_at=state.get("archived_at"),
            )
        )
    return tuple(entries)
