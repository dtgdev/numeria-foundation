"""Request/response models for `/api/constellations` (Task 3 --
"Constellation Framework"). Mirrors `app.models.galaxy`'s own shape --
read-only browse of every `Constellation` Canon record, plus the three
governance actions (Approve/Publish/Create-Revision) every
Bible-pattern type in this table gets, scaled to Constellation's own
Galaxy-scoped structure (each record carries a `galaxy` pointer back
to its parent Galaxy's `slug`).
"""

from __future__ import annotations

from pydantic import BaseModel


class ConstellationSummaryModel(BaseModel):
    constellation_id: str
    slug: str
    galaxy: str
    name: str
    display_name: str
    status: str
    version: str


class ConstellationDetailModel(BaseModel):
    constellation_id: str
    slug: str
    galaxy: str
    name: str
    display_name: str
    description: str
    camera_anchor_x: float | None
    camera_anchor_y: float | None
    created: str
    themes: list[str]
    status: str
    version: str
    previous_revision_id: str | None = None
    #: `ConstellationValidator`'s own diagnostics for this one entity.
    validation_warnings: list[str] = []
