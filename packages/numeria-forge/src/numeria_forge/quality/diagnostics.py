"""Stable `generation.quality-*` diagnostic codes (v1.14.3 -- "Artwork
Quality Evaluation Transparency"). Before this release, `numeria_forge.
artwork.pipeline` collapsed three genuinely different situations into
one string: `generation.quality-failed: automated quality evaluation
failed against '<profile>' v<version>.` A producer reading that line
could not tell whether the *image* failed a real check, the
*evaluator* itself crashed, or the *Quality Profile* was broken/too
strict -- three failure modes that call for three different next
actions (review the image, retry evaluation, fix the profile).

This module is the one place that collapse gets undone: given a
`QualityReport`, it builds the specific child diagnostic(s) that
describe exactly what happened, plus (only for a genuine `FAIL`) the
original `generation.quality-failed` line, kept verbatim as a
backward-compatible parent code -- any existing reader matching on
that prefix keeps working unmodified, it simply now sits alongside
more specific siblings instead of standing alone.
"""

from __future__ import annotations

from numeria_forge.quality.evaluator import (
    FORMAT_NOT_ALLOWED_CODE,
    HEIGHT_BELOW_MINIMUM_CODE,
    QualityCheck,
    QualityReport,
    WIDTH_BELOW_MINIMUM_CODE,
)

#: The parent code this release's own bug report was filed against --
#: kept exactly as it read before, for backward compatibility. Never
#: emitted alone anymore (see `build_check_diagnostics()`): always
#: accompanied by at least one specific child code below.
QUALITY_FAILED_PARENT_CODE = "generation.quality-failed"

#: The evaluator ran to completion and at least one governed check
#: came back negative, but none of the more specific families below
#: apply to it (checksum/provenance/media/generation-validation
#: checks -- a governed *requirement*, not a measurement, was not
#: met).
QUALITY_CHECK_FAILED_CODE = "generation.quality-check-failed"

#: The evaluator itself could not run: it raised an exception, or (see
#: `QUALITY_PROFILE_INVALID_CODE` below) could not resolve the Quality
#: Profile it needed. Distinct from every other code in this module --
#: it means "Numeria could not evaluate this image," not "this image
#: failed evaluation."
QUALITY_EVALUATOR_ERROR_CODE = "generation.quality-evaluator-error"

#: This Foundation's own default `ArtworkQualityProfile` exists but
#: failed to resolve (a governed field referenced by the profile was
#: cleared out from under it, e.g.) -- generation still succeeds (this
#: is never raised as a blocking error), but no evaluation could be
#: attempted against it. Before this release this case was completely
#: silent (`_resolve_optional_quality_profile()` swallowed it and
#: returned `None`, indistinguishable from "no profile authored yet").
QUALITY_PROFILE_INVALID_CODE = "generation.quality-profile-invalid"

#: Reserved for the pre-generation readiness check
#: (`numeria_forge.artwork.pipeline.check_quality_profile_readiness()`):
#: a profile requires a Character Reference Set, Style/Appearance/
#: Composition Bible that does not actually resolve for this
#: generation request. Surfaced as a warning before generation begins,
#: not (yet) as a post-hoc take diagnostic.
QUALITY_REFERENCE_MISSING_CODE = "generation.quality-reference-missing"

#: Reserved for the pre-generation readiness check: the profile
#: demands an output the selected provider is not configured to
#: produce (e.g. a format outside the provider's own capability set).
QUALITY_OUTPUT_UNSUPPORTED_CODE = "generation.quality-output-unsupported"

#: The image's own actual dimensions did not meet the profile's
#: `minimum_width`/`minimum_height`.
QUALITY_DIMENSIONS_MISMATCH_CODE = "generation.quality-dimensions-mismatch"

#: The image's own actual output format is not one of the profile's
#: `allowed_formats`.
QUALITY_FORMAT_MISMATCH_CODE = "generation.quality-format-mismatch"

#: A governed provenance/checksum/completeness requirement
#: (`require_style_bible`, `require_prompt_checksum`, ...) was not
#: met -- the check ran, the requirement simply was not satisfied.
QUALITY_THRESHOLD_NOT_MET_CODE = "generation.quality-threshold-not-met"

#: Every check code from `evaluator.py` that measures the image's own
#: physical output shape rather than a governance/provenance
#: requirement -- everything else blocking falls through to
#: `QUALITY_THRESHOLD_NOT_MET_CODE`.
_DIMENSION_CHECK_CODES = frozenset({WIDTH_BELOW_MINIMUM_CODE, HEIGHT_BELOW_MINIMUM_CODE})
_FORMAT_CHECK_CODES = frozenset({FORMAT_NOT_ALLOWED_CODE})


def diagnostic_family_for_check(check: QualityCheck) -> str:
    """Map one failed `QualityCheck` to the specific `generation.
    quality-*` code family that describes it."""

    if check.code in _DIMENSION_CHECK_CODES:
        return QUALITY_DIMENSIONS_MISMATCH_CODE
    if check.code in _FORMAT_CHECK_CODES:
        return QUALITY_FORMAT_MISMATCH_CODE
    return QUALITY_THRESHOLD_NOT_MET_CODE


def build_check_diagnostics(report: QualityReport) -> tuple[str, ...]:
    """For a `FAIL`-status report: one specific diagnostic per failed
    *blocking* check (grouped by family so five checks failing the
    same way produce one line, not five), followed by exactly one
    `QUALITY_FAILED_PARENT_CODE` summary line -- the same wording this
    Foundation has always used, kept last so a reader scanning
    top-to-bottom sees the specifics before the summary. Returns an
    empty tuple for any status other than `FAIL` (a `WARNING` -- an
    advisory-only check failing -- has never produced a diagnostic,
    unchanged by this release; `PASS`/`ERROR` obviously produce
    none)."""

    if report.status != "FAIL":
        return ()

    failing = [check for check in report.checks if not check.passed and check.blocking]

    by_family: dict[str, list[QualityCheck]] = {}
    order: list[str] = []
    for check in failing:
        family = diagnostic_family_for_check(check)
        if family not in by_family:
            by_family[family] = []
            order.append(family)
        by_family[family].append(check)

    lines: list[str] = []
    for family in order:
        checks = by_family[family]
        detail = "; ".join(f"{check.label}: {check.message}" for check in checks)
        lines.append(f"{family}: {detail}")

    lines.append(
        f"{QUALITY_FAILED_PARENT_CODE}: automated quality evaluation "
        f"failed against '{report.quality_profile_id}' "
        f"v{report.quality_profile_version}."
    )

    return tuple(lines)


def build_evaluator_error_diagnostic(message: str) -> str:
    """The diagnostic recorded alongside an `ERROR`-status report
    caused by the evaluator itself raising -- e.g. a malformed
    resolved profile, an unreadable image path. Never confused with a
    `FAIL`: the image was generated, but Numeria could not judge it."""

    return f"{QUALITY_EVALUATOR_ERROR_CODE}: {message}"


def build_profile_invalid_diagnostic(message: str) -> str:
    """The diagnostic recorded when a default Quality Profile exists
    but fails to resolve -- before this release, this case produced no
    diagnostic and no `quality:` block at all (see
    `_resolve_optional_quality_profile()`'s old behavior)."""

    return f"{QUALITY_PROFILE_INVALID_CODE}: {message}"
