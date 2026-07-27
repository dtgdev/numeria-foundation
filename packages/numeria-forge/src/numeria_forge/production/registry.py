"""`numeria_forge.production.registry` -- Production Job Foundation
(v0.87.0).

The action registry is a governance gate, deliberately independent of
-- but kept in sync with -- the planner. Only an `action_id` this
registry recognizes may ever become a `ProductionJob`. This is a
*narrower* question than "is this action currently available":
`is_registered()` only answers "is this a real action this system
knows how to name at all," rejecting typos and unknown strings before
a Production is even resolved. Whether a registered action is
*currently* available, blocked, or merely recommended for one specific
Production is `plan_production()`'s own live question, re-asked fresh
on every `create_job()` call (see `jobs.py`) -- this module never
caches or duplicates that answer.

Built directly from `planner.ACTION_CATALOG`, not a second
hand-maintained id list, so the two can never drift apart.
"""

from __future__ import annotations

from dataclasses import dataclass

from numeria_forge.production.planner import ACTION_CATALOG, warning_label

#: Prefix for the one dynamic action-id family the planner can emit --
#: one id per outstanding WARNING-severity diagnostic, unbounded (see
#: `planner.build_plan()`'s own warning-scan branch). Registered by
#: prefix rather than enumerated, since the full set of possible codes
#: isn't closed -- any pipeline's own diagnostic code can appear here.
_WARNING_ACTION_PREFIX = "resolve_warning:"

#: Human labels for the fixed catalog -- kept here (not re-derived
#: from `planner.py`'s own internal rule bodies) since the registry's
#: job is to describe an action_id on its own, independent of any one
#: Production's current plan.
_LABELS: dict[str, str] = {
    "resolve_story": "Resolve story requirements",
    "resolve_artwork": "Run or attach artwork workflow",
    "run_voice_workflow": "Run narration voice workflow",
    "attach_animation_direction": "Create or attach an AnimationDirection",
    "resolve_animation_errors": "Resolve animation blockers",
    "review_animation": "Review animation",
    "export_reel": "Export reel",
    "mark_production_ready": "Mark production ready",
}


@dataclass(frozen=True, slots=True)
class ActionDefinition:
    action_id: str
    label: str


def is_registered(action_id: str) -> bool:
    return action_id in ACTION_CATALOG or action_id.startswith(_WARNING_ACTION_PREFIX)


def get_action(action_id: str) -> ActionDefinition | None:
    """`None` if `action_id` isn't registered at all -- callers that
    need to reject unknown ids should check `is_registered()` first,
    or just treat `None` here as "not registered."""

    if action_id in _LABELS:
        return ActionDefinition(action_id, _LABELS[action_id])
    if action_id.startswith(_WARNING_ACTION_PREFIX):
        code = action_id[len(_WARNING_ACTION_PREFIX):]
        return ActionDefinition(action_id, f"Resolve {warning_label(code)} warning")
    return None


def registered_action_ids() -> tuple[str, ...]:
    """The fixed catalog only -- does not enumerate the unbounded
    `resolve_warning:<code>` family. Use `is_registered()` to check a
    specific id, including a warning-family one."""
    return ACTION_CATALOG
