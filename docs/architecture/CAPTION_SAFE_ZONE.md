# Caption Safe Zone (v1.22.0)

## What prompted this

A bug report on the exported movie: bottom captions sit directly on
top of the artwork instead of in a reserved band, and can overlap a
centered or lower/central subject -- confirmed for real Detective
Derivative footage, where both Derivative and Silver Delta occupy the
lower and central portion of the composition. The ask, in order:

1. A caption safe zone -- reserved lower band, 5-8% bottom padding,
   capped at 2 lines, semi-transparent background, ~75-80% width.
2. Per-scene override: `top` / `bottom` / `auto`.
3. An `auto` mode that inspects the scene's real composition data and
   places the caption where it covers the least important content --
   "since your pipeline already has composition and character
   continuity data, this could eventually be driven by real scene
   metadata rather than guessing."
4. Change the code-level default from `bottom` to a safe-zone variant.
5. Guarantee the Animatic Player preview uses the *exact same*
   placement logic as export -- not just similar-looking text in the
   same rough position.

## What shipped

### 1. A real safe zone, not just smaller padding

`reel/effects.py` gained `wrap_caption_safe()`: wraps to ~78% of frame
width (`CAPTION_SAFE_WIDTH_FRACTION`, within the requested 75-80%) and
hard-caps the result to 2 lines (`CAPTION_SAFE_MAX_LINES`), appending
an ellipsis to the last line if real narration text had to be dropped
-- a caption is never silently truncated with no signal more text
existed. This is a new function, not a change to the existing
`wrap_text_for_safe_area()`: "top"/"middle"/legacy "bottom" keep their
exact pre-v1.22.0 wrap behavior, byte-for-byte, for any Direction that
already set one of those positions explicitly (the real
`NUM-ANIMDIR-000001` had `caption: position: bottom` authored, so this
distinction is not hypothetical).

`build_caption_filter()`'s "bottom" anchor formula
(`y_expr = f"h-{margin_px}-text_h"`, `margin_px` from the existing
`safe_margin` -- 8% by default, matching the requested "5-8% bottom
padding" exactly) is reused unchanged for the new `"bottom-safe"`
value. What actually produces the safe-zone effect is which wrap
function ran first: `wrap_caption_safe()`'s 2-line cap keeps a
`"bottom-safe"` caption's top edge down near that anchor instead of
letting a long line wrap upward into the frame.

### 2. Real per-scene override: `top` / `bottom-safe` / `auto`

`ExportConfig` gained `frame_caption_position: dict[int, str]` --
keyed by manifest `frame_number`, the same pattern `frame_camera`
(v0.84.0) already established for "a global default plus a per-frame
override." A new `_resolve_caption_position(config, frame_number)`
helper is the single place that decides the *effective* position for
one frame: a real per-frame override wins if one exists; otherwise the
Direction's own resolved global position is used as-is (this is where
`"top"`/`"bottom"`/`"middle"`/`"hidden"`/`"bottom-safe"` all pass
through unchanged); `"auto"` with no per-frame override falls back to
`"bottom-safe"`.

The code-level *default* (used only when a Direction's Canon record
omits `caption.position` entirely) changed from `"bottom"` to
`"bottom-safe"` in both `ExportConfig.caption_position`'s own default
and `animation.resolver`'s `caption.get("position", ...)` fallback --
zero regression risk, since it only changes behavior for content that
never configured a position in the first place.

### 3. Auto mode, driven by real Composition Bible data -- not guessed

This Foundation already has the exact signal the user speculated
about: `CompositionBible`'s governed vocabulary
(`composition/vocabulary.py`) includes a real `text_safe_area` field
with values `top_band` / `upper_left` / `upper_right` / `bottom_band`
/ `lower_left` / `lower_right` / `none`, and every `ArtworkTake`
already records real provenance back to the `CompositionBible` it was
generated from (`ArtworkTake.generation.composition_bible_id`, from
v1.3.0). Neither piece of data had ever been wired into caption
rendering before.

`reel/timeline.py`'s `build_timeline()` now carries each frame's own
`composition_bible_id` straight off its `ArtworkTake`'s real
provenance onto `TimelineFrame`; `reel/manifest.py` surfaces it into
the compiled manifest. When an `AnimationDirection`'s authored
`caption.position` really is `"auto"`, `animation.resolver` iterates
the manifest's frames, resolves each frame's `CompositionBible` via
`KnowledgeQuery.get()`, reads its `text_safe_area`, and maps it
through `_TEXT_SAFE_AREA_TO_CAPTION_POSITION` (`top_band`/
`upper_left`/`upper_right` -> `"top"`; `bottom_band`/`lower_left`/
`lower_right` -> `"bottom-safe"`) into `ExportConfig.
frame_caption_position`. A frame whose take predates Composition Bible
integration, or whose Bible has no usable `text_safe_area`, gets no
override and falls back to `"bottom-safe"` -- never a guessed
placement.

**Real verification against Detective Derivative:** `NUM-REEL-000001`'s
6 frames all resolve to the same `CompositionBible`
(`NUM-COMP-000001`), which has `text_safe_area: upper_right`. Setting
`caption.position: auto` (see below) resolves all 6 frames to `"top"`
-- exactly matching the report's own stated intuition that "moving the
caption to the top would likely work better since both Derivative and
Delta occupy the lower and central portion of the artwork," derived
from real Canon data rather than asserted by hand.

