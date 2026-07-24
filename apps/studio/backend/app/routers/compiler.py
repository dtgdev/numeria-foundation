"""`/api/compiler/*` -- Studio's connection to the real Forge compiler
(v0.29.0 -- "Studio Integration", Phase 1: Compiler Integration). See
`app/services/compiler_service.py`'s module docstring for what backs
each endpoint and why it's independent of `/api/graph/*`.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, status

from app.models.compiler import (
    CanonTreeResponse,
    DependencyGraphResponse,
    DiagnosticsResponse,
    ExtensionsResponse,
    ProjectInfo,
)
from app.services.compiler_service import compiler_service


router = APIRouter(prefix="/api/compiler", tags=["compiler"])


@router.get("/project", response_model=ProjectInfo)
def get_project() -> ProjectInfo:
    """"Open a Forge project": resolve and describe the root
    `numeria.yaml`. 404s with a clear message if none exists at the
    resolved repository root, rather than a raw `FileNotFoundError`
    traceback."""

    try:
        return compiler_service.get_project_info()
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No numeria.yaml found: {exc}",
        ) from exc
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc


@router.get("/canon-tree", response_model=CanonTreeResponse)
def get_canon_tree(
    refresh: bool = Query(
        default=False,
        description=(
            "Bypass the cached knowledge model and reload from disk."
        ),
    ),
) -> CanonTreeResponse:
    try:
        return compiler_service.get_canon_tree(refresh=refresh)
    except (RuntimeError, ValueError, FileNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to build the Canon tree: {exc}",
        ) from exc


@router.post("/compile")
def run_compile(
    incremental: bool = Query(
        default=False,
        description=(
            "Skip regenerating output for entities unaffected since "
            "the last incremental compile (v0.27.0). Diagnostics are "
            "always fully recomputed regardless."
        ),
    ),
) -> dict:
    """Run `FoundationCompiler().compile()` against the resolved
    project root -- the same real pipeline `forge compile` runs, not
    a Studio-specific reimplementation. Always returns 200: a Canon
    that fails to validate is a normal, successful *response*
    carrying an unsuccessful *report* (`"success": false"`), not an
    HTTP error -- exactly how `forge compile`'s own exit code works
    (1 on `success=False`, not a crash)."""

    try:
        return compiler_service.compile(incremental=incremental)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No numeria.yaml found: {exc}",
        ) from exc


@router.get("/report")
def get_report() -> dict:
    """The last compile's full `CompilationReport` (as
    `report.to_dict()`, widened with `loaded_extensions`) -- the same
    shape as `forge compile --json` / `build/reports/compile.json`.
    `{"has_compiled": false}` if this process hasn't run a compile
    yet, rather than a 404 the frontend has to special-case on load.
    """

    report = compiler_service.get_report()

    if report is None:
        return {"has_compiled": False}

    return {"has_compiled": True, **report}


@router.get("/diagnostics", response_model=DiagnosticsResponse)
def get_diagnostics() -> DiagnosticsResponse:
    return compiler_service.get_diagnostics()


@router.get("/extensions", response_model=ExtensionsResponse)
def get_extensions() -> ExtensionsResponse:
    return compiler_service.get_extensions()


@router.get(
    "/entity/{entity_id}/dependencies",
    response_model=DependencyGraphResponse,
)
def get_entity_dependencies(
    entity_id: str,
    direction: str = Query(
        default="both",
        description=(
            "'ancestors' (everything pointing at entity_id), "
            "'descendants' (everything entity_id points at), or "
            "'both'."
        ),
    ),
    max_depth: int | None = Query(default=None, ge=1),
) -> DependencyGraphResponse:
    """v0.30.0 -- "Canon Authoring": graph visualization of
    dependencies. Backed by `KnowledgeQuery.ancestors`/`.descendants`
    (v0.26.0's "Unified Semantic API") plus the underlying
    `SemanticGraph`'s edges -- the induced subgraph, not just a node
    list, so a caller can actually draw it."""

    if direction not in ("ancestors", "descendants", "both"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "direction must be 'ancestors', 'descendants', or "
                "'both'"
            ),
        )

    graph = compiler_service.get_dependency_graph(
        entity_id, direction=direction, max_depth=max_depth
    )

    if graph is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Canon entity '{entity_id}' not found",
        )

    return graph
