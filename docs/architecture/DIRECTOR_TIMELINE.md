# Director Timeline & Director's Notes (v1.20.0)

## What prompted this

A third creative-director pass on Animation Studio, following v1.19.0's
Timeline-Centric redesign (rated 9.6/10). Two items remained:

1. **The Timeline.** The Storyboard was still "a collection of cards" --
   professional tools (Premiere, Resolve) show a real horizontal
   timeline with every scene laid out by length, captions/transitions/
   camera visible at a glance, edited in a timeline context rather than
   one scene at a time.
2. **An "AI Director panel"** surfacing suggestions ("Zoom in on the
   Silver Delta reveal," "Hold Scene 6 two seconds longer") each
   individually acceptable/rejectable, with a stated "Confidence: 92%."

A longer-term three-tier vision (Quick Direct / Scene Direct / Director
Timeline) was also described as roadmap framing, not an immediate ask.

## What shipped

### 1. Director Timeline

The flat storyboard filmstrip is replaced with a horizontal track where
each frame's width is proportional to its real `duration_ms` (the same
per-frame timing the v1.19.0 Animatic Player already plays back with),
via a plain flex row (`flexGrow: frameDurations[index]`) rather than
CSS Grid. A `min-width`/`max-width` floor and ceiling keep segments
legible when many short frames would otherwise crowd together -- a
disclosed approximation, not a claim of pixel-perfect proportionality.

Each segment shows: the frame's thumbnail, its number, its resolved
camera icon, a dot if it has a caption, and a colored dot for its
Character Identity Continuity status (reusing the same status/tone
mapping as the Continuity cards elsewhere in the Studio). A small
transition icon sits between each pair of segments, reusing the same
`TRANSITION_TYPE_META` glyphs from the v1.19.0 transition chain.
Intro/Outro fixed-width end caps appear only when the direction
actually has an intro/outro title configured -- they deliberately do
NOT get a duration-proportional width, since `export.py`'s
`DEFAULT_TITLE_CARD_S`/`DEFAULT_CREDITS_S` are fixed encoder constants,
not part of the frame-duration timeline being visualized.

Clicking a segment calls the same `jumpToFrame()` the old filmstrip
used, so all existing Player/camera-editor wiring is unchanged. The
currently-selected segment is highlighted; while playing, it also gets
a pulse animation. No separate playhead line was added: a continuously
interpolated position (`elapsedMs / totalDurationMs` as a percentage)
could visually drift from the actual flex-grow + min-width segment
boundaries under many-short-frames conditions, so the honest choice is
to drive the highlight from the same `selectedFrameNumber` state the
playback clock already derives, which is always exactly correct rather
than an approximation.

Below the track, the currently-selected frame's Artwork/Voice/Camera/
Caption/Transition/Duration chips (from v1.19.0's `frameChips()`) are
shown, so the per-frame status detail the previous design was praised
for is preserved rather than lost in the redesign.

### 2. Director's Notes (not an "AI Director")

The requested "AI Director panel" implies an AI/ML suggestion engine
with a computed confidence score. This Foundation has no such engine
wired up for this purpose, and fabricating a "Confidence: 92%" number
would violate this project's standing anti-fabrication policy (already
applied to the continuity checklist and named-studio presets in
v1.18.0/v1.19.0).

Instead, **Director's Notes** is a rule-based panel
(`buildDirectorNotes()` in `animationProfile.ts`) that only ever
surfaces conditions computed directly from real, already-resolved
data:

- A frame with a `static` effective camera mode holding for 10+
  seconds of real `duration_ms` -- suggests a zoom, and is the one note
  type with a real one-click **Apply** (`upsertCameraEntry()` with
  `mode: "zoom_in"`, `zoom: 1.15` -- the existing camera-plan write
  path, not a new mechanism).
- A frame whose `duration_source` is `"fallback"` (no narration take to
  time it against) -- flagged for a manual check, no Apply action.
- A frame whose Character Identity Continuity status is
  `needs_review`/`failed`/`evaluation_error` -- points back at the
  existing Continuity cards.
- Missing music, missing intro title, missing outro title -- direct
  reads of `draft.music.path` / `draft.title_cards.*`.

Every other note is informational only -- there is no "Accept/Reject"
control implying an effect that doesn't exist. The panel's own copy
states plainly that this is rule-based over real data, not an AI
suggestion engine, and that there is deliberately no confidence score.

### Three-tier vision (not implemented)

The user's longer-term Quick Direct / Scene Direct / Director Timeline
framing was explicitly offered as roadmap context, not an immediate
build ask, and nothing was implemented against it this round.

## Deliberately declined (not fabricated)

- **A computed AI confidence score** ("Confidence: 92%"). No AI/ML
  suggestion engine exists in this Foundation for animation direction;
  Director's Notes surfaces only real, inspectable rule matches.
- **Accept/Reject controls on every note.** Only the zoom-on-long-hold
  note has a real mechanical effect to apply; giving every note a fake
  "Accept" button would imply an effect the system doesn't take.
- **A continuously interpolated playhead line.** Would visually drift
  from real segment boundaries under the flex-grow + min-width layout;
  the active-segment highlight is exact instead of approximate.
- **Duration-proportional Intro/Outro/Credits segments.** Their real
  lengths are fixed encoder constants (`DEFAULT_TITLE_CARD_S`/
  `DEFAULT_CREDITS_S`), not part of the per-frame timeline being
  visualized.

## Verification

- `npx tsc -b --force` in `apps/studio/frontend`: clean.
- CSS brace balance: 143 open / 143 close after appending ~215 new
  lines for `.numeria-animation-timeline*` and
  `.numeria-animation-director-notes*`, reusing the file's existing
  design tokens throughout.
- Real-manifest check: `build/reels/NUM-REEL-000001/manifest.json` --
  6 frames, `total_duration_ms: 102250`, frame 1 `duration_ms: 15900`
  (`"voice"`), confirming the Director Timeline's segment-width math
  and the Director's Notes long-hold rule both operate on real,
  previously-verified data (the same manifest v1.19.0 verified against).

No live backend smoke test was possible in this sandbox -- `apps/
studio/backend/.venv` ships a Python-3.11-only compiled `pydantic_core`
this sandbox's Python 3.10 cannot import, the same pre-existing,
previously documented constraint as prior releases. This release made
no backend changes.
