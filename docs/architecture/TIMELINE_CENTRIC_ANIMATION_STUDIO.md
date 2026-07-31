# Timeline-Centric Animation Studio (v1.19.0)

## What prompted this

A second creative-director pass on the v1.18.0 Cinematic Animation
Studio, scored 8.8/10 against a 9.7+ target. The critique's core
complaint: "everything feels like a form" -- dense radio buttons and
tables where a professional tool (Premiere, Resolve, Canva) would be
visual. Twelve concrete items followed, several assuming capabilities
(a video scrubber, a percentage-based continuity score, named-studio
presets) that needed reconciling against what this Foundation can
honestly support.

## What shipped

### 1. Animatic Player (items 1, 3, 12 -- timeline as center, larger
preview, Play/Pause)

The old separate "Storyboard" strip and frame-by-frame "Frame
Preview" card merge into one Animatic Player: a large frame image,
Play/Pause/Prev/Next transport, an elapsed/total timecode, and the
storyboard filmstrip underneath for scrubbing. Play/Pause is real
sequenced playback -- each frame holds for its own real
`PreviewFrame.duration_ms`, a field that already existed on every
compiled Reel's `manifest.json` (`duration_ms`/`duration_source`,
written by `reel.manifest.build_manifest()` since v0.75.0) but was
never threaded through `preview_direction()` into the Studio's API
response until now. Verified against `NUM-REEL-000001`'s real
manifest: frame 1 is 15,900ms, `duration_source: "voice"` (its real
narration take's length), matching the actual `AnimationDirection`
this reel resolves against.

This is still not decoded video -- the module docstring's "no video-
decode capability" limitation from v1.18.0 stands. It is real images
sequenced by real per-frame timing, which is what an animatic
(pre-production sequenced-image reel) has always meant, not a claim of
new decode capability.

### 2. Icon camera controls + motion path overlay (items 2, 8)

The old per-frame radio-button list is replaced by one icon-button
row for whichever frame is currently selected in the Player (click a
frame, edit its camera directly -- no scrolling a long per-frame
grid). A small SVG overlay draws over the preview image reflecting
that frame's real resolved `camera_mode` -- an arrow for a pan
direction, a nested-rectangle glyph for zoom in/out. Purely
decorative signage over a real, already-resolved value; no new camera
capability.

### 3. Visual transition chain + Storyboard status chips (items 4, 6)

Transitions render as a horizontal chain ("Frame 1 -- [icon] -- Frame
2 -- ...") instead of a plain table, with a small icon per transition
type. Each Storyboard card now shows real Artwork/Voice/Camera/
Caption/Transition/Duration chips -- computed from fields this
Foundation already resolves (`StoryboardFrame.artworkReady`/
`voicePresent`, `draft.camera_plan`/`transition_plan` overrides,
`PreviewFrame.caption_text`/`duration_source`). No fabricated
per-frame status.

### 4. Direction Style + Export Platform presets (items 7, 9)

One-click presets bulk-write fields `AnimationDirection` already
persists: Direction Style (Cinematic/Documentary/Educational/Dynamic/
Gentle Pan) sets `camera_plan` uniformly across every current frame
plus `export_defaults.transition_type`/`transition_s` and
`caption.position`/`fade_s`; Export Platform (YouTube/720p/4K/
TikTok-Reels-Shorts/Instagram Feed) sets `export_defaults.width`/
`height`/`fps`. Deliberately generic style names rather than
Disney/Pixar/Marvel/Ghibli as the critique suggested -- this
Foundation has no license or affiliation to reference a specific
studio's house style by name. Raw resolution/frame-rate/encoder/CRF
fields move under an "Advanced" disclosure (CRF was newly exposed --
it existed on `ExportDefaults` since v0.77.0 but was never in the UI).

### 5. Production Readiness dashboard (item 10)

A percent bar plus category rows (Story/Artwork/Voice/Music/Credits/
Continuity), each bucketed from the real `Diagnostic`s
`resolve_animation()` already emits (`animation.<category>-ready` /
`animation.missing-<category>` codes) plus the separately-fetched,
real `ReelContinuityReportResponse.status`. Deliberately no Camera or
Transitions row in this pass/fail dashboard -- neither ever has a
real failure state (both always resolve to a documented default), so
inventing a pass/fail signal for them would be fabricated, not
computed. A category with no diagnostic yet is `"pending"` and
excluded from the percent, never assumed passing. The full raw
diagnostic list stays available under a "View all diagnostics"
disclosure -- summarizing into categories doesn't hide the underlying
messages.

### 6. Compile Reel hidden behind Advanced (item 11)

Since v1.18.4, `export_direction()` already recompiles the Reel
automatically before every export. The manual "Compile Reel" button
moves under an "Advanced" disclosure in the Directions rail, with a
note explaining it's no longer required for a normal Save -> Export
flow -- kept for producers who want to inspect a compile result in
isolation, not removed outright.

## Deliberately declined (not fabricated)

- **A percentage-based, full-trait continuity checklist** ("98% --
  Face Hair Clothing Accessories..."). `continuity/model.py`'s
  `CharacterIdentityResult` only ever records *differing* traits; the
  evaluator is structural, not pixel-based. This was already declined
  in the v1.18.0 doc and remains declined here for the same reason.
- **Named-studio Direction presets** (Disney/Pixar/Marvel/Ghibli).
  Replaced with generic style descriptions this Foundation can
  honestly back with real camera/transition/caption configuration,
  with no studio-affiliation claim.
- **True video-decode playback of the exported MP4 as a scrubbable
  timeline inside the Studio.** The Animatic Player plays real images
  on real timing; the actual rendered MP4 still only plays via the
  `<video controls>` element in the Export card, unchanged from
  v1.18.3/v1.18.4.
- **Camera/Transitions rows in the Readiness percent dashcard.**
  Neither has a real failure state to report.

## Verification

- `npx tsc -b --force` in `apps/studio/frontend`: clean, both after
  the `animationProfile.ts` helper additions and after the full
  `AnimationStudio.tsx` rewrite.
- `python3 -m ast.parse` clean on both edited backend files
  (`app/models/animation_studio.py`, `app/services/
  animation_studio_service.py`).
- Real-manifest check: read `build/reels/NUM-REEL-000001/
  manifest.json` directly -- confirmed real `duration_ms`/
  `duration_source`/`caption_text` values per frame (frame 1:
  15,900ms, `"voice"`, full real narration text), matching exactly
  what `PreviewFrame`'s new fields now surface and what the Animatic
  Player consumes.
- CSS: verified balanced braces (115 open / 115 close) after
  appending ~280 new lines of CSS for the Player, presets, icon camera
  row, transition chain, and readiness dashboard, reusing the file's
  own existing design tokens throughout.

No live backend smoke test was possible in this sandbox -- `apps/
studio/backend/.venv` ships a Python-3.11-only compiled
`pydantic_core` this sandbox's Python 3.10 cannot import, a
pre-existing, previously documented constraint unrelated to this
release.