### 4. Studio preview uses the identical resolution, not a lookalike

All of the above computation happens exactly once, inside
`resolve_animation()`, producing `ExportConfig.frame_caption_position`.
Both `reel.export.export_reel_mp4()` (via `_resolve_caption_position()`
in its own per-frame render loop) and the Studio's
`animation_studio_service.preview_direction()` (via the same
`_resolve_caption_position()`, imported and called against the same
resolved `ExportConfig`) consume the identical function -- never two
independently reimplemented algorithms that could quietly drift apart.
`PreviewFrame` gained a `caption_position: str` field carrying this
per-frame resolved value straight through to the frontend.

### 5. A real, pre-existing preview bug, fixed

The Animatic Player's caption CSS was hardcoded to always render at
the bottom (`position: absolute; bottom: 12px`), completely ignoring
`draft.caption.position` -- a real bug: a Direction authored with
`"top"` or `"middle"` would still show its caption at the bottom in
Studio preview, even though a real export (which did respect
`config.caption_position`) would render it correctly elsewhere. Studio
preview could look acceptable while the exported movie differed --
precisely the failure mode raised in the bug report. Fixed by adding
`--top` / `--bottom` / `--middle` / `--bottom-safe` / `--auto` CSS
modifier classes (the `--bottom-safe` and `auto` fallback numbers --
78% width, 8% bottom padding, 2-line clamp -- mirror
`CAPTION_SAFE_WIDTH_FRACTION` and `DEFAULT_SAFE_TITLE_MARGIN` exactly)
and selecting the class from the backend's own resolved
`caption_position`, never recomputed client-side.

### Real content: `NUM-ANIMDIR-000001` set to Auto

`caption.position` on the real Detective Derivative theatrical-cut
Direction was changed from `bottom` to `auto` -- the proof-of-concept
this feature was built for. Re-resolved against the real Canon: ready,
all 6 frames resolve to `"top"`.

## Deliberately declined (not fabricated)

- **A subject-bounding-box heuristic.** The user explicitly floated
  "inspect the scene's composition or subject bounding area" as the
  strongest option, but also noted this "could eventually be driven by
  real scene metadata rather than guessing." This Foundation has no
  computer-vision subject-detection step anywhere in the pipeline --
  building one now would mean fabricating a bounding-box estimate with
  no real detector behind it. The `CompositionBible.text_safe_area`
  field is real, already-governed Canon data recorded at generation
  time for exactly this purpose (guiding where a scene's artwork
  leaves text-safe space) -- using it is the honest version of "real
  scene metadata," not a compromise.

## Verification

- `python3 -m ast.parse` clean on every edited `numeria_forge` file
  (`reel/models.py`, `reel/timeline.py`, `reel/manifest.py`,
  `reel/effects.py`, `reel/export.py`, `animation/resolver.py`).
- `npx tsc -b --force` in `apps/studio/frontend`: clean.
- CSS brace balance: 151 open / 151 close after the new
  `.numeria-animation-player-caption--*` position variants.
- `wrap_caption_safe()` unit-checked directly: a long sample caption
  wraps to exactly 2 lines with a trailing ellipsis, at 1920px/42pt.
- `_resolve_caption_position()` unit-checked across all four branches:
  no override + `"auto"` -> `"bottom-safe"`; per-frame override wins
  even when the global setting isn't `"auto"`; a different frame
  number with no override still falls through to the global setting;
  an explicit non-`"auto"` global value (`"bottom"`) passes through
  unchanged.
- **Real-data, real-content proof:** re-compiled `NUM-REEL-000001`
  (confirmed all 6 frames now carry a real `composition_bible_id:
  NUM-COMP-000001` in the manifest), edited the real
  `NUM-ANIMDIR-000001` entity to `caption.position: auto`, and called
  `resolve_animation()` against the real Canon + real compiled
  manifest: `ready: True`, `caption_position: "auto"`,
  `frame_caption_position: {1: "top", 2: "top", 3: "top", 4: "top",
  5: "top", 6: "top"}` -- confirming Auto mode independently arrives at
  the same placement the bug report suggested by eye, driven entirely
  by real governed data.
- Confirmed zero regression for already-authored content: before the
  `NUM-ANIMDIR-000001` content edit, resolving it against its
  unmodified `caption: position: bottom` produced
  `caption_position: "bottom"` and an empty `frame_caption_position`
  -- unchanged from pre-v1.22.0 behavior, since only the *default*
  changed, not any explicitly-set value.

An attempt to render a real proof-of-concept MP4 (to visually confirm
the caption box in an actual output frame) was blocked by a sandbox
environment issue unrelated to this code: 6 of this reel's artwork PNG
files under the mounted `build/reels/` directory return `OSError:
Resource deadlock avoided` on any read attempt in this session,
including via plain `cat`. This is the same class of sandbox
constraint documented in every prior release's verification section
(no live backend smoke test possible here) -- pipeline-level
verification against real Canon and manifest data stands in for it, as
it has for prior releases.

No live backend smoke test was possible in this sandbox -- the same
pre-existing `apps/studio/backend/.venv` Python-version constraint
documented in every prior release.
