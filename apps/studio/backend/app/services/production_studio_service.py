"""Backend for Production Studio (v0.85.0 -- "Production Foundation").

Mirrors `animation_studio_service.py`'s own shape and reasoning: a
`Production` entity's own authored fields are already fully visible
client-side through the entity graph, so this module adds only what
the client graph genuinely can't produce on its own -- authoring a new
Production (id assignment + the formal `HAS_PRODUCTION` edge, reusing
the exact same `numeria_forge.commands._workspace_shared` helpers
`forge production create` itself calls) and resolving its Scenes/
Story/Artwork/Voice/Animation status via `numeria_forge.production.
resolve_production()`. This module generates nothing and calls no AI
provider -- it only reads Canon and calls existing resolvers, the same
boundary `resolve_production()` itself documents.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from numeria_forge.integrity import open_canon_write
from numeria_forge.commands._workspace_shared import (
    next_entity_id,
    next_relationship_id,
    slugify,
    write_entity,
)
from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.knowledge import CanonicalKnowledgeModel
from numeria_forge.production import (
    ProductionResolutionError,
    ReleaseError,
    evaluate_release_readiness,
    plan_production,
    release_book,
    resolve_book_department_progress,
    resolve_production,
)

from app.core import repository_root
from app.models.production_studio import (
    BookDepartmentProgressResponse,
    DepartmentSummaryModel,
    ProductionActionModel,
    ProductionDiagnostic,
    ProductionPlanResponse,
    ProductionStageStatus,
    ProductionStatus,
    ProductionSummary,
    ReleaseGateModel,
    ReleaseReadinessResponse,
    SceneProductionStatusModel,
)

REELS_BUCKET = "reels"


class ProductionStudioBookNotFoundError(LookupError):
    """`book_id` doesn't resolve to a `Book` entity."""


class ProductionStudioProductionNotFoundError(LookupError):
    """`production_id` doesn't resolve to a `Production` entity, or its
    `book` pointer is broken."""


class ProductionStudioReleaseError(RuntimeError):
    """A release readiness gate failed at write time, or `version`
    repeats one already in this Production's own release history --
    see `numeria_forge.production.release.ReleaseError`. Distinct from
    `ProductionStudioProductionNotFoundError`: that's a lookup failure
    (404), this is a governed refusal to write (409) -- the same
    distinction `release_book()`'s own docstring draws between its
    precondition checks."""


def _knowledge_root() -> Path:
    return repository_root() / "knowledge"


def _reels_root() -> Path:
    return repository_root() / "build" / REELS_BUCKET


def _music_root() -> Path:
    return repository_root() / "music"


def _production_yaml(*, production_id: str, name: str, book_id: str) -> str:
    data: dict = {
        "id": production_id,
        "name": name,
        "type": "Production",
        "status": "CANON",
        "version": "1.0.0",
        "slug": slugify(name),
        "book": {"id": book_id},
    }
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def _relationship_yaml(
    *, rel_id: str, book_id: str, book_name: str, production_id: str, production_name: str
) -> str:
    data: dict = {
        "id": rel_id,
        "type": "HAS_PRODUCTION",
        "status": "CANON",
        "version": "1.0.0",
        "source": {"id": book_id, "type": "Book", "name": book_name},
        "target": {"id": production_id, "type": "Production", "name": production_name},
    }
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def create_production(book_id: str, name: str | None) -> ProductionSummary:
    knowledge_root = _knowledge_root()
    canon = CanonLoader().load(knowledge_root)

    book = canon.entities.get(book_id)
    if book is None or book.type != "Book":
        raise ProductionStudioBookNotFoundError(f"no Book found with id '{book_id}'")

    book_name = str(book.get("title") or book.get("name") or book_id)
    production_name = name or book_name

    existing_productions = sorted(
        str((rel.get("target") or {}).get("id"))
        for rel in canon.relationships()
        if rel.type == "HAS_PRODUCTION" and (rel.get("source") or {}).get("id") == book_id
    )
    warnings = (
        [
            f"{book_id} already has {len(existing_productions)} Production(s): "
            f"{', '.join(existing_productions)}. A new one was created; it doesn't "
            "borrow or merge with them."
        ]
        if existing_productions
        else []
    )

    with open_canon_write(knowledge_root):
        production_id = next_entity_id(knowledge_root, "Production")
        production_slug = slugify(production_name)

        write_entity(
            knowledge_root,
            collection="productions",
            entity_id=production_id,
            slug=production_slug,
            yaml_body=_production_yaml(production_id=production_id, name=production_name, book_id=book_id),
        )

        rel_id = next_relationship_id(knowledge_root)
        rel_slug = slugify(f"{book.get('slug') or book_id} has production {production_slug}")
        write_entity(
            knowledge_root,
            collection="relationships",
            entity_id=rel_id,
            slug=rel_slug,
            yaml_body=_relationship_yaml(
                rel_id=rel_id, book_id=book_id, book_name=book_name,
                production_id=production_id, production_name=production_name,
            ),
        )

    return ProductionSummary(
        id=production_id, name=production_name, book_id=book_id, warnings=warnings
    )


