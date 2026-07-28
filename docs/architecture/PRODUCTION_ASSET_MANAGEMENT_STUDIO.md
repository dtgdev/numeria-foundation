# Production Asset Management Studio (v0.98.0)

## What this is

v0.97.0 completed the ability to generate a production asset through
an interchangeable provider. This release shifts focus from
generation to lifecycle management: a new "Assets" Studio page where
a producer can browse every generated `ArtworkTake`, inspect its full
provenance, compare versions, see a Production's missing-asset
dashboard, and perform existing lifecycle actions -- all without
leaving the page. Lightroom, not Photoshop, per spec: no AI planning,
no queues, no automation, no new business logic.

```
Studio (AssetManagementStudio)
    |
    +-- FilterToolbar / AssetGrid       (list + filter)
    +-- AssetDetailPanel                (preview, metadata, history, timeline, actions)
    +-- CompareView                     (side-by-side, read-only)
    +-- ProductionDashboard             (missing-asset summary)
            |
            v
    /api/asset-management (new, read-only)  +  /api/artwork-authoring (existing, actions)
            |
            v
    numeria_forge.artwork.pipeline / production.assets / production.parameters / production
            |
            v
    ArtworkTake / Production Canon entities
```

No new persistence layer, no Canon schema changes, no changes to the
generation pipeline, the CLI, or the provider abstraction -- this
release is a presentation layer over what already exists.

## 1. Backend: `/api/asset-management` (new, entirely read-only)

`apps/studio/backend/app/services/asset_management_service.py` --
every function is a pure Canon read or a call into an existing
resolver:

