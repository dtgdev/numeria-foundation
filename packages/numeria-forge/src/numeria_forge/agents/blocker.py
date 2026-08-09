"""`numeria_forge.agents.blocker` -- Agent Foundation (v7.2.0).

`Blocker` is the PRD's own formal model (§11) for "something is
stopping progress, and here is why" -- built directly from
`production.planner.ProductionPlan.blocked_actions`, one `Blocker`
per `ProductionAction` the planner already computed. No new blocking
logic exists anywhere in this module: `plan_production()` remains the
sole authority on what's blocked and why (PRD §10's own "workflow
next-step selection remains deterministic" acceptance criterion,
unchanged by this release).

A second, distinct kind of "not proceeding right now" exists in this
Foundation and deliberately is *not* modeled as a `Blocker`:
`recommended_actions` (a Scene that still needs to be written, a
warning worth resolving) name real next work, but nothing is stopping
that work from happening -- a human simply hasn't done it yet. Folding
those into `blockers` would misrepresent ordinary pending creative
work as a system fault. `state.py`'s `ProductionState.next_step`
carries that guidance instead; see its own docstring.
"""

from __future__ import annotations

from dataclasses import dataclass

from numeria_forge.production.planner import ProductionAction, ProductionPlan


@dataclass(frozen=True, slots=True)
class Blocker:
    action_id: str
    label: str
    reason: str

    def to_dict(self) -> dict:
        return {"action_id": self.action_id, "label": self.label, "reason": self.reason}

    @classmethod
    def from_action(cls, action: ProductionAction) -> "Blocker":
        return cls(action_id=action.action_id, label=action.label, reason=action.reason)


def blockers_from_plan(plan: ProductionPlan) -> tuple[Blocker, ...]:
    """Every currently-blocked action in `plan`, as `Blocker`s, in
    the same order `plan_production()` itself produced them --
    `build_plan()`'s own construction order (animation review/export
    checked before `mark_production_ready`), never re-sorted here."""

    return tuple(Blocker.from_action(action) for action in plan.blocked_actions)
