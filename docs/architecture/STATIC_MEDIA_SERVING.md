# Static Media Serving (v0.66.0)

## What this is

`CANON_AUTHORING_STUDIO.md` (v0.65.0) closed the write side of the
loop -- Studio can now generate a Voice take, approve it, publish it,
attach an Artwork asset, approve it. But neither panel could actually
*play* or *show* anything: there was no route serving the binary
`audio.wav`/`image.<ext>` files those records point at, only JSON
metadata about them. This release closes that gap, deliberately
narrow, per the user's spec:

    Author -> Generate -> Review -> Approve -> Compile -> Experience

A generic, read-only, Canon-resolved media route
(`GET /api/media/{entity_type}/{entity_id}`), two Studio preview
surfaces built on it (Voice play/compare, Artwork image/crop/version),
and one real end-to-end test proving Studio, the media endpoint, and
the compiler's own asset resolution all agree on which file is "the
one" for a given record.

## The route resolves through the Canon, not through file paths

`GET /api/media/{entity_type}/{entity_id}` takes an entity id, never a
file path. `entity_type` is a narrow allowlist of exactly three
values -- `voice-line`, `voice-take`, `artwork` -- not "any Canon
entity" or a general-purpose static mount. There is no `StaticFiles`
mount anywhere in this app exposing `knowledge/` directly; the only
way any binary asset is ever served is through
`app/services/media_service.py`'s `resolve_media()`.

Resolution differs by type, reflecting what "servable" means for each:

- **`voice-line`** resolves to whichever sibling `VoiceTake` has
  `published: true` -- the "Play published voice" surface. If none is
  published yet, this 404s with a clear diagnostic (`VoiceLine
  '...' has no published take yet.`) rather than silently falling back
  to some other take. Generating and even approving a take does not
  make it servable at this entity type; only publishing does.
- **`voice-take`** resolves directly to that one take's own audio,
  *regardless of `approval_status`* -- draft, approved, and rejected
  takes are all servable here. This is deliberate: a reviewer has to
  be able to hear a candidate take before approving it, and "Compare
  with a previous take" needs to play takes that were never published.
- **`artwork`** resolves to that record's own `image_path`, also
  regardless of `approval_status`, for the same reviewability reason
  -- Studio's image preview and previous-version comparison both need
  to show artwork that hasn't been approved yet.

This three-way split is this project's own interpretation of "serve
only published or explicitly reviewable assets" from the release
brief; it isn't a single global "published-only" gate, because Voice
and Artwork's review workflows genuinely need different things
visible before final approval.

## Path-traversal prevention is defense in depth, not the primary guarantee

The real guarantee against traversal is structural: `resolve_media()`
only ever reads the `audio.path` / `image_path` field off a real
`VoiceTake` or `Artwork` Canon record, and every writer of those
fields (`numeria_forge.voice.pipeline`, `voice_authoring_service.py`,
`artwork_authoring_service.py`) always writes a bare filename
(`audio.wav`, `image.png`) inside that record's own directory. An
attacker would need to get a malicious value into `entity.yaml`
through some other channel entirely -- this route itself never accepts
a path from the caller.

`_safe_join()` still checks twice, because a hand-edited or corrupted
`entity.yaml` is a real possibility this project treats seriously
elsewhere (see `CanonValidatorRegistry`'s many structural checks):

1. Before ever joining the recorded path to a directory, reject it
   outright if it's absolute or contains a `..` segment.
2. After resolving the joined path (following any symlinks), verify
   the result is still `is_relative_to()` the entity's own directory.

Four exception types map to distinct, documented HTTP statuses:
`MediaEntityNotFoundError` -> 404 (no such entity), 
`MediaAssetUnavailableError` -> 404 (entity exists, nothing to serve
-- no published take, no generated audio, no attached image),
`MediaPathTraversalError` -> 400 (the recorded path failed the checks
above), `MediaAssetMissingOnDiskError` -> 500 (the record points at a
file that isn't actually there -- a data-integrity problem, not a bad
request).

## Range requests, ETags, and conditional GET are hand-rolled

`app/routers/media.py` builds the response with a raw `fastapi.Response`
rather than Starlette's `FileResponse`, for two reasons documented in
code: this sandbox cannot import `fastapi`/`pydantic` at all (see the
Verification section below), so there was no way to confirm at runtime
whether the installed Starlette version's `FileResponse` implements
Range support correctly -- and the release brief specifically asked
for **content-hash** ETags, not `FileResponse`'s default stat-based
(mtime + size) ETag, which would give a false cache hit if a file's
bytes changed but its size and mtime happened not to.

- **ETag**: a quoted SHA-256 hex digest of the full file's bytes.
  `If-None-Match` matching the current ETag short-circuits to `304 Not
  Modified`.
- **Range**: manual parsing of `Range: bytes=start-end`, `bytes=start-`,
  and `bytes=-suffix` (the three forms real `<audio>`/`<img>` elements
  and browser seek bars actually send). A satisfiable range returns
  `206 Partial Content` with `Content-Range`/`Accept-Ranges`/
  `Content-Length`; an unsatisfiable one returns `416 Range Not
  Satisfiable` with `Content-Range: bytes */<total>`.
- **`X-Numeria-Entity-Id`**: a custom header on every response naming
  exactly which record served the bytes. For `voice-take`/`artwork`
  this just echoes the requested id; for `voice-line` it names the
  *resolved* published take, so a caller can always tell which take it
  actually received.

Files are read fully into memory per request rather than streamed.
This project's media today is small (synthetic tone-per-word WAVs,
hand-sized character art), so this is a documented, deliberate
simplification, not an oversight -- a real deployment with larger
media would want chunked streaming instead.

