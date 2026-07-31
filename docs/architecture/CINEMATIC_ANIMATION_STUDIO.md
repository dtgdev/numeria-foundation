# Cinematic Animation Studio (v1.18.0)

## What prompted this

The user rated the previous Animation Studio 7.5/10 -- functional but
feeling like "a developer tool" or "an enterprise CRUD application" --
against a 9.5+/10 target: a "cinematic," Pixar-internal-tools-style
creative production environment. The critique listed 10 concrete
gaps, backed by an attached screenshot of the *current* (unmodified)
Studio, not a new mockup.

## What shipped

Every item below traces to a real, already-existing field, endpoint,
or resolver. Nothing was fabricated to make a section look richer
than the data actually is -- consistent with this project's
standing anti-fabrication policy (see `docs/architecture/
CHARACTER_IDENTITY_CONSISTENCY.md`'s own "Known Evaluator
Limitations" section for the precedent this release follows).

### 1. Storyboard Hero + Production Pipeline breadcrumb

`animationProfile.ts`'s new `resolveReelStoryboard()` reuses
`storyReelProfile.resolveReels()` (no new backend endpoint -- the
Book -> Reel -> Scene graph this Foundation already resolves) to
build one `StoryboardFrame` per Reel page: frame number, scene name,
the page's own published `ArtworkTake` id (rendered via the existing
`mediaUrl("artwork-take", ...)` endpoint), whether a voice take is
present, and the page's real Character Identity Continuity status
(from `ReelContinuityReportResponse.pages`). Clicking a frame updates
the Frame Preview and Camera Editor's active card.

The `PRODUCTION_PIPELINE_STAGES` breadcrumb (Story -> Scene Planning
-> Artwork -> Voice -> Animation -> Direction -> Export) is purely
illustrative wayfinding -- no click targets, no fabricated per-stage
status beyond what's already shown elsewhere on the page.

### 2. Character Identity Continuity visual cards

`buildCharacterContinuityCards()` groups the real per-page
`identity_evaluation.characters[]` entries (written by the v1.16.0
continuity evaluator, never recomputed client-side) by character,
computes the worst `effective_status` across all a Reel's pages, and
de-duplicates drift entries. Each card shows a reference-vs-scene-frame
thumbnail pair (`resolveCharacterPortraitTakeId()` walks published
`Artwork`/`ArtworkTake` entities purely for display, never as a stand-in
for the server-side identity judgment) and either "No identity drift
detected" or the real `DriftEntry[]` messages this evaluator recorded
(e.g. "Hair Texture differs from the approved reference").

Deliberately NOT built: a full "traits checked" checklist (✓ Face ✓
Hair ✓ Necklace) or a percentage score. `continuity/model.py`'s own
`CharacterIdentityResult` only ever records *differing* traits, and
this evaluator is explicitly structural, never pixel-based -- so
neither a full checklist nor a percentage exists to show honestly.

### 3. Production Readiness panel

Reuses `previewAnimationDirection()`'s existing readiness diagnostics
(same data the old "Preview (no export)" button already fetched) --
now auto-fetched on Direction selection via a new `useEffect`, with a
Ready/Not-Ready banner and the real diagnostic list underneath.

### 4. Timeline & Camera cards + radio-button Camera Editor

The dense `<table>` was replaced with one card per Storyboard frame.
Camera mode selection uses a real radio-button group over the
existing `CAMERA_MODES` vocabulary (plus a "(global default)" option
that clears the per-frame override), and a zoom slider (`<input
type="range">`, 1-3, step 0.05) appears only for non-static modes,
bound to the same `CameraPlanEntry.zoom` field the old dropdown wrote.
The Transitions table was left unchanged -- it was already reasonably
compact.

### 5. Direction cards + Frame Preview + Export polish

Each Direction list item now shows a real "`N` scene(s)" badge
(`storyboard.length` for the selected Reel). The new "Frame Preview"
card shows the selected frame's real Artwork image, large, with
Prev/Next stepping -- explicitly labeled Frame Preview, not video,
since this Foundation has no video-decode capability. The Export card
gained real `export_defaults` fields that already existed on
`AnimationDirection` but were never surfaced in the UI: width, height,
frame rate, and encoder preset.

## Deliberately deferred (not fabricated)

These require capabilities this Foundation genuinely does not have
yet. Building UI for them would mean inventing data or provider
behavior that doesn't exist, which this project's session-long policy
rules out:

- **True video playback/decode** in the Studio itself (the Frame
  Preview card shows a still image, not a video scrubber).
- **Drag-and-drop timeline reordering** (frame order still follows
  the Reel's own resolved page order).
- **Multi-format export** (GIF/PDF/Frames/JSON/YouTube) -- only MP4
  export exists in `numeria_forge.reel.export`.
- **Multi-provider export** (Runway/Pika) -- no such export provider
  exists; only the existing ffmpeg-based exporter.
- **A percentage-based continuity score** ("98% Excellent") -- the
  evaluator is structural/binary by design; see `continuity/
  model.py`'s own docstring.

## Verification

- `npx tsc -b --force` in `apps/studio/frontend`: clean, both after
  the `animationProfile.ts` helper additions and after the full
  `AnimationStudio.tsx`/`.css` rewrite.
- Real-data schema check: read `get_reel_continuity_report()`
  (`apps/studio/backend/app/services/animation_studio_service.py`)
  and `ContinuityReport.to_dict()`/`CharacterIdentityResult.to_dict()`
  (`numeria_forge/continuity/model.py`) to confirm the
  `identity_evaluation.characters[]` shape (`character_id`,
  `character_name`, `effective_status`, `drift: [{trait, severity,
  message, reference_value, candidate_value}]`) matches exactly what
  `animationProfile.ts`'s `readCharacterEntries`/`DriftEntry` expect.
  Confirmed against a real take
  (`NUM-ARTTAKE-000026-delta-expression-take-1`), which carries real
  recorded drift (`diversity_attributes.hair_texture`,
  `diversity_attributes.body_type`) in exactly this shape.
- Real-data schema check for `resolveCharacterPortraitTakeId()`:
  confirmed real `Artwork` entities carry `character: {id: ...}` and
  real `ArtworkTake` entities carry `artwork: {id: ...}` +
  `published: true` (checked against
  `NUM-ARTTAKE-000026-delta-expression-take-1/entity.yaml`), matching
  the resolver's own filter logic exactly.
- Real-data check for the Storyboard: confirmed `NUM-REEL-000001`
  ("The Adventures of Detective Derivative -- Reel") resolves to
  `book: {id: NUM-BOOK-000001}`, the same book `resolveReelStoryboard()`
  passes through to the already-proven `resolveStoryReels()` helper.
- CSS: added ~35 new class names to `AnimationStudio.css` (storyboard,
  pipeline breadcrumb, continuity cards, readiness panel, frame
  preview, camera cards) using the file's own existing design tokens
  (`--numeria-space-*`, `--numeria-border`, `--numeria-radius-md`,
  `--numeria-text-muted`); one pre-existing class,
  `.numeria-animation-direction-item`, was extended (block -> flex)
  rather than duplicated, since the existing button element gained two
  new inline `<span>` children rather than being replaced.

No live backend smoke test was possible in this sandbox -- `apps/
studio/backend/.venv` ships a Python-3.11-only compiled
`pydantic_core` this sandbox's Python 3.10 cannot import, a
pre-existing, previously documented constraint unrelated to this
release.
