"""Compiler stage: the Validation Engine."""

from __future__ import annotations

from numeria_forge.compiler.context import CompilerContext
from numeria_forge.compiler.stage import CompilerStage
from numeria_forge.domain.canon.validation import (
    CanonValidator,
    CanonValidatorRegistry,
    ValidationContext,
    ValidationResult,
    build_default_registry,
    create_default_canon_validators,
    summarize_validation_results,
)


class ValidateCanonStage(CompilerStage):
    """Run every canon validator and record diagnostics.

    Requires ``context.loaded_canon`` to already be set (run
    :class:`~numeria_forge.compiler.stages.load_canon.LoadCanonStage`
    first).
    """

    def __init__(
        self,
        validators: tuple[CanonValidator, ...] | None = None,
        registry: CanonValidatorRegistry | None = None,
    ) -> None:
        self._validators = validators or create_default_canon_validators()
        # v0.35.0 -- "Diagnostics": used only to look up each
        # validator's category/display-name for `ValidatorSummary`,
        # the same way `CanonValidationRunner` already does for
        # `forge validate` -- never to decide which validators run
        # (still exactly `self._validators`, unchanged). Defaults to
        # the full default registry so a custom, explicitly-passed
        # `validators` subset still resolves correct metadata for
        # anything that IS a known, registered validator.
        self._registry = registry or build_default_registry()

    @property
    def name(self) -> str:
        return "validate-canon"

    def execute(self, context: CompilerContext) -> CompilerContext:
        if context.loaded_canon is None:
            raise RuntimeError(
                "ValidateCanonStage requires context.loaded_canon to be "
                "set; run LoadCanonStage first."
            )

        validation_context = ValidationContext(canon=context.loaded_canon)

        results: list[ValidationResult] = [
            validator.validate(validation_context) for validator in self._validators
        ]

        for result in results:
            context.diagnostics.extend(result.diagnostics)

        # v0.35.0 -- "Diagnostics": preserve per-validator/per-category
        # structure onto context (and therefore CompilationReport)
        # instead of losing it the moment results are flattened into
        # context.diagnostics above -- the same breakdown `forge
        # validate`'s CanonValidationReport has had since v0.21.0, now
        # also available on the `forge compile` path.
        context.validator_summaries.extend(
            summarize_validation_results(results, self._registry)
        )

        return context