- `list_artwork_takes(...)` -- `query.entities_of_type("ArtworkTake")`
  across the whole Canon (no existing service listed takes outside
  one Artwork's scope), filterable by status/provider_id/model/
  character_id/book_id/production_id, all combining with AND.
- `get_artwork_take(take_id)` -- one take's full detail, including its
  raw `generation:` block (`provider_metadata` included when present,
  v0.97.0's own provenance fields).
- `get_artwork_history(artwork_id)` -- calls
  `artwork.pipeline.list_takes()` verbatim, the same function `forge
  artwork list` and the existing Authoring panel already call, so
  version history can never disagree between three different
  surfaces.
- `compare_takes(a, b)` -- both takes' full detail, side by side. No
  pixel diff, no AI analysis.
- `get_production_assets(production_id)` -- calls
  `numeria_forge.production.assets.list_assets()` (v0.94.0/v0.95.0)
  directly, raw pass-through.
- `get_production_dashboard(production_id)` -- `overall_percent`/
  `overall_ready` come straight from `resolve_production()` (v0.85.0);
  the missing-artwork count reuses `list_eligible_targets(
  "artwork.generate", ...)` (v0.92.0) cross-referenced against
  `list_artwork_takes()`'s own already-computed `published` status.
  No independent completeness calculation.

**Production/Character/Book resolution** (`_AssetContext`, the one
piece of real logic in this module): reuses
`list_eligible_targets("artwork.generate", production_id, query)`
verbatim to build an Artwork -> Production map (the same "which
Artwork belongs to which Production" computation the Targeted Actions
Studio already relies on), reads `Artwork.character.id` and
`Production.book.id` as direct Canon pointers (no traversal needed for
either), and memoizes the whole thing once per request so listing
every take stays O(unique Productions), not O(takes).

**Not resolved: Story.** No existing resolver in this Foundation
exposes "which Story does this Artwork's illustration belong to" --
`list_eligible_targets()` only covers portrait `Artwork`, not
`SceneArtwork` page illustrations (no parameterized action is
registered for that entity type). Inventing that traversal would
itself be the "duplicate computation" this release is scoped to
avoid, so a Story filter is intentionally not offered. Documented
directly in `_AssetContext`'s own docstring.

**Mutating actions are not implemented in this module.** The
frontend calls the existing `/api/artwork-authoring/artwork-takes/
{id}/approve|reject|publish` and `/api/artwork-authoring/artwork/{id}/
generate` endpoints (v0.65.0/v0.67.0) directly -- this release adds
zero new write endpoints.

## 2. A gap this release also closed

While wiring "Regenerate" to reuse an existing endpoint, found that
`ArtworkAuthoringService.generate_artwork()` -- the Studio's own
`/api/artwork-authoring/artwork/{id}/generate` action, which this
release's Regenerate button now calls -- was still hardcoded to
`DeterministicRenderProvider()` directly, bypassing the Generation
Provider Registry entirely (the same gap v0.97.0 fixed in `forge
artwork generate`'s CLI path, missed in the Studio backend's own
generate endpoint). Fixed alongside this release: it now resolves
through `default_registry().get_default("artwork", config=...)`, the
same as the CLI and the Production handler. Without this fix, clicking
Regenerate from the new Asset Management Studio would have silently
always used the placeholder provider, never honoring a configured
`openai-artwork` provider.

## 3. Frontend: `AssetManagementStudio`

New nav entry "Assets" (icon reused from Art, sits between Generation
and Compiler -- v0.97.0 made a real provider available, this release
is the lifecycle-management layer over what it produces, still
upstream of the pipeline that consumes only the published takes).

`apps/studio/frontend/src/studios/AssetManagementStudio/`:

- `AssetManagementStudio.tsx` -- fetches the full take list once
  (`fetchArtworkTakes()`), derives every filter's available options
  from it client-side (`useMemo`), and filters client-side too --
  the same plain-array pattern `UniverseExplorer` already established
  in this codebase (confirmed no virtualization library is in use
  anywhere in this frontend); a plain `.filter()` over a JS array
  stays responsive well past the spec's 1,000-take target. Renders
  the grid, the filter toolbar, and triggers the Missing Asset
  Dashboard for a chosen Production.
- `AssetDetailPanel.tsx` -- full-resolution preview (`mediaUrl(
  "artwork-take", id)`, the existing v0.66.0 media endpoint -- no new
  image-serving path), a broken-image fallback with a diagnostic
  message, the Metadata Inspector (every field either real or "Not
  available," never fabricated), the Generation Provenance section
  (v0.97.0's `provider_metadata`: prompt/output checksums, request
  id, revised prompt, request parameters), Version History (fetches
  `/api/asset-management/artwork/{id}/history`, click switches the
  selected take), a simple linear Timeline built from that same
  history, and the four action buttons wired straight to
  `api/artwork-authoring.ts`'s existing `approveArtworkTake`/
  `rejectArtworkTake`/`publishArtworkTake`/`generateArtwork`.
- `CompareView.tsx` -- a modal overlay rendering two takes' images and
  metadata side by side, flattening both `generation` blocks and
  diff-highlighting any key whose value differs. Read-only.
- `AssetManagementStudio.css` -- status-colored badges (published/
  approved/rejected/draft), reusing this codebase's existing
  `--numeria-*` design tokens throughout, no new tokens introduced.
- `index.ts` -- barrel export, matching every other Studio.

`api/asset-management.ts` -- a plain `fetch` client mirroring
`api/artwork-authoring.ts`'s own `request<T>()` wrapper convention
exactly (same base URL, same error-shape handling).

## What stays out

Per spec's own explicit list: AI prompt editing, prompt generation,
provider selection UI, cost tracking, OpenAI billing, queue
management, background workers, asset tagging AI, image editing,
Photoshop features, animation/video/voice/music review, multi-user
approvals, comments, review assignments. Also out, by the same "no
duplicate computation" reasoning: a Story filter (see section 1), and
a "Book pages needing artwork" dashboard group (no existing resolver
covers `SceneArtwork` scope the way `list_eligible_targets()` covers
portrait `Artwork`).

## Verification

- `ast.parse`: every new/edited backend file parses cleanly.
- `tsc -b --noEmit`: the whole frontend (including the new API
  client, three new components, and the registry/router wiring)
  typechecks clean, zero errors.
- **Read-only smoke test against the real repository's own Canon**
  (safe to run directly -- every function in `asset_management_service.py`
  is a pure read, confirmed by inspection, so no sandbox copy was
  needed): `list_artwork_takes()` found every real `ArtworkTake` (14
  in this Foundation's current Canon, 8 published), status filtering
  correct; `get_artwork_take()` returned full detail including a real
  take's raw `generation:` block, and correctly raised
  `AssetNotFoundError` for an unknown id; `get_artwork_history()`
  returned a real 4-take version history for `NUM-ARTWORK-000001`
  with the correct `published_take_id`, and correctly raised
  `ArtworkNotFoundError` for an unknown Artwork; `compare_takes()`
  returned both real takes' detail; `get_production_dashboard()`
  returned `NUM-PROD-000001`'s real `overall_percent` (100, from
  `resolve_production()`) alongside its real missing-artwork count (5
  of 5 characters, from `list_eligible_targets()`) side by side --
  deliberately not reconciled into one number, since both are
  independent existing signals this release surfaces together rather
  than recomputing; correctly raised `ProductionNotFoundError` for an
  unknown Production.
- `git status --porcelain`: confirmed only the intended files changed
  (`main.py`, `artwork_authoring_service.py`, `StudioRegistry.ts`,
  `StudioRouter.tsx` modified; the new `asset_management` backend
  module, `asset-management.ts`, and `AssetManagementStudio/` added).
- Not run: a live `fastapi`/`uvicorn` server -- this sandbox has no
  outbound network access and cannot install `fastapi`/`pydantic`
  (confirmed, same constraint documented for every prior Studio
  release in this repository's history). Verified instead via direct
  execution of the service layer's real logic (with a minimal
  structural stand-in for `pydantic.BaseModel`/`Field`, sufficient
  for this module's plain-data-class usage) against this Foundation's
  actual Canon, plus `tsc` for the frontend. A live
  `uvicorn`+`vite dev` smoke test should be run by whoever deploys
  this, the same caveat already standing for every other Studio
  release built in this sandbox.
