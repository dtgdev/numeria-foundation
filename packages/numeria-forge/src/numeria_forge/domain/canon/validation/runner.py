"""Load a knowledge root and run the full Canon Validation Engine.

This is the domain-level entry point used by both `forge validate`
(validate-only, no compilation) and indirectly by
`ValidateCanonStage`/`FoundationCompiler` (which share the same default
validator set via `create_default_canon_validators`).
"""

from __future__ import annotations

from pathlib import Path

from numeria_forge.diagnostics import Diagnostic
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
    summarize_validation_results,
)
from numeria_forge.domain.canon.validation.result import ValidationResult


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

        diagnostics: list[Diagnostic] = [
            diagnostic for result in results for diagnostic in result.diagnostics
        ]

        # v0.35.0 -- "Diagnostics": shared with ValidateCanonStage
        # (the forge compile path) via summarize_validation_results,
        # instead of two copies of the same summarization logic.
        summaries = summarize_validation_results(results, self._registry)

        return CanonValidationReport(
            knowledge_root=knowledge_root,
            entity_count=len(canon),
            diagnostics=tuple(diagnostics),
            validator_summaries=summaries,
        )
