# Studio API Client Error Handling (v4.8.4)

## Bug report

A live screenshot showed clicking "Validate Chapter" (Story Forge)
producing a red error box reading:

```
Something went wrong
[object Object]
```

Backend logs told a clean story: `POST /api/ai/draft` 200 OK, then
`POST /api/creator/scenes/validate` 422 Unprocessable Entity. The
backend correctly rejected a malformed request and correctly returned
a real, readable reason for FastAPI to describe *why* -- the frontend
just never showed it.

## Root cause

FastAPI's automatic validation-error response body has a specific
shape: `{"detail": [{"loc": [...], "msg": "...", "type": "..."}]}` --
`detail` is an **array of objects**, one per failing field. That's
different from every handwritten `HTTPException(..., detail="...")`
in this backend (409s, 500s), where `detail` is a plain **string**.

Nearly every file in `apps/studio/frontend/src/api/*.ts` independently
reimplements its own small fetch-and-error-handle wrapper
(`postJson`/`request`/`patchJson` -- no shared HTTP client module
existed before this release). Each copy assumed `detail` was always a
string, in one of two ways:

- `throw new Error(payload.detail)` -- passing the array straight into
  `Error()`. JavaScript silently stringifies that via `String()` to
  the literal, useless text `"[object Object]"` -- exactly what the
  user saw.
- A truthiness check that happened to catch the array case and fall
  back to a generic `"Request failed: ..."` message -- safe, but
  discarded the real reason FastAPI gave.

Because this wrapper was copy-pasted rather than shared, the same bug
existed in slightly different textual variants in roughly 27 files.
`scenes.ts` (the file behind "Validate Chapter") was one of them,
which is what turned Bug 3's real 422 reason into an opaque
`[object Object]` box instead of a message anyone could act on.

## Fix

New shared module, `apps/studio/frontend/src/api/httpError.ts`,
exporting one function: `extractErrorMessage(payload, response)`. It
handles all three shapes a Studio backend response can actually send:

- a plain string `detail` (every handwritten `HTTPException`) -- used
  as-is;
- a FastAPI validation array -- mapped to `"field.path: message"` per
  item (dropping the leading `"body"` segment of `loc`, which is
  implementation noise, not information) and joined with `"; "`;
- neither (network-level failure, no JSON body, or an unrecognized
  shape) -- falls back to `"Request failed: {status} {statusText}"`,
  the same fallback every wrapper already had.

25 of the 27 duplicated wrappers were swept to `throw new
Error(extractErrorMessage(payload, response))` in place of their own
ad hoc logic, with the shared import added: `ai.ts`,
`animationStudio.ts`, `artwork-authoring.ts` (3 independent
fetch-wrapper functions in this one file, all three patched),
`artworkStyle.ts`, `asset-management.ts`, `bookStudio.ts`,
`characterAppearance.ts`, `characterDna.ts`,
`characterReferenceSet.ts`, `compositionBible.ts`, `concepts.ts`,
`constellations.ts`, `dashboard.ts`, `galaxies.ts`,
`generationProviders.ts`, `productionJobs.ts`, `productionStudio.ts`,
`qualityProfile.ts`, `relationships.ts`, `scenePlanning.ts`,
`scenes.ts`, `storyArchitect.ts`, `voice-authoring.ts`,
`workspaceStudio.ts`, `world.ts`.

## Declined, with reasons

**`auth.ts` and `workspaceMembers.ts` were left unpatched.** Both use
a distinct, purpose-built `ApiError` class (`workspaceMembers.ts`'s
carries a `.code` field for programmatic handling) and already
type-check `detail` before using it -- a string is used directly, a
structured `{code, message}` object (this backend's other documented
4xx shape, used by auth/membership endpoints specifically) is
unpacked field-by-field, and anything else falls back to a generic
message. Neither ever coerces an array into `Error()`, so neither
exhibits this bug; folding them into the shared helper would be a
refactor for its own sake, not a fix, and would need to preserve the
`.code` field `workspaceMembers.ts` callers rely on -- out of scope
for a bug-fix release.

## Verification

`npx tsc -b` clean (0 errors) across the full frontend after the
sweep. Confirmed by inspection that `auth.ts`/`workspaceMembers.ts`
already fail safely (never produce `"[object Object]"`) and were
correctly left out of the mechanical sweep.

## Files changed

- `apps/studio/frontend/src/api/httpError.ts` (new)
- 25 files listed above under Fix
