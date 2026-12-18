"""The actual production step v0.67.0 ("Artwork Generation Pipeline")
adds on top of v0.52.0's Artwork Pipeline Foundation:

    Artwork slot -> build governed prompt -> generate image
                 -> save candidate -> review -> approve -> publish

Deliberately mirrors `numeria_forge.voice.pipeline` function-for-
function -- both packages solve the exact same production problem
(generate -> review -> approve -> publish, with an explicit,
individually-invoked function per stage and no "generate everything"
batch entry point) for two different media types, and there is no
reason for the two workflows to diverge in shape. Every stage here is
disk-visible and reviewable: `generate_take()` writes a new
`ArtworkTake` entity (and its `HAS_ARTWORK_TAKE` relationship) plus a
real image file; `approve_take()`/`reject_take()` flip `approval_status`
in place; `publish_take()` flips `published` (after checking
`approval_status` first). Nothing here mutates an `Artwork` record
itself -- the "Live Image" an `Artwork` slot shows is resolved at
compile time (`generate_missing_assets.py`) and at request time
(`media_service.py`'s `artwork` resolution) by finding whichever of
its takes has `published: true`, the same read-time-resolution shape
VoiceLine's own take resolution already established.
"""

from __future__ import annotations

import hashlib
import re
import struct
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import yaml

from numeria_forge.integrity import open_canon_write, reserve_ids, update_record_file
from numeria_forge.artwork.prompt import ArtworkPromptError, build_portrait_prompt, build_scene_prompt
from numeria_forge.artwork.providers.base import ArtworkProvider
from numeria_forge.artwork.validation import (
    PNG_SIGNATURE,
    SUPPORTED_FORMATS,
    ValidationResult,
    validate_image,
)
from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.quality import default_artwork_quality_profile_id
from numeria_forge.quality import evaluate as evaluate_quality
from numeria_forge.quality.diagnostics import (
    build_check_diagnostics,
    build_evaluator_error_diagnostic,
    build_profile_invalid_diagnostic,
)
from numeria_forge.quality.evaluator import build_error_report
from numeria_forge.quality.take import take_kind_for
from numeria_forge.quality.resolver import (
    QualityProfileResolutionError,
    resolve_artwork_quality_profile,
)
from numeria_forge.appearance import (
    AppearanceResolutionError,
    compute_identity_checksum,
    find_appearance_for_character,
    resolve_character_appearance,
)
from numeria_forge.character_dna import (
    DnaResolutionError,
    find_dna_for_character,
    resolve_character_dna,
)
from numeria_forge.reference import (
    ReferenceResolutionError,
    find_active_reference_set_for_character,
    resolve_character_reference_set,
)
from numeria_forge.composition import (
    CompositionResolutionError,
    default_composition_bible_id_for_target_use,
    resolve_composition_bible,
)
from numeria_forge.style import (
    StyleBibleResolutionError,
    default_style_bible_id,
    resolve_style_bible,
)
from numeria_forge.knowledge.model import CanonicalKnowledgeModel
from numeria_forge.semantics.ontology import OntologyError, RelationshipOntology
from numeria_forge.scene_plan import (
    ScenePlanResolutionError,
    resolve_scene_plan,
)
from numeria_forge.continuity.model import (
    CONTINUITY_EVALUATOR_VERSION,
    CharacterIdentityResult,
    ContinuityReport,
    rollup_take_status,
)
from numeria_forge.continuity.evaluator import evaluate_character_identity
from numeria_forge.continuity.reference import resolve_identity_reference
from numeria_forge.continuity.resolver import (
    ContinuityProfileResolutionError,
    default_continuity_profile_id,
    resolve_character_continuity_profile,
)
from numeria_forge.continuity.diagnostics import build_take_diagnostics

TAKE_ID_PREFIX = "NUM-ARTTAKE"
TAKE_DIRECTORY_NAME = "artwork-takes"
RELATIONSHIP_ID_PREFIX = "NUM-REL"
RELATIONSHIP_TYPE = "HAS_ARTWORK_TAKE"

#: v1.7.0 -- "Canon-Governed Character-Scene Selection". The stable
#: error code `_ensure_character_appears_in_scene()` raises when a
#: caller (Studio, CLI, or any direct API request) asks for a
#: Character-scoped take against a ScenePlan whose linked Scene the
#: Character has no `FEATURES_CHARACTER` relationship to. Matches the
#: requirement spec's own JSON contract byte-for-byte:
#: `{"code": "artwork.character-not-in-scene", "message": "..."}`.
CHARACTER_NOT_IN_SCENE_CODE = "artwork.character-not-in-scene"


class ArtworkPipelineError(Exception):
    """Raised for any pipeline precondition failure: an unknown
    Artwork id, an unresolvable or non-CANON Character, an attempt to
    approve/publish a take that hasn't earned it, or a take id that
    doesn't resolve. Kept as one plain exception type (rather than a
    hierarchy), mirroring `VoicePipelineError` -- every call site in
    the CLI handles this the same way: print the message, exit
    non-zero.

    v1.7.0 -- "Canon-Governed Character-Scene Selection" adds one
    optional `code` attribute, `None` for every pre-existing raise
    site (unchanged behavior -- `str(error)` remains the whole
    story). Set only where a caller (the Studio API layer, today)
    needs a *stable, machine-checkable* identifier for one specific
    failure -- `artwork.character-not-in-scene` -- rather than a
    string message that could drift. A hierarchy of exception
    subclasses would have meant every existing `except
    ArtworkPipelineError` call site across the CLI/Studio needing to
    know about a new subclass; an optional attribute on the one
    existing type does not."""

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class GenerateResult:
    take_id: str
    take_directory: Path
    image_path: Path
    validation: ValidationResult
    width: int
    height: int
    #: v1.6.4 -- "First Real Image". Non-fatal, human-readable
    #: `generation.*` diagnostics recorded on this take -- e.g.
    #: `generation.reference-images-unsupported` (a resolved Reference
    #: Set the selected provider didn't consume) or
    #: `generation.quality-failed` (this take's own fresh Quality
    #: Profile evaluation came back FAIL). Empty for the overwhelming
    #: majority of takes; never raised as an exception -- a diagnostic
    #: here describes a condition worth a producer's attention, not a
    #: reason generation itself was refused.
    diagnostics: tuple[str, ...] = ()


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "take"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _load_canon(knowledge_root: Path) -> Canon:
    return CanonLoader().load(knowledge_root)


def _resolve_optional_style(canon: Canon, style_bible_id: str | None):
    """v1.1.0 -- "Artwork Style Bible Foundation". `style_bible_id`
    explicit -> resolve exactly that one (raising `ArtworkPipelineError`
    if it doesn't resolve, same treatment as an unresolvable Character).
    `style_bible_id=None` (every call site before this release, and
    every call site after it that doesn't pass one) -> auto-resolve
    the Foundation's one unambiguous default Style Bible if exactly
    one CANON `StyleBible` exists, else `None` -- so a Foundation that
    hasn't authored a Style Bible yet (or has authored more than one,
    ambiguously) generates exactly as it did before this release, byte
    for byte. This is the one place "every artwork generation request
    is driven by a governed Style Bible" (the v1.1.0 Definition of
    Done) actually becomes true by default, without any caller (the
    CLI, the `artwork.generate` production handler) having to change."""

    resolved_id = style_bible_id or default_style_bible_id(canon)
    if resolved_id is None:
        return None

    try:
        return resolve_style_bible(resolved_id, canon=canon)
    except StyleBibleResolutionError as error:
        raise ArtworkPipelineError(str(error)) from error


def _resolve_optional_appearance(
    canon: Canon, character_id: str, appearance_id: str | None
):
    """v1.2.0 -- "Character Appearance Bible". Mirrors
    `_resolve_optional_style()`'s own reasoning exactly, scoped
    per-Character instead of Foundation-wide: `appearance_id` explicit
    -> resolve exactly that one (raising `ArtworkPipelineError` if it
    doesn't resolve). `appearance_id=None` (every call site before
    this release, and every call site after it that doesn't pass one)
    -> auto-resolve the one unambiguous CANON `CharacterAppearance`
    whose `character.id` matches `character_id`, if exactly one
    exists, else `None` -- so a Character with no Appearance Bible
    authored yet (or with more than one, ambiguously) generates
    exactly as it did before this release, byte for byte."""

    resolved_id = appearance_id or find_appearance_for_character(
        character_id, canon=canon
    )
    if resolved_id is None:
        return None

    try:
        return resolve_character_appearance(resolved_id, canon=canon)
    except AppearanceResolutionError as error:
        raise ArtworkPipelineError(str(error)) from error

def _resolve_optional_dna(canon: Canon, character_id: str, dna_id: str | None):
    """v2.7.0 -- "Character DNA Studio". Mirrors
    `_resolve_optional_appearance()`'s own reasoning exactly:
    `dna_id` explicit -> resolve exactly that one (raising
    `ArtworkPipelineError` if it doesn't resolve). `dna_id=None`
    (every call site before this release) -> auto-resolve the one
    unambiguous CANON `CharacterDna` whose `character.id` matches
    `character_id`, if exactly one exists, else `None` -- so a
    Character with no DNA record authored yet (or with more than
    one, ambiguously) generates exactly as it did before this
    release, byte for byte."""

    resolved_id = dna_id or find_dna_for_character(character_id, canon=canon)
    if resolved_id is None:
        return None

    try:
        return resolve_character_dna(resolved_id, canon=canon)
    except DnaResolutionError as error:
        raise ArtworkPipelineError(str(error)) from error


def _resolve_optional_composition(
    canon: Canon, target_use: str, composition_bible_id: str | None
):
    """v1.3.0 -- "Composition Bible Foundation". `composition_bible_id`
    explicit -> resolve exactly that one, raising `ArtworkPipelineError`
    if it doesn't resolve (same treatment as an unresolvable Character)
    OR if it resolves but its own governed `target_use` doesn't include
    `target_use` -- an explicit request for a Composition Bible that
    doesn't declare support for this generation context is a caller
    mistake, loud enough to reject rather than silently ignore (the
    v1.3.0 spec's own "Unsupported target types do not receive
    composition accidentally" acceptance criterion, applied to the
    *explicit* path).

    `composition_bible_id=None` (every call site before this release,
    and every call site after it that doesn't pass one) -> auto-resolve
    the Foundation's one unambiguous default Composition Bible *for
    this `target_use`* via `default_composition_bible_id_for_target_use()`
    -- `None` if no default exists, more than one exists, or the
    default doesn't declare support for `target_use`, so a Foundation
    without composition governance (or with a default that doesn't
    apply to this generation context) generates exactly as it did
    before this release, byte for byte. This is the *quiet* half of
    the same acceptance criterion: an auto-resolved default that
    doesn't apply here is simply skipped, never an error."""

    if composition_bible_id is not None:
        try:
            resolved = resolve_composition_bible(composition_bible_id, canon=canon)
        except CompositionResolutionError as error:
            raise ArtworkPipelineError(str(error)) from error

        if target_use not in resolved.target_use:
            raise ArtworkPipelineError(
                f"CompositionBible '{composition_bible_id}' doesn't "
                f"declare support for target_use {target_use!r} (its own "
                f"target_use is {list(resolved.target_use)}) -- pass a "
                "Composition Bible that supports this generation "
                "context, or omit composition_bible_id to auto-resolve "
                "the Foundation's default instead."
            )
        return resolved

    resolved_id = default_composition_bible_id_for_target_use(canon, target_use)
    if resolved_id is None:
        return None

    try:
        return resolve_composition_bible(resolved_id, canon=canon)
    except CompositionResolutionError as error:
        raise ArtworkPipelineError(str(error)) from error


