# Artwork Quality Gate Foundation (v1.4.0)

v1.1.0 through v1.3.0 taught Numeria three governed creative
ingredients -- Style, Character Appearance, and Composition -- folded
into the shared prompt builder so a provider renders *from* Canon
rather than an ad-hoc prompt string. This release is a deliberate
pivot: instead of teaching Numeria what to generate, it teaches
Numeria how to verify what it already generated. An
`ArtworkQualityProfile` is Canon's own governed production contract --
minimum resolution, allowed output formats, and required provenance
(Style/Appearance/Composition Bible ids, prompt checksum, output
checksum) -- and `evaluate()` answers exactly one question per check:
does this `ArtworkTake` satisfy that contract. It never asks whether
the image is beautiful, whether a character "smiles enough," or any
other aesthetic judgment; those are explicitly out of scope for this
release (human review, or a future vision model, is the intended job
for that question).

```
Canon defines the production contract.
The resolver normalizes the contract.
The evaluator checks a generated take against it.
approve_take() enforces it.
```

## What "governed" means here

`ArtworkQualityProfile` is a new Canon entity type (`NUM-ARTQ-######`,
`packages/numeria-forge/src/numeria_forge/domain/canon/prefixes.py`)
with a fixed set of governed fields: `minimum_width`/`minimum_height`
(positive integers), `allowed_formats` (a non-empty list, currently
only `png` is ever accepted -- see `numeria_forge.artwork.validation.
SUPPORTED_FORMATS`, the single source of truth both the resolver and
`ArtworkQualityProfileValidator` read from, never a separately
hand-maintained copy), and five `require_*` booleans
(`require_style_bible`, `require_appearance_bible`,
`require_composition_bible`, `require_prompt_checksum`,
`require_output_checksum`) that toggle which provenance checks are
enforced. Like `CompositionBible`, a Foundation may keep several named
profiles (a strict "print" profile alongside a looser "draft" one),
only one of which is ever the active default at a time, tracked by an
explicit `is_default` field. One proof-of-concept record exists today,
`NUM-ARTQ-000001` ("Numeria Storybook Artwork Quality"), status
`CANON`, `is_default: true`, at `knowledge/artwork-quality-profiles/
NUM-ARTQ-000001-numeria-storybook-artwork-quality/`. Its
`minimum_width`/`minimum_height` are deliberately set to 256x256 --
matching `DeterministicRenderProvider.DEFAULT_WIDTH_PX/
DEFAULT_HEIGHT_PX` exactly -- rather than the larger production
values a real print pipeline would eventually want, so the gate is
honestly satisfiable by this Foundation's own current placeholder
provider today. Raise this floor once a higher-fidelity provider (for
example `OpenAIArtworkProvider`, see `PRODUCTION_TTS_PROVIDER.md`'s
own artwork-side counterpart) becomes the default.

Deliberately **not** a creative-brief ingredient: `numeria_forge.
artwork.prompt` never imports `numeria_forge.quality`, and no
`ArtworkQualityProfile` field is ever folded into prompt text. The
evaluator runs strictly *after* generation, over an already-produced
take's own recorded data.

## Resolver

`numeria_forge.quality.resolve_artwork_quality_profile(quality_profile_id,
*, canon)` (`packages/numeria-forge/src/numeria_forge/quality/
resolver.py`) mirrors every other Bible resolver's own structural-only
gate: entity exists, correct type, `CANON` status, every governed
field present and well-typed. It never rejects a value on
*governance* grounds (a non-positive dimension, an unrecognized
format, more than one active default) -- that is
`ArtworkQualityProfileValidator`'s job, at WARNING severity, opt-in.
Raises `QualityProfileResolutionError` on any structural problem; a
Quality Profile still being authored (a field simply absent) can't be
resolved yet, which is not the same as it being wrong.

`default_artwork_quality_profile_id(canon)` returns the Foundation's
one unambiguous `CANON` `ArtworkQualityProfile` with `is_default:
true`, or `None` if zero or more than one exists -- the same
conservative "never guess when ambiguous" rule `default_composition_
bible_id()` already established.

## Evaluator

`numeria_forge.quality.evaluate()` (`packages/numeria-forge/src/
numeria_forge/quality/evaluator.py`) takes an already-resolved
`ResolvedArtworkQualityProfile` plus a take's own `generation`/
`image`/`validation` blocks, `take_kind`, and image file path -- pure
data in, a `QualityReport` out, no Canon lookups of its own. This lets
it run identically whether called from `artwork.pipeline.
generate_take()`/`generate_scene_take()` (evaluating a take about to
be written for the very first time, before any file exists to re-read)
or from the standalone `evaluate_artwork_take()` (re-evaluating a take
that already exists on disk).

Twelve checks run, in order, each producing one `QualityCheck` (code,
label, `passed`, `blocking`, message):

