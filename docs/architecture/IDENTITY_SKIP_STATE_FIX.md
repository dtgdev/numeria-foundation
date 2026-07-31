# Identity Evaluation Skip-State and Rejection-Gate Fix (v1.16.1)

v1.16.0 built `evaluate_character_identity()` and its `skipped` status
correctly from day one -- confirmed again this release by re-reading
`continuity/reference.py` and `continuity/evaluator.py`: a take with no
resolvable identity reference gets `status: skipped`, `score: null`,
never a verdict on the image, and nothing in that code path ever wrote
`approval_status: rejected`. So the reported bug -- "Missing Appearance
/ Reference Set -> Identity cannot be evaluated -> Take is incorrectly
rejected" -- was real, but not where the bug report's own suggested
search pattern (`if identity_status != "passed": reject_take()`) said
to look. No such broad rejection gate exists anywhere in this
Foundation; `reject_take()`/`reject_artwork()` are explicit, manual-only
producer actions.

## Root cause: a different, older evaluator with the same blind spot

`numeria_forge.quality` (v1.4.0, the Quality Gate, not v1.16.0's own
new code) runs its own independent check --
`MISSING_APPEARANCE_PROVENANCE_CODE`, "Appearance Bible Provenance" --
on every portrait take when the resolved `ArtworkQualityProfile`
has `require_appearance_bible: true` (true for the Foundation's one
default profile, `NUM-ARTQ-000001`). Before this fix that check was
hardcoded `blocking=True` whenever `generation.appearance_id` was
empty, with no distinction between two very different situations:

- a real defect (an Appearance *did* exist for the Character but
  wasn't threaded into this particular take), vs.
- an expected, non-defect state (no Appearance or Reference Set has
  ever been authored for this Character at all -- there was nothing to
  thread in).

Both produced the same hard `quality.status: FAIL`, rendered in Studio
as a red "Quality: FAIL" badge, even though `identity_evaluation`
already correctly reported `skipped` (non-blocking) for the exact same
underlying condition. Two independent evaluators, one shared
root cause, only one of them handling it correctly. This coupling is
the actual "false rejection" mechanism the bug report described.

Real, reproducible proof from live Canon data before this fix, take
`NUM-ARTTAKE-000053` (Captain Chain Rule, Turnaround, no Appearance or
Reference Set exists for NUM-CHR-000009 anywhere in this Foundation):

```
quality.status: FAIL
  quality.missing-appearance-provenance: blocking=true, passed=false
identity_evaluation.status: skipped
  score: null
  reason: "No Character Reference Set or published Character
  Appearance could be resolved for this Character -- Reference Set
  Missing."
approval_status: draft
```

## The fix: `appearance_governable`

`evaluate()` (`quality/evaluator.py`) grows one new parameter,
`appearance_governable: bool = True`. The Appearance Bible Provenance
check's `blocking` value is now:

```python
appearance_check_blocking = bool(appearance_id) or appearance_governable
```

- `appearance_id` present -> always `blocking=True` regardless of
  `appearance_governable` (a threading defect stays a defect).
- `appearance_id` absent, `appearance_governable=True` (some Appearance
  or Reference Set *does* exist for the Character, just wasn't threaded
  into this take) -> `blocking=True`, unchanged from before -- this is
  still a real provenance defect worth failing on.
- `appearance_id` absent, `appearance_governable=False` (nothing has
  ever been authored for this Character) -> `blocking=False`. The
  check still reports `passed=False` (nothing to point to) but now
  degrades the take to `WARNING`, never `FAIL`, with a message that
  explains this is expected, not a defect, and names the next step
  ("author one (Character Appearance Studio) to enable full identity
  governance for future takes").

The default of `True` preserves today's stricter behavior for any
caller that isn't updated -- this is additive, not a silent behavior
change for unrelated call sites.

`appearance_governable` is computed with the same best-effort,
defensively-wrapped lookup at both real call sites --
`artwork/pipeline.py`'s `generate_take()` (right before quality
evaluation runs, alongside the existing `continuity_profile`
resolution) and `quality/take.py`'s standalone `evaluate_artwork_take()`
(the "Retry Evaluation" / `forge artwork quality evaluate` path) -- by
calling `resolve_identity_reference()` and checking whether it resolves
to anything at all across all four tiers (Reference Set, published
Appearance, a prior published take's Appearance, or a producer
override). Any exception defaults conservatively to `True`, so a
resolver failure can never accidentally make a real defect look benign.

`generate_scene_take()` needed no changes: its Appearance Bible
Provenance check is already scoped to `take_kind == "portrait"` only
(Scene Illustration takes are `take_kind: scene_illustration`), so this
condition never applies there.

## Scene Plan readiness fix

The Artwork Generation Panel's readiness checklist warned "Scene Plan
Not Linked" for Character Artwork regardless of category. A Turnaround
is a standing character-reference sheet, not tied to any one Scene --
it structurally never needs a Scene Plan link. The other five
categories (expression, pose, palette, costume, prop) can still
reasonably be scene-specific, so the fix is scoped to exactly the one
category that never applies rather than loosening the check for all of
Character Artwork:

```javascript
if (mode === "character" && category !== "turnaround") {
  // ...Scene Linked / Scene Plan Not Linked rows...
}
```

## Real-data proof

Re-ran the fixed `evaluate_artwork_take()` against the same real take,
`NUM-ARTTAKE-000053` (Captain Chain Rule, Turnaround, Appearance
Missing, Reference Set Missing -- the exact reported scenario):

```
Take: NUM-ARTTAKE-000053
Generation: Generated (entity status CANON, unchanged)
Quality: WARNING (was FAIL) -- "no Appearance Bible or Reference Set
  has been authored yet for this Character -- not a defect; author one
  (Character Appearance Studio) to enable full identity governance for
  future takes"
Identity: skipped, score: null, drift: []
  reason: "No Character Reference Set or published Character
  Appearance could be resolved for this Character -- Reference Set
  Missing."
approval_status: draft (never rejected)
Blocking: No (the Appearance check's own blocking flag is now false)
```

This matches every behavior the bug report required: identity status
`skipped`, score `null`, take lifecycle stays `generated`/`draft`, no
identity-drift diagnostic, no automatic rejection.

Confirmed no regression on takes that *do* have a resolvable identity
reference: re-ran the same fixed evaluator against
`NUM-ARTTAKE-000015` (Detective Derivative, has a published
`CharacterReferenceSet`, `appearance_id` present) -- `quality.status`
unchanged (`WARNING`, same as before, for an unrelated non-blocking
check), and the Appearance Bible Provenance check itself stays
`blocking=true, passed=true` exactly as before this fix.

Confirmed determinism: running the fixed evaluator twice against
`NUM-ARTTAKE-000053` produced byte-identical reports (excluding only
`evaluated_at`).

Confirmed no governance-validator regressions: `CharacterContinuityProfileValidator`,
`CharacterReferenceSetValidator`, and `ArtworkQualityProfileValidator`
each report zero diagnostics against the real Canon after this fix.

## Scope

This release is narrowly scoped to the one reported defect and its
Scene Plan corollary. The UI affordances suggested in the bug report
("Author Appearance", "Create Reference Set", "Use as Reference
Candidate" links on the `skipped` identity panel) are a real,
worthwhile follow-up but a distinct piece of UI work, not required to
fix the false-rejection behavior itself -- `IdentityStatusPanel`'s
`skipped` state already renders a clear, correctly non-alarming message
("Character Identity Continuity: skipped -- no identity reference
could be resolved for the Character(s) in this take. This is not a
failed score.") and the underlying Quality Gate no longer blocks on the
same condition. Scoped out of this release; tracked as a follow-up.