def _resolve_optional_reference_set(
    canon: Canon, character_id: str, reference_set_id: str | None
):
    """v1.5.0 -- "Character Reference Set Foundation". Mirrors
    `_resolve_optional_appearance()`'s own reasoning exactly, scoped
    per-Character exactly the same way: `reference_set_id` explicit ->
    resolve exactly that one (raising `ArtworkPipelineError` if it
    doesn't resolve -- including if it points at an unpublished
    ArtworkTake, the structural "published references only" Canon
    rule `resolve_character_reference_set()` itself enforces).
    `reference_set_id=None` (every call site before this release, and
    every call site after it that doesn't pass one) -> auto-resolve
    the one unambiguous CANON `CharacterReferenceSet` with
    `is_active: true` whose `character.id` matches `character_id`, if
    exactly one exists, else `None` -- so a Character with no active
    reference set authored yet (or with more than one, ambiguously)
    generates exactly as it did before this release, byte for byte."""

    resolved_id = reference_set_id or find_active_reference_set_for_character(
        character_id, canon=canon
    )
    if resolved_id is None:
        return None

    try:
        return resolve_character_reference_set(resolved_id, canon=canon)
    except ReferenceResolutionError as error:
        raise ArtworkPipelineError(str(error)) from error


def _resolve_optional_scene_plan(canon: Canon, scene_plan_id: str | None):
    """v1.6.0 -- "Scene Planning Foundation". Unlike every
    `_resolve_optional_*` helper above, there is no auto-discovery
    fallback here: a Style/Appearance/Composition/Reference Bible
    answers "what should everything look like," resolvable without
    the caller knowing anything; a ScenePlan answers "which production
    task is this specific generation call fulfilling," which is
    inherently a caller-supplied fact (the CLI/Studio action already
    knows which scene it's producing artwork for) -- an Artwork slot
    has no Book/Scene relationship of its own to auto-discover a
    "the" ScenePlan from the way a Character has "the" active
    CharacterReferenceSet. `scene_plan_id=None` (every call site
    before this release, and every call site after it that doesn't
    pass one) -> `None`, so nothing about this take's `generation:`
    block changes unless a caller explicitly opts in."""

    if scene_plan_id is None:
        return None

    try:
        return resolve_scene_plan(scene_plan_id, canon=canon)
    except ScenePlanResolutionError as error:
        raise ArtworkPipelineError(str(error)) from error


def _ensure_character_appears_in_scene(
    knowledge_root: Path, canon: Canon, character_id: str, scene_plan
) -> None:
    """v1.7.0 -- "Canon-Governed Character-Scene Selection". Backend
    enforcement of the same rule the Artwork Studio's Scene picker
    enforces in the UI: a Character-scoped take that names a
    `scene_plan_id` may only claim a Scene the Character canonically
    appears in. Deliberately lives inside `generate_take()` itself
    (the one function `forge artwork generate`, the Studio's
    `generate_for_target()`, and every future agent/direct API caller
    all funnel through) rather than only at the Studio API layer --
    "filtering must not exist only in the UI" per the requirement
    spec. A no-op when `scene_plan` is `None` (no Scene claimed, so
    nothing to check -- general Character artwork remains unrestricted)
    or when the resolved ScenePlan has no linked Scene at all (nothing
    for a Character to canonically appear *in*).

    Resolves participation the exact same way
    `GET /api/characters/{id}/scenes` and the Artwork Studio's Scene
    dropdown do: `KnowledgeQuery.scenes_for_character()`, walking the
    real `FEATURES_CHARACTER` Canon relationship -- never the
    ScenePlan's own convenience `characters` tuple (which itself falls
    back to the Scene's `participants` field, a parallel expression of
    the same fact this check exists to verify independently of).
    """

    if scene_plan is None or scene_plan.scene_id is None:
        return

    try:
        ontology = RelationshipOntology.load_from_knowledge_root(knowledge_root)
    except OntologyError:
        # Mirrors `CanonicalKnowledgeModel.build_from_root()`'s own
        # fail-open fallback: an empty ontology still lets
        # `scenes_for_character()` answer correctly, since it walks
        # `graph`, not `ontology` -- this only protects against an
        # unrelated ontology-file problem blocking a check that has
        # nothing to do with the ontology file itself.
        ontology = RelationshipOntology(
            path=knowledge_root / "ontology" / "relationship-types.yaml",
            version="",
            status="",
            types={},
        )

    model = CanonicalKnowledgeModel.build(canon, ontology)
    scene_ids = {scene.id for scene in model.query.scenes_for_character(character_id)}

    if scene_plan.scene_id not in scene_ids:
        raise ArtworkPipelineError(
            "The selected character does not canonically participate "
            "in the selected scene.",
            code=CHARACTER_NOT_IN_SCENE_CODE,
        )


def _resolve_optional_quality_profile(canon: Canon):
    """v1.4.0 -- "Artwork Quality Gate Foundation". Auto-resolve the
    Foundation's one unambiguous default `ArtworkQualityProfile`
    (`default_artwork_quality_profile_id()`), returning `None` if zero
    or more than one CANON profile has `is_default: true` -- the same
    "quiet, backward-compatible" convention `_resolve_optional_style()`/
    `_resolve_optional_appearance()`/`_resolve_optional_composition()`
    already established: a Foundation that hasn't authored a Quality
    Profile yet (or has authored more than one, ambiguously) generates
    exactly as it did before this release, and simply gets no
    `quality:` block recorded on the take -- never an error. Unlike
    those three, there is no *explicit* id parameter on `generate_take()`/
    `generate_scene_take()` for this release -- automatic, default-only
    resolution is the only path during generation; explicit-profile
    evaluation is only available via the standalone
    `numeria_forge.quality.evaluate_artwork_take()` (see `forge artwork
    quality evaluate --profile`), which re-evaluates a take that
    already exists."""

    resolved_id = default_artwork_quality_profile_id(canon)
    if resolved_id is None:
        return None, None

    try:
        return resolve_artwork_quality_profile(resolved_id, canon=canon), None
    except QualityProfileResolutionError as error:
        # v1.14.3 -- "Artwork Quality Evaluation Transparency". A
        # default that fails to resolve (a governed field was cleared
        # out from under it after being marked CANON, e.g.) still must
        # never fail generation itself -- but before this release it
        # was *silently* treated the same as "no default configured,"
        # which meant a broken profile and an unauthored one were
        # indistinguishable to a producer. Now the caller gets the
        # failure reason back and records it as a visible
        # `generation.quality-profile-invalid` diagnostic instead.
        return None, str(error)


def _resolve_optional_continuity_profile(canon: Canon):
    """v1.16.0 -- "Character Identity Consistency for Production".
    Auto-resolve the Foundation's one unambiguous default
    `CharacterContinuityProfile` (`default_continuity_profile_id()`),
    returning `None` if zero or more than one CANON profile has
    `is_default: true` -- the same "quiet, backward-compatible"
    convention `_resolve_optional_quality_profile()` already
    established: a Foundation that hasn't authored a Continuity
    Profile yet generates exactly as it did before this release, and
    simply gets no `identity_evaluation:` block recorded on the take
    (and no "CHARACTER IDENTITY -- LOCKED" prompt clause) -- never an
    error."""

    resolved_id = default_continuity_profile_id(canon)
    if resolved_id is None:
        return None, None

    try:
        return resolve_character_continuity_profile(resolved_id, canon=canon), None
    except ContinuityProfileResolutionError as error:
        return None, str(error)


def _existing_takes_for_artwork(canon: Canon, artwork_id: str) -> tuple[CanonEntity, ...]:
    takes = []

    for entity in canon.by_type("ArtworkTake"):
        pointer = entity.get("artwork") or {}
        if isinstance(pointer, dict) and pointer.get("id") == artwork_id:
            takes.append(entity)

    return tuple(sorted(takes, key=lambda take: take.id))


def _next_take_id(canon: Canon) -> str:
    highest = 0

    for entity in canon.by_type("ArtworkTake"):
        match = re.match(rf"^{TAKE_ID_PREFIX}-(\d+)$", entity.id)
        if match:
            highest = max(highest, int(match.group(1)))

    return f"{TAKE_ID_PREFIX}-{highest + 1:06d}"


def _next_relationship_id(canon: Canon) -> str:
    highest = 0

    for entity in canon.relationships():
        match = re.match(rf"^{RELATIONSHIP_ID_PREFIX}-(\d+)$", entity.id)
        if match:
            highest = max(highest, int(match.group(1)))

    return f"{RELATIONSHIP_ID_PREFIX}-{highest + 1:06d}"


def _take_directory(knowledge_root: Path, take_id: str, slug: str) -> Path:
    take_number = take_id.rsplit("-", 1)[-1]
    return knowledge_root / TAKE_DIRECTORY_NAME / f"{TAKE_ID_PREFIX}-{take_number}-{slug}"


def _reserve_take_directory(
    knowledge_root: Path, canon: Canon, slug: str
) -> tuple[str, Path]:
    """Reserve a take id + directory pair, safe against concurrent
    generation requests.

    `_next_take_id()` computes "highest id in the already-loaded Canon
    snapshot, plus one." Two requests that each loaded their own Canon
    snapshot at nearly the same moment (e.g. a double-click on
    "Generate New Version," or two producers generating at once) can
    compute the *same* next id and both attempt to create the same
    take directory. `Path.mkdir(exist_ok=False)` is atomic at the OS
    level, so exactly one of them wins -- the loser previously
    crashed the request with an unhandled `FileExistsError` instead of
    simply trying the next id. This retries with successive candidate
    ids whenever the directory already exists (bounded, so a genuine
    filesystem problem still surfaces as an error rather than looping
    forever), which resolves the race correctly for any number of
    concurrent callers without needing a lock file.
    """
    # canon-write-integrity: take IDs come from the shared allocator and
    # are reserved in the ledger before the folder exists, so concurrent
    # requests can't compute the same ID. The retry only covers a stray
    # folder left on disk under an ID that was never reserved.
    take_id = ""
    for _ in range(50):
        take_id = reserve_ids(knowledge_root, TAKE_ID_PREFIX)[0]
        take_dir = _take_directory(knowledge_root, take_id, slug)
        try:
            take_dir.mkdir(parents=True, exist_ok=False)
        except FileExistsError:
            continue
        return take_id, take_dir

    raise ArtworkPipelineError(
        "could not reserve a unique ArtworkTake directory after 50 attempts "
        f"starting from '{take_id}' -- this should not happen under normal "
        "use; check for a stuck or runaway generation process writing into "
        f"'{knowledge_root / TAKE_DIRECTORY_NAME}'"
    )


def _read_take(canon: Canon, take_id: str) -> CanonEntity:
    take = canon.entities.get(take_id)

    if take is None or take.type != "ArtworkTake":
        raise ArtworkPipelineError(f"no ArtworkTake found with id '{take_id}'")

    return take


