# Character Bootstrap Workflow (v1.16.2)

v1.16.1 stopped the Quality Gate from hard-failing a take just because
no Appearance Bible had ever been authored for its Character -- but it
did so by softening `blocking` on the Appearance Bible Provenance
check, which downgraded `quality.status` from `FAIL` to `WARNING`. The
check still showed up in Studio as a failed, if tolerated, requirement:

```
generation.quality-threshold-not-met:
Appearance Bible Provenance...
```

Meanwhile the Generation Readiness panel (fixed in the same release)
had already stopped listing Appearance/Reference Set as blocking
requirements for the first turnaround. Two policies, same take, in
open disagreement: Generation Readiness said Appearance was optional,
the Quality Gate said it was required-but-forgiven. The Quality Gate
was validating something the generation workflow explicitly allowed.

## Root cause: no real "not applicable" state existed

`QualityCheck` had exactly two dimensions -- `passed` and `blocking` --
and every combination of the two still reads as "this check ran and
had an opinion." There was no way to say "this check does not apply to
this take," only degrees of failing it. A check that's structurally
inapplicable (an Appearance Bible cannot exist before the artwork that
will become it) is not the same thing as a check that applies and
merely tolerates failure. Conflating them is what produced the
contradiction: `_rollup()` still counted the check against the take
and Studio still rendered a "requirement not met" message.

## The two production phases

Every Character now moves through exactly two phases, and the Quality
Gate is aware of which one a given take belongs to:

```
Phase 1 -- Character Bootstrap
Character -> Generate Initial Turnaround -> Review -> Approve ->
Create Appearance Bible -> Create Reference Set
(No Appearance exists yet. No Reference Set exists yet. Valid.)

Phase 2 -- Governed Production
Appearance Bible + Reference Set -> revisions -> scene illustrations
-> books -> animation
(Provenance is now mandatory.)
```

A Character is in Bootstrap for exactly as long as it has never had a
published (`status: CANON`) `CharacterAppearance`. The moment one is
published, every future take for that Character is Governed
Production, permanently -- there is no going back to Bootstrap.

## The fix: `applicable`, not just `blocking`

`QualityCheck` (`quality/evaluator.py`) grows a third field,
`applicable: bool = True`, orthogonal to `passed`/`blocking`:

```python
@property
def severity(self) -> str:
    if not self.applicable:
        return "not_applicable"
    return "blocking" if self.blocking else "advisory"
```

`_rollup()` now excludes non-applicable checks from the FAIL/WARNING
computation entirely -- not "counted as passing," genuinely not
counted:

```python
def _rollup(checks: tuple[QualityCheck, ...]) -> str:
    applicable_checks = tuple(c for c in checks if c.applicable)
    if any(not c.passed and c.blocking for c in applicable_checks):
        return FAIL
    if any(not c.passed and not c.blocking for c in applicable_checks):
        return WARNING
    return PASS
```

`applicable` defaults to `True`, so all 11 other checks in the
evaluator are unaffected -- this is additive.

## Appearance Bible Provenance: three-way outcome

`evaluate()`'s `appearance_governable: bool` parameter (v1.16.1) is
replaced by `is_character_bootstrap: bool = False`, and the check
branches three ways instead of two:

```python
if profile.require_appearance_bible and take_kind == "portrait":
    appearance_id = str(generation.get("appearance_id") or "")
    if appearance_id:
        # Appearance Bible Provenance: PASS, blocking, applicable
        # "generated with Appearance Bible '<id>'"
    elif is_character_bootstrap:
        # Appearance Bible Provenance: PASS, non-blocking, NOT APPLICABLE
        # "not applicable -- this artwork establishes the baseline
        #  Appearance for this Character (Character Bootstrap)..."
    else:
        # Appearance Bible Provenance: FAIL, blocking, applicable
        # "an Appearance Bible already exists for this Character and
        #  should have been threaded into generation"
```

The third branch is the real defect case the check exists to catch:
an Appearance Bible *does* exist for this Character, but this
particular take didn't use it. That still fails, hard, exactly as
before v1.16.1. Nothing about defect detection got weaker -- only the
first-ever turnaround, which structurally cannot carry this
provenance, stopped being treated as a defect.

## `is_character_bootstrap`: narrower than v1.16.1's `appearance_governable`

