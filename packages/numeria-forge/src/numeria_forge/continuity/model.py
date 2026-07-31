"""Result model for Character Identity Continuity evaluation (v1.16.0
-- "Character Identity Consistency for Production"). Mirrors
`numeria_forge.quality.evaluator`'s own `QualityCheck`/`QualityReport`
shape field-for-field -- immutable dataclasses, a `to_dict()` on each,
one explicit status vocabulary -- because Quality and Identity are
deliberately separate, side-by-side results (see the release's own
"Evaluation Model" section: "One result must never overwrite or hide
the other"), not a shared or merged report type.

The one real difference from `QualityReport`: a single take can
involve more than one Character (a Scene Illustration), so
`ContinuityReport` wraps a tuple of per-Character
`CharacterIdentityResult` values rather than a flat list of checks --
"a single scene may include multiple characters. Each character
receives its own result," per the spec's own wording.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

#: Bumped whenever this module's own *shape* changes -- not whenever a
#: particular evaluation's outcome changes. Mirrors
#: `QUALITY_EVALUATOR_VERSION`'s own reasoning.
CONTINUITY_EVALUATOR_VERSION = "1.0"

# ------------------------------------------------------------- statuses
#: Meets the profile's own `pass` threshold.
PASSED = "passed"
#: Below `pass` but at or above `review` -- a producer should look,
#: but this is not a blocking problem by itself.
NEEDS_REVIEW = "needs_review"
#: Below the profile's own `review` threshold -- a blocking problem.
FAILED = "failed"
#: The evaluator could not produce a verdict at all (a resolution
#: entity is missing/malformed, or the evaluator itself raised) --
#: distinct from `FAILED` the same way `quality.evaluator.ERROR` is
#: distinct from `quality.evaluator.FAIL`: a producer seeing `FAILED`
#: should read the drift list; a producer seeing `EVALUATION_ERROR`
#: should read the error.
EVALUATION_ERROR = "evaluation_error"
#: No valid identity reference could be resolved for this Character at
#: all (see `continuity.reference.resolve_identity_reference()`) --
#: "This must not be reported as a failed identity score" per the
#: spec's own Scenario 4.
SKIPPED = "skipped"
#: A producer explicitly accepted a `FAILED`/`NEEDS_REVIEW` result as
#: intentional (see `continuity.take.record_manual_identity_override()`).
#: The stored automated `score`/`status` never change when this
#: happens -- `OVERRIDDEN` is the take's own *effective* status, read
#: alongside the still-intact automated one, never a replacement of it.
OVERRIDDEN = "overridden"

TAKE_LEVEL_STATUSES = (
    PASSED,
    NEEDS_REVIEW,
    FAILED,
    EVALUATION_ERROR,
    SKIPPED,
    OVERRIDDEN,
)

# --------------------------------------------------------- drift codes
#: One diagnostic code per locked trait this evaluator can actually
#: compare -- see `continuity.diagnostics.drift_code_for_trait()`.
#: Reserved codes for drift categories this structural evaluator does
#: *not* populate (no pixel-level vision capability exists in this
#: Foundation -- see the package's own `__init__.py` docstring and
#: docs/architecture/CHARACTER_IDENTITY_CONSISTENCY.md's "Known
#: Evaluator Limitations" section) are still exposed here so a future,
#: real vision-backed evaluator has somewhere to plug into without a
#: schema change -- exactly the precedent
#: `QualityCheck.severity`'s own "somewhere to plug into later"
#: reasoning already set.
COSTUME_DRIFT_CODE = "identity.costume-drift"
ACCESSORY_DRIFT_CODE = "identity.accessory-drift"
SILHOUETTE_DRIFT_CODE = "identity.silhouette-drift"
CHARACTER_MISSING_CODE = "identity.character-missing"
UNEXPECTED_CHARACTER_CODE = "identity.unexpected-character"


@dataclass(frozen=True)
class DriftEntry:
    """One locked trait whose value differs between the take's own
    candidate `CharacterAppearance` and the resolved identity
    reference's `CharacterAppearance` -- built from
    `numeria_forge.appearance.identity_lock.identity_snapshot()`'s own
    field values, never a pixel-level judgment (this evaluator never
    looks at the generated image itself; see the package docstring)."""

    trait: str
    severity: str  # "warning" | "blocking"
    message: str
    reference_value: str = ""
    candidate_value: str = ""

    def to_dict(self) -> dict:
        return {
            "trait": self.trait,
            "severity": self.severity,
            "message": self.message,
            "reference_value": self.reference_value,
            "candidate_value": self.candidate_value,
        }


@dataclass(frozen=True)
class CharacterIdentityResult:
    """One Character's own identity-continuity result within a take's
    `ContinuityReport` -- exactly the per-character JSON shape the
    spec's own "Per-Character Identity Result" section shows."""

    character_id: str
    character_name: str
    status: str
    reference_source: str | None = None
    reference_set_id: str | None = None
    reference_appearance_id: str | None = None
    reference_version: str | None = None
    candidate_appearance_id: str | None = None
    score: float | None = None
    drift: tuple[DriftEntry, ...] = field(default_factory=tuple)
    reason: str = ""
    #: Non-`None` only once `continuity.take.record_manual_identity_override()`
    #: has been called for this Character on this take -- see that
    #: function's own docstring. Never written by the automated
    #: evaluator itself.
    override: dict | None = None

    @property
    def effective_status(self) -> str:
        """`OVERRIDDEN` if a producer has recorded a manual override
        for this Character on this take, otherwise the automated
        `status` unchanged. This is the one field Studio/CLI display
        should read to decide what a producer *sees* -- `status`
        itself always stays the untouched automated verdict, per the
        spec's own "the automated score must remain unchanged" rule."""

        return OVERRIDDEN if self.override is not None else self.status

    def to_dict(self) -> dict:
        return {
            "character_id": self.character_id,
            "character_name": self.character_name,
            "status": self.status,
            "effective_status": self.effective_status,
            "reference_source": self.reference_source,
            "reference_set_id": self.reference_set_id,
            "reference_appearance_id": self.reference_appearance_id,
            "reference_version": self.reference_version,
            "candidate_appearance_id": self.candidate_appearance_id,
            "score": self.score,
            "drift": [entry.to_dict() for entry in self.drift],
            "reason": self.reason,
            "override": self.override,
        }


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