def _take_name(artwork: CanonEntity, take_id: str, attempt_number: int) -> str:
    artwork_name = artwork.get("name") or artwork.id
    take_number = take_id.rsplit("-", 1)[-1]
    return f"{artwork_name} -- Take {take_number} (attempt {attempt_number})"


def _render_take_entity_yaml(data: dict) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def _render_relationship_yaml(
    *, relationship_id: str, artwork: CanonEntity, take_id: str, take_name: str
) -> str:
    data = {
        "id": relationship_id,
        "type": RELATIONSHIP_TYPE,
        "status": "CANON",
        "version": "1.0.0",
        "source": {
            "id": artwork.id,
            "type": "Artwork",
            "name": artwork.get("name") or artwork.id,
        },
        "target": {
            "id": take_id,
            "type": "ArtworkTake",
            "name": take_name,
        },
        "description": f"A generated image take for {artwork.get('name') or artwork.id}.",
    }

    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def generate_take(
    *,
    knowledge_root: Path,
    artwork_id: str,
    provider: ArtworkProvider,
    generation_params: dict | None = None,
    style_bible_id: str | None = None,
    appearance_id: str | None = None,
    composition_bible_id: str | None = None,
    reference_set_id: str | None = None,
    scene_plan_id: str | None = None,
    regenerated_from_take_id: str | None = None,
) -> GenerateResult:
    """Generate one new `ArtworkTake` for `artwork_id`: build a
    governed prompt from the slot's Character, synthesize an image via
    `provider`, validate it, and write both a new `ArtworkTake` entity
    and its `HAS_ARTWORK_TAKE` relationship to disk. Always creates a
    brand-new take (never overwrites a prior one) -- "retry/regenerate"
    is simply calling this again, so an Artwork slot's take history is
    a real, inspectable audit trail rather than a single mutable slot,
    the same convention `voice.pipeline.generate_take()` established
    for audio."""

    generation_params = generation_params or {}
    canon = _load_canon(knowledge_root)

    artwork = canon.entities.get(artwork_id)
    if artwork is None or artwork.type != "Artwork":
        raise ArtworkPipelineError(f"no Artwork found with id '{artwork_id}'")

    character_id = (artwork.get("character") or {}).get("id")
    character = canon.entities.get(character_id) if character_id else None

    if character is None or character.type != "Character":
        raise ArtworkPipelineError(
            f"Artwork '{artwork_id}' has no resolvable Character "
            f"(character.id={character_id!r}) to build a governed "
            "prompt from"
        )

    style = _resolve_optional_style(canon, style_bible_id)
    appearance = _resolve_optional_appearance(canon, character.id, appearance_id)
    dna = _resolve_optional_dna(canon, character.id, None)
    composition = _resolve_optional_composition(canon, "portrait", composition_bible_id)
    reference_set = _resolve_optional_reference_set(canon, character.id, reference_set_id)
    scene_plan = _resolve_optional_scene_plan(canon, scene_plan_id)
    _ensure_character_appears_in_scene(knowledge_root, canon, character.id, scene_plan)

    # v1.16.0 -- "Character Identity Consistency for Production". Same
    # auto-default-only resolution `_resolve_optional_quality_profile()`
    # already established for Quality Profiles -- resolved here (before
    # the prompt is built) so its own `locked_traits` can be folded
    # into the governed prompt's "CHARACTER IDENTITY -- LOCKED" clause
    # (see `_identity_lock_clause()`), then reused again below to run
    # this take's own automated identity evaluation.
    continuity_profile, continuity_profile_error = _resolve_optional_continuity_profile(canon)

    # v1.16.2 -- "Character Bootstrap Workflow" (replacing v1.16.1's
    # `appearance_governable`). Best-effort, defensive-only lookup of
    # whether this Character has ever had a published Appearance Bible
    # at all -- computed once, here, purely to inform the Quality
    # evaluator's own Appearance Bible Provenance check below (see
    # `quality.evaluator.evaluate()`'s own `is_character_bootstrap`
    # docstring): a Character's very first Turnaround *is* the artwork
    # that will eventually become its Appearance Bible, so requiring
    # provenance from an Appearance Bible that cannot exist yet is
    # circular, not a generation defect. Reuses the exact same
    # resolver `_resolve_optional_appearance()` above already calls
    # (`find_appearance_for_character()`) -- the one fact that actually
    # distinguishes Character Bootstrap from Governed Production, see
    # `evaluate()`'s own docstring for why a Reference Set can't exist
    # without an Appearance Bible behind it. Any exception here is
    # treated conservatively as "not bootstrap" (`False`, today's
    # original stricter behavior) rather than silently loosening a
    # check because of an unexpected error; the identity evaluation
    # block below still resolves (and reports) its own continuity
    # reference independently, unaffected by this lookup.
    try:
        is_character_bootstrap = (
            find_appearance_for_character(character.id, canon=canon) is None
        )
    except Exception:  # noqa: BLE001 -- see comment above
        is_character_bootstrap = False

    try:
        prompt = build_portrait_prompt(
            character=character,
            artwork=artwork,
            style=style,
            appearance=appearance,
            composition=composition,
            reference_set=reference_set,
            identity_lock_traits=(
                continuity_profile.locked_traits if continuity_profile is not None else None
            ),
            dna=dna,
        )
    except ArtworkPromptError as error:
        raise ArtworkPipelineError(str(error)) from error

    existing_takes = _existing_takes_for_artwork(canon, artwork_id)
    attempt_number = len(existing_takes) + 1

    slug = _slugify(f"{artwork.get('slug') or artwork_id}-take-{attempt_number}")

    # v0.68.0 -- "Artwork Studio Redesign". Default `seed` to this
    # take's own `attempt_number` when the caller didn't supply one,
    # so calling `generate_take()` again for the same Artwork slot
    # (identical governed prompt) produces a genuinely different
    # image by default -- before this, two takes of the same prompt
    # rendered byte-identical bytes, confirmed against the real
    # v0.67.0 proof-of-concept takes. A caller that wants byte-for-
    # byte reproducibility can still pass an explicit `seed` in
    # `generation_params`, which is never overridden here.
    resolved_generation_params = dict(generation_params)
    resolved_generation_params.setdefault("seed", attempt_number)

    generated = provider.generate(prompt, resolved_generation_params)
    validation = validate_image(
        format=generated.format,
        width=generated.width,
        height=generated.height,
        image_bytes=generated.image_bytes,
    )

    # v1.17.1 -- id + directory reservation happens after generation
    # (the generated image doesn't depend on which take id it lands
    # in) and via the race-safe `_reserve_take_directory()` helper
    # rather than a bare `_next_take_id()` + `mkdir(exist_ok=False)`
    # -- see that helper's docstring for why the bare version could
    # crash the request under concurrent generation.
    take_id, take_dir = _reserve_take_directory(knowledge_root, canon, slug)
    take_name = _take_name(artwork, take_id, attempt_number)

    image_path = take_dir / f"image.{generated.format}"

    # v1.4.0 -- "Artwork Quality Gate Foundation". `prompt_checksum`/
    # `checksum` are unconditional, recorded for every take regardless
    # of provider or whether any Quality Profile exists -- unlike
    # `style_*`/`appearance_*`/`composition_*` below (which are only
    # present when the *creative brief* actually used one), a
    # checksum is cheap, always computable audit provenance for the
    # artifact this take itself produced, so there is no "quiet if
    # absent" case here the way there is for an unauthored Bible.
    prompt_checksum = hashlib.sha256(prompt.text.encode("utf-8")).hexdigest()
    output_checksum = hashlib.sha256(generated.image_bytes).hexdigest()

    # v1.6.4 -- "First Real Image". Write the generated bytes, then
    # read them straight back off disk and re-hash *that* copy --
    # never trusting that a successful `write_bytes()` call actually
    # means the file on disk matches what was generated in memory
    # (a truncated write, a filesystem quirk, a full disk). A take is
    # only ever recorded once this readback checksum has been proven
    # to match the in-memory `output_checksum` above -- the spec's own
    # "read the persisted file back, calculate its checksum, and
    # confirm it matches" requirement, applied before this take's
    # `entity.yaml` -- or even its take directory's *other* contents --
    # is written at all.
    try:
        image_path.write_bytes(generated.image_bytes)
        readback_bytes = image_path.read_bytes()
    except OSError as error:
        raise ArtworkPipelineError(
            "generation.output-write-failed: failed to persist take "
            f"image to '{image_path.name}' -- {error}"
        ) from error

    readback_checksum = hashlib.sha256(readback_bytes).hexdigest()
    if readback_checksum != output_checksum:
        raise ArtworkPipelineError(
            "generation.output-write-failed: persisted image checksum "
            f"({readback_checksum}) does not match the generated image "
            f"checksum ({output_checksum}) -- refusing to record an "
            "unverified take"
        )

    # v1.6.4 -- "First Real Image". Non-fatal `generation.*`
    # diagnostics collected as this take is assembled -- see
    # `GenerateResult.diagnostics`'s own docstring for what these mean
    # and why they never raise.
    diagnostics: list[str] = []

    entity_data = {
        "id": take_id,
        "name": take_name,
        "type": "ArtworkTake",
        "status": "CANON",
        "version": "1.0.0",
        "slug": slug,
        "artwork": {"id": artwork_id},
        "approval_status": "draft",
        "published": False,
        "generation": {
            "provider_id": provider.provider_id,
            "provider_version": provider.provider_version,
            "requested_at": _utc_now_iso(),
            "attempt_number": attempt_number,
            "prompt": prompt.text,
            "prompt_version": prompt.version,
            "prompt_source_fields": list(prompt.source_fields),
            "generation_params": resolved_generation_params,
            "prompt_checksum": prompt_checksum,
        },
        "image": {
            "path": f"image.{generated.format}",
            "format": generated.format,
            "width": generated.width,
            "height": generated.height,
            "file_size_bytes": len(generated.image_bytes),
            "checksum": output_checksum,
        },
        "validation": validation.to_dict(),
        "notes": "",
    }

    # v0.97.0 -- "OpenAI Artwork Provider". `generated.metadata` is
    # empty for every provider before this release (and stays empty
    # for `DeterministicRenderProvider`) -- only recorded when a
    # provider actually returns audit provenance (see
    # `GeneratedImage`'s own docstring), so this never changes the
    # entity shape of a take generated by a provider that doesn't set
    # it. Kept as its own nested block rather than merged into
    # `generation` directly, so it can never collide with or overwrite
    # one of this Foundation's own fixed `generation.*` keys above.
    if generated.metadata:
        entity_data["generation"]["provider_metadata"] = generated.metadata

    # v1.1.0 -- "Artwork Style Bible Foundation". Only present when a
    # style was actually resolved (explicit or auto-resolved default)
    # -- a take generated before this release, or generated in a
    # Foundation with no Style Bible authored yet, has no `style_*`
    # keys at all, keeping its `generation:` block exactly the shape
    # it always was.
    if style is not None:
        entity_data["generation"]["style_bible_id"] = style.style_bible_id
        entity_data["generation"]["style_version"] = style.version

    # v1.2.0 -- "Character Appearance Bible". Same conditional-
    # recording rule as `style_*` above: only present when an
    # Appearance Bible was actually resolved (explicit or
    # auto-resolved default) -- a take generated before this release,
    # or generated for a Character with no Appearance Bible authored
    # yet, has no `appearance_*` keys at all, keeping its
    # `generation:` block exactly the shape it always was.
    if appearance is not None:
        entity_data["generation"]["appearance_id"] = appearance.appearance_id
        entity_data["generation"]["appearance_version"] = appearance.version

    # v2.7.0 -- "Character DNA Studio". Same conditional-recording
    # rule as `style_*`/`appearance_*` above: only present when a
    # CharacterDna record was actually resolved (auto-resolved
    # default, since no Studio call site passes an explicit
    # `dna_id` yet) -- a take generated before this release, or
    # generated for a Character with no DNA record authored yet,
    # has no `dna_*` keys at all, keeping its `generation:` block
    # exactly the shape it always was.
    if dna is not None:
        entity_data["generation"]["dna_id"] = dna.dna_id
        entity_data["generation"]["dna_version"] = dna.version

    # v1.3.0 -- "Composition Bible Foundation". Same conditional-
    # recording rule as `style_*`/`appearance_*` above: only present
    # when a Composition Bible was actually resolved (explicit or
    # auto-resolved default) -- a take generated before this release,
    # or generated in a Foundation with no applicable Composition
    # Bible, has no `composition_*` keys at all, keeping its
    # `generation:` block exactly the shape it always was.
    if composition is not None:
        entity_data["generation"]["composition_bible_id"] = composition.composition_bible_id
        entity_data["generation"]["composition_version"] = composition.version

    # v1.5.0 -- "Character Reference Set Foundation". Same
    # conditional-recording rule as `style_*`/`appearance_*`/
    # `composition_*` above: only present when an active reference set
    # was actually resolved (explicit or auto-resolved active) -- a
    # take generated before this release, or generated for a
    # Character with no active CharacterReferenceSet authored yet, has
    # no `reference_*` keys at all, keeping its `generation:` block
    # exactly the shape it always was. Every referenced asset's own id
    # and checksum is persisted here (not just the reference set's own
    # id) so this take's own generation is independently reproducible/
    # auditable even if the reference set itself is later edited.
    if reference_set is not None:
        entity_data["generation"]["reference_set_id"] = reference_set.reference_set_id
        entity_data["generation"]["reference_set_version"] = reference_set.version
        entity_data["generation"]["reference_assets"] = [
            {
                "role": reference.role,
                "artwork_take_id": reference.artwork_take_id,
                "checksum": reference.checksum,
            }
            for reference in reference_set.references
        ]

        # v1.6.4 -- "First Real Image". `generated.metadata` carries
        # `reference_images_supported` whenever the bridged provider
        # actually received reference assets (see
        # `_OpenAIArtworkLegacyBridge.generate()` / `OpenAIArtworkProvider.
        # generate()`'s own provenance block) -- `False` means a
        # Reference Set genuinely resolved for this take, but the
        # provider that generated it doesn't read `reference_assets` at
        # all, so this take's image was never actually guided by it.
        # Silently absent (no check, no diagnostic) for a provider that
        # doesn't report this key at all -- e.g. the placeholder, which
        # never claims reference support in the first place.
        if generated.metadata.get("reference_images_supported") is False:
            diagnostics.append(
                "generation.reference-images-unsupported: Reference Set "
                "was resolved but was not consumed because the selected "
                "provider does not support reference images."
            )

    # v1.6.0 -- "Scene Planning Foundation". Same conditional-
    # recording rule as `style_*`/`appearance_*`/`composition_*`/
    # `reference_*` above: only present when a caller explicitly
    # supplied `scene_plan_id` (there is no auto-discovery here -- see
    # `_resolve_optional_scene_plan()`'s own docstring) -- a take
    # generated without one, which is every take generated before
    # this release plus any call site that still doesn't pass one,
    # has no `scene_plan_*`/`book_id` keys at all, keeping its
    # `generation:` block exactly the shape it always was.
    if scene_plan is not None:
        entity_data["generation"]["scene_plan_id"] = scene_plan.scene_plan_id
        entity_data["generation"]["scene_plan_version"] = scene_plan.version
        entity_data["generation"]["book_id"] = scene_plan.book_id

    # v1.4.0 -- "Artwork Quality Gate Foundation". Runs automatically,
    # right here, right after generation succeeded and before this
    # take's own `entity.yaml` is ever written -- so the very first
    # on-disk copy of a new take already carries its `quality:` block,
    # never a separate follow-up write. Silently absent (no `quality:`
    # key at all, not an empty/error one) when no unambiguous default
    # `ArtworkQualityProfile` exists in this Foundation yet -- the same
    # backward-compatible convention `style`/`appearance`/`composition`
    # above already established. A failed quality evaluation is still
    # recorded normally: this never blocks the take from being written,
    # never deletes the generated image, and never raises -- only
    # `approve_take()` (see below) actually enforces it.
    quality_profile, quality_profile_error = _resolve_optional_quality_profile(canon)
    if quality_profile_error is not None:
        # v1.14.3 -- "Artwork Quality Evaluation Transparency". A
        # default Quality Profile exists but failed to resolve --
        # previously silent, now a visible `ERROR`-status `quality:`
        # block plus a specific diagnostic, never a `FAIL`.
        diagnostics.append(build_profile_invalid_diagnostic(quality_profile_error))
        entity_data["quality"] = build_error_report(
            take_id=take_id,
            quality_profile_id=default_artwork_quality_profile_id(canon) or "",
            quality_profile_version="",
            error_code="quality.profile-resolution-failed",
            error_message=quality_profile_error,
        ).to_dict()
    elif quality_profile is not None:
        # v1.14.3 -- the evaluator is pure/defensive by construction
        # (see `evaluator.evaluate()`'s own docstring) and should never
        # raise, but "should never" is not "cannot" -- an internal
        # crash here must produce a visible `ERROR`-status `quality:`
        # block, never a raw exception that aborts a generation whose
        # image already exists and is otherwise perfectly fine.
        try:
            quality_report = evaluate_quality(
                take_id=take_id,
                profile=quality_profile,
                generation=entity_data["generation"],
                image=entity_data["image"],
                validation=validation.to_dict(),
                take_kind="portrait",
                image_path=image_path,
                is_character_bootstrap=is_character_bootstrap,
            )
        except Exception as error:  # noqa: BLE001 -- deliberately broad, see above
            quality_report = build_error_report(
                take_id=take_id,
                quality_profile_id=quality_profile.quality_profile_id,
                quality_profile_version=quality_profile.version,
                error_code="quality.evaluator-exception",
                error_message=str(error),
            )
            diagnostics.append(build_evaluator_error_diagnostic(str(error)))

        entity_data["quality"] = quality_report.to_dict()

        # v1.6.4 -- "First Real Image", extended v1.14.3 -- "Artwork
        # Quality Evaluation Transparency". A fresh FAIL is recorded as
        # non-fatal diagnostics alongside the take's own `quality:`
        # block -- generation itself is never blocked or undone by a
        # failed evaluation (only `approve_take()` actually enforces
        # this gate, unchanged since v1.4.0). Since v1.14.3 this is one
        # specific `generation.quality-*` line per failed check family
        # plus the original summary line, not one generic line alone.
        if quality_report.status == "FAIL":
            diagnostics.extend(build_check_diagnostics(quality_report))

    # v1.16.0 -- "Character Identity Consistency for Production". Runs
    # automatically, right here, the same "right after generation
    # succeeded, before this take's own entity.yaml is ever written"
    # placement `quality:` above already established -- always its own
    # `identity_evaluation:` block, never merged into or overwriting
    # `quality:` ("One result must never overwrite or hide the
    # other," per the release's own spec). Silently absent (no
    # `identity_evaluation:` key at all) when no unambiguous default
    # `CharacterContinuityProfile` exists yet -- the same
    # backward-compatible convention `quality`/`style`/`appearance`/
    # `composition` above already established.
    if continuity_profile_error is not None:
        diagnostics.append(
            f"production.character-identity-profile-invalid: {continuity_profile_error}"
        )
        entity_data["identity_evaluation"] = ContinuityReport(
            take_id=take_id,
            continuity_profile_id=default_continuity_profile_id(canon) or "",
            continuity_profile_version="",
            evaluator_version=CONTINUITY_EVALUATOR_VERSION,
            evaluated_at=_utc_now_iso(),
            status="evaluation_error",
            characters=(),
            error={
                "code": "production.character-identity-profile-invalid",
                "message": continuity_profile_error,
            },
        ).to_dict()
    elif continuity_profile is not None:
        try:
            identity_reference = resolve_identity_reference(character.id, canon=canon)
            identity_result = evaluate_character_identity(
                character_id=character.id,
                character_name=character.get("name") or character.id,
                candidate_appearance_id=(
                    appearance.appearance_id if appearance is not None else None
                ),
                reference=identity_reference,
                profile=continuity_profile,
                canon=canon,
            )
        except Exception as error:  # noqa: BLE001 -- see evaluate_character_identity's own docstring for why this must never propagate
            identity_result = CharacterIdentityResult(
                character_id=character.id,
                character_name=character.get("name") or character.id,
                status="evaluation_error",
                candidate_appearance_id=(
                    appearance.appearance_id if appearance is not None else None
                ),
                reason=str(error),
            )

        identity_report = ContinuityReport(
            take_id=take_id,
            continuity_profile_id=continuity_profile.continuity_profile_id,
            continuity_profile_version=continuity_profile.version,
            evaluator_version=CONTINUITY_EVALUATOR_VERSION,
            evaluated_at=_utc_now_iso(),
            status=rollup_take_status((identity_result,)),
            characters=(identity_result,),
            error=None,
        )
        entity_data["identity_evaluation"] = identity_report.to_dict()

        for identity_diagnostic in build_take_diagnostics(identity_report):
            diagnostics.append(f"{identity_diagnostic['code']}: {identity_diagnostic['message']}")

    # v1.6.4 -- "First Real Image". A nested `generation.creative_brief`
    # block, additive alongside the flat `style_bible_id`/`appearance_id`/
    # `composition_bible_id`/`reference_set_id`/`scene_plan_id` keys
    # above (never a replacement for them -- every existing reader of
    # those flat keys keeps working unmodified). `None` for any Bible/
    # ScenePlan/Quality Profile that didn't resolve, the same "quiet if
    # absent" meaning every `_resolve_optional_*()` helper already
    # carries -- this block is simply a single, convenient summary of
    # exactly what governed this one take, for a Studio Result Card
    # that wants it in one place rather than five.
    entity_data["generation"]["creative_brief"] = {
        "character_id": character.id,
        "scene_plan_id": scene_plan.scene_plan_id if scene_plan is not None else None,
        "style_bible_id": style.style_bible_id if style is not None else None,
        "appearance_id": appearance.appearance_id if appearance is not None else None,
        "dna_id": dna.dna_id if dna is not None else None,
        "composition_bible_id": (
            composition.composition_bible_id if composition is not None else None
        ),
        "reference_set_id": (
            reference_set.reference_set_id if reference_set is not None else None
        ),
        "quality_profile_id": (
            quality_profile.quality_profile_id if quality_profile is not None else None
        ),
    }


    # v1.16.0 -- "Character Identity Consistency for Production". Only
    # present when this take was created by
    # `regenerate_with_identity_lock()` -- the regeneration-provenance
    # link back to the take it's retrying, per the spec's own
    # "regeneration provenance links new attempt -> failed take"
    # requirement. Absent for every ordinary generate/regenerate call,
    # keeping this take's own `generation:` block exactly the shape it
    # always was.
    if regenerated_from_take_id:
        entity_data["generation"]["regenerated_from_take_id"] = regenerated_from_take_id
    if diagnostics:
        entity_data["generation"]["diagnostics"] = list(diagnostics)

    with open_canon_write(knowledge_root) as canon_write:
        canon_write.write_text(take_dir / "entity.yaml",
            _render_take_entity_yaml(entity_data), encoding="utf-8"
        )

        relationship_id = canon_write.allocate(RELATIONSHIP_ID_PREFIX)
        relationship_dir = (
            knowledge_root
            / "relationships"
            / f"{relationship_id}-has_artwork_take-{slug}"
        )
        canon_write.write_text(relationship_dir / "entity.yaml",
            _render_relationship_yaml(
                relationship_id=relationship_id,
                artwork=artwork,
                take_id=take_id,
                take_name=take_name,
            ),
            encoding="utf-8",
        )

    return GenerateResult(
        take_id=take_id,
        take_directory=take_dir,
        image_path=image_path,
        validation=validation,
        width=generated.width,
        height=generated.height,
        diagnostics=tuple(diagnostics),
    )


