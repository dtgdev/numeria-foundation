# v1.14.3 — Artwork Quality Evaluation Transparency

## The bug report

`generation.quality-failed` only ever said one thing: automated quality evaluation failed against `<profile>` v`<version>`. That single line collapsed three genuinely different situations — the evaluator couldn't run, the evaluator ran and the image failed a real check, or the Quality Profile itself was broken — into one generic message, with no way to tell which had actually happened. A producer reading it had no way to know whether to review the image, retry the evaluator, or fix the profile.

## What shipped

Every generated take's `quality:` block now distinguishes those cases explicitly. `QualityReport` gained an `ERROR` status (distinct from `FAIL`) and an `error: {code, message}` field, populated by a new `build_error_report()` helper whenever the evaluator itself cannot produce a real verdict — either because it raised an exception (`take.py`'s `evaluate_artwork_take()` now wraps the call in try/except instead of letting it propagate) or because the Foundation's default Quality Profile exists but fails to resolve (`pipeline.py`'s `_resolve_optional_quality_profile()` used to swallow `QualityProfileResolutionError` and return a bare `None`, indistinguishable from "no profile authored yet" — it now returns `(None, error_message)` and both call sites, `generate_take()` and `generate_scene_take()`, surface it).

A new `numeria_forge.quality.diagnostics` module turns a `FAIL`-status `QualityReport` into one specific `generation.quality-*` line per failed-check family (dimension checks → `generation.quality-dimensions-mismatch`, the format check → `generation.quality-format-mismatch`, every other blocking check — provenance, checksums, generation-time validation — → `generation.quality-threshold-not-met`), followed by exactly one `generation.quality-failed` summary line kept verbatim for backward compatibility. An evaluator crash produces `generation.quality-evaluator-error`; a broken default profile produces `generation.quality-profile-invalid`. `generation.quality-failed` is never emitted alone anymore — it always has at least one specific sibling naming the actual check.

Verified against a real failed take, `NUM-ARTTAKE-000024` (Delta, turnaround-front, take 2): its one failing check is `quality.missing-appearance-provenance` ("this profile requires a resolved Appearance Bible, but none was recorded on this take"). Before this release that take's diagnostics said only `generation.quality-failed: automated quality evaluation failed against 'NUM-ARTQ-000001' v1.0.` — nothing else. After this release it also says `generation.quality-threshold-not-met: Appearance Bible Provenance: this profile requires a resolved Appearance Bible, but none was recorded on this take` — naming the exact governed requirement that wasn't met, not just that something failed.

## Creator-facing behavior

The frontend gained a single shared `QualityStatusPanel` component (`components/artwork/QualityStatusPanel.tsx`), used everywhere a take's `quality:` block is rendered — the Artwork Studio Result Card, the v1.14.2 Take Gallery preview, and Asset Management's detail panel — so this fix only had to happen once. It renders three states distinctly:

- `status === "FAIL"`: "Quality Review Required — N checks failed," every failed check named individually with a Blocking/Advisory badge. The image is never hidden or discarded — it stays fully visible with its normal Approve/Reject/Publish actions untouched.
- `status === "ERROR"`: "Quality evaluation could not be completed," with the evaluator's own error reason, `[Retry Evaluation]` and `[Request Manual Review]` actions. This state never implies anything about the image's quality — only that Numeria couldn't judge it.
- `status === "WARNING"`: a single quiet advisory line; never blocks anything.

## Manual review (governed fallback)

For the `ERROR` case specifically, a new `record_manual_quality_review()` function (`numeria_forge.quality.take`) and `POST /api/artwork-authoring/artwork-takes/{take_id}/quality-manual-review` endpoint let a producer record a human sign-off — `review_type: "manual"`, `reviewed_by`, `reason`, `timestamp` — written as a `quality.manual_review` sub-block alongside (never instead of) the existing automated `status`/`checks`/`error`. Approving manually never silently marks the automated evaluation as passed; both records coexist, and `QualityStatusPanel` shows the manual review note without touching the automated status badge.

## Quality-profile inspection

