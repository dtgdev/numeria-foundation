"""Request/response models for `/api/galaxies` (Task 2 -- "Galaxy Canon
System"). Read-only browse of every `Galaxy` Canon record plus its
live-computed `exploration_state` (Active/Emerging/Unexplored, see
`numeria_forge.galaxy.resolver.compute_exploration_state()`), and the
three governance actions the PRD names -- Approve, Publish, and
create-a-Revision -- mirroring `CharacterAppearance`'s own
Save/Approve/Publish/Create-Revision Studio shape (NUM-APPEAR-001),
scaled down to Galaxy's own three-status DRAFT/APPROVED/PUBLISHED
vocabulary (no Studio-side editing of governed fields yet -- Galaxy
content today is authored directly in `entity.yaml`, per this
release's scope; the workflow actions below are what a governance
reviewer needs).
"""

from __future__ import annotations

from pydantic import BaseModel


class GalaxySummaryModel(BaseModel):
    galaxy_id: str
    slug: str
    name: str
    display_name: str
    status: str
    exploration_state: str
    version: str


class GalaxyDetailModel(BaseModel):
    galaxy_id: str
    slug: str
    name: str
    display_name: str
    description: str
    branch: str
    primary_color: str
    secondary_color: str
    camera_anchor_x: float | None
    camera_anchor_y: float | None
    default_zoom: float | None
    created: str
    constellations: list[str]
    future_expansion: list[str]
    status: str
    exploration_state: str
    version: str
    previous_revision_id: str | None = None
    #: `GalaxyValidator`'s own diagnostics for this one entity --
    #: unrecognized status, missing governed fields on a non-draft
    #: record, dangling revision pointer, duplicate slug.
    validation_warnings: list[str] = []