def _read_png_dimensions(image_bytes: bytes) -> tuple[int, int]:
    """v1.28.0 -- "Artwork Take Studio", Upload Artwork. A generated
    take always already knows its own `width`/`height` (the provider
    built the pixels, see `DeterministicRenderProvider._encode_png()`)
    -- an *uploaded* file doesn't come with that, and this Foundation
    has no image-decoding dependency (Pillow or otherwise) to lean on.
    Hand-parsing the PNG IHDR chunk is enough: the signature (8 bytes)
    is always followed by the IHDR chunk's 4-byte length, 4-byte type
    (`IHDR`), then width and height as two big-endian uint32s -- a
    fixed 16-byte offset per the PNG spec, true for every valid PNG
    regardless of color type or compression. Raises
    `ArtworkPipelineError` (not a bare exception) for anything that
    isn't a well-formed PNG, so a corrupt or truncated upload fails
    with the same governed error type every other pipeline failure
    uses, not an unhandled `struct.error`."""

    if image_bytes[:8] != PNG_SIGNATURE:
        raise ArtworkPipelineError(
            "upload.invalid-png: file does not start with a valid PNG "
            "signature -- the image data is corrupt, truncated, or not "
            "a PNG at all"
        )

    if len(image_bytes) < 24:
        raise ArtworkPipelineError(
            "upload.invalid-png: file is too short to contain a valid "
            "IHDR chunk"
        )

    width, height = struct.unpack(">II", image_bytes[16:24])
    return width, height


