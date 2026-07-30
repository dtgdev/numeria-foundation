"""Request/response models for `/api/dashboard` (v1.10.0 -- "Universe
Dashboard Experience Redesign").

The redesigned Universe Dashboard needs one thing the client graph
can't produce on its own: a live, whole-Canon read of "is anything
wrong" that isn't gated on the last manual `POST /api/compiler/compile`
the way `GET /api/.../diagnostics` (`compiler_service`) is. This module
covers that single read -- everything else the new dashboard needs
(Production Journey, Current Productions, Recommended Next Actions)
already exists in `production_studio` and the client-side entity graph.

`DashboardHealthResponse` is deliberately a *aggregation* of the same,
unchanged `Diagnostic` objects the real validator registry already
produces (see `dashboard_service.py`'s docstring) -- grouped by owning
entity type (for "Character Appearance -- 10 issues -- Review" style
cards, spec section 5/13) and by a coarse six-dimension breakdown (spec
section 4), never by re-deriving or re-scoring anything the validators
themselves didn't already say.
"""

from __future__ import annotations

from pydantic import BaseModel


class DashboardDiagnostic(BaseModel):
    severity: str
    code: str
    message: str
    location: str | None = None
    entity_type: str | None = None
    entity_id: str | None = None


class DashboardFindingGroup(BaseModel):
    """One "Character Appearance -- 10 issues" style card."""

    label: str
    entity_type: str | None
    count: int
    critical_count: int
    warning_count: int
    info_count: int
    sample_messages: list[str]


class DashboardDimensionScore(BaseModel):
    """One "Canon" / "Relationships" / ... breakdown row."""

    dimension: str
    critical_count: int
    warning_count: int
    info_count: int


class DashboardHealthResponse(BaseModel):
    score: int
    critical_count: int
    warning_count: int
    suggestion_count: int
    dimensions: list[DashboardDimensionScore]
    groups: list[DashboardFindingGroup]
    diagnostics: list[DashboardDiagnostic]