| Check | Code | Blocking | Gated by |
|---|---|---|---|
| Output format allowed | `quality.format-not-allowed` | yes | always |
| Meets minimum width | `quality.width-below-minimum` | yes | always |
| Meets minimum height | `quality.height-below-minimum` | yes | always |
| Generation-time validation passed | `quality.generation-validation-failed` | yes | always |
| Prompt checksum present | `quality.missing-prompt-checksum` | yes | `require_prompt_checksum` |
| Output checksum present | `quality.missing-output-checksum` | yes | `require_output_checksum` |
| Style Bible provenance | `quality.missing-style-provenance` | yes | `require_style_bible` |
| Appearance Bible provenance | `quality.missing-appearance-provenance` | yes | `require_appearance_bible` AND `take_kind == "portrait"` |
| Composition Bible provenance | `quality.missing-composition-provenance` | yes | `require_composition_bible` |
| Provider metadata present | `quality.missing-provider-metadata` | yes | always |
| Published media exists on disk | `quality.missing-media` | yes | always |
| External provider audit trail | `quality.no-external-provider-audit` | **no** | always (advisory only) |

The Appearance Bible check is silently skipped -- no diagnostic
produced at all, never a failure -- for `take_kind == "scene_illustration"`,
mirroring `build_portrait_prompt()`'s own scope: a scene illustration
can involve several characters at once, so there is no single
Character to carry an Appearance Bible for. `take_kind_for()`
(`numeria_forge.quality.take`) determines this by resolving the take's
own `artwork` pointer: `"scene_illustration"` if it points to a
`SceneArtwork`, `"portrait"` otherwise.

`_rollup()` computes the overall `status`: **FAIL** if any blocking
check failed, else **WARNING** if the one non-blocking check
(external provider audit) failed, else **PASS**. `NO_EXTERNAL_
PROVIDER_AUDIT_CODE` is deliberately the only check that can never
push a report to FAIL -- `DeterministicRenderProvider` never returns
`provider_metadata`, so every take generated by this Foundation's own
placeholder provider caps out at WARNING at best today, which is an
honest, expected outcome, not a defect.

## Pipeline wiring

`generate_take()`/`generate_scene_take()`
(`packages/numeria-forge/src/numeria_forge/artwork/pipeline.py`)
unconditionally compute `prompt_checksum` and `output_checksum` and
auto-resolve Style/Appearance/Composition Bible provenance onto every
new take's `generation:` block (all three now real preconditions the
quality gate can actually check). After that, `_resolve_optional_
quality_profile()` auto-resolves the Foundation's own default Quality
Profile (`None` if no unambiguous default exists -- never an error;
generation must always be able to proceed even before any Quality
Profile is registered). If a profile resolves, `evaluate()` runs
immediately against the in-memory take data and its `to_dict()` is
written into the new take's own `quality:` block as part of its first
write -- never a separate follow-up write.

`approve_take()` enforces a hard gate: a take whose `quality:` block
has `status == "FAIL"` cannot be approved; `ArtworkQualityEvaluationError`
lists every blocking check that failed. A take with `status ==
"WARNING"` can still be approved (WARNING is advisory, never blocking
by construction -- see the rollup rule above); a take with no
`quality:` block at all (no default profile existed at generation
time) can also still be approved -- `approve_take()` has no quality
opinion about a take nobody asked it to evaluate. Evaluating a take
never retroactively touches its `approval_status`/`published` fields
or deletes its media file, even when the fresh report is FAIL --
verified directly against real Canon data (see Proof of concept,
below).

`evaluate_artwork_take()` (`numeria_forge.quality.take`) is the
standalone re-evaluation path: loads a real take from Canon by id,
resolves a Quality Profile (explicit `quality_profile_id`, or the
Foundation default if omitted -- raising `ArtworkQualityEvaluationError`
if neither resolves, unlike Style/Appearance/Composition's own
silent-skip convention, since a requested evaluation that produces no
report is not a quiet no-op), runs `evaluate()`, and rewrites the
take's own `quality:` block on disk with the fresh report. Used by
`forge artwork quality evaluate`, the Studio's "Evaluate Quality"/
"Re-evaluate Quality" action, and nothing else -- `asset_management_
service`'s own read paths only ever read whatever `quality:` block a
take already carries.

## CLI

- `forge artwork quality profiles` -- list registered `ArtworkQualityProfile` records.
- `forge artwork quality evaluate <take-id> [--profile <id>]` -- re-run `evaluate_artwork_take()` and print the resulting status.
- `forge artwork quality report <take-id>` -- print a take's own already-recorded `quality:` block without re-evaluating.

## Studio

**Quality Profile Studio** (`apps/studio/frontend/src/studios/
QualityProfileStudio/`) is a new Bible-shaped Studio built entirely
from the shared `components/bible/` primitives (`BibleRail`,
`BibleMetadataPanel`, `BibleResolvedSpecificationPanel`,
`BibleDiagnosticsPanel`, `BibleUsagePanel`) that every prior Bible
Studio already reuses -- no new shared-component work was needed. Its
own form fields are specific to this entity: `minimum_width`/
`minimum_height` number inputs, an `allowed_formats` checklist read
from `GET /api/quality-profile/formats` (never a hand-duplicated
frontend list), and five `require_*` checkboxes with inline
descriptions. Its own Usage panel lists every `ArtworkTake` that
recorded this profile's id in its own `quality.quality_profile_id`,
with each entry's live status (PASS/WARNING/FAIL) and evaluation
timestamp.