def create_upload_take(
    *,
    knowledge_root: Path,
    artwork_id: str,
    filename: str,
    image_bytes: bytes,
    uploaded_by: str | None = None,
) -> GenerateResult:
    """v1.28.0 -- "Artwork Take Studio", Upload Artwork. The upload
    counterpart to `generate_take()` above -- same take-reservation,
    write, and readback-checksum discipline, same `GenerateResult`
    return shape, same governed Draft -> Review -> Approve -> Publish
    lifecycle once the take exists (`approve_take()`/`publish_take()`
    don't distinguish how a take was created) -- but sources its image
    bytes from a producer's own file instead of a generation provider,
    so there is no prompt to build and no Style/Appearance/Composition/
    Reference/ScenePlan/Quality/Identity resolution to run: none of
    that governance applies to an image nobody asked this Foundation
    to generate. `Artwork Take Studio`'s own architecture notes
    (`ARTWORK_TAKE_STUDIO.md`) document why quality/identity evaluation
    is deliberately skipped here rather than run against generation
    provenance that doesn't exist for an upload -- `approve_take()`
    already treats a take with no `quality:`/`identity_evaluation:`
    block as it always has (no Quality/Continuity Profile existed to
    evaluate it against), so this is not a new code path there, just a
    take that happens to arrive with those blocks absent from the
    start.

    PNG-only, matching `validate_image()`'s own `SUPPORTED_FORMATS`
    (this Foundation has no image-decoding dependency to derive real
    pixel dimensions from a JPEG/WEBP without one -- see
    `_read_png_dimensions()`'s own docstring); a non-PNG upload fails
    with a governed `upload.unsupported-format` error before anything
    is written to disk, the same "fail loudly, before persisting
    anything" discipline `generate_take()`'s own readback-checksum
    check uses for a different failure mode."""

    canon = _load_canon(knowledge_root)

    artwork = canon.entities.get(artwork_id)
    if artwork is None or artwork.type != "Artwork":
        raise ArtworkPipelineError(f"no Artwork found with id '{artwork_id}'")

    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension not in SUPPORTED_FORMATS:
        raise ArtworkPipelineError(
            f"upload.unsupported-format: '.{extension}' is not a "
            "supported take upload format (supported: "
            + ", ".join(f".{fmt}" for fmt in SUPPORTED_FORMATS)
            + ") -- PNG is the only format this Foundation can derive "
            "real pixel dimensions from without an image-decoding "
            "dependency it doesn't have"
        )

    width, height = _read_png_dimensions(image_bytes)
    validation = validate_image(
        format=extension,
        width=width,
        height=height,
        image_bytes=image_bytes,
    )

    existing_takes = _existing_takes_for_artwork(canon, artwork_id)
    attempt_number = len(existing_takes) + 1
    slug = _slugify(f"{artwork.get('slug') or artwork_id}-take-{attempt_number}")

    take_id, take_dir = _reserve_take_directory(knowledge_root, canon, slug)
    take_name = _take_name(artwork, take_id, attempt_number)

    image_path = take_dir / f"image.{extension}"
    output_checksum = hashlib.sha256(image_bytes).hexdigest()

    # v1.6.4's own "read the persisted file back, calculate its
    # checksum, and confirm it matches" discipline, unchanged from
    # `generate_take()` -- a take is only ever recorded once the
    # on-disk copy has been proven to match what was uploaded.
    try:
        image_path.write_bytes(image_bytes)
        readback_bytes = image_path.read_bytes()
    except OSError as error:
        raise ArtworkPipelineError(
            "upload.output-write-failed: failed to persist uploaded "
            f"image to '{image_path.name}' -- {error}"
        ) from error

    readback_checksum = hashlib.sha256(readback_bytes).hexdigest()
    if readback_checksum != output_checksum:
        raise ArtworkPipelineError(
            "upload.output-write-failed: persisted image checksum "
            f"({readback_checksum}) does not match the uploaded image "
            f"checksum ({output_checksum}) -- refusing to record an "
            "unverified take"
        )

    entity_data = {
        "id": take_id,
        "name": take_name,
        "type": "ArtworkTake",
        "status": "CANON",
        "version": "1.0.0",
        "slug": slug,
        "artwork": {"id": artwork_id},
        "approval_status": "draft",
        "published": False,
        "generation": {
            # v1.28.0 -- "Artwork Take Studio". No `provider_id`/
            # `prompt`/Bible fields at all -- this take was never
            # generated, so recording placeholder values for fields
            # that don't apply would be dishonest provenance, not
            # helpful. `source: "manual_upload"` is the one flag every
            # consumer (Studio's provenance panel, a future validator)
            # needs to tell an uploaded take apart from a generated
            # one at a glance.
            "source": "manual_upload",
            "uploaded_at": _utc_now_iso(),
            "uploaded_by": uploaded_by or "",
            "original_filename": filename,
            "attempt_number": attempt_number,
            "output_checksum": output_checksum,
        },
        "image": {
            "path": f"image.{extension}",
            "format": extension,
            "width": width,
            "height": height,
            "file_size_bytes": len(image_bytes),
            "checksum": output_checksum,
        },
        "validation": validation.to_dict(),
        "notes": "",
    }

    with open_canon_write(knowledge_root) as canon_write:
        canon_write.write_text(take_dir / "entity.yaml",
            _render_take_entity_yaml(entity_data), encoding="utf-8"
        )

        relationship_id = canon_write.allocate(RELATIONSHIP_ID_PREFIX)
        relationship_dir = (
            knowledge_root
            / "relationships"
            / f"{relationship_id}-has_artwork_take-{slug}"
        )
        canon_write.write_text(relationship_dir / "entity.yaml",
            _render_relationship_yaml(
                relationship_id=relationship_id,
                artwork=artwork,
                take_id=take_id,
                take_name=take_name,
            ),
            encoding="utf-8",
        )

    return GenerateResult(
        take_id=take_id,
        take_directory=take_dir,
        image_path=image_path,
        validation=validation,
        width=width,
        height=height,
        diagnostics=(),
    )


