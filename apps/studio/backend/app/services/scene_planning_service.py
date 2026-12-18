"""Backend for `/api/scene-planning` (v1.6.0 -- "Scene Planning
Foundation"). Browse/author `ScenePlan` Canon records, preview what
they resolve to, and read a Book's Story Timeline -- mirrors
`app.services.character_reference_set_service`'s own shape field-for-
field. Every governed field this module reads or writes is exactly
the set `resolve_scene_plan()`/`resolve_story_timeline()`
(`numeria_forge.scene_plan.resolver`) and `ScenePlanValidator`
(`numeria_forge.domain.canon.validation.scene_plan`) already read, so
this service is a thin CRUD/preview layer over those two, never a
second implementation of what "valid" or "resolved" means.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from numeria_forge.integrity import open_canon_write
from numeria_forge.commands._workspace_shared import (
    next_entity_id,
    next_relationship_id,
    slugify,
    write_entity,
)
from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.scene_plan import ScenePlanValidator
from numeria_forge.scene_plan import (
    ResolvedScenePlan,
    ScenePlanResolutionError,
    resolve_scene_plan,
    resolve_story_timeline,
)

from app.core.canon_writes import rewrite_record
from app.core import repository_root
from app.models.scene_planning import (
    BookOption,
    CharacterOption,
    ConceptOption,
    CreateScenePlanRequest,
    LearningObjectiveOption,
    LocationOption,
    ResolvedScenePlanModel,
    SceneOption,
    ScenePlanDetail,
    ScenePlanDiagnostic,
    ScenePlanGovernedFields,
    ScenePlanSummary,
    ScenePlanUsageItem,
    StoryTimelineEntry,
    StoryTimelineResponse,
    UpdateScenePlanRequest,
)
from app.services import graph_service

COLLECTION = "scene-plans"
RELATIONSHIP_TYPE = "HAS_SCENE_PLAN"


class ScenePlanNotFoundError(LookupError):
    """No `ScenePlan` exists with the requested id."""


class BookNotFoundError(LookupError):
    """No `Book` exists with the requested id."""


def _knowledge_root() -> Path:
    return repository_root() / "knowledge"


def _dump(data: dict[str, Any]) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=88)


def _pointer_id(value: object) -> str:
    return str(value.get("id") or "").strip() if isinstance(value, dict) else ""


def _string_list(value: object) -> list[str]:
    return [str(item) for item in value] if isinstance(value, list) else []


def _book_title(canon, book_id: str) -> str:  # noqa: ANN001
    book = canon.entities.get(book_id)
    if book is None:
        return book_id
    return str(book.data.get("title") or book_id)


def _fields_from_data(data: dict[str, Any]) -> ScenePlanGovernedFields:
    location_raw = data.get("location")
    location_id = _pointer_id(location_raw) or None

    return ScenePlanGovernedFields(
        name=str(data.get("name") or ""),
        book_id=_pointer_id(data.get("book")),
        sequence=int(data.get("sequence")) if isinstance(data.get("sequence"), int) else 0,
        purpose=str(data.get("purpose") or ""),
        scene_id=_pointer_id(data.get("scene")) or None,
        summary=str(data.get("summary") or ""),
        characters=_string_list(data.get("characters")),
        location_id=location_id,
        educational_objectives=_string_list(data.get("educational_objectives")),
        concepts=_string_list(data.get("concepts")),
        required_outputs=_string_list(data.get("required_outputs")),
        transition=str(data.get("transition")) if data.get("transition") else None,
        estimated_duration_seconds=(
            data.get("estimated_duration_seconds")
            if isinstance(data.get("estimated_duration_seconds"), int)
            else None
        ),
        notes=str(data.get("notes") or ""),
    )


def _resolved_to_model(resolved: ResolvedScenePlan) -> ResolvedScenePlanModel:
    return ResolvedScenePlanModel(
        scene_plan_id=resolved.scene_plan_id,
        book_id=resolved.book_id,
        sequence=resolved.sequence,
        name=resolved.name,
        purpose=resolved.purpose,
        summary=resolved.summary,
        scene_id=resolved.scene_id,
        characters=list(resolved.characters),
        location_id=resolved.location_id,
        educational_objectives=list(resolved.educational_objectives),
        concepts=list(resolved.concepts),
        narrative_beat=resolved.narrative_beat,
        required_outputs=list(resolved.required_outputs),
        transition=resolved.transition,
        estimated_duration_seconds=resolved.estimated_duration_seconds,
        notes=resolved.notes,
        version=resolved.version,
    )


def _diagnostics_for(entity_id: str, canon) -> list[ScenePlanDiagnostic]:  # noqa: ANN001
    result = ScenePlanValidator().validate(ValidationContext(canon=canon))
    return [
        ScenePlanDiagnostic(
            severity=diagnostic.severity.value,
            code=diagnostic.code,
            message=diagnostic.message,
        )
        for diagnostic in result.diagnostics
        if f"'{entity_id}'" in diagnostic.message
    ]


def _usage_for(scene_plan_id: str, canon) -> list[ScenePlanUsageItem]:  # noqa: ANN001
    """Every real `ArtworkTake`/`VoiceTake` whose own
    `generation.scene_plan_id` provenance names this ScenePlan --
    mirrors `character_reference_set_service._usage_for()`'s own
    shape, computed fresh from the loaded Canon each call, across both
    take types since a ScenePlan can drive either pipeline."""

    usage: list[ScenePlanUsageItem] = []

    for take_type in ("ArtworkTake", "VoiceTake"):
        for take in canon.by_type(take_type):
            generation = take.data.get("generation") or {}
            if generation.get("scene_plan_id") != scene_plan_id:
                continue

            usage.append(
                ScenePlanUsageItem(
                    take_id=take.id,
                    take_type=take_type,
                    label=str(take.data.get("name") or take.id),
                    approval_status=str(take.data.get("approval_status") or ""),
                    published=bool(take.data.get("published")),
                )
            )

    return sorted(usage, key=lambda item: item.take_id)


class ScenePlanningService:
    def list_books(self) -> list[BookOption]:
        canon = CanonLoader().load(_knowledge_root())
        return sorted(
            (
                BookOption(id=entity.id, title=str(entity.data.get("title") or entity.id))
                for entity in canon.by_type("Book")
            ),
            key=lambda option: option.title,
        )

    def list_scenes(self) -> list[SceneOption]:
        canon = CanonLoader().load(_knowledge_root())
        return sorted(
            (
                SceneOption(id=entity.id, name=str(entity.data.get("name") or entity.id))
                for entity in canon.by_type("Scene")
            ),
            key=lambda option: option.name,
        )

    def list_characters(self) -> list[CharacterOption]:
        canon = CanonLoader().load(_knowledge_root())
        return sorted(
            (
                CharacterOption(id=entity.id, name=str(entity.data.get("name") or entity.id))
                for entity in canon.by_type("Character")
            ),
            key=lambda option: option.name,
        )

    def list_locations(self) -> list[LocationOption]:
        canon = CanonLoader().load(_knowledge_root())
        return sorted(
            (
                LocationOption(id=entity.id, name=str(entity.data.get("name") or entity.id))
                for entity in canon.by_type("Location")
            ),
            key=lambda option: option.name,
        )

    def list_learning_objectives(self) -> list[LearningObjectiveOption]:
        canon = CanonLoader().load(_knowledge_root())
        return sorted(
            (
                LearningObjectiveOption(
                    id=entity.id, name=str(entity.data.get("name") or entity.id)
                )
                for entity in canon.by_type("LearningObjective")
            ),
            key=lambda option: option.name,
        )

    def list_concepts(self) -> list[ConceptOption]:
        canon = CanonLoader().load(_knowledge_root())
        return sorted(
            (
                ConceptOption(id=entity.id, name=str(entity.data.get("name") or entity.id))
                for entity in canon.by_type("Concept")
            ),
            key=lambda option: option.name,
        )

    def list_scene_plans(
        self, book_id: str | None = None, character_id: str | None = None
    ) -> list[ScenePlanSummary]:
        """v1.7.0 -- "Canon-Governed Character-Scene Selection" adds
        `character_id`: when given, only ScenePlans whose linked Scene
        the Character canonically appears in are returned. Resolved
        through `KnowledgeQuery.scenes_for_character()` -- the exact
        same Canon-graph traversal `GET /api/characters/{id}/scenes`
        and `artwork.pipeline.generate_take()`'s own backend
        enforcement both use -- never the ScenePlan's own convenience
        `characters` field (which itself falls back to the linked
        Scene's `participants`, a parallel expression of the same
        fact). A ScenePlan with no linked Scene at all is excluded
        once `character_id` is given: there is nothing for a Character
        to canonically appear *in*."""

        canon = CanonLoader().load(_knowledge_root())

        allowed_scene_ids: set[str] | None = None
        if character_id:
            from numeria_forge.knowledge.model import CanonicalKnowledgeModel
            from numeria_forge.semantics.ontology import (
                OntologyError,
                RelationshipOntology,
            )

            try:
                ontology = RelationshipOntology.load_from_knowledge_root(
                    _knowledge_root()
                )
            except OntologyError:
                ontology = RelationshipOntology(
                    path=_knowledge_root() / "ontology" / "relationship-types.yaml",
                    version="",
                    status="",
                    types={},
                )

            model = CanonicalKnowledgeModel.build(canon, ontology)
            allowed_scene_ids = {
                scene.id for scene in model.query.scenes_for_character(character_id)
            }

        summaries: list[ScenePlanSummary] = []
        for entity in canon.by_type("ScenePlan"):
            entity_book_id = _pointer_id(entity.data.get("book"))
            if book_id and entity_book_id != book_id:
                continue

            if allowed_scene_ids is not None:
                entity_scene_id = _pointer_id(entity.data.get("scene"))
                if entity_scene_id not in allowed_scene_ids:
                    continue

            summaries.append(
                ScenePlanSummary(
                    id=entity.id,
                    name=str(entity.data.get("name") or entity.id),
                    status=str(entity.data.get("status") or ""),
                    book_id=entity_book_id,
                    book_title=_book_title(canon, entity_book_id),
                    sequence=(
                        entity.data.get("sequence")
                        if isinstance(entity.data.get("sequence"), int)
                        else 0
                    ),
                    purpose=str(entity.data.get("purpose") or ""),
                    required_outputs=_string_list(entity.data.get("required_outputs")),
                )
            )

        return sorted(summaries, key=lambda item: (item.book_title, item.sequence))

    def get_scene_plan(self, scene_plan_id: str) -> ScenePlanDetail:
        canon = CanonLoader().load(_knowledge_root())
        entity = canon.entities.get(scene_plan_id)

        if entity is None or entity.type != "ScenePlan":
            raise ScenePlanNotFoundError(f"No ScenePlan found with id '{scene_plan_id}'.")

        return self._detail_for(entity.id, entity.data, canon)

    def _detail_for(self, entity_id: str, data: dict[str, Any], canon) -> ScenePlanDetail:  # noqa: ANN001
        resolved: ResolvedScenePlanModel | None = None
        resolution_error: str | None = None

        try:
            resolved = _resolved_to_model(resolve_scene_plan(entity_id, canon=canon))
        except ScenePlanResolutionError as exc:
            resolution_error = str(exc)

        return ScenePlanDetail(
            id=entity_id,
            status=str(data.get("status") or ""),
            fields=_fields_from_data(data),
            resolved=resolved,
            resolution_error=resolution_error,
            diagnostics=_diagnostics_for(entity_id, canon),
            usage=_usage_for(entity_id, canon),
        )

    def _entity_from_fields(
        self, entity_id: str, slug: str, fields: ScenePlanGovernedFields, status: str
    ) -> dict[str, Any]:
        entity: dict[str, Any] = {
            "id": entity_id,
            "name": fields.name,
            "type": "ScenePlan",
            "status": status,
            "version": "1.0.0",
            "slug": slug,
            "book": {"id": fields.book_id},
            "sequence": fields.sequence,
            "purpose": fields.purpose,
        }
        if fields.scene_id:
            entity["scene"] = {"id": fields.scene_id}
        if fields.summary:
            entity["summary"] = fields.summary
        if fields.characters:
            entity["characters"] = list(fields.characters)
        if fields.location_id:
            entity["location"] = {"id": fields.location_id}
        if fields.educational_objectives:
            entity["educational_objectives"] = list(fields.educational_objectives)
        if fields.concepts:
            entity["concepts"] = list(fields.concepts)
        if fields.required_outputs:
            entity["required_outputs"] = list(fields.required_outputs)
        if fields.transition:
            entity["transition"] = fields.transition
        if fields.estimated_duration_seconds is not None:
            entity["estimated_duration_seconds"] = fields.estimated_duration_seconds
        if fields.notes:
            entity["notes"] = fields.notes
        return entity

    def create_scene_plan(self, request: CreateScenePlanRequest) -> ScenePlanDetail:
        knowledge_root = _knowledge_root()
        canon = CanonLoader().load(knowledge_root)
        fields = request.fields

        book = canon.entities.get(fields.book_id)
        if book is None or book.type != "Book":
            raise BookNotFoundError(f"No Book found with id '{fields.book_id}'.")

        with open_canon_write(knowledge_root):
            entity_id = next_entity_id(knowledge_root, "ScenePlan")
            slug = slugify(fields.name)
            entity = self._entity_from_fields(entity_id, slug, fields, status="DRAFT")

            write_entity(
                knowledge_root,
                collection=COLLECTION,
                entity_id=entity_id,
                slug=slug,
                yaml_body=_dump(entity),
            )

            # HAS_SCENE_PLAN: Book -> ScenePlan, the formal graph edge
            # dual-modeled alongside this entity's own `book: {id: ...}`
            # pointer, same convention as HAS_REEL/HAS_ANIMATION_DIRECTION/
            # HAS_PRODUCTION -- `type` on a relationship entity IS the
            # relationship type itself (e.g. `HAS_SCENE_PLAN`), not a
            # separate field, and `source`/`target` are each a full
            # `{id, type, name}` triple, mirroring
            # `animation_studio_service._relationship_yaml()` exactly.
            relationship_id = next_relationship_id(knowledge_root)
            relationship_slug = slugify(f"has scene plan {slug}")
            relationship_entity: dict[str, Any] = {
                "id": relationship_id,
                "type": RELATIONSHIP_TYPE,
                "status": "CANON",
                "version": "1.0.0",
                "source": {
                    "id": fields.book_id,
                    "type": "Book",
                    "name": _book_title(canon, fields.book_id),
                },
                "target": {"id": entity_id, "type": "ScenePlan", "name": fields.name},
            }
            write_entity(
                knowledge_root,
                collection="relationships",
                entity_id=relationship_id,
                slug=relationship_slug,
                yaml_body=_dump(relationship_entity),
            )

        graph_service.refresh()

        return self.get_scene_plan(entity_id)

    def update_scene_plan(
        self, scene_plan_id: str, request: UpdateScenePlanRequest
    ) -> ScenePlanDetail:
        canon = CanonLoader().load(_knowledge_root())
        entity = canon.entities.get(scene_plan_id)

        if entity is None or entity.type != "ScenePlan":
            raise ScenePlanNotFoundError(f"No ScenePlan found with id '{scene_plan_id}'.")

        status = str(entity.data.get("status") or "DRAFT")
        slug = str(entity.data.get("slug") or slugify(request.fields.name))
        updated = self._entity_from_fields(scene_plan_id, slug, request.fields, status=status)

        rewrite_record(entity.source_path, _dump(updated), entity.id)
        graph_service.refresh()

        return self.get_scene_plan(scene_plan_id)

    def publish_scene_plan(self, scene_plan_id: str) -> ScenePlanDetail:
        canon = CanonLoader().load(_knowledge_root())
        entity = canon.entities.get(scene_plan_id)

        if entity is None or entity.type != "ScenePlan":
            raise ScenePlanNotFoundError(f"No ScenePlan found with id '{scene_plan_id}'.")

        data = dict(entity.data)
        data["status"] = "CANON"
        rewrite_record(entity.source_path, _dump(data), entity.id)
        graph_service.refresh()

        return self.get_scene_plan(scene_plan_id)

    def get_story_timeline(self, book_id: str) -> StoryTimelineResponse:
        canon = CanonLoader().load(_knowledge_root())
        book = canon.entities.get(book_id)

        if book is None or book.type != "Book":
            raise BookNotFoundError(f"No Book found with id '{book_id}'.")

        resolution_error: str | None = None
        entries: list[StoryTimelineEntry] = []

        try:
            resolved_plans = resolve_story_timeline(book_id, canon=canon)
        except ScenePlanResolutionError as exc:
            resolution_error = str(exc)
            resolved_plans = ()

        for plan in resolved_plans:
            entries.append(
                StoryTimelineEntry(
                    scene_plan_id=plan.scene_plan_id,
                    sequence=plan.sequence,
                    name=plan.name,
                    purpose=plan.purpose,
                    scene_id=plan.scene_id,
                    narrative_beat=plan.narrative_beat,
                    required_outputs=list(plan.required_outputs),
                    transition=plan.transition,
                    estimated_duration_seconds=plan.estimated_duration_seconds,
                )
            )

        return StoryTimelineResponse(
            book_id=book_id,
            book_title=_book_title(canon, book_id),
            entries=entries,
            resolution_error=resolution_error,
        )


scene_planning_service = ScenePlanningService()
