"""The validation report produced by `forge validate` / CanonValidationRunner."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from numeria_forge.diagnostics import Diagnostic, Severity

if TYPE_CHECKING:
    from numeria_forge.domain.canon.validation.registry import CanonValidatorRegistry
    from numeria_forge.domain.canon.validation.result import ValidationResult


#: Used for any validator a registry doesn't recognize -- a hand-built
#: `CanonValidator` run directly, never formally registered. A summary
#: still needs *a* category to bucket it under; "custom" says plainly
#: that the registry has no opinion about it, rather than guessing
#: "structural" and being wrong. (v0.35.0 -- "Diagnostics": moved here
#: from `runner.py` so `ValidateCanonStage` can share the exact same
#: fallback instead of re-deciding it.)
UNKNOWN_VALIDATOR_CATEGORY = "custom"


@dataclass(frozen=True, slots=True)
class ValidatorSummary:
    """One validator's contribution to a `CanonValidationReport` --
    the per-validator/per-category breakdown a flat `diagnostics` list
    can't answer on its own ("which category produced the most
    warnings," "did the creative validators find anything"). Built by
    `CanonValidationRunner` from each `ValidationResult` plus the
    matching `ValidatorDescriptor`'s metadata (v0.21.0 -- "Canon
    Validator Registry"), not stored on `Diagnostic` itself -- a
    diagnostic's `code` already identifies which validator produced
    it, so duplicating category/name onto every individual diagnostic
    would just be redundant with this one summary per validator.
    """

    id: str
    name: str
    category: str
    error_count: int
    warning_count: int


#: Sort order for format_human_readable() -- errors first, so a long
#: diagnostics list doesn't bury the findings that actually block a
#: build under interleaved warnings/info in raw producer order.
#: Display-only: to_dict()/to_json() keep producer (stage-execution)
#: order, which is itself meaningful and which existing consumers may
#: reasonably depend on.
_SEVERITY_DISPLAY_ORDER = {Severity.ERROR: 0, Severity.WARNING: 1, Severity.INFO: 2}


def sorted_diagnostics_for_display(
    diagnostics: "list[Diagnostic] | tuple[Diagnostic, ...]",
) -> tuple[Diagnostic, ...]:
    """Errors before warnings before info; stable within a severity
    tier by (code, location) so same-code findings group together
    instead of interleaving in raw producer order. v0.35.0 --
    "Diagnostics"."""

    return tuple(
        sorted(
            diagnostics,
            key=lambda d: (
                _SEVERITY_DISPLAY_ORDER.get(d.severity, 3),
                d.code,
                str(d.location) if d.location is not None else "",
            ),
        )
    )


def format_validator_breakdown(
    validator_summaries: "tuple[ValidatorSummary, ...]",
) -> list[str]:
    """Lines summarizing which validators actually found something,
    for format_human_readable() -- empty (nothing to show) when there
    are no summaries, or every summary is clean. v0.35.0 --
    "Diagnostics": the category/validator breakdown
    `CanonValidationReport`/`CompilationReport` compute (`category_summary()`,
    `validator_summaries`) was previously only visible via `--json`;
    a human running `forge validate`/`forge compile` in a terminal saw
    none of it."""

    with_findings = [
        summary
        for summary in validator_summaries
        if summary.error_count or summary.warning_count
    ]

    if not with_findings:
        return []

    lines = ["Validators with findings:"]

    for summary in with_findings:
        lines.append(
            f"  - {summary.name} ({summary.category}): "
            f"{summary.error_count} error(s), {summary.warning_count} warning(s)"
        )

    return lines


def summarize_validation_results(
    results: "list[ValidationResult] | tuple[ValidationResult, ...]",
    registry: "CanonValidatorRegistry",
) -> tuple[ValidatorSummary, ...]:
    """Build one `ValidatorSummary` per `ValidationResult`, looking up
    each validator's display name/category from `registry`.

    v0.35.0 -- "Diagnostics": extracted from `CanonValidationRunner.run()`
    so `ValidateCanonStage` (the `forge compile` path) can build the
    identical per-validator/per-category breakdown that `forge
    validate` has had since v0.21.0, instead of discarding the
    per-validator structure the moment `execute()` flattens results
    into `context.diagnostics`.
    """

    summaries: list[ValidatorSummary] = []

    for result in results:
        error_count = sum(
            1 for d in result.diagnostics if d.severity is Severity.ERROR
        )
        warning_count = sum(
            1 for d in result.diagnostics if d.severity is Severity.WARNING
        )

        descriptor = registry.get(result.validator)

        summaries.append(
            ValidatorSummary(
                id=result.validator,
                name=descriptor.name if descriptor else result.validator,
                category=(
                    descriptor.category
                    if descriptor
                    else UNKNOWN_VALIDATOR_CATEGORY
                ),
                error_count=error_count,
                warning_count=warning_count,
            )
        )

    return tuple(summaries)


@dataclass(frozen=True, slots=True)
class CanonValidationReport:
    """Answers: is this canon internally consistent?"""

    knowledge_root: Path
    entity_count: int
    diagnostics: tuple[Diagnostic, ...]
    #: Empty by default -- `CanonValidationReport` predates
    #: `ValidatorSummary` (v0.14.0 vs. v0.21.0), and every existing
    #: construction site (tests, `build_reports.py`) that only cares
    #: about the flat diagnostics list keeps working unchanged.
    validator_summaries: tuple[ValidatorSummary, ...] = field(default_factory=tuple)

    @property
    def errors(self) -> tuple[Diagnostic, ...]:
        return tuple(
            d for d in self.diagnostics if d.severity is Severity.ERROR
        )

    @property
    def warnings(self) -> tuple[Diagnostic, ...]:
        return tuple(
            d for d in self.diagnostics if d.severity is Severity.WARNING
        )

    @property
    def success(self) -> bool:
        """True when the canon has no ERROR-severity diagnostics.

        Warnings do not block a build -- only errors do.
        """

        return len(self.errors) == 0

    def to_dict(self) -> dict:
        return {
            "knowledge_root": str(self.knowledge_root),
            "entity_count": self.entity_count,
            "success": self.success,
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "diagnostics": [
                {
                    "severity": diagnostic.severity.value,
                    "code": diagnostic.code,
                    "message": diagnostic.message,
                    "location": (
                        str(diagnostic.location)
                        if diagnostic.location is not None
                        else None
                    ),
                }
                for diagnostic in self.diagnostics
            ],
            # v0.21.0 ("Canon Validator Registry") -- per-validator and
            # per-category breakdown, for the CLI and Studio to render
            # without having to re-derive it from the flat diagnostics
            # list by parsing each diagnostic's `code`.
            "validators": [
                {
                    "id": summary.id,
                    "name": summary.name,
                    "category": summary.category,
                    "error_count": summary.error_count,
                    "warning_count": summary.warning_count,
                }
                for summary in self.validator_summaries
            ],
            "categories": self.category_summary(),
        }

    def category_summary(self) -> dict[str, dict[str, int]]:
        """`{category: {"error_count": N, "warning_count": N}}`, one
        entry per distinct category present in `validator_summaries`,
        in first-seen order."""

        summary: dict[str, dict[str, int]] = {}

        for validator_summary in self.validator_summaries:
            bucket = summary.setdefault(
                validator_summary.category, {"error_count": 0, "warning_count": 0}
            )
            bucket["error_count"] += validator_summary.error_count
            bucket["warning_count"] += validator_summary.warning_count

        return summary

    def to_json(self, *, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    def format_human_readable(self) -> str:
        lines = [
            f"Validated {self.entity_count} canonical entities under "
            f"{self.knowledge_root}",
            "",
        ]

        if not self.diagnostics:
            lines.append("Canon is internally consistent. No issues found.")
            return "\n".join(lines)

        # v0.35.0 -- "Diagnostics": surface the per-validator breakdown
        # this report already computes, before the flat diagnostics
        # list -- previously only visible via --json.
        breakdown = format_validator_breakdown(self.validator_summaries)

        if breakdown:
            lines.extend(breakdown)
            lines.append("")

        for diagnostic in sorted_diagnostics_for_display(self.diagnostics):
            location = (
                f" ({diagnostic.location})"
                if diagnostic.location is not None
                else ""
            )

            lines.append(
                f"[{diagnostic.severity.value.upper()}] "
                f"{diagnostic.code}: {diagnostic.message}{location}"
            )

        lines.append("")
        lines.append(
            f"{len(self.errors)} error(s), {len(self.warnings)} warning(s)."
        )
        lines.append(
            "Canon is internally consistent."
            if self.success
            else "Canon is NOT internally consistent."
        )

        return "\n".join(lines)
