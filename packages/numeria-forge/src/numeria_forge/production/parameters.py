"""`numeria_forge.production.parameters` -- Parameterized Production
Actions (v0.92.0).

v0.85-91.0 built a complete Production system on top of one closed,
unparameterized action vocabulary: `planner.ACTION_CATALOG`'s eight
stage-level ids (`resolve_story`, `review_animation`, `export_reel`,
...), each of which either names a single parameter-light pipeline
call or is a navigational hint pointing a human at manual work in the
right Studio. Real per-entity operations -- "generate a take for
*this* Artwork," "generate a take for *this* VoiceLine" -- don't fit
that shape at all: there is no single "the" Artwork or "the" VoiceLine
for a Production, only however many exist for its cast and its
Book's narration. This module introduces a second, narrower action
class for exactly that: `ParameterizedActionDefinition`, an action
type that names a target entity and validates it before a job is ever
queued.

## Why this is a second registry, not an extension of `ACTION_CATALOG`

The spec this release implements is explicit: "No planner changes. No
new workflow. Only parameterized execution." `planner.ACTION_CATALOG`,
`planner.build_plan()`, and everything `plan_production()` returns are
untouched by this release -- confirmed by grep, not just by intent.
That constraint has a direct structural consequence: `jobs.create_job()`
has always gated a would-be job on membership in the *fresh plan's*
`available_actions` (see `jobs.py`'s own "why only available_actions"
note) -- and a parameterized action type like `artwork.generate` can
never appear there, because the planner was never taught about it and
this release doesn't teach it. So parameterized actions are
admitted through a genuinely different gate: not "is this action_id
in the Production's current plan," but "does this exact target entity
exist, belong to this Production, and remain eligible for this
action, checked fresh against Canon." `validate_parameters()` below is
that gate -- entity-level, not stage-level, and it runs instead of
(never in addition to) the classic `available_actions` check for a
parameterized `action_id`. `jobs.create_job()` and
`worker.revalidate_and_run()` both branch on `is_parameterized_action_type()`
to pick the right gate.

## What "belongs to this Production" means, concretely

Neither `Artwork` nor `VoiceLine` carries a direct pointer to a
Production, a Book, or even a Scene -- `Artwork` only points at a
`Character` (see `knowledge/artwork/*/entity.yaml`); `VoiceLine`
points at a `Character` and, for narration lines, a `Narration`
(`knowledge/voice/*/entity.yaml`). This module reuses the identical
governed pipeline `resolver._resolve_story_and_artwork()`/
`_resolve_voice()` already call -- `books.resolver.resolve_book()` --
to answer "which Characters and Narrations does this Production's Book
actually reference," rather than re-deriving that traversal a second
time:

    resolve_book(book_id, query).pages
        -> page.scene.get("participants")   # Character ids in-cast
        -> page.narration.id                # Narration ids in-book

An `Artwork` is eligible for `artwork.generate` iff its `character.id`
is one of those cast Character ids. A `VoiceLine` is eligible for
`voice.generate` iff its own `narration.id` is one of those Narration
ids, *or* (for a non-narration "signature line") its `character.id`
is one of those cast Character ids. Both checks are pure reads over
`KnowledgeQuery` plus one `resolve_book()` call -- no new Canon
schema, no new relationship type.

## What "belongs to Workspace" collapses into

The spec's own parameter-validation checklist lists "belongs to
Production" and "belongs to Workspace" as two separate checks. This
Foundation's Workspace/Project model (v0.78-83.0) scopes *Workspace*
and *Project* entities and the `PROJECT_REFERENCES` edges between
them -- it was never extended to a per-entity ownership tag on every
other Canon entity type (`Artwork`, `VoiceLine`, ...), and every
entity in this repository's Canon today lives under the same single
default Workspace/Project. Given that, a real "does this Artwork's
Workspace match this Production's Workspace" check has no data to
check against beyond what "belongs to Production" already covers --
implementing it as a second, always-true check would be theater, not
governance. This module folds "belongs to Workspace" into "belongs to
Production" and says so here rather than pretending to check
something the schema can't yet express; a genuinely multi-tenant
Foundation (multiple Workspaces each with their own Books/Characters)
would need Workspace scoping added to `Artwork`/`VoiceLine`
themselves before this check could mean anything real.

## Validated parameters are stored, not re-derived

`validate_parameters()` returns a plain `dict[str, str]` -- the exact
parameter values the caller supplied, unchanged, once every check has
passed. `jobs.create_job()` stores this dict verbatim on the
`ProductionJob` it creates; nothing here resolves "the current best
Artwork" or infers a target on the caller's behalf -- the producer (or
a future advisory AI, per the spec's own v0.93.0 framing) always
supplies the exact target id, and this module only ever says yes or
no to it.
"""

