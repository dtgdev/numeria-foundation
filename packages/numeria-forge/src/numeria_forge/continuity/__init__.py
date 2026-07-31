"""`numeria_forge.continuity` -- Character Identity Consistency for
Production (v1.16.0). Where `numeria_forge.quality` verifies that a
generated `ArtworkTake` satisfies its own technical/provenance
contract, this package verifies something different and independent:
that every recurring Character *still looks like themselves* across
the takes generated for them -- "One result must never overwrite or
hide the other," per the release's own "Evaluation Model" section.
`identity_evaluation:` is always its own block on a take, alongside
(never inside, never merged with) `quality:`.

This evaluator is, by deliberate design, exactly as structural and
provenance-based as the Quality evaluator already is: this Foundation
has no pixel-level computer-vision capability, so this package never
fabricates a "character-consistency percentage" by looking at the
generated image itself. What it *can* honestly measure: whether a
candidate take was generated from the same `CharacterAppearance`
record (diffed field-by-field over the existing Character Identity
Lock Rule's own locked-trait vocabulary -- `numeria_forge.appearance.
identity_lock.IDENTITY_DEFINING_FIELDS`/`IDENTITY_DEFINING_DIVERSITY_FIELDS`,
never a new, separate trait list) that currently governs that
Character's identity, resolved through the spec's own four-tier
Identity Reference Resolution order. See docs/architecture/
CHARACTER_IDENTITY_CONSISTENCY.md's "Known Evaluator Limitations"
section for the full accounting of what this evaluator cannot detect
(true pixel-level generation drift within a single, unchanged
Appearance record).

Package layout, mirroring `numeria_forge.quality`'s own:
- `model` -- status vocabulary, `DriftEntry`, `CharacterIdentityResult`,
  `ContinuityReport`, `rollup_take_status()`.
- `resolver` -- `resolve_character_continuity_profile()`, the governed
  `CharacterContinuityProfile` normalizer.
- `reference` -- `resolve_identity_reference()`, the spec's own
  four-tier Identity Reference Resolution order.
- `evaluator` -- `evaluate_character_identity()`, the pure per-Character
  structural comparison.
- `diagnostics` -- the eight stable spec diagnostic codes plus the
  per-trait drift code family.
- `take` -- `evaluate_take_identity()`/`record_manual_identity_override()`,
  the pipeline-facing, Canon-reading/writing entry points.
"""

from __future__ import annotations

from numeria_forge.continuity.diagnostics import (
    BLOCKS_PUBLICATION_CODE,
    EVALUATION_SKIPPED_CODE,
    EVALUATOR_ERROR_CODE,
    IDENTITY_DRIFT_CODE,
    IDENTITY_SCORE_LOW_CODE,
    OVERRIDE_REQUIRED_CODE,
    PROFILE_INVALID_CODE,
    REFERENCE_MISSING_CODE,
    build_character_diagnostics,
    build_take_diagnostics,
    drift_code_for_trait,
)
from numeria_forge.continuity.evaluator import evaluate_character_identity
from numeria_forge.continuity.model import (
    CONTINUITY_EVALUATOR_VERSION,
    EVALUATION_ERROR,
    FAILED,
    NEEDS_REVIEW,
    OVERRIDDEN,
    PASSED,
    SKIPPED,
    CharacterIdentityResult,
    ContinuityReport,
    DriftEntry,
    build_error_report,
    rollup_take_status,
)
from numeria_forge.continuity.reference import (
    SOURCE_DEFAULT_APPEARANCE,
    SOURCE_IDENTITY_REFERENCE_ARTWORK,
    SOURCE_PRODUCER_SELECTED,
    SOURCE_REFERENCE_SET,
    ResolvedIdentityReference,
    resolve_identity_reference,
)
from numeria_forge.continuity.resolver import (
    ALLOWED_LOCKED_TRAITS,
    CONTINUITY_RESOLVER_VERSION,
    ContinuityProfileResolutionError,
    ResolvedCharacterContinuityProfile,
    default_continuity_profile_id,
    resolve_character_continuity_profile,
)
from numeria_forge.continuity.take import (
    ArtworkIdentityEvaluationError,
    ParticipatingCharacter,
    evaluate_take_identity,
    participating_characters_for_take,
    record_manual_identity_override,
)

__all__ = [
    "ALLOWED_LOCKED_TRAITS",
    "BLOCKS_PUBLICATION_CODE",
    "CONTINUITY_EVALUATOR_VERSION",
    "CONTINUITY_RESOLVER_VERSION",
    "EVALUATION_ERROR",
    "EVALUATION_SKIPPED_CODE",
    "EVALUATOR_ERROR_CODE",
    "FAILED",
    "IDENTITY_DRIFT_CODE",
    "IDENTITY_SCORE_LOW_CODE",
    "NEEDS_REVIEW",
    "OVERRIDDEN",
    "OVERRIDE_REQUIRED_CODE",
    "PASSED",
    "PROFILE_INVALID_CODE",
    "REFERENCE_MISSING_CODE",
    "SKIPPED",
    "SOURCE_DEFAULT_APPEARANCE",
    "SOURCE_IDENTITY_REFERENCE_ARTWORK",
    "SOURCE_PRODUCER_SELECTED",
    "SOURCE_REFERENCE_SET",
    "ArtworkIdentityEvaluationError",
    "CharacterIdentityResult",
    "ContinuityProfileResolutionError",
    "ContinuityReport",
    "DriftEntry",
    "ParticipatingCharacter",
    "ResolvedCharacterContinuityProfile",
    "ResolvedIdentityReference",
    "build_character_diagnostics",
    "build_error_report",
    "build_take_diagnostics",
    "default_continuity_profile_id",
    "drift_code_for_trait",
    "evaluate_character_identity",
    "evaluate_take_identity",
    "participating_characters_for_take",
    "record_manual_identity_override",
    "resolve_character_continuity_profile",
    "resolve_identity_reference",
    "rollup_take_status",
]