def _render_uses_artwork_take_relationship_yaml(
    *, relationship_id: str, scene_artwork: CanonEntity, take_id: str, take_name: str
) -> str:
    data = {
        "id": relationship_id,
        "type": "USES_ARTWORK_TAKE",
        "status": "CANON",
        "version": "1.0.0",
        "source": {
            "id": scene_artwork.id,
            "type": "SceneArtwork",
            "name": scene_artwork.get("name") or scene_artwork.id,
        },
        "target": {
            "id": take_id,
            "type": "ArtworkTake",
            "name": take_name,
        },
        "description": (
            f"A generated scene-illustration image take for "
            f"{scene_artwork.get('name') or scene_artwork.id}."
        ),
    }

    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def generate_scene_take(
    *,
    knowledge_root: Path,
    scene_artwork_id: str,
    provider: ArtworkProvider,
    generation_params: dict | None = None,
    style_bible_id: str | None = None,
    composition_bible_id: str | None = None,
    regenerated_from_take_id: str | None = None,
) -> GenerateResult:
    """Generate one new `ArtworkTake` for a `SceneArtwork` illustration
    requirement (v0.70.0 -- "Book Composition Pipeline") -- the scene-
    composition counterpart to `generate_take()` above. Mirrors it
    exactly except: the governed prompt comes from `build_scene_prompt()`
    (the Scene's own Canon fields, not a Character's), and the take's
    fulfillment relationship is recorded as `USES_ARTWORK_TAKE`
    (`SceneArtwork -> ArtworkTake`), matching the ontology registered
    for this release, rather than `HAS_ARTWORK_TAKE`
    (`Artwork -> ArtworkTake`).

    The take's own `artwork: {id: ...}` field is reused generically here
    as "the slot this take fulfills" -- already true of `generate_take()`'s
    own character-portrait takes -- so `approve_take()`/`publish_take()`/
    `list_takes()` work completely unchanged for scene takes: none of
    them assume that pointer resolves to an `Artwork`-typed entity, they
    only ever read/write by `take_id` or filter existing takes by that
    one generic pointer value."""

    generation_params = generation_params or {}
    canon = _load_canon(knowledge_root)

    scene_artwork = canon.entities.get(scene_artwork_id)
    if scene_artwork is None or scene_artwork.type != "SceneArtwork":
        raise ArtworkPipelineError(f"no SceneArtwork found with id '{scene_artwork_id}'")

    scene_id = (scene_artwork.get("scene") or {}).get("id")
    scene = canon.entities.get(scene_id) if scene_id else None

    if scene is None or scene.type != "Scene":
        raise ArtworkPipelineError(
            f"SceneArtwork '{scene_artwork_id}' has no resolvable Scene "
            f"(scene.id={scene_id!r}) to build a governed prompt from"
        )

    style = _resolve_optional_style(canon, style_bible_id)
    composition = _resolve_optional_composition(
        canon, "scene_illustration", composition_bible_id
    )

    # v1.16.0 -- "Character Identity Consistency for Production". Scene
    # illustration takes have historically recorded NO per-Character
    # Appearance provenance at all (`generation.character_id`/
    # `appearance_id` were always `None` -- Appearance Bible
    # governance is a per-Character concept, and a scene can involve
    # several Characters at once, the same reason `build_scene_prompt()`
    # never folds an `_appearance_clause()` in). This real, additive
    # extension resolves each participating Character's *current*
    # default Appearance (via the Scene's own `participants` list,
    # reusing `find_appearance_for_character()` -- no new resolution
    # logic) and records it separately as `generation.
    # participant_appearance_ids`, so scene-level identity evaluation
    # below has something real to compare against -- otherwise every
    # Scene Illustration would report `skipped` for every Character,
    # even though Reels/Books are built from these takes far more than
    # from single-Character portraits.
    scene_participant_ids = tuple(
        str(participant_id).strip()
        for participant_id in (scene.get("participants") or [])
        if str(participant_id or "").strip()
    )
    participant_appearance_ids = [
        {
            "character_id": participant_id,
            "appearance_id": find_appearance_for_character(participant_id, canon=canon),
        }
        for participant_id in scene_participant_ids
    ]

    # v1.17.0 -- "Visual Reference-Driven Scene Generation". Resolves
    # each participating Character's active `CharacterReferenceSet` --
    # auto-discovery only (`reference_set_id=None`), reusing
    # `_resolve_optional_reference_set()` unchanged, the exact same
    # resolver `generate_take()` already calls for a single Character.
    # A participant with no active reference set authored yet simply
    # contributes no entry (`build_scene_prompt()` already treats a
    # `None` resolution as "not resolved" and drops it from both the
    # prompt text and the flattened `references` tuple), so a Scene
    # whose Characters have no published artwork yet generates exactly
    # as it did before this release, byte for byte.
    character_references: list[tuple[CanonEntity, object]] = []
    for participant_id in scene_participant_ids:
        participant_character = canon.entities.get(participant_id)
        if participant_character is None:
            continue
        resolved_reference_set = _resolve_optional_reference_set(
            canon, participant_id, None
        )
        character_references.append((participant_character, resolved_reference_set))

    try:
        prompt = build_scene_prompt(
            scene=scene,
            scene_artwork=scene_artwork,
            style=style,
            composition=composition,
            character_references=tuple(character_references),
        )
    except ArtworkPromptError as error:
        raise ArtworkPipelineError(str(error)) from error

    existing_takes = _existing_takes_for_artwork(canon, scene_artwork_id)
    attempt_number = len(existing_takes) + 1

    slug = _slugify(f"{scene_artwork.get('slug') or scene_artwork_id}-take-{attempt_number}")

    resolved_generation_params = dict(generation_params)
    resolved_generation_params.setdefault("seed", attempt_number)

    generated = provider.generate(prompt, resolved_generation_params)
    validation = validate_image(
        format=generated.format,
        width=generated.width,
        height=generated.height,
        image_bytes=generated.image_bytes,
    )

    # v1.17.1 -- see generate_take()'s own comment on this block above;
    # identical race-safety reasoning applies to scene-illustration
    # takes (this is exactly the path the real "Failed to fetch" /
    # FileExistsError bug report against generate_scene_take() hit).
    take_id, take_dir = _reserve_take_directory(knowledge_root, canon, slug)
    take_number = take_id.rsplit("-", 1)[-1]
    take_name = (
        f"{scene.get('name') or scene.id} -- Scene Illustration Take "
        f"{take_number} (attempt {attempt_number})"
    )

    image_path = take_dir / f"image.{generated.format}"

    # v1.4.0 -- see generate_take()'s own comment on this block above;
    # identical reasoning applies to scene-illustration takes.
    prompt_checksum = hashlib.sha256(prompt.text.encode("utf-8")).hexdigest()
    output_checksum = hashlib.sha256(generated.image_bytes).hexdigest()

    # v1.6.4 -- see generate_take()'s own comment on this block above;
    # identical readback-verification reasoning applies to
    # scene-illustration takes.
    try:
        image_path.write_bytes(generated.image_bytes)
        readback_bytes = image_path.read_bytes()
    except OSError as error:
        raise ArtworkPipelineError(
            "generation.output-write-failed: failed to persist take "
            f"image to '{image_path.name}' -- {error}"
        ) from error

    readback_checksum = hashlib.sha256(readback_bytes).hexdigest()
    if readback_checksum != output_checksum:
        raise ArtworkPipelineError(
            "generation.output-write-failed: persisted image checksum "
            f"({readback_checksum}) does not match the generated image "
            f"checksum ({output_checksum}) -- refusing to record an "
            "unverified take"
        )

    diagnostics: list[str] = []

    entity_data = {
        "id": take_id,
        "name": take_name,
        "type": "ArtworkTake",
        "status": "CANON",
        "version": "1.0.0",
        "slug": slug,
        "artwork": {"id": scene_artwork_id},
        "approval_status": "draft",
        "published": False,
        "generation": {
            "provider_id": provider.provider_id,
            "provider_version": provider.provider_version,
            "requested_at": _utc_now_iso(),
            "attempt_number": attempt_number,
            "prompt": prompt.text,
            "prompt_version": prompt.version,
            "prompt_source_fields": list(prompt.source_fields),
            "generation_params": resolved_generation_params,
            "prompt_checksum": prompt_checksum,
            # v8.0.0 -- "Creative Story Studio". The Scene's own
            # `content_revision` counter (apps/studio/backend's
            # `scene_context_service.apply()` bumps it on every real
            # content write; absent means the Scene has never been
            # edited through that endpoint, i.e. still its originally-
            # authored revision 1) at the exact moment this take was
            # generated. `production.scene_pipeline.
            # resolve_scene_production()` compares this recorded value
            # against the Scene's *current* `content_revision` to
            # decide whether a published take is stale.
            "source_scene_revision": int(scene.get("content_revision") or 1),
        },
        "image": {
            "path": f"image.{generated.format}",
            "format": generated.format,
            "width": generated.width,
            "height": generated.height,
            "file_size_bytes": len(generated.image_bytes),
            "checksum": output_checksum,
        },
        "validation": validation.to_dict(),
        "notes": (
            f"Scene illustration for SceneArtwork '{scene_artwork_id}' "
            "(Book Composition Pipeline, v0.70.0)."
        ),
    }

    # v0.97.0 -- see generate_take()'s own comment on this block above;
    # identical reasoning applies to scene-illustration takes.
    if generated.metadata:
        entity_data["generation"]["provider_metadata"] = generated.metadata

    # v1.1.0 -- see generate_take()'s own comment on this block above;
    # identical reasoning applies to scene-illustration takes.
    if style is not None:
        entity_data["generation"]["style_bible_id"] = style.style_bible_id
        entity_data["generation"]["style_version"] = style.version

    # v1.3.0 -- see generate_take()'s own comment on this block above;
    # identical reasoning applies to scene-illustration takes.
    if composition is not None:
        entity_data["generation"]["composition_bible_id"] = composition.composition_bible_id
        entity_data["generation"]["composition_version"] = composition.version

    # v1.16.0 -- "Character Identity Consistency for Production". Only
    # recorded when this Scene actually names at least one participant
    # -- an empty list (rather than the key's absence) would be
    # indistinguishable from "not yet supported" for a reader; a truly
    # participant-less Scene simply carries no `participant_
    # appearance_ids` key at all, the same "quiet if absent" meaning
    # every `_resolve_optional_*()`-driven field above already
    # carries.
    if participant_appearance_ids:
        entity_data["generation"]["participant_appearance_ids"] = participant_appearance_ids

    # v1.17.0 -- "Visual Reference-Driven Scene Generation". Only
    # recorded when at least one participant's `CharacterReferenceSet`
    # actually resolved (`prompt.scene_reference_sets`, built by
    # `build_scene_prompt()` above) -- same "quiet if absent" meaning
    # `participant_appearance_ids` itself already carries. Each entry
    # is a small, named-fields-only audit record of which published
    # artwork backed that Character's visual anchor for this take; the
    # resolved reference *image* assets themselves are never recorded
    # here -- they live only in `prompt.references`, consumed directly
    # by the provider bridge, never duplicated onto the take.
    if prompt.scene_reference_sets:
        entity_data["generation"]["character_references"] = [
            {
                "character_id": entry.character_id,
                "character_name": entry.character_name,
                "reference_set_id": entry.reference_set_id,
                "reference_version": entry.version,
                "asset_count": entry.asset_count,
            }
            for entry in prompt.scene_reference_sets
        ]

    # v1.16.0 -- see generate_take()'s own comment on this block above;
    # identical reasoning applies to scene-illustration takes.
    continuity_profile, continuity_profile_error = _resolve_optional_continuity_profile(canon)

    # v1.4.0 -- see generate_take()'s own comment on this block above;
    # identical reasoning applies to scene-illustration takes, except
    # `take_kind="scene_illustration"` -- so an Appearance Bible
    # requirement on the resolved Quality Profile (if any) is never
    # checked here, the same portrait-only scope
    # `_resolve_optional_appearance()` itself already has.
    quality_profile, quality_profile_error = _resolve_optional_quality_profile(canon)
    if quality_profile_error is not None:
        # v1.14.3 -- "Artwork Quality Evaluation Transparency". A
        # default Quality Profile exists but failed to resolve --
        # previously silent, now a visible `ERROR`-status `quality:`
        # block plus a specific diagnostic, never a `FAIL`.
        diagnostics.append(build_profile_invalid_diagnostic(quality_profile_error))
        entity_data["quality"] = build_error_report(
            take_id=take_id,
            quality_profile_id=default_artwork_quality_profile_id(canon) or "",
            quality_profile_version="",
            error_code="quality.profile-resolution-failed",
            error_message=quality_profile_error,
        ).to_dict()
    elif quality_profile is not None:
        # v1.14.3 -- see generate_take()'s own comment on this block
        # above; identical reasoning applies to scene-illustration
        # takes.
        try:
            quality_report = evaluate_quality(
                take_id=take_id,
                profile=quality_profile,
                generation=entity_data["generation"],
                image=entity_data["image"],
                validation=validation.to_dict(),
                take_kind="scene_illustration",
                image_path=image_path,
            )
        except Exception as error:  # noqa: BLE001 -- deliberately broad, see above
            quality_report = build_error_report(
                take_id=take_id,
                quality_profile_id=quality_profile.quality_profile_id,
                quality_profile_version=quality_profile.version,
                error_code="quality.evaluator-exception",
                error_message=str(error),
            )
            diagnostics.append(build_evaluator_error_diagnostic(str(error)))

        entity_data["quality"] = quality_report.to_dict()

        # v1.6.4 -- see generate_take()'s own comment on this block
        # above; identical reasoning applies to scene-illustration
        # takes.
        if quality_report.status == "FAIL":
            diagnostics.extend(build_check_diagnostics(quality_report))

    # v1.16.0 -- "Character Identity Consistency for Production".
    # Mirrors generate_take()'s own single-Character identity
    # evaluation block above, except it runs once per participating
    # Character (`participant_appearance_ids`, resolved above) and
    # rolls every result up into one take-level `ContinuityReport` --
    # "a single scene may include multiple characters. Each character
    # receives its own result," per the spec's own wording. Silently
    # absent when either no unambiguous default `CharacterContinuityProfile`
    # exists, or this Scene names zero participants at all (the
    # take-level rollup of zero results is `skipped`, "not applicable"
    # rather than a fabricated pass -- see `rollup_take_status()`'s
    # own docstring).
    if continuity_profile_error is not None:
        diagnostics.append(
            f"production.character-identity-profile-invalid: {continuity_profile_error}"
        )
        entity_data["identity_evaluation"] = ContinuityReport(
            take_id=take_id,
            continuity_profile_id=default_continuity_profile_id(canon) or "",
            continuity_profile_version="",
            evaluator_version=CONTINUITY_EVALUATOR_VERSION,
            evaluated_at=_utc_now_iso(),
            status="evaluation_error",
            characters=(),
            error={
                "code": "production.character-identity-profile-invalid",
                "message": continuity_profile_error,
            },
        ).to_dict()
    elif continuity_profile is not None:
        scene_identity_results: list[CharacterIdentityResult] = []
        for participant in participant_appearance_ids:
            participant_character_id = participant["character_id"]
            participant_character = canon.entities.get(participant_character_id)
            participant_character_name = (
                participant_character.get("name")
                if participant_character is not None
                else participant_character_id
            ) or participant_character_id
            try:
                participant_reference = resolve_identity_reference(
                    participant_character_id, canon=canon
                )
                scene_identity_results.append(
                    evaluate_character_identity(
                        character_id=participant_character_id,
                        character_name=participant_character_name,
                        candidate_appearance_id=participant["appearance_id"],
                        reference=participant_reference,
                        profile=continuity_profile,
                        canon=canon,
                    )
                )
            except Exception as error:  # noqa: BLE001 -- see evaluate_character_identity's own docstring for why this must never propagate
                scene_identity_results.append(
                    CharacterIdentityResult(
                        character_id=participant_character_id,
                        character_name=participant_character_name,
                        status="evaluation_error",
                        candidate_appearance_id=participant["appearance_id"],
                        reason=str(error),
                    )
                )

        scene_identity_report = ContinuityReport(
            take_id=take_id,
            continuity_profile_id=continuity_profile.continuity_profile_id,
            continuity_profile_version=continuity_profile.version,
            evaluator_version=CONTINUITY_EVALUATOR_VERSION,
            evaluated_at=_utc_now_iso(),
            status=rollup_take_status(tuple(scene_identity_results)),
            characters=tuple(scene_identity_results),
            error=None,
        )
        entity_data["identity_evaluation"] = scene_identity_report.to_dict()

        for identity_diagnostic in build_take_diagnostics(scene_identity_report):
            diagnostics.append(f"{identity_diagnostic['code']}: {identity_diagnostic['message']}")

    # v1.6.4 -- see generate_take()'s own comment on this block above;
    # a scene-illustration take has no single Character (`character_id`
    # is always `None` here) and never accepts a `reference_set_id`/
    # `scene_plan_id` of its own (this function has no such parameters),
    # so both are always `None` too -- still recorded, for the same
    # "one summary in one place" reason.
    entity_data["generation"]["creative_brief"] = {
        "character_id": None,
        "scene_plan_id": None,
        "style_bible_id": style.style_bible_id if style is not None else None,
        "appearance_id": None,
        "composition_bible_id": (
            composition.composition_bible_id if composition is not None else None
        ),
        "reference_set_id": None,
        # v1.17.0 -- "Visual Reference-Driven Scene Generation". The
        # single-Character `reference_set_id` field above stays `None`
        # for scene mode (same reasoning as `character_id`/
        # `appearance_id` -- there is no one Character); this list is
        # the scene-mode equivalent, one entry per participant whose
        # `CharacterReferenceSet` actually resolved, so a reader of the
        # creative brief can see at a glance exactly which published
        # artwork this take was visually anchored to.
        "character_reference_set_ids": [
            {
                "character_id": entry.character_id,
                "reference_set_id": entry.reference_set_id,
            }
            for entry in prompt.scene_reference_sets
        ],
        "quality_profile_id": (
            quality_profile.quality_profile_id if quality_profile is not None else None
        ),
    }


    # v1.16.0 -- "Character Identity Consistency for Production". Only
    # present when this take was created by
    # `regenerate_with_identity_lock()` -- the regeneration-provenance
    # link back to the take it's retrying, per the spec's own
    # "regeneration provenance links new attempt -> failed take"
    # requirement. Absent for every ordinary generate/regenerate call,
    # keeping this take's own `generation:` block exactly the shape it
    # always was.
    if regenerated_from_take_id:
        entity_data["generation"]["regenerated_from_take_id"] = regenerated_from_take_id
    if diagnostics:
        entity_data["generation"]["diagnostics"] = list(diagnostics)

    with open_canon_write(knowledge_root) as canon_write:
        canon_write.write_text(take_dir / "entity.yaml",
            _render_take_entity_yaml(entity_data), encoding="utf-8"
        )

        relationship_id = canon_write.allocate(RELATIONSHIP_ID_PREFIX)
        relationship_dir = (
            knowledge_root
            / "relationships"
            / f"{relationship_id}-uses_artwork_take-{slug}"
        )
        canon_write.write_text(relationship_dir / "entity.yaml",
            _render_uses_artwork_take_relationship_yaml(
                relationship_id=relationship_id,
                scene_artwork=scene_artwork,
                take_id=take_id,
                take_name=take_name,
            ),
            encoding="utf-8",
        )

    return GenerateResult(
        take_id=take_id,
        take_directory=take_dir,
        image_path=image_path,
        validation=validation,
        width=generated.width,
        height=generated.height,
        diagnostics=tuple(diagnostics),
    )


