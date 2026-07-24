"""Backend for /api/compiler/* -- Studio's real connection to the
Forge compiler (v0.29.0 -- "Studio Integration", Phase 1: Compiler
Integration).

Before this version, Studio's only view of the Canon was
`app/core.load_canon()`: a hand-rolled `entity.yaml` walker with no
schema validation, no ontology awareness, and no relationship-endpoint
type checking (see that module's docstring-free implementation) --
good enough for a fast read-only entity/relationship browser
(`graph_service`, `/api/graph/*`), but not the real Forge compiler.
This module is deliberately independent of `graph_service`: it goes
straight through `numeria_forge` -- `FoundationLoader`,
`CanonicalKnowledgeModel.build_from_root` (built for exactly this,
per its own docstring: "the entry point for standalone consumers...
Numeria Studio"), `FoundationCompiler`, and `ExtensionLoader` -- the
same real compiler `forge compile` runs, not a second reimplementation
of it.

`app/core.load_canon()` and `graph_service` are untouched. Migrating
the existing `/api/graph/*` browser and the `/api/creator/*` write
flows onto `numeria_forge` outright is a natural follow-on (it would
give them real Canon Law validation for free) but is a separate,
larger change than "add compiler integration" -- out of scope for this
version. See `docs/architecture/STUDIO_INTEGRATION.md`.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from numeria_forge.compiler import FoundationCompiler
from numeria_forge.compiler.foundation_result import FoundationCompilationResult
from numeria_forge.domain.canon.entity import CanonEntity as ForgeCanonEntity
from numeria_forge.extensions import ExtensionLoader
from numeria_forge.infrastructure.foundation_loader import FoundationLoader
from numeria_forge.knowledge.model import CanonicalKnowledgeModel

from app.core import repository_root
from app.models import CanonEntity, CanonSummary
from app.models.compiler import (
    CanonTreeResponse,
    DependencyGraphEdge,
    DependencyGraphResponse,
    DiagnosticsResponse,
    ExtensionOut,
    ExtensionsResponse,
    ProjectInfo,
)


class CompilerService:
    """Studio-side wrapper around `FoundationCompiler`. Holds the last
    compile's result in memory (module-level singleton, matching
    `GraphService`'s own `graph_service` pattern) so `/report` and
    `/diagnostics` can answer without recompiling -- a compile can be
    a real, possibly-slow pipeline run (Canon load, sixteen
    validators, graph build, generation...), not something every
    dashboard refresh should trigger on its own.
    """

    def __init__(self) -> None:
        self._last_result: FoundationCompilationResult | None = None

    # -- Project -----------------------------------------------------

    def get_project_info(self) -> ProjectInfo:
        root = repository_root()
        manifest = FoundationLoader().load(root)

        return ProjectInfo(
            root_path=str(root),
            foundation_id=manifest.metadata.id,
            foundation_name=manifest.metadata.name,
            foundation_version=manifest.metadata.version,
            schema_version=manifest.schema_version,
            knowledge_root=str(
                manifest.knowledge_root.relative_to(root)
            ),
            workspace_count=len(manifest.workspaces),
        )

    # -- Canon tree ----------------------------------------------------

    @staticmethod
    @lru_cache(maxsize=1)
    def _cached_knowledge_model() -> CanonicalKnowledgeModel:
        root = repository_root()
        manifest = FoundationLoader().load(root)

        return CanonicalKnowledgeModel.build_from_root(
            manifest.knowledge_root
        )

    @classmethod
    def _clear_knowledge_model_cache(cls) -> None:
        cls._cached_knowledge_model.cache_clear()
        cls._cached_knowledge_model_summary.cache_clear()

    @staticmethod
    @lru_cache(maxsize=1)
    def _cached_knowledge_model_summary() -> tuple[
        tuple[CanonEntity, ...], CanonSummary
    ]:
        root = repository_root()
        model = CompilerService._cached_knowledge_model()

        entities = tuple(
            _to_canon_entity(entity, root)
            for entity in sorted(
                model.query.non_relationships(),
                key=lambda e: (e.type, e.id),
            )
        )

        entity_types: dict[str, int] = {}
        for entity in entities:
            entity_types[entity.type] = entity_types.get(entity.type, 0) + 1

        relationship_count = len(model.canon.relationships())
        relationship_types: dict[str, int] = {}
        for relationship in model.canon.relationships():
            relationship_types[relationship.type] = (
                relationship_types.get(relationship.type, 0) + 1
            )

        summary = CanonSummary(
            entities=len(entities),
            relationships=relationship_count,
            entity_types=dict(sorted(entity_types.items())),
            relationship_types=dict(sorted(relationship_types.items())),
        )

        return entities, summary

    def get_canon_tree(self, *, refresh: bool = False) -> CanonTreeResponse:
        if refresh:
            self._clear_knowledge_model_cache()

        entities, summary = self._cached_knowledge_model_summary()
        return CanonTreeResponse(entities=list(entities), summary=summary)

    def get_dependency_graph(
        self,
        entity_id: str,
        *,
        direction: str = "both",
        max_depth: int | None = None,
    ) -> DependencyGraphResponse | None:
        """The induced subgraph over `entity_id`'s ancestors and/or
        descendants (v0.30.0 -- "Canon Authoring"). `None` if
        `entity_id` isn't in the Canon at all, so the router can
        answer 404 rather than an empty, misleading graph.
        """

        model = self._cached_knowledge_model()
        root_entity = model.query.get(entity_id)

        if root_entity is None:
            return None

        root = repository_root()

        ancestors = (
            model.query.ancestors(entity_id, max_depth=max_depth)
            if direction in ("both", "ancestors")
            else ()
        )
        descendants = (
            model.query.descendants(entity_id, max_depth=max_depth)
            if direction in ("both", "descendants")
            else ()
        )

        node_by_id = {root_entity.id: root_entity}
        for entity in (*ancestors, *descendants):
            node_by_id[entity.id] = entity

        edges = tuple(
            edge
            for edge in model.graph.edges
            if edge.source_id in node_by_id and edge.target_id in node_by_id
        )

        return DependencyGraphResponse(
            entity_id=entity_id,
            nodes=[
                _to_canon_entity(entity, root)
                for entity in sorted(
                    node_by_id.values(), key=lambda e: (e.type, e.id)
                )
            ],
            edges=[
                DependencyGraphEdge(
                    id=edge.id,
                    type=edge.type,
                    source=edge.source_id,
                    target=edge.target_id,
                )
                for edge in sorted(edges, key=lambda e: e.id)
            ],
        )

    # -- Compile -------------------------------------------------------

    def compile(self, *, incremental: bool = False) -> dict:
        root = repository_root()

        result = FoundationCompiler().compile(root, incremental=incremental)
        self._last_result = result

        # A compile can change the Canon's on-disk shape not at all
        # (compilation never writes back to knowledge/), but it can
        # be the *reason* Studio's cached tree was stale (the user
        # edited entity.yaml files out of band, then hit Compile) --
        # so always refresh the cache after a real compile.
        self._clear_knowledge_model_cache()

        return self._report_payload(result)

    def get_report(self) -> dict | None:
        if self._last_result is None:
            return None

        return self._report_payload(self._last_result)

    def get_diagnostics(self) -> DiagnosticsResponse:
        if self._last_result is None:
            return DiagnosticsResponse(has_compiled=False, diagnostics=[])

        return DiagnosticsResponse(
            has_compiled=True,
            diagnostics=self._last_result.report.to_dict()["diagnostics"],
        )

    @staticmethod
    def _report_payload(result: FoundationCompilationResult) -> dict:
        return {
            **result.report.to_dict(),
            "loaded_extensions": list(result.context.loaded_extensions),
        }

    # -- Extensions ------------------------------------------------------

    def get_extensions(self) -> ExtensionsResponse:
        installed = [
            ExtensionOut(
                name=entry_point.name,
                source="discovered",
                entry_point=entry_point.value,
            )
            for entry_point in ExtensionLoader().discover_entry_points()
        ]

        loaded = (
            list(self._last_result.context.loaded_extensions)
            if self._last_result is not None
            else []
        )

        return ExtensionsResponse(
            installed=installed,
            loaded=loaded,
            discovery_enabled=True,
        )


def _to_canon_entity(entity: ForgeCanonEntity, root: Path) -> CanonEntity:
    data = entity.data
    name = data.get("name") or data.get("title") or entity.id

    return CanonEntity(
        id=entity.id,
        type=entity.type,
        name=str(name),
        path=str(entity.source_path.relative_to(root)),
        data=data,
    )


compiler_service = CompilerService()
