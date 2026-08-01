# Artwork Take Studio (v1.28.0)

## What prompted this

A PRD titled "Artwork Take Studio," theme "From approved artwork specification
to published portrait in one seamless workflow." Its own framing of the
problem: Character Studio's Artwork tab let a user navigate to a Character's
Artwork Gallery, but the workflow dead-ended there -- no way to create,
upload, review, approve, or publish actual artwork from inside Character
Studio. "The application exposes Canon structure instead of a user workflow."
The PRD's own north star: a first-time user should be able to publish a
character portrait without ever needing to understand that "Artwork" and
"ArtworkTake" are two different Canon entity types.

## Scoping this against what already existed

Research turned up something important before any code was written: the
overwhelming majority of the PRD's UI surface -- take history, version
comparison, publish confirmation, quality/identity status, the fullscreen
lightbox -- already existed as reusable, prop-driven "dumb view" components
under `apps/studio/frontend/src/components/artwork/` (`ArtworkTakeGallery`,
`ArtworkTakePreview`, `ArtworkTakeComparison`, `PublishedArtworkCard`,
`PublishTakeDialog`, `Lightbox`, `QualityStatusPanel`, `IdentityStatusPanel`).
They were built for the standalone Artwork Studio, but architecturally
designed for exactly this kind of reuse -- none of them assume where they're
mounted. The highest-leverage path was reusing them as-is, wiring a new,
narrower "smart" container (`ArtworkTakeStudioPanel.tsx`) that opens when a
Character Studio Artwork Gallery card is selected, rather than rebuilding any
of that interaction surface from scratch.

The one genuinely new piece of production logic this release needed: the
existing `attach_asset()` upload path writes an image straight to the Artwork
record's `image_path`, live immediately, bypassing the entire
Draft -> Review -> Approve -> Publish take pipeline every generated image
already goes through. That doesn't satisfy "every new Artwork Take begins as
Draft" for uploads. A new, parallel take-creation path was needed so uploads
and generations become interchangeable inputs to the same governed pipeline.

## Real tensions between the PRD and this codebase's existing architecture

**AI Prompt Editor.** The PRD asks for an editable Prompt / Negative Prompt /
Style / Provider / Seed. Since v1.1.0, artwork generation prompts are
auto-composed server-side from Style/Appearance/Composition Bibles --
`GenerateForTargetRequest`'s own docstring says "No prompt field -- there is
nothing for a producer to write." Free-text prompt editing would let a
producer bypass governed Canon inputs. Resolved by exposing only `seed` as an
editable, regenerate-triggering field (`GenerateForTargetRequest.seed` /
`generation_params={"seed": ...}`), with the composed prompt itself staying
read-only. This is a governance guarantee worth protecting, not a gap to
patch around.

**Delete.** The Draft Workflow section lists Delete as an action. Every take-
writing function in `pipeline.py` and its own module comment
(`artwork_authoring.py:479`) documents "never modified or deleted, stays in
history" as a deliberate design principle -- no DELETE endpoint exists
anywhere in the artwork-authoring surface. Declined; Reject is the real,
governed equivalent (marks a take rejected, keeps it in history for audit).

**Upload format support.** The PRD names PNG/JPEG/WEBP for Upload Artwork.
`validate_image()`'s own `SUPPORTED_FORMATS = ("png",)` constraint, combined
with this Foundation having zero image-decoding dependency (no Pillow, no
equivalent), means there's no way to derive real pixel dimensions from a
JPEG or WEBP without either a new dependency or a hand-written decoder for
each format. Scoped this pass to PNG only, with a hand-rolled PNG IHDR-chunk
parser (`_read_png_dimensions()`) rather than adding a new third-party
dependency for one release. JPEG/WEBP is a real, honestly-declared gap for a
future pass, not silently dropped.

**Live "Hero Preview."** The PRD's own "How this portrait appears" section
asks for simultaneous live previews across Character Library, Hero Command
Deck, Book Cover, and Relationship Graph. Actually mounting four other
Studios' components inside this panel isn't realistic in one pass. Declined
in favor of what already exists and is honest: `refreshStudio()` (the one
existing "refetch everything" mechanism) is called after every mutation, so
Character Library and Hero Command Deck update live with no page reload --
which was the acceptance criterion that actually mattered.

**Pan/zoom, Crop.** `Lightbox.tsx`'s own docstring already documents
click-to-zoom as the deliberately-scoped-down interaction (no drag-to-pan).
Declined building true pan/zoom or a crop tool in this pass; the existing
zoom toggle is reused as-is.

## What shipped

### Backend

