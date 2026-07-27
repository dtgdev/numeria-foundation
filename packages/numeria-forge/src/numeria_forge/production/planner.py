"""`plan_production()` -- Producer Planning Foundation (v0.86.0).

Given a `ResolvedProduction` (v0.85.0's own status board), calculate
the valid next actions -- deterministically, from `STAGE_ORDER` and
each stage's `StageState`, never from an LLM. This module is the
"deterministic planning contract" the spec explicitly wants in place
*before* an autonomous AI Producer (deferred to a later release) is
allowed to operate on top of it: "AI may propose. The governed
production system decides what is valid."

Nothing here executes an action, calls a provider, or touches the
Canon. `plan_production()` reads the same `ResolvedProduction` the
Dashboard already renders and returns a `ProductionPlan` -- a second,
purely-derived view over the exact same data, the same "one resolver,
several read-only views" shape `ResolvedAnimationManifest` and
`ResolvedProduction` themselves already are.

Rule table (from the spec, verbatim intent):

    Story incomplete    -> resolve story requirements
    Artwork missing     -> run or attach artwork workflow
    Voice missing       -> run narration voice workflow
    Animation missing   -> create or attach an AnimationDirection
    Animation warning   -> resolve the specific warning

A "Book missing" rule is also named in the spec's table, but
`resolve_production()` itself already raises `ProductionResolutionError`
before a `ResolvedProduction` can even exist if the `book` pointer
doesn't resolve -- so that rule is documented here for completeness
but is not reachable through `plan_production()`; a caller sees the
resolution error first, the same way a broken `book` pointer already
short-circuits `resolve_production()` before this module is ever
reached.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.knowledge.query import KnowledgeQuery
from numeria_forge.production.models import (
    ResolvedProduction,
    STAGE_ORDER,
    StageState,
)
from numeria_forge.production.resolver import resolve_production


@dataclass(frozen=True, slots=True)
class ProductionAction:
    """One entry in a `ProductionPlan`'s recommended/available/blocked
    lists -- always carries a human-readable `reason`, per the spec's
    own explainability requirement ("Every recommendation should say
    why it exists")."""

    action_id: str
    label: str
    reason: str


#: Remediation action for each of the first three stages when they
#: aren't yet READY -- fixed per the spec's own rule table, not
#: derived from anything configurable.
_STAGE_REMEDIATION: dict[str, tuple[str, str]] = {
    "story": ("resolve_story", "Resolve story requirements"),
    "artwork": ("resolve_artwork", "Run or attach artwork workflow"),
    "voice": ("run_voice_workflow", "Run narration voice workflow"),
}

#: v0.87.0 -- "Production Job Foundation": the fixed catalog of every
#: action_id this rule engine can ever place into recommended_actions/
#: available_actions/blocked_actions, excluding the dynamic
#: `resolve_warning:<code>` family (one id per outstanding warning
#: diagnostic, unbounded -- `production.registry` handles that prefix
#: separately). Exported so `production.registry` has one source of
#: truth for "is this a real action" instead of a second,
#: hand-maintained list that could silently drift from the rules
#: below.
ACTION_CATALOG: tuple[str, ...] = (
    "resolve_story",
    "resolve_artwork",
    "run_voice_workflow",
    "attach_animation_direction",
    "resolve_animation_errors",
    "review_animation",
    "export_reel",
    "mark_production_ready",
)


def _stage_label(name: str) -> str:
    return name[:1].upper() + name[1:]


def _first_error_message(diagnostics: tuple[Diagnostic, ...], fallback: str) -> str:
    for diagnostic in diagnostics:
        if diagnostic.severity == Severity.ERROR:
            return diagnostic.message
    return fallback


def warning_label(code: str) -> str:
    """`"animation.missing-music"` -> `"missing music"` -- the same
    transform the spec's own worked example uses ("Resolve missing
    music warning" from `animation.missing-music`). Public (not
    prefixed `_`) as of v0.87.0 so `production.registry` can build the
    same human label for a `resolve_warning:<code>` action id without
    re-deriving the transform itself."""
    suffix = code.rsplit(".", 1)[-1]
    return suffix.replace("-", " ")


def build_plan(resolved: ResolvedProduction) -> "ProductionPlan":
    """Pure function: `ResolvedProduction` in, `ProductionPlan` out.
    No I/O, no Canon access -- everything it needs is already on
    `resolved`. Kept separate from `plan_production()` (which does
    the resolving) the same way `resolve_animation()`'s internal
    helpers are kept separate from its top-level entry point, so the
    rules themselves are testable against a hand-built
    `ResolvedProduction` without a real Canon.
    """

    stages_by_name = {stage.name: stage for stage in resolved.stages}
    first_incomplete = next(
        (stages_by_name[name] for name in STAGE_ORDER if stages_by_name[name].state != StageState.READY),
        None,
    )

    recommended: list[ProductionAction] = []
    available: list[ProductionAction] = []
    blocked: list[ProductionAction] = []

    if first_incomplete is not None:
        if first_incomplete.name in _STAGE_REMEDIATION:
            action_id, label = _STAGE_REMEDIATION[first_incomplete.name]
            reason = _first_error_message(
                first_incomplete.diagnostics,
                f"{_stage_label(first_incomplete.name)} is not yet ready.",
            )
            recommended.append(ProductionAction(action_id, label, reason))
        elif first_incomplete.name == "animation":
            if first_incomplete.state == StageState.NOT_STARTED:
                upstream_ready = all(
                    stages_by_name[name].state == StageState.READY
                    for name in STAGE_ORDER
                    if name != "animation"
                )
                reason = (
                    "Production references a ready Book, but no "
                    "AnimationDirection is attached."
                    if upstream_ready
                    else "No AnimationDirection is attached yet."
                )
                recommended.append(
                    ProductionAction(
                        "attach_animation_direction",
                        "Create or attach an AnimationDirection",
                        reason,
                    )
                )
            else:
                reason = _first_error_message(
                    first_incomplete.diagnostics, "Animation is not yet ready."
                )
                recommended.append(
                    ProductionAction("resolve_animation_errors", "Resolve animation blockers", reason)
                )
    else:
        # Every stage is READY -- surface the first outstanding
        # WARNING-severity diagnostic (if any), in STAGE_ORDER, as the
        # single recommended action. Matches the spec's own worked
        # example exactly: an animation.missing-music WARNING becomes
        # "Resolve missing music warning."
        for name in STAGE_ORDER:
            warning = next(
                (d for d in stages_by_name[name].diagnostics if d.severity == Severity.WARNING),
                None,
            )
            if warning is not None:
                recommended.append(
                    ProductionAction(
                        f"resolve_warning:{warning.code}",
                        f"Resolve {warning_label(warning.code)} warning",
                        warning.message,
                    )
                )
                break

    animation_stage = stages_by_name["animation"]
    #: `resolve_production()`'s animation resolver returns NOT_STARTED
    #: exactly when the Production has no `animation_direction`
    #: pointer at all (see `_resolve_animation_stage()`) -- so
    #: "an AnimationDirection is attached" is fully recoverable from
    #: `state != NOT_STARTED`, with no need to re-read the raw Canon
    #: entity here.
    direction_attached = animation_stage.state != StageState.NOT_STARTED

    if direction_attached:
        available.append(
            ProductionAction(
                "review_animation",
                "Review animation",
                "An AnimationDirection is attached and can be reviewed.",
            )
        )

    if animation_stage.state == StageState.READY:
        available.append(
            ProductionAction("export_reel", "Export reel", "Animation is ready to export.")
        )
    else:
        blocked.append(
            ProductionAction(
                "export_reel",
                "Export reel",
                f"Animation is not ready ({animation_stage.state.value}).",
            )
        )

    if resolved.overall_ready:
        available.append(
            ProductionAction(
                "mark_production_ready",
                "Mark production ready",
                "All stages are ready.",
            )
        )
    else:
        blocked.append(
            ProductionAction(
                "mark_production_ready",
                "Mark production ready",
                "Not all stages are ready yet.",
            )
        )

    current_stage = first_incomplete.name if first_incomplete is not None else STAGE_ORDER[-1]

    all_diagnostics = tuple(resolved.graph_diagnostics) + tuple(
        d for stage in resolved.stages for d in stage.diagnostics
    )

    return ProductionPlan(
        production_id=resolved.production_id,
        current_stage=current_stage,
        completion_percent=resolved.overall_percent,
        recommended_actions=tuple(recommended),
        available_actions=tuple(available),
        blocked_actions=tuple(blocked),
        diagnostics=all_diagnostics,
    )


@dataclass(frozen=True, slots=True)
class ProductionPlan:
    """A resolved, derived result -- not a new Canon entity, per the
    spec's own framing. `diagnostics` is every diagnostic from the
    underlying `ResolvedProduction` (graph-level plus every stage's
    own), flattened, so a caller has full context without a second
    fetch."""

    production_id: str
    current_stage: str
    completion_percent: int
    recommended_actions: tuple[ProductionAction, ...]
    available_actions: tuple[ProductionAction, ...]
    blocked_actions: tuple[ProductionAction, ...]
    diagnostics: tuple[Diagnostic, ...]


def plan_production(
    production_id: str,
    *,
    query: KnowledgeQuery,
    compiled_root: Path,
    music_root: Path | None = None,
) -> ProductionPlan:
    """Resolve `production_id` (via `resolve_production()`, unchanged)
    and turn the result into a `ProductionPlan`. Raises
    `ProductionResolutionError` under exactly the same conditions
    `resolve_production()` itself does -- this function adds no new
    failure modes."""

    resolved = resolve_production(
        production_id, query=query, compiled_root=compiled_root, music_root=music_root
    )
    return build_plan(resolved)