def regenerate_with_identity_lock(
    *,
    knowledge_root: Path,
    failed_take_id: str,
    provider: ArtworkProvider,
    generation_params: dict | None = None,
) -> GenerateResult:
    """v1.16.0 -- "Character Identity Consistency for Production"'s own
    "Regenerate with Identity Lock" action -- a specific, named
    operation distinct from `generate_take()`/`generate_scene_take()`'s
    own generic "call again to retry" convention (what `forge artwork
    regenerate` already does), reserved for the case a producer has
    just seen a `FAILED`/`NEEDS_REVIEW` Character Identity Continuity
    result and wants a new attempt that's actively steered back toward
    the Character's own governing identity, not merely a fresh roll of
    the same dice.

    Reuses the same scene/creative brief the failed take itself
    recorded (`generation.creative_brief`, or `scene`/`composition`
    for a scene-illustration take, resolved via
    `numeria_forge.quality.take_kind_for()` -- the same take-kind
    classifier the Quality package already established, reused rather
    than re-derived) -- never a different Artwork/SceneArtwork slot,
    never a different Style/Composition Bible. "Strengthens" the
    identity-lock instructions not through different prompt wording,
    but by forcing the *current, governing* identity reference (via
    `continuity.reference.resolve_identity_reference()`) rather than
    whatever Appearance the failed take happened to be generated from
    -- for a portrait take, this becomes an explicit `appearance_id`
    override passed straight through to `generate_take()`, so the new
    attempt is generated from, and its own prompt's own "CHARACTER
    IDENTITY -- LOCKED" clause describes, the Character's own
    currently-governing Appearance Bible, even if the failed take
    drifted from it.

    "Preserve the failed take in history" is automatic: neither
    `generate_take()` nor `generate_scene_take()` ever overwrites or
    deletes a prior take -- this call simply creates one more.
    "Link the new attempt to the failed take as regeneration
    provenance" is the `regenerated_from_take_id` parameter both
    functions now accept, threaded straight through here."""

    canon = _load_canon(knowledge_root)
    failed_take = canon.entities.get(failed_take_id)

    if failed_take is None or failed_take.type != "ArtworkTake":
        raise ArtworkPipelineError(f"no ArtworkTake found with id '{failed_take_id}'")

    slot_id = (failed_take.get("artwork") or {}).get("id")
    if not slot_id:
        raise ArtworkPipelineError(
            f"ArtworkTake '{failed_take_id}' has no resolvable Artwork/"
            "SceneArtwork slot to regenerate against"
        )

    take_kind = take_kind_for(canon, failed_take)
    generation = failed_take.get("generation") or {}

    if take_kind == "portrait":
        creative_brief = generation.get("creative_brief") or {}
        character_id = creative_brief.get("character_id")

        governing_appearance_id = None
        if character_id:
            governing_reference = resolve_identity_reference(str(character_id), canon=canon)
            if governing_reference is not None:
                governing_appearance_id = governing_reference.appearance_id

        return generate_take(
            knowledge_root=knowledge_root,
            artwork_id=slot_id,
            provider=provider,
            generation_params=generation_params,
            style_bible_id=creative_brief.get("style_bible_id"),
            appearance_id=governing_appearance_id or creative_brief.get("appearance_id"),
            composition_bible_id=creative_brief.get("composition_bible_id"),
            reference_set_id=creative_brief.get("reference_set_id"),
            scene_plan_id=creative_brief.get("scene_plan_id"),
            regenerated_from_take_id=failed_take_id,
        )

    return generate_scene_take(
        knowledge_root=knowledge_root,
        scene_artwork_id=slot_id,
        provider=provider,
        generation_params=generation_params,
        style_bible_id=generation.get("style_bible_id"),
        composition_bible_id=generation.get("composition_bible_id"),
        regenerated_from_take_id=failed_take_id,
    )


def _rewrite_take(knowledge_root: Path, take_id: str, mutate) -> CanonEntity:
    canon = _load_canon(knowledge_root)
    take = _read_take(canon, take_id)

    data = dict(take.data)
    mutate(data)

    take_path = take.source_path
    update_record_file(take_path, _render_take_entity_yaml(data), canon_id=take_id, knowledge_root=knowledge_root)

    # Return the freshly-written state, not the pre-mutation entity
    # loaded at the top of this function -- mirrors
    # `voice.pipeline._rewrite_take`'s own fix for the exact stale-read
    # bug that pattern once had (see VOICE_GENERATION_PIPELINE.md):
    # every caller needs the take's real on-disk state, not what was
    # true before this mutation.
    refreshed_canon = _load_canon(knowledge_root)
    return _read_take(refreshed_canon, take_id)


def _rewrite_entity(knowledge_root: Path, entity_id: str, mutate) -> CanonEntity:
    """The same read -> mutate -> write -> reload -> return-fresh
    shape `_rewrite_take()` above already established, generalized to
    any Canon entity, not only an `ArtworkTake` -- `_render_take_entity_yaml()`
    was already just a plain `yaml.safe_dump()` with no take-specific
    behavior, so no new renderer was needed. Introduced for v1.6.8 --
    "Character Diversity Attributes": `publish_take()` uses this to
    write a `CharacterAppearance`'s `identity_lock` block, the first
    time this pipeline module has ever needed to rewrite an entity
    that isn't an `ArtworkTake`."""

    canon = _load_canon(knowledge_root)
    entity = canon.entities.get(entity_id)
    if entity is None:
        raise ArtworkPipelineError(f"no entity found with id '{entity_id}'")

    data = dict(entity.data)
    mutate(data)

    update_record_file(
        entity.source_path, _render_take_entity_yaml(data), canon_id=entity_id, knowledge_root=knowledge_root
    )

    refreshed_canon = _load_canon(knowledge_root)
    refreshed = refreshed_canon.entities.get(entity_id)
    if refreshed is None:
        raise ArtworkPipelineError(
            f"entity '{entity_id}' vanished after being rewritten"
        )
    return refreshed


