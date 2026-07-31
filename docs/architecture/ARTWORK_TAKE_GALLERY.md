# v1.14.2 — Artwork Take Gallery & Published Image Replacement

## What shipped

The published-image thumbnail that used to sit small, next to the Scene selector, is gone. In its place `PublishedArtworkCard` renders a large, explicit "Current Published Illustration" card near the top of Artwork Studio — the image itself, a "Click to view takes" hover hint, the published take's short id and attempt number, the target name, and `[View All Takes (N)]` / `[Generate New Version]` buttons. Clicking the image or "View All Takes" opens `ArtworkTakeGallery`, a full take-browsing modal scoped to the exact `SceneArtwork`/`Artwork` target selected — filter chips (`All`/`Published`/`Approved`/`Draft`/`Rejected`), a thumbnail grid, single-take preview with status-based actions, and a side-by-side comparison against the currently published take. Publishing a candidate now always goes through `PublishTakeDialog`, which surfaces the downstream Book/Reel/Animation impact before confirming — matching the spec's "Publishing Take 35 will replace Take 31 for: Book, Story Reel, Animation" mockup exactly.

The creator's mental model is now the one the spec asked for: see current image → click it → browse alternatives → compare → publish replacement, instead of reading metadata cards to figure out which take belongs to which target.

## No new backend endpoint

Per this project's standing "no new endpoint, the graph already has it" discipline (unbroken since v0.25): every piece of data and every mutation this feature needed already existed.

- **Gallery data**: `GET /api/artwork-authoring/artwork/{artworkId}` (client `getArtwork()`) already returns the full `ArtworkDetail` — every take, `approval_status`, `published`, `published_take_id` computed server-side in `get_artwork_detail()`. The only real gap was that `ArtworkGenerationPanel.tsx` never loaded this until *after* a generate/action; a new proactive `useEffect` (keyed on `brief?.current_artwork` / `sceneBrief?.current_artwork`) now calls `getArtwork(preview.artwork_id)` as soon as a target with an existing artwork slot is selected.
- **Downstream impact**: `resolveDownstreamImpact()` (v1.11.0) already computes the Book/Reel/Animation consumer list from the Scene/Book/Reel/AnimationDirection graph — `PublishTakeDialog` reuses it verbatim rather than re-deriving impact.
- **Publish + refresh**: `handleTakeAction(takeId, "publish")` → `publishArtworkTake()` (v1.6.x/v1.9.1) already atomically updates `published_take`, refreshes affected Books, and calls `refreshStudio()` / `refreshArtwork()` — reused unchanged. This alone satisfies requirements #9, #10, and #11 (older takes are never deleted, only `published` flags and parent pointers move).

## Component structure (as named in the spec)

- `PublishedArtworkCard.tsx` — the large clickable published-image card; empty state ("No illustration generated yet") and single-take state ("1 illustration available... Generate another version to compare") per the spec's mockups.
- `ArtworkTakeGallery.tsx` — the modal opened on image click. Internal `grid` / `preview` / `compare` mode state machine rendered inside one `Dialog` (width="large"); resets to grid + "All" filter on close.
- `ArtworkTakeThumbnail.tsx` — one grid cell: thumbnail, ★ overlay if published, take/attempt title, status + quality badges, date, provider.
- `ArtworkTakeFilters.tsx` — the `[All] [Published] [Approved] [Draft] [Rejected]` chip row with live counts, `role="tablist"`.
- `ArtworkTakePreview.tsx` — single-take detail view with status-gated actions: Draft → Approve/Reject; Approved → Publish (only if not already published) / Reject; Published → informational note only; Rejected → Regenerate. A draft or rejected take can never reach the Publish action — `canPublish()` gates it at the helper level, not just visually.
- `ArtworkTakeComparison.tsx` — side-by-side "Current Published" vs "Candidate" grid with attempt numbers, statuses, and a `[Publish Candidate]` button (same `canPublish()` gate).
- `PublishTakeDialog.tsx` — the confirmation ("Publishing Take X will replace Take Y for: ‑ Book ‑ Story Reel ‑ Animation"), built on the shared `Dialog`, falls back to a simpler one-line message for Character Artwork publishes (no Book/Reel/Animation consumers in that mode).

`shared/artwork/artworkTakeProfile.ts` holds the pure helpers all of the above share: `statusTone`/`statusLabel`/`qualityTone`, `TAKE_FILTERS`/`matchesFilter`/`filterTakes`/`takeFilterCounts`, `attemptNumber` (1-based chronological index, since `list_takes()` returns takes append-only), `findPublishedTake`, `formatGeneratedAt`, `providerLabel`, and `canPublish`.

## Dialog stacking

`ArtworkTakeGallery` and `PublishTakeDialog` are two independent `Dialog` instances — the gallery does not nest the confirmation inside itself. Both share the existing `numeria-dialog-backdrop` (`z-index: 1000`); because `PublishTakeDialog` only mounts (and is JSX-ordered after `ArtworkTakeGallery`) once a publish candidate is chosen, it paints on top with no CSS changes required.

## Verified

- `npx tsc -b --force`: clean.
- Grep confirmed the old `.artwork-generation-target-thumb` block and the entire dead History card/CSS were fully removed from `ArtworkGenerationPanel.tsx`/`.css`; the only remaining reference is a doc-comment in `PublishedArtworkCard.tsx` describing what it replaces.
- Real-data check against Detective Derivative's `NUM-ARTWORK-000001` ("turnaround-front", 9 real `ArtworkTake` entities): 2 rejected, 4 approved, 2 draft, 1 published (take 9, `NUM-ARTTAKE-000022`) — matches `TAKE_FILTERS` counts exactly, confirms `attemptNumber` walks take-1..take-9 in chronological order, and confirms `canPublish()` correctly identifies the 4 approved-and-unpublished takes as valid publish candidates while excluding the already-published one and both drafts/rejects.
- Backend (`get_artwork_detail`, `publish_take`) was not modified in this release — no backend regression surface to re-verify beyond the data-shape check above.