def get_production_status(production_id: str) -> ProductionStatus:
    """Resolve `production_id`'s Scenes -> Story -> Artwork -> Voice ->
    Animation Timeline. Read-only -- generates nothing, compiles
    nothing."""

    model = CanonicalKnowledgeModel.build_from_root(_knowledge_root())

    try:
        resolved = resolve_production(
            production_id,
            query=model.query,
            compiled_root=_reels_root(),
            music_root=_music_root(),
        )
    except ProductionResolutionError as error:
        raise ProductionStudioProductionNotFoundError(str(error)) from error

    return ProductionStatus(
        production_id=resolved.production_id,
        book_id=resolved.book_id,
        name=resolved.name,
        stages=[
            ProductionStageStatus(
                name=stage.name,
                state=stage.state.value,
                diagnostics=[
                    ProductionDiagnostic(severity=d.severity.value, code=d.code, message=d.message)
                    for d in stage.diagnostics
                ],
            )
            for stage in resolved.stages
        ],
        graph_diagnostics=[
            ProductionDiagnostic(severity=d.severity.value, code=d.code, message=d.message)
            for d in resolved.graph_diagnostics
        ],
        overall_ready=resolved.overall_ready,
        overall_percent=resolved.overall_percent,
    )

def get_production_plan(production_id: str) -> ProductionPlanResponse:
    """Calculate `production_id`'s valid next actions -- deterministically,
    from `STAGE_ORDER` and each stage's readiness (v0.86.0, "Producer
    Planning Foundation"). Read-only, same as `get_production_status()`:
    generates nothing, executes nothing, calls no AI provider."""

    model = CanonicalKnowledgeModel.build_from_root(_knowledge_root())

    try:
        plan = plan_production(
            production_id,
            query=model.query,
            compiled_root=_reels_root(),
            music_root=_music_root(),
        )
    except ProductionResolutionError as error:
        raise ProductionStudioProductionNotFoundError(str(error)) from error

    def _action(action) -> ProductionActionModel:
        return ProductionActionModel(id=action.action_id, label=action.label, reason=action.reason)

    return ProductionPlanResponse(
        production_id=plan.production_id,
        current_stage=plan.current_stage,
        completion_percent=plan.completion_percent,
        recommended_actions=[_action(a) for a in plan.recommended_actions],
        available_actions=[_action(a) for a in plan.available_actions],
        blocked_actions=[_action(a) for a in plan.blocked_actions],
        diagnostics=[
            ProductionDiagnostic(severity=d.severity.value, code=d.code, message=d.message)
            for d in plan.diagnostics
        ],
    )



def _department_progress_response(progress, *, book_id: str) -> BookDepartmentProgressResponse:
    return BookDepartmentProgressResponse(
        book_id=book_id,
        scenes=[
            SceneProductionStatusModel(
                scene_id=scene.scene_id,
                book_id=scene.book_id,
                title=scene.title,
                story=scene.story.value,
                artwork=scene.artwork.value,
                voice=scene.voice.value,
                diagnostics=[
                    ProductionDiagnostic(severity=d.severity.value, code=d.code, message=d.message)
                    for d in scene.diagnostics
                ],
                artwork_stale=scene.artwork_stale,
            )
            for scene in progress.scenes
        ],
        departments=[
            DepartmentSummaryModel(
                name=department.name,
                ready_count=department.ready_count,
                total_count=department.total_count,
                started=department.started,
                percent=department.percent,
                ready=department.ready,
            )
            for department in progress.departments
        ],
    )


def get_book_department_progress(book_id: str) -> BookDepartmentProgressResponse:
    """Scene-native Story/Artwork/Voice progress for `book_id` (v5.0.0,
    "Production Pipeline") -- works for *any* Book shape, unlike
    `get_production_status()`'s `stages`, which only resolves for a
    picture-book Production (see `numeria_forge.production.
    scene_pipeline`'s own module docstring). Read-only."""

    model = CanonicalKnowledgeModel.build_from_root(_knowledge_root())

    try:
        progress = resolve_book_department_progress(book_id, query=model.query)
    except ValueError as error:
        raise ProductionStudioBookNotFoundError(str(error)) from error

    return _department_progress_response(progress, book_id=book_id)


def _release_readiness_response(readiness) -> ReleaseReadinessResponse:
    return ReleaseReadinessResponse(
        production_id=readiness.production_id,
        book_id=readiness.book_id,
        gates=[
            ReleaseGateModel(name=gate.name, required=gate.required, passed=gate.passed, reason=gate.reason)
            for gate in readiness.gates
        ],
        ready=readiness.ready,
        release_history=list(readiness.release_history),
    )


def get_release_readiness(production_id: str) -> ReleaseReadinessResponse:
    """Evaluate `production_id`'s four Release Ceremony gates (v5.0.0)
    without writing anything. `evaluate_release_readiness()` only ever
    raises `ReleaseError` for a lookup failure (unknown production, or
    a broken `book` pointer) -- "not ready" is expressed in the
    response body's `ready: false`, never an exception."""

    model = CanonicalKnowledgeModel.build_from_root(_knowledge_root())

    try:
        readiness = evaluate_release_readiness(production_id, query=model.query)
    except ReleaseError as error:
        raise ProductionStudioProductionNotFoundError(str(error)) from error

    return _release_readiness_response(readiness)


def release_production(production_id: str, version: str, released_by: str) -> ReleaseReadinessResponse:
    """The v5.0.0 Release Ceremony's governed write: re-evaluates
    readiness fresh and refuses (raising `ProductionStudioReleaseError`)
    if a required gate hasn't passed or `version` repeats a prior
    release. On success, invalidates the cached Canon graph -- the same
    v4.39.1 cache-invalidation contract every other Canon-writing
    endpoint in this backend already follows -- so the next read
    reflects the new `release`/`release_history` fields."""

    model = CanonicalKnowledgeModel.build_from_root(_knowledge_root())

    try:
        readiness = release_book(production_id, version, released_by=released_by, query=model.query)
    except ReleaseError as error:
        raise ProductionStudioReleaseError(str(error)) from error

    from app.services import graph_service

    graph_service.refresh()

    return _release_readiness_response(readiness)
