"""Load a knowledge root and run the full Canon Validation Engine.

This is the domain-level entry point used by both `forge validate`
(validate-only, no compilation) and indirectly by
`ValidateCanonStage`/`FoundationCompiler` (which share the same default
validator set via `create_default_canon_validators`).
"""

from __future__ import annotations

from pathlib import Path

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.registry import (
    CanonValidatorRegistry,
    build_default_registry,
    create_default_canon_validators,
)
from numeria_forge.domain.canon.validation.report import (
    CanonValidationReport,
    ValidatorSummary,
)
from numeria_forge.domain.canon.validation.result import ValidationResult

#: Used for any validator the runner doesn't recognize -- a hand-built
#: `CanonValidator` passed directly to `CanonValidationRunner(validators=...)`
#: that was never registered anywhere (a test double, or a future
#: plugin validator run ad hoc before it's formally registered). The
#: report still needs *a* category to bucket it under; "custom" says
#: plainly that the registry has no opinion about it, rather than
#: guessing "structural" and being wrong.
_UNKNOWN_CATEGORY = "custom"


class CanonValidationRunner:
    """Load a knowledge root and validate it end to end."""

    def __init__(
        self,
        validators: tuple[CanonValidator, ...] | None = None,
        loader: CanonLoader | None = None,
        registry: CanonValidatorRegistry | None = None,
    ) -> None:
        self._validators = validators or create_default_canon_validators()
        self._loader = loader or CanonLoader()
        # Used only to look up a validator's category/display-name for
        # `ValidatorSummary` -- never to decide *which* validators run
        # (that's still exactly `self._validators`, unchanged from
        # before this registry existed). Defaults to the full default
        # registry so a custom, explicitly-passed `validators` subset
        # (e.g. `forge graph validate`'s two-validator call) still
        # resolves correct metadata for anything that IS a known,
        # registered validator.
        self._registry = registry or build_default_registry()

    def run(self, knowledge_root: Path) -> CanonValidationReport:
        canon = self._loader.load(knowledge_root)
        context = ValidationContext(canon=canon)

        results: list[ValidationResult] = [
            validator.validate(context) for validator in self._validators
        ]

        diagnostics: list[Diagnostic] = []
        summaries: list[ValidatorSummary] = []

        for result in results:
            diagnostics.extend(result.diagnostics)

            error_count = sum(
                1 for d in result.diagnostics if d.severity is Severity.ERROR
            )
            warning_count = sum(
                1 for d in result.diagnostics if d.severity is Severity.WARNING
            )

            descriptor = self._registry.get(result.validator)

            summaries.append(
                ValidatorSummary(
                    id=result.validator,
                    name=descriptor.name if descriptor else result.validator,
                    category=descriptor.category if descriptor else _UNKNOWN_CATEGORY,
                    error_count=error_count,
                    warning_count=warning_count,
                )
            )

        return CanonValidationReport(
            knowledge_root=knowledge_root,
            entity_count=len(canon),
            diagnostics=tuple(diagnostics),
            validator_summaries=tuple(summaries),
        )