from __future__ import annotations

from dataclasses import dataclass

from numeria_forge.books.resolver import resolve_book
from numeria_forge.knowledge.query import KnowledgeQuery
from numeria_forge.production.errors import ErrorCode, ProductionJobError
from numeria_forge.production.resolver import ProductionResolutionError


def _pointer_id(value: object) -> str | None:
    """Identical in shape to `resolver._pointer_id()`/
    `handlers._pointer_id()` -- reimplemented here rather than
    importing a private name across modules, the same call each of
    those two already made for the same reason."""

    if isinstance(value, dict):
        pointer_id = value.get("id")
        return str(pointer_id) if pointer_id else None
    return None


@dataclass(frozen=True, slots=True)
class ProductionActionParameter:
    """One named, typed parameter a `ParameterizedActionDefinition`
    declares. `entity_type` is a Canon entity type name (`"Artwork"`,
    `"VoiceLine"`) -- the parameter's value must resolve to a real
    entity of exactly that type."""

    name: str
    required: bool
    entity_type: str


@dataclass(frozen=True, slots=True)
class ParameterizedActionDefinition:
    action_type: str
    label: str
    parameters: tuple[ProductionActionParameter, ...]


_PARAMETERIZED_ACTIONS: dict[str, ParameterizedActionDefinition] = {}


def register_parameterized_action(definition: ParameterizedActionDefinition) -> None:
    """Registers `definition`, overwriting any prior registration for
    the same `action_type` -- used at module import time below, and
    available to a future release/extension that wants to register
    more parameterized actions (`animation.generate`, `publish.take`,
    ... -- the spec's own longer list) without editing this file."""

    _PARAMETERIZED_ACTIONS[definition.action_type] = definition


def get_parameterized_action(action_type: str) -> ParameterizedActionDefinition | None:
    return _PARAMETERIZED_ACTIONS.get(action_type)


def is_parameterized_action_type(action_type: str) -> bool:
    return action_type in _PARAMETERIZED_ACTIONS


def registered_parameterized_action_types() -> tuple[str, ...]:
    return tuple(sorted(_PARAMETERIZED_ACTIONS))


_TAKE_RELATIONSHIP_TYPE: dict[str, str] = {
    "Artwork": "HAS_ARTWORK_TAKE",
    "VoiceLine": "HAS_VOICE_TAKE",
}


def _target_status(
    entity_type: str, entity_id: str, query: KnowledgeQuery
) -> tuple[str, int, str | None]:
    """`(status_summary, take_count, last_generated_at)` for one
    eligible target -- read-only, computed fresh every call. Walks
    `_TAKE_RELATIONSHIP_TYPE[entity_type]` outgoing from the target
    entity to find every take (`ArtworkTake`/`VoiceTake`) generated
    for it so far, the same edge
    `compiler/stages/generate_missing_assets.py` and
    `reel/resolver.py` already walk for the identical entities --
    reused here rather than re-deriving the pointer-scan
    `artwork/pipeline.py`'s `_existing_takes_for_artwork()` (and
    `voice/pipeline.py`'s `_existing_takes_for_line()`) use, since
    those operate over a raw `Canon` with no `KnowledgeQuery` in
    scope and this module already has one.

    A take counts as "published" the same way `resolve_book()` and
    every other read path in this Foundation already treats it:
    `published: true` on the take record. "Approved" means
    `approval_status == "approved"` but not yet published -- a real,
    distinct state a producer can be in (reviewed, not yet released).
    Anything else is a draft."""

    relationship_type = _TAKE_RELATIONSHIP_TYPE.get(entity_type)
    if relationship_type is None:
        return ("Status unavailable for this entity type.", 0, None)

    takes = query.related(entity_id, relationship_type, direction="outgoing")
    if not takes:
        return ("No take generated yet.", 0, None)

    generated_ats = [
        str((take.get("generation") or {}).get("requested_at") or "")
        for take in takes
    ]
    last_generated_at = max(generated_ats) if any(generated_ats) else None

    published = [take for take in takes if take.get("published")]
    if published:
        attempt = (published[0].get("generation") or {}).get("attempt_number")
        version = f" (attempt {attempt})" if attempt is not None else ""
        summary = f"Published{version}."
        return (summary, len(takes), last_generated_at)

    approved = [take for take in takes if take.get("approval_status") == "approved"]
    if approved:
        summary = (
            f"Approved, not yet published ({len(approved)} of {len(takes)} take"
            f"{'s' if len(takes) != 1 else ''})."
        )
        return (summary, len(takes), last_generated_at)

    summary = f"{len(takes)} draft take{'s' if len(takes) != 1 else ''}, none approved."
    return (summary, len(takes), last_generated_at)