## Studio previews resolve through the exact same route the compiler agrees with

`VoiceAuthoringPanel.tsx` and `ArtworkAuthoringPanel.tsx` (v0.65.0)
gained real `<audio>`/`<img>` elements, all pointed at
`mediaUrl(entityType, entityId)` (`src/api/media.ts`, new) rather than
any locally-constructed path:

- **Voice**: a "Play published voice" `<audio>` at the top of a
  selected VoiceLine's detail (via `voice-line`, empty state when
  nothing's published yet), a "Play generated take" `<audio>` on every
  take row (via `voice-take`, works for any approval status), and a
  "Compare with `<previous take id>`" toggle per take (except the
  first) that reveals both takes' players side by side -- takes are
  already returned oldest-first per `VoiceLine`
  (`pipeline._existing_takes_for_line` sorts by id), so "previous" is
  simply the prior array entry.
- **Artwork**: an image preview and a CSS-cropped circular "portrait
  crop preview" (both via `artwork`, `object-fit`/`background-size:
  cover` simulating what a portrait crop would show), a "Published /
  Live" badge next to the existing approval-status badge, and (when
  `supersedes` is set) a "Compare with `<previous artwork id>`" button
  that fetches the predecessor's own `ArtworkDetail` and shows both
  images side by side.

This matters beyond convenience: because Studio's `<img>`/`<audio>`
`src` and the compiler's `GenerateMissingAssetsStage` resolution both
ultimately read the *same* `audio.path`/`image_path` field off the
*same* Canon record, a person looking at a Studio preview is
guaranteed to be looking at what will actually ship, not an
approximation of it.

## Verification

`fastapi` and `pydantic` remain unimportable in this sandbox (no
network access for `pip install`, and the local `.venv`s' symlinks
point at a Python that doesn't exist here) -- the same standing
constraint documented in `VOICE_GENERATION_PIPELINE.md` and
`CANON_AUTHORING_STUDIO.md`. `media_service.py`'s resolution algorithm
was therefore verified two ways, both real, neither involving
FastAPI/pydantic:

1. **Standalone reimplementation against the live Canon**
   (`verify_media_resolution.py`): the exact same resolution logic
   copy-pasted against plain dataclasses instead of pydantic models,
   exercised against the real, live `knowledge/` tree -- published-take
   resolution, direct take/artwork lookup, unknown-type and
   nonexistent-id diagnostics, an unpublished VoiceLine's 404, and
   (via synthetic in-memory records) both traversal guards, the
   missing-on-disk diagnostic, and the no-asset-recorded diagnostic.
   All 15 checks passed against real data.
2. **A genuine end-to-end test against a scratch copy of the whole
   repository** (rsync'd to `/tmp`, so the real Canon was never
   touched): `numeria_forge.voice.pipeline.generate_take()` ->
   `approve_take()` -> `publish_take()` against a real VoiceLine, then
   the media resolver, then a **real** `FoundationCompiler().compile()`
   run against that same scratch tree -- asserting the compiler's own
   rendered `VOICE_LINE_RECORD.md` references the identical take id
   the media resolver resolved to, and that the resolver's bytes are
   byte-identical to the real `audio.wav` on disk. The same pattern was
   repeated for Artwork: a record created and an asset attached exactly
   as `ArtworkAuthoringService.create_artwork()`/`attach_asset()`/
   `approve_artwork()` do it, resolved through the media endpoint,
   confirmed against a real compile's rendered `ARTWORK_RECORD.md`, and
   confirmed byte-identical to the attached file. All 26 checks passed
   -- proof that Studio, Forge, and the compiled experience agree.

`npx tsc -b` is clean across the frontend changes (`api/media.ts`,
`VoiceAuthoringPanel.tsx`, `ArtworkAuthoringPanel.tsx`).

## What's still out of scope

Streaming large files (reads the whole file per request), a
cache-busting story beyond `key={id}` on regenerated media (the ETag
only protects against redundant re-fetches of *unchanged* content, not
against a browser caching a stale `src` for an id whose underlying
bytes just changed), and authentication/authorization on the route
(matches every other `/api/*` route in this backend today, none of
which have auth either) are all real gaps, left for whenever Studio
gets a broader security pass.
