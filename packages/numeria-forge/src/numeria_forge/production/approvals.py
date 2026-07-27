"""`numeria_forge.production.approvals` -- Production Job Foundation
(v0.87.0).

Approval is *recorded*, not gated: this release has no separate
pending-approval workflow or endpoint -- the CLI/API surface only has
`execute`, not `propose` + `approve`. The act of calling `forge
production execute` or `POST .../jobs` *is* the approval, attributed
to whichever acting caller made that call. `ProductionJobApproval` is
kept as its own small value type, in its own module, per the release's
own deliverable list, so a later release that adds a real
pending-approval gate (a human reviewing a job before it's queued) can
attach a richer approval workflow around `ProductionJob` without
reshaping the job record itself -- the same "domain model before the
thing that uses it" shape this whole release takes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class ProductionJobApproval:
    approved_by: str
    approved_at: str
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "approved_by": self.approved_by,
            "approved_at": self.approved_at,
            "note": self.note,
        }

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "ProductionJobApproval":
        return ProductionJobApproval(
            approved_by=str(data["approved_by"]),
            approved_at=str(data["approved_at"]),
            note=data.get("note"),
        )
