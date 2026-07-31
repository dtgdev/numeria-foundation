"""`numeria_forge.quality` -- the Artwork Quality Gate Foundation
(v1.4.0). Where every prior artwork-governance release
(`numeria_forge.style`, `numeria_forge.appearance`,
`numeria_forge.composition`) teaches Numeria *what to generate* (a
governed creative brief -- style, character appearance, scene
composition, folded into the prompt a provider renders against), this
package teaches Numeria *how to verify what it generated*: an
`ArtworkQualityProfile` is Canon's governed production contract -- the
minimum resolution, allowed output formats, and required provenance
(Style/Appearance/Composition Bible ids, prompt checksum, output
checksum) a generated `ArtworkTake` must satisfy.

Deliberately NOT a creative-brief ingredient: `numeria_forge.artwork.
prompt` never imports this package, and no `ArtworkQualityProfile`
field is ever folded into prompt text. This package's own
`evaluate()` (`numeria_forge.quality.evaluator`) runs strictly *after*
generation, over an already-produced take's own recorded data --
"Numeria verifying that the generated artifact satisfies the
production contract," never "Numeria judging whether the art is good."

See docs/architecture/ARTWORK_QUALITY_GATE.md.
"""

from __future__ import annotations

from numeria_forge.quality.diagnostics import (
    QUALITY_CHECK_FAILED_CODE,
    QUALITY_DIMENSIONS_MISMATCH_CODE,
    QUALITY_EVALUATOR_ERROR_CODE,
    QUALITY_FAILED_PARENT_CODE,
    QUALITY_FORMAT_MISMATCH_CODE,
    QUALITY_OUTPUT_UNSUPPORTED_CODE,
    QUALITY_PROFILE_INVALID_CODE,
    QUALITY_REFERENCE_MISSING_CODE,
    QUALITY_THRESHOLD_NOT_MET_CODE,
    build_check_diagnostics,
    build_evaluator_error_diagnostic,
    build_profile_invalid_diagnostic,
    diagnostic_family_for_check,
)
from numeria_forge.quality.evaluator import (
    ERROR,
    FAIL,
    PASS,
    QUALITY_EVALUATOR_VERSION,
    WARNING,
    QualityCheck,
    QualityReport,
    build_error_report,
    evaluate,
)
from numeria_forge.quality.resolver import (
    QUALITY_RESOLVER_VERSION,
    QualityProfileResolutionError,
    ResolvedArtworkQualityProfile,
    default_artwork_quality_profile_id,
    resolve_artwork_quality_profile,
)
from numeria_forge.quality.take import (
    ArtworkQualityEvaluationError,
    evaluate_artwork_take,
    record_manual_quality_review,
    take_kind_for,
)

__all__ = [
    "ERROR",
    "FAIL",
    "PASS",
    "WARNING",
    "QUALITY_CHECK_FAILED_CODE",
    "QUALITY_DIMENSIONS_MISMATCH_CODE",
    "QUALITY_EVALUATOR_ERROR_CODE",
    "QUALITY_EVALUATOR_VERSION",
    "QUALITY_FAILED_PARENT_CODE",
    "QUALITY_FORMAT_MISMATCH_CODE",
    "QUALITY_OUTPUT_UNSUPPORTED_CODE",
    "QUALITY_PROFILE_INVALID_CODE",
    "QUALITY_REFERENCE_MISSING_CODE",
    "QUALITY_RESOLVER_VERSION",
    "QUALITY_THRESHOLD_NOT_MET_CODE",
    "ArtworkQualityEvaluationError",
    "QualityCheck",
    "QualityProfileResolutionError",
    "QualityReport",
    "ResolvedArtworkQualityProfile",
    "build_check_diagnostics",
    "build_error_report",
    "build_evaluator_error_diagnostic",
    "build_profile_invalid_diagnostic",
    "default_artwork_quality_profile_id",
    "diagnostic_family_for_check",
    "evaluate",
    "evaluate_artwork_take",
    "record_manual_quality_review",
    "resolve_artwork_quality_profile",
    "take_kind_for",
]