**Artwork Authoring Panel** (`ArtworkAuthoringPanel.tsx`) gains a
Quality section on every take card: a status badge, a list of any
failing checks (blocking failures styled red, the advisory check
styled yellow), and an Evaluate/Re-evaluate Quality button calling
`POST /api/artwork-authoring/artwork-takes/{id}/evaluate-quality`.

**Asset Management Studio** (`AssetDetailPanel.tsx`) gains a matching
Quality card in its detail view, reading the same `quality` block now
included on `AssetSummary`/`AssetDetail`.

## Validator

`ArtworkQualityProfileValidator` (`packages/numeria-forge/src/
numeria_forge/domain/canon/validation/artwork_quality_profile.py`,
validator name `canon.quality-profile.governance`) is WARNING-only,
opt-in (`default_enabled=False` -- today only one proof-of-concept
Quality Profile exists in the real Foundation, and nothing here should
be build-blocking yet), and flags semantic governance problems the
resolver deliberately doesn't reject: missing `name`
(`quality-profile.missing-name`), an invalid or ambiguously-defaulted
`is_default` (`quality-profile.invalid-default`), more than one active
default across all `CANON` profiles (`quality-profile.multiple-defaults`),
a non-positive `minimum_width`/`minimum_height`
(`quality-profile.invalid-minimum-dimension`), an empty or
unrecognized `allowed_formats` entry (`quality-profile.invalid-allowed-formats`),
a non-boolean `require_*` flag (`quality-profile.invalid-require-flag`),
and one cross-entity check: any `ArtworkTake` whose own `quality.
quality_profile_id` no longer resolves to a real `ArtworkQualityProfile`
(`quality-profile.not-found`) -- computed from real Canon data, the
same "real usage, not a synthetic count" discipline `CompositionBibleValidator`'s
own cross-entity checks already apply.

## Proof of concept

Two real, non-synthetic outcomes were produced against the real
Detective Derivative Canon (not a scratch copy):

- `NUM-ARTTAKE-000015` (a new take, attempt 5 of `NUM-ARTWORK-000001`)
  was generated for real through `generate_take()` against
  `DeterministicRenderProvider`. Its `generation:` block carries a real
  `prompt_checksum`, `style_bible_id: NUM-STYLE-000001`,
  `appearance_id: NUM-APPEAR-000001`, and `composition_bible_id:
  NUM-COMP-000001`; its `image:` block carries a real checksum. Its
  `quality:` block evaluated to `WARNING` -- only the advisory
  external-provider-audit check failed, exactly as expected for the
  placeholder provider -- and it was successfully approved via
  `approve_take()`, proving a WARNING-status take is not blocked.
- `NUM-ARTTAKE-000003` (a pre-existing, already-published take that
  predates this release's provenance fields entirely) was
  re-evaluated via the standalone `evaluate_artwork_take()`. It
  correctly produced `FAIL` (five blocking provenance/checksum
  failures, plus the one advisory failure). Its `image.png` file and
  its `approval_status`/`published` fields were confirmed unchanged on
  disk afterward -- evaluating a take to FAIL never retroactively
  deletes media or unpublishes already-approved content; the gate only
  ever affects *future* `approve_take()` calls.

## Compiler and determinism

The real Foundation was compiled twice via `FoundationCompiler().compile()`
after this release's Canon and pipeline changes; both runs reported
`success: True`. All build artifacts were confirmed byte-identical
between the two runs except `reports/compile.json`'s own volatile
fields (`duration_seconds`, `compilation_id`, `compiled_at`) -- the
same accepted non-determinism every prior release's own Compiler Law
#1 verification already establishes; see `governance/COMPILER_LAWS.md`.

## Tests

- `packages/numeria-forge/tests/quality/test_resolver.py` -- field
  normalization, every structural rejection case (unknown id, wrong
  type, non-`CANON` status, each invalid/missing governed field), and
  `default_artwork_quality_profile_id()`'s exactly-one-default rule.
- `packages/numeria-forge/tests/quality/test_evaluator.py` -- PASS,
  WARNING-only (missing external audit), and FAIL scenarios exercising
  every one of the twelve checks directly, plus the
  `take_kind == "scene_illustration"` appearance-check skip and the
  `require_*` gating behavior.
- `packages/numeria-forge/tests/domain/canon/validation/
  test_artwork_quality_profile.py` -- all seven `ArtworkQualityProfileValidator`
  diagnostic codes, mirroring `test_composition_bible.py`'s own
  structure and shared `conftest.py` helpers.
