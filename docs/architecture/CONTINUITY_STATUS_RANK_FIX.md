# Fix: Undefined `_CONTINUITY_STATUS_RANK` in Reel Continuity Report (v1.17.3)

## The bug

Opening the Character Identity Continuity panel for any Reel (e.g.
Animation Studio -> "The Adventures of Detective Derivative -- Reel")
crashed the request with "Failed to fetch" and:

```
File ".../app/services/animation_studio_service.py", line 279, in get_reel_continuity_report
    if _CONTINUITY_STATUS_RANK.get(page_status_entry.status, 0) > _CONTINUITY_STATUS_RANK.get(
       ^^^^^^^^^^^^^^^^^^^^^^^
NameError: name '_CONTINUITY_STATUS_RANK' is not defined
```

## Root cause

`get_reel_continuity_report()`'s own docstring (v1.16.0, "Character
Identity Consistency for Production") already described the intended
rollup: "rolls every page's status up into one Reel-wide status via
`_CONTINUITY_STATUS_RANK`'s worst-status-wins precedence." The
function body used that name -- but the dict itself was never actually
defined anywhere in the module. Every call that reached this line (any
Reel with at least one resolved page) crashed immediately; a Reel with
zero pages would have to hit this too, since the loop runs even over
an empty `pages` list -- but in practice any real Reel has pages, so
this was a 100%-reproducible crash for every real user, not an edge
case.

This is a pure oversight, not a logic error: the *intended* behavior
(worst-first rollup) was fully specified in the surrounding code and
docstring; only the dict itself was missing.

## The fix

Defined `_CONTINUITY_STATUS_RANK` at module level in
`animation_studio_service.py`, built from the same status string
constants `numeria_forge.continuity.model` already owns
(`SKIPPED`, `PASSED`, `NEEDS_REVIEW`, `FAILED`, `EVALUATION_ERROR`)
rather than re-hardcoding the strings, so this rollup and
`continuity.model`'s own per-Character `_ROLLUP_PRECEDENCE` can never
silently drift apart on spelling:

```python
_CONTINUITY_STATUS_RANK: dict[str, int] = {
    SKIPPED: 0,
    PASSED: 1,
    NEEDS_REVIEW: 2,
    FAILED: 3,
    EVALUATION_ERROR: 4,
}
```

Mirrors `continuity.model._ROLLUP_PRECEDENCE`'s own worst-first
ordering (`EVALUATION_ERROR` worst, `SKIPPED` lowest/default) at the
next layer up: page -> Reel, rather than Character -> take.

## Scope

One new module-level constant + import in
`apps/studio/backend/app/services/animation_studio_service.py`. No
schema change, no `numeria_forge` package change -- the existing
per-page status values (already written correctly by v1.16.0's take-
level evaluation) were always correct; only the Reel-level rollup that
reads them was broken.

## Verification

- `ast.parse` on the changed file: clean.
- Real-data proof: `numeria_forge.reel.resolve_reel()` +
  the exact rollup loop (copied verbatim from the fixed function, run
  standalone since this sandbox's `apps/studio/backend/.venv` ships a
  Python 3.11-only compiled `pydantic_core` that this sandbox's system
  Python 3.10 can't import -- a pre-existing, previously documented
  environment constraint, not something this fix touches) against the
  real `NUM-REEL-000001` ("The Adventures of Detective Derivative --
  Reel") -- the exact Reel open in the user's screenshot. All 6 pages
  resolved with status `passed`; the rollup correctly returned
  `passed` with zero `NameError`.
- Synthetic worst-first precedence check: a `[skipped, passed,
  needs_review]` sequence rolls up to `needs_review`; a `[passed,
  evaluation_error, failed]` sequence rolls up to `evaluation_error` --
  confirming the ranking order itself, not just the absence-of-crash.
