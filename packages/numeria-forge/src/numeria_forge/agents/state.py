"""`numeria_forge.agents.state` -- Agent Foundation (v7.2.0).

`ProductionState`: the PRD's own single canonical view (§18) --
`steps[]`, `overall_status`, `percent_complete`, `next_step`,
`blockers[]` -- built entirely as a derived read over
`production.planner.ProductionPlan` / `production.models.
ResolvedProduction`. This module computes nothing `plan_production()`
/ `resolve_production()` didn't already compute; it only reshapes
their existing output into the one shape the PRD asks every future
consumer (a developer diagnostic view today; a future simple UI per
the user's own stated v7.3.0 sequencing) to read instead of each
inventing its own progress math. This is the load-bearing answer to
the PRD's own explicit warning: "do not add yet another progress
calculation."

`ProducerState` (READY/WORKING/WAITING_FOR_HUMAN/BLOCKED/
TASK_COMPLETE/READY_TO_PUBLISH/PUBLISHED) is a second, pure function
of the same `ProductionPlan` -- see `compute_producer_state()`'s own
docstring for the exact, deterministic rule table and an honest note
on the one state (`PUBLISHED`) this Foundation cannot yet reach.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from numeria_forge.agents.blocker import Blocker, blockers_from_plan
from numeria_forge.production.models import ResolvedProduction, StageState
from numeria_forge.production.planner import ProductionAction, ProductionPlan


class ProducerState(str, Enum):
    """PRD §19's own state machine. `WORKING` is deliberately never
    returned by `compute_producer_state()` (a pure function over an
    already-finished plan has no notion of "an execution is in
    flight right now") -- it exists on the enum because
    `Producer.execute_next()` sets it explicitly, synchronously,
    for the duration of one `Agent.execute()` call (see
    `producer.py`)."""

    READY = "ready"
    WORKING = "working"
    WAITING_FOR_HUMAN = "waiting_for_human"
    BLOCKED = "blocked"
    TASK_COMPLETE = "task_complete"
    READY_TO_PUBLISH = "ready_to_publish"
    PUBLISHED = "published"


@dataclass(frozen=True, slots=True)
class ProductionStep:
    """One row of `ProductionState.steps` -- a direct reshape of one
    `production.models.ProductionStage` (`scenes`/`story`/`artwork`/
    `voice`/`animation`, `production.models.STAGE_ORDER`'s own fixed
    five), never a new stage vocabulary."""

    key: str
    state: str
    diagnostic_count: int

    @classmethod
    def from_stage(cls, stage) -> "ProductionStep":
        return cls(key=stage.name, state=stage.state.value, diagnostic_count=len(stage.diagnostics))


@dataclass(frozen=True, slots=True)
class NextStep:
    """`ProductionState.next_step` -- the Producer's single arbitrated
    recommendation (PRD §14, "Producer arbitration must resolve to
    one action"), plus every other real recommendation the planner
    surfaced this run as `advisories`, so a disagreement is
    represented, never silently dropped (PRD §21). `executable=True`
    iff this is a real `available_actions` entry a registered Agent
    could run right now; `executable=False` means this is guidance
    only (a `recommended_actions` entry -- human creative work, or a
    warning worth a human's attention)."""

    action_id: str
    label: str
    reason: str
    executable: bool
    owning_domain: str | None
    advisories: tuple[ProductionAction, ...] = ()

    def to_dict(self) -> dict:
        return {
            "action_id": self.action_id,
            "label": self.label,
            "reason": self.reason,
            "executable": self.executable,
            "owning_domain": self.owning_domain,
            "advisories": [
                {"action_id": a.action_id, "label": a.label, "reason": a.reason}
                for a in self.advisories
            ],
        }


@dataclass(frozen=True, slots=True)
class ProductionState:
    """The PRD §18 canonical shape. `percent_complete` is `plan.
    completion_percent` verbatim -- `resolved.overall_percent`'s own
    "whole stages, not weighted" figure `production.models.
    ResolvedProduction.overall_percent` already computes; this module
    never recalculates it."""

    production_id: str
    overall_status: ProducerState
    percent_complete: int
    steps: tuple[ProductionStep, ...]
    next_step: NextStep | None
    blockers: tuple[Blocker, ...]

    def to_dict(self) -> dict:
        return {
            "production_id": self.production_id,
            "overall_status": self.overall_status.value,
            "percent_complete": self.percent_complete,
            "steps": [
                {"key": s.key, "state": s.state, "diagnostic_count": s.diagnostic_count}
                for s in self.steps
            ],
            "next_step": self.next_step.to_dict() if self.next_step else None,
            "blockers": [b.to_dict() for b in self.blockers],
        }


def compute_producer_state(plan: ProductionPlan) -> ProducerState:
    """Deterministic `ProducerState` from a fresh `ProductionPlan`,
    in this fixed priority order:

    1. `available_actions` non-empty and includes
       `mark_production_ready` -> `READY_TO_PUBLISH` (every stage is
       ready; the only remaining available action is the publish
       gate itself).
    2. `available_actions` non-empty (anything else available) ->
       `READY` (a registered Agent could execute real work right
       now).
    3. `recommended_actions` non-empty -> `WAITING_FOR_HUMAN` (real
       next work exists, but only a human can do it -- see
       `production.jobs`'s own "why only available_actions is
       job-eligible" reasoning).
    4. `blocked_actions` non-empty (and neither of the above true) ->
       `BLOCKED`.
    5. Nothing available, recommended, or blocked -> `TASK_COMPLETE`.

    `PUBLISHED` is never returned by this function: no field on the
    `Production` entity's own Canon schema records "this has been
    published" as a durable fact `plan_production()` could read (the
    same gap `production.handlers`'s own v0.89.0 docstring already
    names for why `mark_production_ready` has no real handler --
    `production.release.release_book()`, v5.0.0, *does* now write a
    real `release`/`release_history` block, but nothing in `production.
    models`/`production.planner` reads it back into stage/plan state
    yet). Claiming `PUBLISHED` is reachable here would be exactly the
    kind of fabricated state this Foundation's own "no agent theater"
    rule exists to prevent -- `READY_TO_PUBLISH` is this function's
    honest terminal state for a fully-ready Production today. See
    `docs/architecture/AGENT_FOUNDATION.md`'s "Declined" section."""

    available = {a.action_id for a in plan.available_actions}
    if "mark_production_ready" in available:
        return ProducerState.READY_TO_PUBLISH
    if available:
        return ProducerState.READY
    if plan.recommended_actions:
        return ProducerState.WAITING_FOR_HUMAN
    if plan.blocked_actions:
        return ProducerState.BLOCKED
    return ProducerState.TASK_COMPLETE


def _next_step_from_plan(plan: ProductionPlan, owning_domain_of) -> NextStep | None:
    """The single arbitrated next step: the first `available_actions`
    entry if any exist (real, job-eligible work -- `build_plan()`'s
    own construction order already prioritizes review before export
    before publish), else the first `recommended_actions` entry
    (guidance only). Every other `recommended_actions` entry (if the
    chosen step came from `available_actions`) rides along as
    `advisories` -- never dropped."""

    if plan.available_actions:
        primary = plan.available_actions[0]
        return NextStep(
            action_id=primary.action_id,
            label=primary.label,
            reason=primary.reason,
            executable=True,
            owning_domain=owning_domain_of(primary.action_id),
            advisories=plan.recommended_actions,
        )
    if plan.recommended_actions:
        primary = plan.recommended_actions[0]
        return NextStep(
            action_id=primary.action_id,
            label=primary.label,
            reason=primary.reason,
            executable=False,
            owning_domain=owning_domain_of(primary.action_id),
            advisories=plan.recommended_actions[1:],
        )
    return None


def build_production_state(
    production_id: str,
    plan: ProductionPlan,
    resolved: ResolvedProduction,
    *,
    owning_domain_of,
) -> ProductionState:
    """Assemble the canonical `ProductionState` from one fresh
    `(plan, resolved)` pair -- both already produced by
    `plan_production()`'s own single Canon read this Producer run
    (see `producer.py`). `owning_domain_of` is a
    `Callable[[str], str | None]` -- typically `AgentRegistry.
    by_capability(action_id)` composed with `.domain` -- passed in
    rather than imported, so this module stays free of any dependency
    on `AgentRegistry`/concrete Agents (a pure state-shaping module,
    the same separation `production.models`/`production.planner`
    already keep from `production.jobs`)."""

    return ProductionState(
        production_id=production_id,
        overall_status=compute_producer_state(plan),
        percent_complete=plan.completion_percent,
        steps=tuple(ProductionStep.from_stage(stage) for stage in resolved.stages),
        next_step=_next_step_from_plan(plan, owning_domain_of),
        blockers=blockers_from_plan(plan),
    )