- `packages/numeria-forge/src/numeria_forge/artwork/pipeline.py`:
  `_read_png_dimensions()` (hand-rolled PNG IHDR parser, PNG spec: signature
  + 4-byte length + `IHDR` + width/height as two big-endian uint32s at a
  fixed 16-byte offset) and `create_upload_take()` -- the upload counterpart
  to `generate_take()`. Same take-reservation, write, and readback-checksum
  discipline (v1.6.4's own "never trust that a successful write actually
  matches what's on disk" convention); deliberately skips automatic quality/
  identity evaluation, since neither applies to an image nobody asked this
  Foundation to generate -- `approve_take()` already treats a take with no
  `quality:`/`identity_evaluation:` block as unblocked, so this isn't a new
  code path there, just a take that arrives with those blocks absent.
- `apps/studio/backend/app/models/artwork_authoring.py`: `UpdateArtworkRequest.
  name` (Rename action -- `name` was previously write-once at creation),
  `GenerateForTargetRequest.seed` (AI Prompt Editor's one editable field),
  new `UploadTakeResponse` (mirrors `GenerateArtworkResponse` field-for-field
  so the Studio's "after Generate" and "after Upload" rendering share one
  code path).
- `apps/studio/backend/app/services/artwork_authoring_service.py`:
  `update_artwork()` threads `name`; `generate_for_target()` threads `seed`
  into `generation_params`; new `upload_take()` method calling
  `create_upload_take()`.
- `apps/studio/backend/app/routers/artwork_authoring.py`: new
  `POST /artwork/{artwork_id}/takes/upload` endpoint, mirroring the existing
  `attach_asset` router pattern (`UploadFile`, acting-user plumbing via
  `get_current_user_optional`, same 404/400 error mapping).

### Frontend

- `apps/studio/frontend/src/api/artwork-authoring.ts`: `name?`/`seed?` added
  to the matching request interfaces, new `UploadTakeResponse` interface,
  new `uploadArtworkTake()` (mirrors `attachAsset()`'s FormData/fetch shape).
- `apps/studio/frontend/src/studios/CharacterStudio/components/ArtworkTakeStudio/
  ArtworkTakeStudioPanel.tsx` (new): the smart container. Fetches its own
  `ArtworkDetail`, owns busy/error state, and wires Generate / Upload /
  Rename / Approve / Reject / Publish / quality-reevaluate / identity-
  reevaluate / regenerate-with-identity-lock to the real API, calling
  `onChanged()` (the parent's `refreshStudio()`) after every mutation.
  Empty state matches the PRD's own copy ("No artwork has been created yet.
  Choose how to begin." with Generate Artwork / Upload Artwork side by
  side); once a take exists, reuses `PublishedArtworkCard` for the large
  preview and `ArtworkTakeGallery` (opened via "History") for take history,
  compare, and the full take-detail/approve/publish flow -- all unmodified,
  dumb views.
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.tsx`: the
  dead `<ul>` gallery is now a grid of real `<button>` cards; selecting one
  sets `selectedArtworkId` and mounts `ArtworkTakeStudioPanel` in its place.
  `selectedArtworkId` resets to `null` alongside the existing per-character
  tab-reset effect, so a stale Artwork id from a previous hero never leaks
  into the next one's Artwork tab.

## Verification

`npx tsc -b --force` in `apps/studio/frontend`: clean (exit 0).

Backend Python files (`ast.parse`): `pipeline.py`, `models/artwork_authoring.
py`, `services/artwork_authoring_service.py`, `routers/artwork_authoring.py`
all parse cleanly. Live execution of the FastAPI service layer isn't
possible in this sandbox (no network access to install `pydantic`/`fastapi`),
consistent with this session's established verification pattern for Studio
backend changes.

`create_upload_take()` and the seed-threaded `generate_take()` call were both
exercised directly against real Canon data (`NUM-ARTWORK-000003`, Detective
Derivative's own artwork slot) -- the parts of this release that don't
require the FastAPI layer and therefore could run in this sandbox:

- A hand-built 64x48 PNG was uploaded through `create_upload_take()`: the
  IHDR parser correctly read back `64x48`, the take was written with
  `generation.source: manual_upload`, and the readback-checksum matched.
  Validation correctly failed on "dimensions below minimum" (64px is
  under this Foundation's minimum artwork side) -- proof the real validator
  is wired in, not bypassed.
- `generate_take()` was called with `generation_params={"seed": 424242}`;
  the resulting `entity.yaml` recorded `seed: 424242` in its
  `generation_params` block, confirming the seed override reaches the take
  rather than being silently dropped in favor of the default
  attempt-number-derived seed.

Both verification takes and their `HAS_ARTWORK_TAKE` relationships were
removed afterward -- this was sandbox verification against real Canon data,
not new content for this release.

## Out of scope, declined with reasons

Video generation, animation, pose editor, layer editor, PSD editing,
background removal, external asset management, batch rendering,
collaborative editing, and version branching were all explicitly out of
scope in the PRD itself. JPEG/WEBP upload, true drag-to-pan/zoom, a crop
tool, and simultaneous live cross-Studio Hero Preview mounts were in the
PRD but declined this pass for the reasons above -- real gaps, not silent
omissions.

## Files

- `packages/numeria-forge/src/numeria_forge/artwork/pipeline.py`
- `apps/studio/backend/app/models/artwork_authoring.py`
- `apps/studio/backend/app/services/artwork_authoring_service.py`
- `apps/studio/backend/app/routers/artwork_authoring.py`
- `apps/studio/frontend/src/api/artwork-authoring.ts`
- `apps/studio/frontend/src/studios/CharacterStudio/components/ArtworkTakeStudio/ArtworkTakeStudioPanel.tsx` (new)
- `apps/studio/frontend/src/studios/CharacterStudio/components/ArtworkTakeStudio/ArtworkTakeStudioPanel.css` (new)
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.css`
- `docs/architecture/ARTWORK_TAKE_STUDIO.md` (new)
