"""The validation report produced by `forge validate` / CanonValidationRunner."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from numeria_forge.diagnostics import Diagnostic, Severity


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

        for diagnostic in self.diagnostics:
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
