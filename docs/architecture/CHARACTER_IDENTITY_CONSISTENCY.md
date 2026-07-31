# Character Identity Consistency for Production (v1.16.0)

Every prior Bible/Profile release taught Numeria a governed creative
*ingredient* -- Style, Appearance, Composition, Quality, Reference,
Scene Plan -- folded into generation. This release is different: it
teaches Numeria to check something *after* generation that spans many
takes over time -- does a recurring Character still look like
themselves? A production with dozens of takes across many Scenes
inevitably regenerates a Character's portrait or illustration more
than once; nothing before this release noticed if take #12 quietly
drifted from take #1's own locked traits. `CharacterContinuityProfile`
is Canon's own governed continuity contract, and
`evaluate_character_identity()` answers exactly one question per
Character per take: does this candidate still match the identity
reference that currently governs them.

```
Canon defines which traits are identity-defining, and the pass/review thresholds.
Identity Reference Resolution picks the one Appearance Bible a Character is judged against.
The evaluator diffs a candidate against that reference, over locked traits only.
Studio/CLI surface the result. A producer may override it, never overwrite it.
```

## What "governed" means here

`CharacterContinuityProfile` is a new Canon entity type
(`NUM-CHARCONT-######`,
`packages/numeria-forge/src/numeria_forge/domain/canon/prefixes.py`)
with `thresholds` (`pass`/`review`, both 0-1, `pass` the higher bar),
`policy` (`require_reference_set`, `block_reel_publish_on_failure`,
`allow_manual_override`, all booleans), and `locked_traits` -- which
traits this profile actually enforces, drawn from the *existing*
Character Identity Lock Rule vocabulary
(`numeria_forge.appearance.identity_lock.IDENTITY_DEFINING_FIELDS` +
`IDENTITY_DEFINING_DIVERSITY_FIELDS`, 13 traits total: `hair`, `eyes`,
`face_shape`, `skin_tone`, `height`, and eight
`diversity_attributes.*` fields) -- never a new, separately maintained
trait list. Like every other Bible/Profile, only one CANON profile is
ever the active default at a time (`is_default: true`). One
proof-of-concept record exists today, `NUM-CHARCONT-000001` ("Numeria
Storybook Character Continuity"), `pass: 0.9`, `review: 0.7`, at
`knowledge/character-continuity-profiles/
NUM-CHARCONT-000001-numeria-storybook-character-continuity/`.

## Identity Reference Resolution (four tiers)

`numeria_forge.continuity.reference.resolve_identity_reference(character_id,
*, canon, override_appearance_id=None)` picks the one
`CharacterAppearance` a candidate take is judged against, in this
order:

1. **Approved reference set** -- an active `CharacterReferenceSet` for
   the Character (`find_active_reference_set_for_character()`), via
   that Character's own default Appearance.
2. **Published default Appearance** -- `find_appearance_for_character()`,
   the same resolver `generate_take()` already uses at generation
   time.
3. **A prior published take's own recorded Appearance** -- reads the
   Character's published-portrait-take chain
   (`Artwork` -> `ArtworkTake.generation.appearance_id`).
4. **Producer-selected override** -- `override_appearance_id`, when
   given, always wins outright (tier `producer_selected`).

Real-data proof: Detective Derivative resolves via tier 1 (has an
active `NUM-CHARREF-000001` reference set); Delta has no active
reference set and resolves via tier 2 (`NUM-APPEAR-000007`,
`is_default: true`).

## Evaluator

`numeria_forge.continuity.evaluator.evaluate_character_identity()` is,
by design, exactly as structural as `numeria_forge.quality`'s own
evaluator: this Foundation has no pixel-level vision capability, so it
never fabricates a "looks like them" percentage from the image itself.
What it honestly measures: whether the candidate's own
`CharacterAppearance` id exactly matches the resolved reference's
(fast-path `PASSED`, score `1.0`, no diff needed), and if not, a
field-by-field diff over the profile's own `locked_traits` only --
built from the same `identity_snapshot()` the Identity Lock Rule
already uses, so a costume, season, or styling-note change (fields
**not** in `locked_traits`) never counts as drift. Score is
`(locked_traits - drifted) / locked_traits`, compared against the
profile's `pass`/`review` thresholds.

### Six statuses

| Status | Meaning |
|---|---|
| `passed` | At/above `pass` threshold (or fast-path exact match). |
| `needs_review` | Below `pass`, at/above `review` -- worth a look, not blocking. |
| `failed` | Below `review` -- blocking. |
| `evaluation_error` | The evaluator itself couldn't run (missing/malformed resolution entity) -- never a verdict on the image. |
| `skipped` | No identity reference could be resolved at all. "This must not be reported as a failed identity score." |
| `overridden` | A producer accepted a `failed`/`needs_review` result as intentional. The automated `status`/`score` never change; `overridden` is the take's *effective* status only. |

Rollup precedence (worst-first, `evaluation_error` > `failed` >
`needs_review` > `passed` > `skipped`) applies per take across however
many Characters participate in it -- a Scene Illustration take can
involve more than one Character, each with an independent result.

### Twelve drift categories, eight stable diagnostic codes

One diagnostic code per locked trait actually compared (the
`identity.<trait>-drift` family -- `identity.hair-color-drift`,
`identity.face-shape-drift`, `identity.eye-shape-drift`, etc.), plus
five categories reserved for a future pixel-level evaluator this
Foundation does not yet have (`identity.costume-drift`,
`identity.accessory-drift`, `identity.silhouette-drift`,
`identity.character-missing`, `identity.unexpected-character` --
placeholders, never populated by this structural evaluator). Eight
stable summary codes cover the take/Character-level outcomes:
`production.character-identity-drift`,
`production.character-identity-score-low`,
`production.character-reference-missing`,
`production.character-identity-profile-invalid`,
`production.character-identity-evaluator-error`,
`production.character-identity-evaluation-skipped`,
`production.character-identity-override-required`,
`production.character-identity-blocks-publication`.

## Pipeline + prompt integration

`numeria_forge.artwork.prompt.build_prompt()` grows one new,
deterministic, optional clause: `_identity_lock_clause()`. When both
an `appearance` and `identity_lock_traits` are resolved, the clause
opens with **"CHARACTER IDENTITY -- LOCKED."**, states the value of
every locked trait that has one, and closes by naming which aspects
*may* vary (costume, pose, expression, environment -- anything outside
`locked_traits`) so a provider isn't told everything is frozen.
`generate_take()`/`generate_scene_take()` run
`evaluate_take_identity()` automatically right after generation,
writing a fresh `identity_evaluation:` block onto the take -- always
its own top-level key, alongside (never inside, never merged with)
`quality:`. "One result must never overwrite or hide the other."

## Studio + CLI

`forge artwork identity evaluate|report|override|regenerate` mirrors
`forge artwork quality`'s own command shape. Studio exposes the same
four actions from the Artwork Generation Panel and Take Gallery:
`IdentityStatusPanel` (`apps/studio/frontend/src/components/artwork/
IdentityStatusPanel.tsx`) renders per-Character cards for anything
`needs_review`/`failed`/`evaluation_error`, an inline Override
form (reason required, disabled while busy), and a distinct
**Regenerate with Identity Lock** action (separate from generic
regenerate) that links the new take's provenance back to the failed
one it was regenerated from. Take Gallery thumbnails and the
Generation Panel Result Card both carry a small identity badge
alongside the existing quality badge (never merged into one). The
Animation Studio's Reel view gained a continuity panel
(`GET /reels/{reel_id}/continuity`) summarizing per-Scene-page status
across the whole Reel.

## Manual override governance

`record_manual_identity_override()` writes an `override:` sub-block
onto one Character's entry within a take's `identity_evaluation:`
block -- `reviewed_by`, `reason`, `automated_score` (a copy, for
audit), `timestamp` -- and flips only that entry's `effective_status`
to `overridden`. It never touches the automated `status`/`score`/
`drift` fields. "The automated score must remain unchanged." A take
with one overridden Character and one still-failing sibling still
rolls up to `failed` at the take level -- override is scoped to one
Character's own result, never a blanket pass for the whole take.

## Real-data proof of concept (Detective Derivative + Delta)

Ran `evaluate_take_identity()` for real against five actual
`ArtworkTake` records, writing genuine `identity_evaluation:` blocks:

- `NUM-ARTTAKE-000020`/`-000021` (Detective Derivative) -- `passed`,
  score `1.0`, fast-path (single Appearance record exists; no
  revisions).
- `NUM-ARTTAKE-000024` (Delta) -- `skipped`; this take carries no
  `generation.appearance_id` at all.
- `NUM-ARTTAKE-000026` (Delta) -- `needs_review`, score `0.8462`; a
  **real, naturally occurring** two-trait drift
  (`diversity_attributes.hair_texture`, `diversity_attributes.
  body_type`) between the take's candidate Appearance and Delta's
  default reference Appearance -- not fabricated, an authentic
  production case.
- `NUM-ARTTAKE-000028` (Delta) -- `passed`, score `1.0`; generated
  from the exact Appearance that is Delta's own current default.

Recorded a real manual override on `NUM-ARTTAKE-000026`'s
`needs_review` result (`record_manual_identity_override()`) --
confirmed the automated `score`/`status`/`drift` were left byte-for-
byte unchanged and only `effective_status` flipped to `overridden`.

Ran a bounded, clearly-labeled **synthetic** stress test (console-only,
never written to Canon) comparing Delta's real candidate Appearance
against Professor Probability's real, structurally distinct Appearance
as a deliberately mismatched tier-4 override reference -- confirmed
`failed`, score `0.4615`, 7 of 13 locked traits drifted, correct
per-trait diagnostics -- proving the `failed` path and diagnostics
work correctly, since no real Character pairing in this Foundation's
current Canon happens to produce a natural `failed` case today.

`CharacterContinuityProfileValidator` (opt-in, WARNING-only) ran
against the real Canon: zero diagnostics -- the one real
`CharacterContinuityProfile` and all `identity_evaluation.
continuity_profile_id` references on real `ArtworkTake`s are
structurally and semantically sound.

Re-running `evaluate_take_identity()` twice against the same take
produced identical results (score, status, drift, reason) excluding
only the `evaluated_at` timestamp -- confirming determinism.

## Scope cuts from the full spec

- **No pixel-level/vision-based drift detection.** This evaluator is
  structural only (compares recorded `CharacterAppearance` field
  values), consistent with every other evaluator in this Foundation.
  The costume/accessory/silhouette/character-presence drift
  categories are reserved codes, not yet populated -- see "Known
  Evaluator Limitations" below.
- **Production-wide continuity reporting** (spec's own cross-Reel
  rollup) was scoped down to the Reel-level report already built in
  task #957/#959; a Production-wide aggregate across multiple Reels
  was not built this release.
- **`require_reference_set` policy enforcement** (blocking generation
  when a Character has no approved reference set) is recorded on the
  profile schema but not yet enforced as a hard gate anywhere in the
  pipeline -- currently informational only.

## Known Evaluator Limitations

This evaluator can only detect drift *between two different
`CharacterAppearance` records*. It cannot detect true pixel-level
generation drift *within* a single, unchanged Appearance record (a
provider rendering the same locked traits inconsistently across takes)
-- that would require an actual vision-capable evaluator this
Foundation does not yet have. `skipped` is a normal, non-failing
result whenever no identity reference resolves at all (a new
Character with no reference set, no published Appearance, and no
prior published take) -- this must never be read as a quality
judgment on the take itself.