def approve_take(*, knowledge_root: Path, take_id: str) -> CanonEntity:
    """Approve a take -- hard-gated on its own validation having
    passed, so a take that failed dimension/format/integrity
    validation can never be approved regardless of how review goes.

    v1.4.0 -- "Artwork Quality Gate Foundation" adds a second, equally
    hard gate: a take that carries a `quality:` block (i.e. a Quality
    Profile existed to evaluate it against at generation time, or it
    was re-evaluated since) can never be approved while that report's
    own `status` is `FAIL` -- a blocking production-contract
    violation. A `WARNING`-status report does NOT block approval (see
    `QualityCheck.blocking`'s own docstring -- only advisory checks
    ever produce a bare WARNING), and a take with no `quality:` block
    at all (no Quality Profile existed when it was generated) is
    treated exactly as it was before this release -- this gate never
    retroactively blocks approval for takes this Foundation has no
    quality opinion about."""

    canon = _load_canon(knowledge_root)
    take = _read_take(canon, take_id)

    validation_block = take.get("validation") or {}
    if not validation_block.get("passed"):
        raise ArtworkPipelineError(
            f"take '{take_id}' failed validation and cannot be approved: "
            f"{', '.join(validation_block.get('reasons', [])) or 'no validation recorded'}"
        )

    quality_block = take.get("quality") or {}
    if quality_block.get("status") == "FAIL":
        failed_codes = [
            check.get("code")
            for check in quality_block.get("checks", [])
            if not check.get("passed") and check.get("blocking")
        ]
        raise ArtworkPipelineError(
            f"take '{take_id}' failed its quality gate and cannot be approved: "
            f"{', '.join(failed_codes) or 'no failing checks recorded'}"
        )

    def mutate(data: dict) -> None:
        data["approval_status"] = "approved"

    return _rewrite_take(knowledge_root, take_id, mutate)


def reject_take(*, knowledge_root: Path, take_id: str, reason: str = "") -> CanonEntity:
    def mutate(data: dict) -> None:
        data["approval_status"] = "rejected"
        data["published"] = False
        if reason:
            data["notes"] = reason

    return _rewrite_take(knowledge_root, take_id, mutate)


@dataclass(frozen=True, slots=True)
class PublishResult:
    """v1.9.1 -- "Published Scene Artwork Propagation Fix". Everything
    a caller (CLI, Studio backend) needs to know about what publishing
    a take actually touched, without re-deriving it: the take itself,
    plus which real Canon entity (and what kind of slot) it fulfills.
    `parent_kind` is `"scene"` for a `SceneArtwork` slot, `"character"`
    for an `Artwork` slot, or `None` if the take's own `artwork`
    pointer doesn't resolve to a real entity at all (an orphaned take
    -- `publish_take()` itself doesn't hard-gate on this, since a
    dangling parent pointer has never blocked publish; only whether
    the parent write for a `SceneArtwork` slot happens depends on
    successfully resolving it)."""

    take: CanonEntity
    parent_kind: str | None
    parent_id: str | None


def publish_take(*, knowledge_root: Path, take_id: str) -> CanonEntity:
    """Publish a take as its Artwork slot's live image -- hard-gated
    on `approval_status == approved` first, and unpublishes every
    other take of the same Artwork slot so at most one take is ever
    published at a time (take-level exclusivity, the same
    one-qualifying-record convention `voice.pipeline.publish_take()`
    already established for VoiceTake). Distinct from -- and
    unaffected by -- Artwork's own `portrait_slot` exclusivity
    (`ArtworkAuthoringService._unset_sibling_portrait_slots`), which
    operates one level up, across Artwork records for the same
    Character, not across takes of the same Artwork.

    Thin wrapper around `publish_take_with_result()` for every
    existing caller (CLI, tests) that only ever wanted the take back.
    """

    return publish_take_with_result(
        knowledge_root=knowledge_root, take_id=take_id
    ).take


def publish_take_with_result(
    *, knowledge_root: Path, take_id: str
) -> "PublishResult":
    """v1.9.1 -- "Published Scene Artwork Propagation Fix". Does
    everything `publish_take()` always did, plus the one thing it
    never did: when the take fulfills a `SceneArtwork` slot (as
    opposed to a Character `Artwork` slot -- dispatched by the real
    parent entity's own `type`, never assumed), atomically writes that
    `SceneArtwork`'s own `published_take: {id: ...}` pointer field
    alongside the take's `published: true` flip, in the same publish
    call -- "persist the parent and take in one governed workflow."

    Before this release, `publish_take()` only ever toggled the take's
    own `published` boolean (and unpublished its siblings) -- Book
    compilation itself was never actually broken by this (`resolve_
    book()` has always walked the `USES_ARTWORK_TAKE` relationship
    graph and already preferred whichever take carries `published:
    true`), but `SceneArtwork.published_take` is a real, pre-existing
    field two other consumers already trust as authoritative --
    `BookMediaValidator` (`domain.canon.validation.book_composition`)
    and Book Studio's own frontend page-dependency view
    (`BookStudio/bookProfile.ts`) -- and neither of those walks the
    graph, so both kept showing whatever take was published_take at
    content-authoring time, forever, no matter how many times a
    producer published a new take afterwards. This is what actually
    produced the user-visible "Book continues showing the old take"
    symptom even though the compiled artifact itself was already
    correct."""

    canon = _load_canon(knowledge_root)
    take = _read_take(canon, take_id)

    if take.get("approval_status") != "approved":
        raise ArtworkPipelineError(
            f"take '{take_id}' must be approved before it can be published "
            f"(current status: {take.get('approval_status')!r})"
        )

    artwork_pointer = take.get("artwork") or {}
    artwork_id = artwork_pointer.get("id")

    parent_entity = canon.entities.get(artwork_id) if artwork_id else None
    parent_kind: str | None
    if parent_entity is None:
        parent_kind = None
    elif parent_entity.type == "SceneArtwork":
        parent_kind = "scene"
    elif parent_entity.type == "Artwork":
        parent_kind = "character"
    else:
        # Neither registered slot kind -- treat like "no resolvable
        # parent" rather than guessing; nothing else in this function
        # branches on it besides the SceneArtwork write below.
        parent_kind = None

    for sibling in _existing_takes_for_artwork(canon, artwork_id):
        if sibling.id != take_id and sibling.get("published"):

            def unpublish(data: dict) -> None:
                data["published"] = False

            _rewrite_take(knowledge_root, sibling.id, unpublish)

    # v1.6.8 -- "Character Diversity Attributes". The Character
    # Identity Lock Rule: the moment a take generated from a given
    # `CharacterAppearance` first goes live is the moment that
    # Appearance's identity-defining fields (hair, eyes, face shape,
    # skin tone, height, diversity_attributes.hair_texture,
    # diversity_attributes.body_type -- see
    # `numeria_forge.appearance.identity_lock`) get locked. A later
    # publish of a *different* take built from the *same, already-
    # locked* Appearance re-checks the checksum first and refuses to
    # publish if the Appearance's identity-defining fields no longer
    # match what was locked -- "routine regeneration must reproduce
    # the published identity exactly." Silently skipped when this take
    # carries no `generation.appearance_id` at all (a Scene take, or a
    # portrait take generated before v1.2.0's Appearance Bible
    # existed) -- this rule has nothing to lock without a Character
    # Appearance to lock.
    appearance_id = (take.get("generation") or {}).get("appearance_id")
    if appearance_id:
        appearance = canon.entities.get(appearance_id)
        if appearance is not None and appearance.type == "CharacterAppearance":
            current_checksum = compute_identity_checksum(appearance.data)
            lock = appearance.get("identity_lock") or {}

            if lock.get("locked"):
                if lock.get("checksum") != current_checksum:
                    raise ArtworkPipelineError(
                        f"cannot publish take '{take_id}': its Appearance "
                        f"Bible '{appearance_id}' has changed one or more "
                        "identity-defining fields (hair, eyes, face shape, "
                        "skin tone, height, hair texture, body type) since "
                        f"its identity was locked by take "
                        f"'{lock.get('locked_by_take_id') or 'unknown'}'. "
                        "The Character Identity Lock Rule requires creating "
                        "a new Character or a formal Canon revision for an "
                        "identity-defining change -- routine regeneration "
                        "must reproduce the published identity exactly."
                    )
            else:

                def lock_identity(data: dict, *, _checksum: str = current_checksum) -> None:
                    data["identity_lock"] = {
                        "locked": True,
                        "checksum": _checksum,
                        "locked_at": datetime.now(timezone.utc).isoformat(),
                        "locked_by_take_id": take_id,
                    }

                _rewrite_entity(knowledge_root, appearance_id, lock_identity)

    def mutate(data: dict) -> None:
        data["published"] = True

    published_take = _rewrite_take(knowledge_root, take_id, mutate)

    # v1.9.1 -- "Published Scene Artwork Propagation Fix". The parent
    # write: a `SceneArtwork` slot's own `published_take: {id: ...}`
    # pointer must always name whichever take this call just
    # published -- written here, atomically with (immediately after)
    # the take's own flip above, so a producer publishing a new take
    # can never observe a state where the take says `published: true`
    # but its parent's own `published_take` still names the old one.
    # Never done for a `character` (`Artwork`) parent -- that slot's
    # own live image has always been "whichever take under it has
    # `published: true`" with nothing else deriving from a parent-side
    # pointer, so introducing one there would be a schema change
    # nothing reads, not a bug fix.
    if parent_kind == "scene" and artwork_id:
        def set_published_take(data: dict, *, _take_id: str = take_id) -> None:
            data["published_take"] = {"id": _take_id}

        _rewrite_entity(knowledge_root, artwork_id, set_published_take)

    return PublishResult(
        take=published_take, parent_kind=parent_kind, parent_id=artwork_id
    )


def list_takes(*, knowledge_root: Path, artwork_id: str) -> tuple[CanonEntity, ...]:
    """v1.6.6 -- "Scene Illustration Generation". Accepts either an
    `Artwork` slot id (a Character's own portrait/turnaround/etc.) or
    a `SceneArtwork` slot id (a Book's own scene-illustration
    requirement, v0.70.0) -- both are "a slot an `ArtworkTake` can
    fulfill" in every way this function (and everything built on top
    of it: `approve_take()`/`reject_take()`/`publish_take()`/Studio's
    own `_artwork_preview()`/`get_artwork_detail()`) actually cares
    about, since every one of them already operates generically by
    the take's own `artwork: {id: ...}` pointer field, never by
    inspecting the pointed-at entity's type. Narrowed to these two
    known slot types (rather than accepting anything) so a typo'd or
    unrelated id still fails loudly here instead of silently returning
    an empty take list."""

    canon = _load_canon(knowledge_root)

    artwork = canon.entities.get(artwork_id)
    if artwork is None or artwork.type not in ("Artwork", "SceneArtwork"):
        raise ArtworkPipelineError(
            f"no Artwork or SceneArtwork found with id '{artwork_id}'"
        )

    return _existing_takes_for_artwork(canon, artwork_id)
