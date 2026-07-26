"""Pydantic response models for /api/compiler/* (v0.29.0 -- "Studio
Integration", Phase 1: Compiler Integration).

`CompilationReport` (numeria_forge.compiler.report) already has a
stable `to_dict()` -- the exact shape `forge compile --json` and
`build/reports/compile.json` produce. The compile/report endpoints
return that dict directly (widened with one extra field,
`loaded_extensions`, which lives on `CompilerContext` rather than the
report itself) instead of re-declaring a parallel Pydantic schema that
could drift from it. Only `ProjectInfo`, `ExtensionOut`/`ExtensionsOut`,
and the diagnostics-endpoint envelope get real models here, since
those don't already have a canonical `to_dict()` upstream.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.models import CanonEntity, CanonSummary


class ProjectInfo(BaseModel):
    """What "open a Forge project" means for Studio: the resolved
    `numeria.yaml` and the handful of fields worth showing before a
    compile has even run."""

    root_path: str
    foundation_id: str
    foundation_name: str
    foundation_version: str
    schema_version: str
    knowledge_root: str
    package_workspace_count: int


class CanonTreeResponse(BaseModel):
    """The Canon tree: every non-relationship entity, grouped
    implicitly by `.type` on the frontend (each entity already
    carries its own `type`), plus the same summary counts
    `/api/graph/summary` reports -- but sourced from
    `CanonicalKnowledgeModel.build_from_root` (real ontology-aware
    loading) rather than `app/core.load_canon()`'s hand-rolled walk.
    """

    entities: list[CanonEntity] = Field(default_factory=list)
    summary: CanonSummary


class DiagnosticsResponse(BaseModel):
    """Live diagnostics -- a thin projection of the last compile's
    `CompilationReport.diagnostics`, without the rest of the report's
    noise. `has_compiled=False` (empty `diagnostics`) before the first
    `POST /api/compiler/compile` this process has served, distinct
    from "compiled cleanly with zero diagnostics"."""

    has_compiled: bool
    diagnostics: list[dict[str, Any]] = Field(default_factory=list)


class ExtensionOut(BaseModel):
    """One extension, from either this process's last compile
    (`source="loaded"`) or `ExtensionLoader.discover_entry_points()`
    (`source="discovered"`) -- see `ExtensionsResponse` for why both
    are surfaced."""

    name: str
    source: str
    entry_point: str | None = None


class DependencyGraphEdge(BaseModel):
    """One edge in a dependency-graph subgraph (v0.30.0 -- "Canon
    Authoring", the "graph visualization of dependencies" capability).
    Mirrors `numeria_forge.semantics.edge.GraphEdge`'s public fields."""

    id: str
    type: str
    source: str
    target: str


class DependencyGraphResponse(BaseModel):
    """The induced subgraph over one entity's ancestors/descendants
    (v0.26.0's `KnowledgeQuery.ancestors`/`.descendants`) -- every
    node reachable within `max_depth`, plus every edge from
    `model.graph.edges` whose endpoints are both in that node set.
    Distinct from `/api/graph/entity/{id}/neighbors` (1-hop only):
    this walks the full transitive dependency chain, the same
    traversal `forge graph query ancestors`/`descendants` uses."""

    entity_id: str
    nodes: list[CanonEntity] = Field(default_factory=list)
    edges: list[DependencyGraphEdge] = Field(default_factory=list)


class ExtensionsResponse(BaseModel):
    """Installed vs. actually-loaded is a real distinction worth
    keeping visible in Studio, not collapsing into one list: an
    extension can be installed (a real entry point exists) but never
    successfully register (see `extensions.registration-error`
    diagnostics -- v0.28.0), and `loaded_extensions` only reflects the
    *last* compile this process ran, which may be stale or may never
    have happened yet."""

    installed: list[ExtensionOut] = Field(default_factory=list)
    loaded: list[str] = Field(default_factory=list)
    discovery_enabled: bool = True