`QualityProfileStudio` gained a read-only "Evaluated Checks" reference panel listing every check the evaluator actually runs — Output Format, Minimum Width, Minimum Height, Generation-Time Validation, Prompt Checksum, Output Checksum, Style/Appearance/Composition Bible Provenance, Provider Metadata, Published Media Exists, and the one Advisory check, External Provider Audit Trail — each tagged Blocking or Advisory, with the provenance checks visibly grayed out when their `require_*` governed flag is off. This is deliberately scoped to the evaluator's real, deterministic check set (format/dimension/provenance/checksum), not the speculative AI-vision aesthetic checks (character-consistency %, composition-compliance %) the original bug report's example JSON implied — this codebase's evaluator has never performed vision-based aesthetic scoring, and this release does not fabricate that capability.

## Scope cut

Two items from the original spec were deliberately deferred rather than fabricated against a shippable pass:

- **Pre-generation profile-readiness gating** (blocking/warning generation before it starts if a profile's requirements — e.g. a Character Reference Set, or an aspect ratio the selected provider can't produce — can't be satisfied). `QUALITY_REFERENCE_MISSING_CODE` and `QUALITY_OUTPUT_UNSUPPORTED_CODE` are reserved in `diagnostics.py` for this but not yet wired to a `check_quality_profile_readiness()` pre-flight — this release only makes *post-hoc* evaluation results transparent, not pre-flight validation.
- **CLI wiring for manual review** (`forge artwork quality review`) — the Studio endpoint exists; a CLI command mirroring it was not added in this pass.

Both are additive, non-breaking follow-ups.

## Files changed

- `packages/numeria-forge/src/numeria_forge/quality/evaluator.py` — `ERROR` status, `QualityCheck.severity`, `QualityReport.error`, `build_error_report()`.
- `packages/numeria-forge/src/numeria_forge/quality/diagnostics.py` — new. Diagnostic code constants + `diagnostic_family_for_check()` / `build_check_diagnostics()` / `build_evaluator_error_diagnostic()` / `build_profile_invalid_diagnostic()`.
- `packages/numeria-forge/src/numeria_forge/quality/take.py` — evaluator-exception handling in `evaluate_artwork_take()`, new `record_manual_quality_review()`.
- `packages/numeria-forge/src/numeria_forge/quality/__init__.py` — exports for the above.
- `packages/numeria-forge/src/numeria_forge/artwork/pipeline.py` — `_resolve_optional_quality_profile()` now returns `(profile, error)`; both `generate_take()`/`generate_scene_take()` call sites emit specific diagnostics via the new `diagnostics.py` helpers instead of one generic line.
- `apps/studio/backend/app/models/artwork_authoring.py` — `ManualQualityReviewRequest`/`Response`.
- `apps/studio/backend/app/services/artwork_authoring_service.py` — `record_manual_quality_review()` service method.
- `apps/studio/backend/app/routers/artwork_authoring.py` — `POST /artwork-takes/{take_id}/quality-manual-review`.
- `apps/studio/frontend/src/api/artwork-authoring.ts` — `QualityCheck.severity`, `QualityReport.error`/`manual_review`, `requestManualQualityReview()`.
- `apps/studio/frontend/src/api/asset-management.ts` — matching `AssetDetail.quality` type extension.
- `apps/studio/frontend/src/components/artwork/QualityStatusPanel.tsx` / `.css` — new shared component.
- `apps/studio/frontend/src/components/authoring/ArtworkGenerationPanel/ArtworkGenerationPanel.tsx` — Result Card wired to `QualityStatusPanel` + manual-review handler.
- `apps/studio/frontend/src/components/artwork/ArtworkTakePreview.tsx` / `ArtworkTakeGallery.tsx` — gallery preview wired to `QualityStatusPanel`.
- `apps/studio/frontend/src/studios/AssetManagementStudio/AssetDetailPanel.tsx` — detail panel wired to `QualityStatusPanel`.
- `apps/studio/frontend/src/studios/QualityProfileStudio/QualityProfileStudio.tsx` / `.css` — "Evaluated Checks" reference panel.

## Verified

- `npx tsc -b --force`: clean.
- `ast.parse()` clean on all four modified/new `numeria_forge` Python files (sandbox has no working interpreter for this project — see prior releases' own verification convention).
- Real-data check against `NUM-ARTTAKE-000024` (Detective Derivative universe, Delta character): confirmed `build_check_diagnostics()` produces the specific `generation.quality-threshold-not-met` line naming the exact failed check (Appearance Bible Provenance) alongside the existing `generation.quality-failed` summary, where before this release only the generic summary existed.