v1.16.1's `appearance_governable` asked a broad question via
`resolve_identity_reference()`: does *any* identity reference exist
across all four tiers (Reference Set, published Appearance, a prior
published take's Appearance, or a producer override)? v1.16.2 asks a
narrower, more precise one via `find_appearance_for_character()`: has
this Character *ever* had a published Appearance Bible at all?

This is deliberately the same resolver `generate_take()` already calls
to thread `appearance_id` into a take (`pipeline.py`,
`_resolve_optional_appearance()`), so "is there an Appearance Bible to
thread in" and "is this Character in Bootstrap" are now answered by
the exact same lookup -- no second, subtly different definition of
"governed" floating around the codebase. It's also provably sufficient
on its own: a `CharacterReferenceSet` cannot exist without an
Appearance Bible behind it (confirmed by reading `reference/resolver.py`'s
resolution order), so checking Appearance existence alone already
implies Reference Set existence or absence.

Computed identically at both real call sites --
`artwork/pipeline.py`'s `generate_take()` and `quality/take.py`'s
standalone `evaluate_artwork_take()` -- with the same defensive
fallback as before: any resolver exception defaults to
`is_character_bootstrap = False`, so a lookup failure can never
accidentally make a real defect look like Bootstrap.

`generate_scene_take()` needed no changes: its Appearance Bible
Provenance check is already scoped to `take_kind == "portrait"` only,
so Scene Illustration takes never carry this check regardless of
phase.

## Studio: a real Not Applicable state, not a hidden warning

`QualityStatusPanel.tsx` now renders non-applicable checks in their
own neutral section, unconditionally, regardless of overall status --
so "Appearance Bible Provenance: Not Applicable" is visible even on a
take whose overall `quality.status` is `PASS`:

```typescript
const notApplicable = checks.filter((c) => c.applicable === false);
const applicableChecks = checks.filter((c) => c.applicable !== false);
```

Only `applicableChecks` feed the failed-blocking/failed-advisory
computation that drives the FAIL/WARNING banners. `QualityProfileStudio.tsx`'s
static reference-table description for
`quality.missing-appearance-provenance` was updated to document the
bootstrap exception for anyone auditing the profile in the abstract,
without that check ever having run.

## Real-data proof

Re-ran the fixed `evaluate_artwork_take()` against `NUM-ARTTAKE-000053`
(Captain Chain Rule, Turnaround -- no Appearance has ever been
published for NUM-CHR-000009):

```
Appearance Bible Provenance:
  passed: true, blocking: false, applicable: false
  severity: not_applicable
  "not applicable -- this artwork establishes the baseline Appearance
  for this Character (Character Bootstrap); no Appearance Bible has
  been authored yet, so none could have been recorded here. Once this
  take is approved, publish it as this Character's Appearance Bible
  (Character Appearance Studio) to enter Governed Production for
  future takes"

Overall quality.status: PASS (was WARNING under v1.16.1, FAIL before
that)
```

Every other check on the take (format, dimensions, checksums, Style
Bible, Composition Bible, provider metadata, media, external audit)
already passed independently, so removing the one non-applicable check
from `_rollup()`'s accounting brings the take all the way to `PASS` --
Bootstrap-phase artwork is no longer penalized at all for a provenance
requirement it cannot possibly satisfy.

Confirmed no regression on Governed Production: re-ran against
`NUM-ARTTAKE-000015` (Detective Derivative, has a published
`CharacterReferenceSet` and `appearance_id` present) --

```
Appearance Bible Provenance:
  passed: true, blocking: true, applicable: true
  severity: blocking
  "generated with Appearance Bible 'NUM-APPEAR-000001'"
```

identical to pre-v1.16.2 behavior; overall `quality.status` unchanged
(`WARNING`, from the same unrelated non-blocking advisory check as
before).

Confirmed determinism: running the fixed evaluator twice against
`NUM-ARTTAKE-000053` produced byte-identical reports (excluding only
`evaluated_at`).

Confirmed no governance-validator regressions:
`ArtworkQualityProfileValidator` and `CharacterContinuityProfileValidator`
report zero diagnostics; `CharacterReferenceSetValidator` reports one
pre-existing `WARNING` (`NUM-CHARREF-000001` references an unpublished
take for role `front_portrait`) that is unrelated to this change and
was not introduced by it.

## Scope

This release is narrowly scoped to reconciling the Quality Gate with
Generation Readiness for the Appearance Bible Provenance check. The
same phase-aware pattern (`applicable`, `is_character_bootstrap`)
generalizes to any future check that only makes sense once governed
production has started -- that generalization (e.g. per-workflow-stage
profile configuration, as sketched in the original proposal) is a
reasonable follow-up but not required to fix the reported
contradiction, and is scoped out of this release.