@dataclass(frozen=True, slots=True)
class ProductionScope:
    """The Character/Narration ids a Production's own Book actually
    references -- computed once per validation call from
    `resolve_book()`, never cached, so a Scene/Book edit is picked up
    the very next time a parameter is (re)validated. This is the
    entire "belongs to this Production" answer for both entity types
    this release covers."""

    character_ids: frozenset[str]
    narration_ids: frozenset[str]


def _production_scope(production_id: str, query: KnowledgeQuery) -> ProductionScope:
    production = query.get(production_id)
    if production is None or production.type != "Production":
        raise ProductionJobError(
            ErrorCode.PRODUCTION_NOT_FOUND,
            f"no Production found with id '{production_id}'",
        )

    book_id = _pointer_id(production.get("book"))
    if not book_id:
        raise ProductionJobError(
            ErrorCode.PRODUCTION_NOT_FOUND,
            f"Production '{production_id}' has no 'book' pointer.",
        )

    try:
        resolved_book = resolve_book(book_id, query)
    except Exception as error:  # noqa: BLE001 -- resolve_book's own errors vary by cause; treated uniformly here
        raise ProductionJobError(
            ErrorCode.PRODUCTION_NOT_FOUND,
            f"Production '{production_id}''s Book '{book_id}' does not resolve: {error}",
        ) from error

    character_ids: set[str] = set()
    narration_ids: set[str] = set()
    for page in resolved_book.pages:
        if page.scene is not None:
            character_ids.update(str(cid) for cid in (page.scene.get("participants") or []))
        if page.narration is not None:
            narration_ids.add(page.narration.id)

    return ProductionScope(
        character_ids=frozenset(character_ids), narration_ids=frozenset(narration_ids)
    )


def _entity_eligible(entity_type: str, entity, scope: ProductionScope) -> bool:
    if entity_type == "Artwork":
        character_id = _pointer_id(entity.get("character"))
        return character_id is not None and character_id in scope.character_ids

    if entity_type == "VoiceLine":
        narration_id = _pointer_id(entity.get("narration"))
        if narration_id is not None and narration_id in scope.narration_ids:
            return True
        character_id = _pointer_id(entity.get("character"))
        return character_id is not None and character_id in scope.character_ids

    # Any future entity_type this module doesn't yet know an
    # eligibility rule for is rejected rather than silently admitted
    # -- a parameter definition should never be registered with an
    # entity_type this function can't actually evaluate.
    return False


