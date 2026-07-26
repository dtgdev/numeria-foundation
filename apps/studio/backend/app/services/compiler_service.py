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

import json
import subprocess
import uuid
from datetime import datetime, timezone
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
            # v0.79.0 -- FoundationManifest.workspaces was renamed to
            # package_workspaces in v0.78.0 ("Workspace Foundation"), to
            # free up "workspace" for the new multi-tenant Canon entity
            # this same release surfaces in Studio -- this call site
            # (missed by that release's grep sweep, scoped to
            # packages/numeria-forge only) was left broken until now.
            package_workspace_count=len(manifest.package_workspaces),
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

    def get_knowledge_model(self) -> CanonicalKnowledgeModel:
        """Public accessor for the same cached knowledge model
        `get_canon_tree()`/`get_dependency_graph()` already use --
        v0.32.0 ("Visual Build Explorer") reuses it from
        `build_explorer_service.py` for books/lessons/full-graph
        browsing rather than loading a second, independent copy."""

        return self._cached_knowledge_model()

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

    def get_full_graph(self):
        """The whole Canon graph -- every non-relationship entity and
        every edge between them (v0.32.0 -- "Visual Build Explorer":
        "explore generated knowledge graphs"). Distinct from
        `get_dependency_graph()`, which is scoped to one entity's
        ancestors/descendants; this has no root and no direction."""

        from app.models.build_explorer import FullGraphResponse

        model = self._cached_knowledge_model()
        root = repository_root()

        nodes = [
            _to_canon_entity(entity, root)
            for entity in sorted(
                model.query.non_relationships(), key=lambda e: (e.type, e.id)
            )
        ]
        node_ids = {node.id for node in nodes}

        edges = [
            DependencyGraphEdge(
                id=edge.id,
                type=edge.type,
                source=edge.source_id,
                target=edge.target_id,
            )
            for edge in sorted(model.graph.edges, key=lambda e: e.id)
            if edge.source_id in node_ids and edge.target_id in node_ids
        ]

        return FullGraphResponse(nodes=nodes, edges=edges)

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

        payload = self._report_payload(result)

        # v0.32.0 -- "Visual Build Explorer": "compare build outputs
        # across versions". numeria_forge itself has no notion of
        # compile history -- every build/ write is unconditionally
        # overwritten (see PublishGeneratedAssetsStage's own
        # docstring) -- so Studio keeps its own append-only log,
        # recorded regardless of success/failure (a failed compile is
        # meaningful history too, same reasoning write_build_reports
        # already applies to diagnostics.md).
        self._record_history(payload)

        return payload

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

    # -- Build history (v0.32.0 -- "Visual Build Explorer") -----------

    @staticmethod
    def _history_path() -> Path:
        return repository_root() / "build" / "studio" / "history.jsonl"

    def _record_history(self, report_payload: dict) -> None:
        path = self._history_path()
        path.parent.mkdir(parents=True, exist_ok=True)

        provenance = report_payload.get("provenance") or {}

        entry = {
            "id": provenance.get("compilation_id") or str(uuid.uuid4()),
            "compiled_at": (
                provenance.get("compiled_at")
                or datetime.now(timezone.utc).isoformat()
            ),
            "success": report_payload["success"],
            "incremental": report_payload["incremental"],
            "stages_executed": report_payload["stages_executed"],
            "duration_seconds": report_payload["duration_seconds"],
            "error_count": report_payload["error_count"],
            "warning_count": report_payload["warning_count"],
            "entity_counts": report_payload["entity_counts"],
            "relationship_count": report_payload["relationship_count"],
            "affected_entity_count": report_payload["affected_entity_count"],
            "git_commit": _current_git_commit(repository_root()),
        }

        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")

    def list_history(self, *, limit: int = 50):
        from app.models.build_explorer import BuildHistoryEntry

        path = self._history_path()

        if not path.is_file():
            return []

        entries: list[BuildHistoryEntry] = []

        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()

            if not line:
                continue

            try:
                entries.append(BuildHistoryEntry(**json.loads(line)))
            except (json.JSONDecodeError, TypeError, ValueError):
                # A corrupt/partial line (e.g. a process killed
                # mid-write) is skipped, not fatal to the whole
                # listing -- this file is Studio's own append-only
                # log, not hand-authored Canon content.
                continue

        entries.sort(key=lambda entry: entry.compiled_at, reverse=True)

        return entries[:limit]

    def compare_history(self, from_id: str, to_id: str):
        from app.models.build_explorer import (
            BuildHistoryComparison,
            BuildHistoryDelta,
        )

        entries = {entry.id: entry for entry in self.list_history(limit=1000)}
        before = entries.get(from_id)
        after = entries.get(to_id)

        if before is None or after is None:
            return None

        deltas: list[BuildHistoryDelta] = []

        for field_name in (
            "success",
            "incremental",
            "stages_executed",
            "duration_seconds",
            "error_count",
            "warning_count",
            "relationship_count",
            "affected_entity_count",
        ):
            before_value = getattr(before, field_name)
            after_value = getattr(after, field_name)

            if before_value != after_value:
                deltas.append(
                    BuildHistoryDelta(
                        field=field_name, before=before_value, after=after_value
                    )
                )

        entity_types = set(before.entity_counts) | set(after.entity_counts)

        for entity_type in sorted(entity_types):
            before_count = before.entity_counts.get(entity_type, 0)
            after_count = after.entity_counts.get(entity_type, 0)

            if before_count != after_count:
                deltas.append(
                    BuildHistoryDelta(
                        field=f"entity_counts.{entity_type}",
                        before=before_count,
                        after=after_count,
                    )
                )

        return BuildHistoryComparison(before=before, after=after, deltas=deltas)


def _current_git_commit(root: Path) -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None

    if result.returncode != 0:
        return None

    return result.stdout.strip() or None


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