#: Rollup precedence, worst-first -- mirrors `quality.evaluator._rollup()`'s
#: own "any blocking failure wins" reasoning, extended to six statuses
#: instead of three. `SKIPPED` deliberately ranks *below* `PASSED` in
#: severity (a Foundation with some Characters skipped and others
#: passed is not thereby a failing take -- "This must not be reported
#: as a failed identity score") but a mix of `SKIPPED` and nothing-but-
#: `PASSED` results still rolls up to `PASSED`, never invented as its
#: own take-level state.
_ROLLUP_PRECEDENCE = (
    EVALUATION_ERROR,
    FAILED,
    NEEDS_REVIEW,
    PASSED,
    SKIPPED,
)


def rollup_take_status(results: tuple[CharacterIdentityResult, ...]) -> str:
    """The take-level `ContinuityReport.status` -- the single worst
    per-Character `effective_status` found, in `_ROLLUP_PRECEDENCE`
    order (an `EVALUATION_ERROR` or `FAILED` anywhere rolls the whole
    take up to that; a take with only `SKIPPED` Characters rolls up to
    `SKIPPED`; a take with zero participating Characters at all also
    rolls up to `SKIPPED` -- "not applicable" rather than a fabricated
    pass). `OVERRIDDEN` is deliberately excluded from this precedence
    scan -- an overridden Character's *automated* `status` (not its
    `effective_status`) is what participates in the take-level rollup,
    so one producer's override of one Character never silently
    launders a still-failing sibling Character's own result."""

    if not results:
        return SKIPPED

    statuses = {result.status for result in results}
    for candidate in _ROLLUP_PRECEDENCE:
        if candidate in statuses:
            return candidate
    return SKIPPED


@dataclass(frozen=True)
class ContinuityReport:
    """An immutable snapshot of one take's Character Identity
    Continuity evaluation -- the sibling of `quality.evaluator.
    QualityReport`, written onto the take's own `identity_evaluation:`
    block (never `quality:` -- the two never share storage, per the
    release's own "One result must never overwrite or hide the other"
    rule)."""

    take_id: str
    continuity_profile_id: str | None
    continuity_profile_version: str | None
    evaluator_version: str
    evaluated_at: str
    status: str
    characters: tuple[CharacterIdentityResult, ...] = field(default_factory=tuple)
    error: dict | None = None

    @property
    def passed(self) -> bool:
        return self.status == PASSED

    def to_dict(self) -> dict:
        return {
            "continuity_profile_id": self.continuity_profile_id,
            "continuity_profile_version": self.continuity_profile_version,
            "evaluator_id": "local-character-continuity",
            "evaluator_version": self.evaluator_version,
            "evaluated_at": self.evaluated_at,
            "status": self.status,
            "characters": [character.to_dict() for character in self.characters],
            "error": self.error,
        }


def build_error_report(
    *,
    take_id: str,
    continuity_profile_id: str | None,
    continuity_profile_version: str | None,
    error_code: str,
    error_message: str,
) -> ContinuityReport:
    """The one place an `EVALUATION_ERROR`-status `ContinuityReport`
    gets constructed -- mirrors `quality.evaluator.build_error_report()`
    field-for-field."""

    return ContinuityReport(
        take_id=take_id,
        continuity_profile_id=continuity_profile_id,
        continuity_profile_version=continuity_profile_version,
        evaluator_version=CONTINUITY_EVALUATOR_VERSION,
        evaluated_at=_utc_now_iso(),
        status=EVALUATION_ERROR,
        characters=(),
        error={"code": error_code, "message": error_message},
    )