def validate_parameters(
    action_type: str,
    parameters: dict[str, str],
    *,
    production_id: str,
    query: KnowledgeQuery,
) -> dict[str, str]:
    """Validate `parameters` for `action_type` against `production_id`,
    fresh, every time -- the parameterized-action equivalent of
    `jobs.create_job()`'s own "re-plan fresh, never trust a cached
    answer" rule. Returns the validated parameters unchanged (a new
    dict, not a mutated one) on success; raises `ProductionJobError`
    with a specific `ErrorCode` on the first failure found, checked in
    this order: unknown action -> unknown/missing parameter names ->
    Production/Book resolution -> per-parameter entity
    existence/type/eligibility."""

    definition = get_parameterized_action(action_type)
    if definition is None:
        raise ProductionJobError(
            ErrorCode.ACTION_NOT_REGISTERED,
            f"'{action_type}' is not a registered parameterized action.",
        )

    declared = {parameter.name: parameter for parameter in definition.parameters}

    unknown = set(parameters) - set(declared)
    if unknown:
        raise ProductionJobError(
            ErrorCode.PARAMETER_UNKNOWN,
            f"'{action_type}' does not accept parameter(s): {', '.join(sorted(unknown))}.",
        )

    for parameter in definition.parameters:
        if parameter.required and parameter.name not in parameters:
            raise ProductionJobError(
                ErrorCode.PARAMETER_MISSING,
                f"'{action_type}' requires parameter '{parameter.name}' "
                f"(entity_type={parameter.entity_type}).",
            )

    scope = _production_scope(production_id, query)

    validated: dict[str, str] = {}
    for parameter in definition.parameters:
        if parameter.name not in parameters:
            continue
        entity_id = str(parameters[parameter.name])
        entity = query.get(entity_id)
        if entity is None or entity.type != parameter.entity_type:
            raise ProductionJobError(
                ErrorCode.PARAMETER_ENTITY_NOT_FOUND,
                f"parameter '{parameter.name}': no {parameter.entity_type} found "
                f"with id '{entity_id}'.",
            )
        if not _entity_eligible(parameter.entity_type, entity, scope):
            raise ProductionJobError(
                ErrorCode.PARAMETER_ENTITY_INELIGIBLE,
                f"parameter '{parameter.name}': {parameter.entity_type} "
                f"'{entity_id}' is not part of Production '{production_id}''s "
                "own Book -- its Character/Narration never appears there.",
            )
        validated[parameter.name] = entity_id

    return validated


@dataclass(frozen=True, slots=True)
class EligibleTarget:
    """One entity a parameterized action could validly target for a
    given Production right now -- what a Studio's own target picker
    (the spec's own "Artwork ▼ Detective Portrait" mockup) lists.

    `status_summary`/`take_count`/`last_generated_at` are v0.93.1
    additions answering a producer's next question after "what can I
    target": *what state is it already in*. Computed fresh from the
    same take entities `validate_parameters()`/`jobs.py` themselves
    read -- never cached, same "ask Canon, not a snapshot" rule as
    everything else in this module."""

    id: str
    label: str
    status_summary: str
    take_count: int
    last_generated_at: str | None


def list_eligible_targets(
    action_type: str, production_id: str, query: KnowledgeQuery
) -> tuple[EligibleTarget, ...]:
    """Every entity of `action_type`'s declared `entity_type` that is
    currently eligible for `production_id` -- computed the same way
    `validate_parameters()` checks one candidate, just applied to
    every entity of that type instead of one supplied id. Read-only;
    queues nothing. Used by the Studio's own parameter picker so a
    producer only ever sees targets that would actually pass
    validation, rather than discovering ineligibility after
    submitting."""

    definition = get_parameterized_action(action_type)
    if definition is None:
        raise ProductionJobError(
            ErrorCode.ACTION_NOT_REGISTERED,
            f"'{action_type}' is not a registered parameterized action.",
        )

    # v1 -- exactly one entity_type per parameterized action
    # (artwork_id/voice_line_id are each the only parameter their own
    # action declares) -- so "the targets for this action" is
    # unambiguous. A future action with more than one parameter would
    # need this function to take a parameter name, not just an
    # action_type; not needed yet.
    if len(definition.parameters) != 1:
        raise ProductionJobError(
            ErrorCode.ACTION_NOT_REGISTERED,
            f"'{action_type}' declares {len(definition.parameters)} parameters -- "
            "list_eligible_targets() only supports single-parameter actions.",
        )
    parameter = definition.parameters[0]

    scope = _production_scope(production_id, query)

    targets: list[EligibleTarget] = []
    for entity in query.entities_of_type(parameter.entity_type):
        if _entity_eligible(parameter.entity_type, entity, scope):
            name = entity.get("name") or entity.id
            status_summary, take_count, last_generated_at = _target_status(
                parameter.entity_type, entity.id, query
            )
            targets.append(
                EligibleTarget(
                    id=entity.id,
                    label=str(name),
                    status_summary=status_summary,
                    take_count=take_count,
                    last_generated_at=last_generated_at,
                )
            )

    return tuple(sorted(targets, key=lambda target: target.label))


register_parameterized_action(
    ParameterizedActionDefinition(
        action_type="artwork.generate",
        label="Generate artwork",
        parameters=(ProductionActionParameter("artwork_id", True, "Artwork"),),
    )
)
register_parameterized_action(
    ParameterizedActionDefinition(
        action_type="voice.generate",
        label="Generate voice take",
        parameters=(ProductionActionParameter("voice_line_id", True, "VoiceLine"),),
    )
)
