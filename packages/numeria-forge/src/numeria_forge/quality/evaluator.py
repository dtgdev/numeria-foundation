"""`evaluate()` -- the core, pure check logic behind `evaluate_artwork_take()`
(v1.4.0 -- "Artwork Quality Gate Foundation"). Answers exactly the
questions the release's own "Philosophy" section lists -- is the
output format allowed, does it meet the governed minimum resolution,
was the correct Style/Appearance/Composition Bible actually used, is a
prompt checksum present, is an output checksum present, is provider
provenance complete, does the declared image file actually exist on
disk -- and nothing else. It never judges whether an image is
beautiful, whether a character "smiles enough", or any other aesthetic
quality; those are explicitly out of scope for this release (human
review or a future vision model's job).

`evaluate()` itself takes already-resolved plain data (a
`ResolvedArtworkQualityProfile`, the take's own `generation`/`image`/
`validation` blocks, its `take_kind`, and its image file's path) so it
can run identically whether called from `artwork.pipeline.
generate_take()`/`generate_scene_take()` (evaluating a take that is
about to be written for the very first time, before any file exists to
re-read) or from the standalone `evaluate_artwork_take()` pipeline
function (re-evaluating a take that already exists on disk). Neither
caller needs its own copy of this check logic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from numeria_forge.quality.resolver import ResolvedArtworkQualityProfile

#: Bumped whenever this module's own *check logic* changes shape (a
#: check added/removed/re-scoped) -- not whenever a particular take's
#: evaluation outcome changes. Recorded onto every `QualityReport` as
#: `evaluator_version`, mirroring `PROMPT_BUILDER_VERSION`'s own
#: "provenance over silent drift" reasoning, applied here to the
#: evaluator instead of the prompt builder.
QUALITY_EVALUATOR_VERSION = "1.0"

PASS = "PASS"
WARNING = "WARNING"
FAIL = "FAIL"
#: v1.14.3 -- "Artwork Quality Evaluation Transparency". Distinct from
#: `FAIL` (the evaluator ran to completion and at least one governed
#: check came back negative) -- `ERROR` means the evaluator itself
#: could not produce a verdict at all (it crashed, or the Quality
#: Profile it needed couldn't be resolved). Conflating the two was
#: exactly the bug this release fixes: a producer seeing `FAIL` should
#: read the image, a producer seeing `ERROR` should read the error.
ERROR = "ERROR"

# ---------------------------------------------------------- diagnostic codes

FORMAT_NOT_ALLOWED_CODE = "quality.format-not-allowed"
WIDTH_BELOW_MINIMUM_CODE = "quality.width-below-minimum"
HEIGHT_BELOW_MINIMUM_CODE = "quality.height-below-minimum"
GENERATION_VALIDATION_FAILED_CODE = "quality.generation-validation-failed"
MISSING_PROMPT_CHECKSUM_CODE = "quality.missing-prompt-checksum"
MISSING_OUTPUT_CHECKSUM_CODE = "quality.missing-output-checksum"
MISSING_STYLE_PROVENANCE_CODE = "quality.missing-style-provenance"
MISSING_APPEARANCE_PROVENANCE_CODE = "quality.missing-appearance-provenance"
MISSING_COMPOSITION_PROVENANCE_CODE = "quality.missing-composition-provenance"
MISSING_PROVIDER_METADATA_CODE = "quality.missing-provider-metadata"
MISSING_MEDIA_CODE = "quality.missing-media"
NO_EXTERNAL_PROVIDER_AUDIT_CODE = "quality.no-external-provider-audit"


@dataclass(frozen=True)
class QualityCheck:
    """One single check's outcome. `blocking=True` means a failure
    here is a production-contract violation (rolls the overall report
    up to `FAIL`, and is what `approve_take()`'s own quality gate --
    see `artwork.pipeline` -- refuses to approve past). `blocking=False`
    is an advisory signal only (rolls the report up to `WARNING` at
    worst, never blocks approval) -- in this release, exactly one
    check is advisory: `NO_EXTERNAL_PROVIDER_AUDIT_CODE` (see its own
    comment in `evaluate()` below).

    `applicable` (v1.16.2 -- "Character Bootstrap Workflow") defaults
    to `True` for every check this evaluator has ever produced.
    `applicable=False` means this check simply does not apply to this
    take at all -- not a pass, not a failure, a category this evaluator
    has nothing meaningful to say yet (today, exactly the Appearance
    Bible Provenance check on a Character's very first, bootstrap-phase
    portrait -- see `evaluate()`'s own `is_character_bootstrap`
    docstring). `_rollup()` excludes `applicable=False` checks from its
    FAIL/WARNING accounting entirely, and `passed` is set `True` on
    them by convention (there is nothing to flag), so any older caller
    that only ever filters on `passed`/`blocking` degrades gracefully;
    callers that want to render the distinct "Not Applicable" state
    read `severity`/`applicable` instead."""

    code: str
    label: str
    passed: bool
    blocking: bool
    message: str
    applicable: bool = True

    @property
    def severity(self) -> str:
        """v1.14.3 -- "Artwork Quality Evaluation Transparency", v1.16.2
        -- "Character Bootstrap Workflow". A display-oriented read of
        this check's outcome: `"not_applicable"` (`applicable=False` --
        takes precedence over `blocking`, this check was never in play
        for this take at all), else `"blocking"` (fails the take -- see
        `_rollup()`) or `"advisory"` (never fails the take; today
        exactly `NO_EXTERNAL_PROVIDER_AUDIT_CODE`, see its own comment
        in `evaluate()` below). There is no fourth, generic
        `"warning"`-severity check yet in this evaluator -- `_rollup()`
        still only ever produces `PASS`/`WARNING`/`FAIL` at the report
        level from these severities, exactly as before this release;
        `severity` exists purely so the Studio/Quality Profile Studio
        can label a check without re-deriving this mapping itself."""
        if not self.applicable:
            return "not_applicable"
        return "blocking" if self.blocking else "advisory"

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "label": self.label,
            "passed": self.passed,
            "blocking": self.blocking,
            "applicable": self.applicable,
            "severity": self.severity,
            "message": self.message,
        }


@dataclass(frozen=True)
class QualityReport:
    """An immutable snapshot of one evaluation of one `ArtworkTake`
    against one `ResolvedArtworkQualityProfile`, at one point in time.
    "Immutable" describes this value itself (a frozen dataclass, never
    mutated in place) -- re-evaluating the same take later produces a
    brand-new `QualityReport`, which simply replaces the take's own
    `quality:` block (see `artwork.pipeline.evaluate_artwork_take()`),
    the same "fresh, complete snapshot each time" convention every
    other resolver in this Foundation already follows for its own
    resolved value."""

    take_id: str
    quality_profile_id: str
    quality_profile_version: str
    evaluator_version: str
    evaluated_at: str
    status: str
    checks: tuple[QualityCheck, ...] = field(default_factory=tuple)
    #: v1.14.3 -- "Artwork Quality Evaluation Transparency". `None` for
    #: every status except `ERROR` -- a `dict` with `code`/`message` keys
    #: describing exactly what stopped the evaluator from running (an
    #: internal exception, or a Quality Profile that failed to resolve).
    #: Never populated alongside a real `checks` list -- `ERROR` and
    #: `FAIL` are mutually exclusive outcomes of the same evaluation
    #: attempt, not a spectrum.
    error: dict | None = None

    @property
    def passed(self) -> bool:
        return self.status == PASS

    def to_dict(self) -> dict:
        return {
            "take_id": self.take_id,
            "quality_profile_id": self.quality_profile_id,
            "quality_profile_version": self.quality_profile_version,
            "evaluator_version": self.evaluator_version,
            "evaluated_at": self.evaluated_at,
            "status": self.status,
            "checks": [check.to_dict() for check in self.checks],
            "error": self.error,
        }


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _rollup(checks: tuple[QualityCheck, ...]) -> str:
    """v1.16.2 -- "Character Bootstrap Workflow". Only `applicable`
    checks ever contribute to the rollup -- a check this evaluator
    marked `applicable=False` (today, exactly a bootstrap-phase
    Appearance Bible Provenance check) is excluded from both the FAIL
    and WARNING accounting below, never merely defaulted to
    `passed=True` and left to participate anyway. This is the one
    place in the evaluator that actually enforces "not applicable
    means not counted", so every caller gets it for free regardless
    of how it reads `checks` itself."""

    applicable_checks = tuple(check for check in checks if check.applicable)
    if any(not check.passed and check.blocking for check in applicable_checks):
        return FAIL
    if any(not check.passed and not check.blocking for check in applicable_checks):
        return WARNING
    return PASS


def build_error_report(
    *,
    take_id: str,
    quality_profile_id: str,
    quality_profile_version: str,
    error_code: str,
    error_message: str,
) -> QualityReport:
    """v1.14.3 -- "Artwork Quality Evaluation Transparency". The one
    place an `ERROR`-status `QualityReport` gets constructed --
    `numeria_forge.artwork.pipeline` (an evaluator exception or a
    broken default Quality Profile during generation) and
    `numeria_forge.quality.take.evaluate_artwork_take()` (the same,
    during a standalone re-evaluation) both call this instead of
    hand-building a `QualityReport` with an empty `checks` tuple, so
    every `ERROR` report this Foundation ever produces has the exact
    same shape."""

    return QualityReport(
        take_id=take_id,
        quality_profile_id=quality_profile_id,
        quality_profile_version=quality_profile_version,
        evaluator_version=QUALITY_EVALUATOR_VERSION,
        evaluated_at=_utc_now_iso(),
        status=ERROR,
        checks=(),
        error={"code": error_code, "message": error_message},
    )


def evaluate(
    *,
    take_id: str,
    profile: ResolvedArtworkQualityProfile,
    generation: dict,
    image: dict,
    validation: dict,
    take_kind: str,
    image_path: Path,
    is_character_bootstrap: bool = False,
    media_exists: bool | None = None,
) -> QualityReport:
    """Run every governed check for one `ArtworkTake` against one
    resolved Quality Profile. `take_kind` is `"portrait"` (a
    Character's own `Artwork` slot -- what `generate_take()` produces)
    or `"scene_illustration"` (a `SceneArtwork` page illustration --
    what `generate_scene_take()` produces); it scopes the Appearance
    Bible check, since -- exactly like `build_portrait_prompt()`'s own
    appearance clause -- Appearance Bible governance is a per-Character
    concept that scene illustrations (which can involve several
    characters at once) never carry.

    `is_character_bootstrap` (v1.16.2 -- "Character Bootstrap
    Workflow", replacing v1.16.1's `appearance_governable`) answers a
    workflow-phase question, not a per-take one: has this Character
    ever had a published (CANON) `CharacterAppearance` at all --
    `numeria_forge.appearance.find_appearance_for_character()` returns
    `None`? Two production phases exist in this Foundation, and the
    Appearance Bible Provenance check means something different in
    each:

      - Character Bootstrap -- no Appearance Bible has been authored
        for this Character yet. The very first Turnaround generated
        for a brand-new Character *is* the artwork that will eventually
        become that Appearance Bible, once reviewed and approved
        (Character Appearance Studio). Requiring Appearance Bible
        Provenance here is circular -- there is nothing this Foundation
        could have supplied. So `is_character_bootstrap=True` makes the
        check `applicable=False`: a real, distinct "Not Applicable"
        state, not a quiet pass and not a blocking failure.
      - Governed Production -- an Appearance Bible already exists for
        this Character. Every take from here on is expected to carry
        one; a take with no `appearance_id` recorded is a genuine
        provenance defect (a resolvable Appearance existed and simply
        wasn't threaded in), so the check stays `blocking=True`,
        `applicable=True` exactly as it always has.

    v1.16.1's own `appearance_governable` asked a broader question (did
    *any* Identity Reference Resolution tier resolve -- Reference Set,
    published Appearance, prior take, or override) and answered it with
    a *conditional-blocking* pass/advisory outcome rather than a
    distinct applicability state -- which produced the contradiction
    this release fixes: a `WARNING`-status take whose one negative
    check still read as "failed but we're letting it slide", not "this
    check doesn't apply yet." `is_character_bootstrap` is deliberately
    narrower (only "does a published Appearance Bible exist", not
    Reference Sets or prior takes) because that is the one fact that
    actually distinguishes the two production phases -- a Reference Set
    cannot exist without an Appearance Bible behind it (see
    `reference.resolver.find_active_reference_set_for_character()`'s
    own resolution order), so checking for the Appearance Bible alone
    is both necessary and sufficient.

    Defaults to `False` (today's stricter, Governed Production
    behavior) so every caller that predates this parameter -- and any
    caller that can't cheaply determine it -- keeps exactly the same
    blocking check it always had."""

    checks: list[QualityCheck] = []

    # -- Is the output format one of this profile's own allowed formats?
    fmt = str(image.get("format") or "")
    format_ok = fmt in profile.allowed_formats
    checks.append(
        QualityCheck(
            code=FORMAT_NOT_ALLOWED_CODE,
            label="Output Format",
            passed=format_ok,
            blocking=True,
            message=(
                f"format {fmt!r} is allowed ({', '.join(profile.allowed_formats)})"
                if format_ok
                else f"format {fmt!r} is not in this profile's allowed_formats "
                f"({', '.join(profile.allowed_formats)})"
            ),
        )
    )

    # -- Does it meet the governed minimum width/height?
    width = image.get("width")
    width_ok = isinstance(width, int) and width >= profile.minimum_width
    checks.append(
        QualityCheck(
            code=WIDTH_BELOW_MINIMUM_CODE,
            label="Minimum Width",
            passed=width_ok,
            blocking=True,
            message=(
                f"width {width}px meets the minimum ({profile.minimum_width}px)"
                if width_ok
                else f"width {width}px is below this profile's minimum "
                f"({profile.minimum_width}px)"
            ),
        )
    )

    height = image.get("height")
    height_ok = isinstance(height, int) and height >= profile.minimum_height
    checks.append(
        QualityCheck(
            code=HEIGHT_BELOW_MINIMUM_CODE,
            label="Minimum Height",
            passed=height_ok,
            blocking=True,
            message=(
                f"height {height}px meets the minimum ({profile.minimum_height}px)"
                if height_ok
                else f"height {height}px is below this profile's minimum "
                f"({profile.minimum_height}px)"
            ),
        )
    )

    # -- Did generation-time validation (format signature/file
    # integrity/fixed sanity-floor dimensions -- see
    # `artwork.validation.validate_image()`) pass? A profile's own
    # minimum_width/minimum_height above are a *governed* floor, which
    # can be stricter than (but never replaces) this fixed sanity
    # floor -- both are checked, independently.
    generation_validation_passed = bool(validation.get("passed"))
    checks.append(
        QualityCheck(
            code=GENERATION_VALIDATION_FAILED_CODE,
            label="Generation-Time Validation",
            passed=generation_validation_passed,
            blocking=True,
            message=(
                "generation-time format/dimension/file-integrity validation passed"
                if generation_validation_passed
                else "generation-time validation failed: "
                f"{', '.join(validation.get('reasons', [])) or 'no validation recorded'}"
            ),
        )
    )

    # -- Prompt checksum present? (only enforced when this profile
    # requires it -- see `require_prompt_checksum`)
    prompt_checksum = str(generation.get("prompt_checksum") or "")
    if profile.require_prompt_checksum:
        checks.append(
            QualityCheck(
                code=MISSING_PROMPT_CHECKSUM_CODE,
                label="Prompt Checksum",
                passed=bool(prompt_checksum),
                blocking=True,
                message=(
                    f"prompt_checksum recorded ({prompt_checksum[:12]}...)"
                    if prompt_checksum
                    else "prompt_checksum is required by this profile but missing"
                ),
            )
        )

    # -- Output checksum present? (only enforced when this profile
    # requires it -- see `require_output_checksum`)
    output_checksum = str(image.get("checksum") or "")
    if profile.require_output_checksum:
        checks.append(
            QualityCheck(
                code=MISSING_OUTPUT_CHECKSUM_CODE,
                label="Output Checksum",
                passed=bool(output_checksum),
                blocking=True,
                message=(
                    f"output checksum recorded ({output_checksum[:12]}...)"
                    if output_checksum
                    else "output checksum is required by this profile but missing"
                ),
            )
        )

    # -- Style Bible provenance present? (only enforced when required)
    if profile.require_style_bible:
        style_bible_id = str(generation.get("style_bible_id") or "")
        checks.append(
            QualityCheck(
                code=MISSING_STYLE_PROVENANCE_CODE,
                label="Style Bible Provenance",
                passed=bool(style_bible_id),
                blocking=True,
                message=(
                    f"generated with Style Bible '{style_bible_id}'"
                    if style_bible_id
                    else "this profile requires a resolved Style Bible, but none "
                    "was recorded on this take"
                ),
            )
        )

    # -- Appearance Bible provenance present? Only meaningful for
    # portrait-kind takes -- a scene illustration has no single
    # Character to carry an Appearance Bible for, the exact same scope
    # `build_portrait_prompt()`'s own appearance clause is limited to.
    # Silently skipped (no diagnostic at all) for scene_illustration
    # takes, never a FAIL -- this mirrors
    # `_resolve_optional_appearance()`'s own "not applicable here" case.
    if profile.require_appearance_bible and take_kind == "portrait":
        appearance_id = str(generation.get("appearance_id") or "")
        # v1.16.2 -- see `is_character_bootstrap`'s own docstring
        # above. Three real outcomes, not two: an Appearance Bible was
        # recorded (passes, applicable); no Appearance Bible was
        # recorded because this Character has never had one at all
        # (Character Bootstrap -- not applicable, neither a pass nor a
        # failure); no Appearance Bible was recorded even though one
        # already exists for this Character (Governed Production -- a
        # real provenance defect, blocking failure).
        if appearance_id:
            checks.append(
                QualityCheck(
                    code=MISSING_APPEARANCE_PROVENANCE_CODE,
                    label="Appearance Bible Provenance",
                    passed=True,
                    blocking=True,
                    applicable=True,
                    message=f"generated with Appearance Bible '{appearance_id}'",
                )
            )
        elif is_character_bootstrap:
            checks.append(
                QualityCheck(
                    code=MISSING_APPEARANCE_PROVENANCE_CODE,
                    label="Appearance Bible Provenance",
                    passed=True,
                    blocking=False,
                    applicable=False,
                    message=(
                        "not applicable -- this artwork establishes the baseline "
                        "Appearance for this Character (Character Bootstrap); no "
                        "Appearance Bible has been authored yet, so none could "
                        "have been recorded here. Once this take is approved, "
                        "publish it as this Character's Appearance Bible "
                        "(Character Appearance Studio) to enter Governed "
                        "Production for future takes"
                    ),
                )
            )
        else:
            checks.append(
                QualityCheck(
                    code=MISSING_APPEARANCE_PROVENANCE_CODE,
                    label="Appearance Bible Provenance",
                    passed=False,
                    blocking=True,
                    applicable=True,
                    message=(
                        "this profile requires a resolved Appearance Bible, but "
                        "none was recorded on this take -- an Appearance Bible "
                        "already exists for this Character and should have been "
                        "threaded into generation"
                    ),
                )
            )

    # -- Composition Bible provenance present? (only enforced when required)
    if profile.require_composition_bible:
        composition_bible_id = str(generation.get("composition_bible_id") or "")
        checks.append(
            QualityCheck(
                code=MISSING_COMPOSITION_PROVENANCE_CODE,
                label="Composition Bible Provenance",
                passed=bool(composition_bible_id),
                blocking=True,
                message=(
                    f"generated with Composition Bible '{composition_bible_id}'"
                    if composition_bible_id
                    else "this profile requires a resolved Composition Bible, but "
                    "none was recorded on this take"
                ),
            )
        )

    # -- Basic provider audit trail present? `provider_id`/
    # `provider_version` are unconditionally recorded by
    # `generate_take()`/`generate_scene_take()` for every provider
    # (placeholder included), so this check is not gated by any
    # profile flag -- it's a defensive completeness check that should
    # always pass in practice; a failure here would mean the take's
    # own `generation:` block was corrupted or hand-edited.
    provider_id = str(generation.get("provider_id") or "")
    provider_version = str(generation.get("provider_version") or "")
    provider_metadata_present = bool(provider_id and provider_version)
    checks.append(
        QualityCheck(
            code=MISSING_PROVIDER_METADATA_CODE,
            label="Provider Metadata",
            passed=provider_metadata_present,
            blocking=True,
            message=(
                f"generated by {provider_id} {provider_version}"
                if provider_metadata_present
                else "generation.provider_id/provider_version are missing from "
                "this take's own record"
            ),
        )
    )

    # -- Does the take's own declared image file actually exist on disk?
    # A6: at generation the image is staged in the same CanonWrite as the
    # take's record (written together or not at all), so the caller says
    # so with `media_exists=True`; otherwise the file is checked on disk.
    if media_exists is None:
        media_exists = image_path.is_file()
    checks.append(
        QualityCheck(
            code=MISSING_MEDIA_CODE,
            label="Published Media Exists",
            passed=media_exists,
            blocking=True,
            message=(
                f"image file exists at {image_path.name}"
                if media_exists
                else f"declared image file '{image_path.name}' does not exist on disk"
            ),
        )
    )

    # -- Advisory only, never blocking: did the provider return its
    # own optional external audit metadata (external request id,
    # provider-side checksums, revised prompt, ...)? A provider that
    # doesn't return this (the placeholder `DeterministicRenderProvider`
    # never does; `OpenAIArtworkProvider` does) simply can't offer an
    # independent, provider-side audit trail alongside this
    # Foundation's own -- a real, meaningful production signal, but
    # not a contract violation, so it's the one check in this
    # evaluator that only ever produces a WARNING, never a FAIL.
    provider_metadata_block = generation.get("provider_metadata")
    has_external_audit = bool(provider_metadata_block)
    checks.append(
        QualityCheck(
            code=NO_EXTERNAL_PROVIDER_AUDIT_CODE,
            label="External Provider Audit Trail",
            passed=has_external_audit,
            blocking=False,
            message=(
                "provider returned external audit metadata"
                if has_external_audit
                else "provider did not return any external audit metadata "
                "(expected for a placeholder/deterministic provider)"
            ),
        )
    )

    checks_tuple = tuple(checks)

    return QualityReport(
        take_id=take_id,
        quality_profile_id=profile.quality_profile_id,
        quality_profile_version=profile.version,
        evaluator_version=QUALITY_EVALUATOR_VERSION,
        evaluated_at=_utc_now_iso(),
        status=_rollup(checks_tuple),
        checks=checks_tuple,
    )
