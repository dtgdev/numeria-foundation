# Story Visualization (v0.72.0)

## What this is

A creator-facing "reel" over a Book's already-composed pages (Book
Studio, v0.71.0): the same real scene sequence -- Derivative Meets
Delta -> The Silver Delta -> The Book of Change Awakens -> The First
Clue of Change -> Measuring the Change -> The Pattern Appears --
viewed three ways from one screen. Timeline mode is a filmstrip of
every scene with its published artwork and a ready/incomplete badge.
Graph mode renders the same six scenes as a left-to-right dependency
chain, each node colored by whether it's ready to compile. Play mode
is a cinematic, one-scene-at-a-time slideshow with narration captioned
like a subtitle. All three read and write the same `selectedPageId`,
so switching modes mid-browse never loses your place.

## No new data, no new backend

Every fact these three modes need already exists somewhere else in
the Canon-derived client graph this project has been building since
Artwork Studio (v0.54.0):

- **Page order, per-page dependency status, and published-artwork
  resolution** come from `resolveBooks()` (`bookProfile.ts`, Book
  Studio v0.71.0) -- the exact walk that already resolves
  `BookPage.scene`/`.layout`/`.narration`, `SceneArtwork.scene`/
  `.published_take`, and computes each page's `ready`/`issues[]`.
  Story Visualization imports this function directly rather than
  re-deriving "is this page ready" a second way -- Graph mode's node
  color and Timeline mode's badge are both reading the identical
  `page.ready` boolean Book Studio's own dependency checklist reads.
- **Narrative beat and atmosphere** (mood chips, the caption overlay's
  tone) come from `readSceneAtmosphere()` (`storyProfile.ts`, Story
  Studio v0.63.0), reading each Scene's own `narrative_beat`/
  `atmosphere:` fields.
- **Published artwork images** reuse the same `/api/media/artwork-take/
  {id}` endpoint (v0.66.0) every other Studio already calls through
  `mediaUrl()`.

`studios/StoryReel/storyReelProfile.ts` is the only new module, and it
is deliberately thin: a `ReelBook`/`ReelScene` view shape that wraps
`resolveBooks()`'s output with the Scene-level atmosphere/beat lookup,
nothing more. There is no new Canon content, no new relationship type,
no new backend endpoint, and no new network call anywhere in this
release -- "no new duplicate story data" holds by construction, not by
convention.

## Frontend

`apps/studio/frontend/src/studios/StoryReel/`:

- `storyReelProfile.ts` -- `resolveReels(entities)`, the thin wrapper
  described above; keeps only Books with at least one composed page
  (an empty book has nothing to play/graph/timeline, so it's dropped
  here rather than shown as a dead picker entry, unlike Book Studio's
  own "not composed yet" state for the same underlying data).
- `TimelineMode.tsx` -- a horizontal filmstrip (`story-reel-filmstrip`)
  of scene frames; clicking a frame sets `selectedPageId`. Below the
  strip, a caption panel shows the selected scene's narration text,
  keyed by page id so `.numeria-fade-in` (the shared reveal from
  v0.60.0's Motion pass) re-triggers on every change.
- `GraphMode.tsx` -- reuses `@xyflow/react`, the same graph library
  `DependencyGraph.tsx` (v0.30.0) already brought into this project,
  rather than a second graph dependency. Six nodes in scene order,
  connected left-to-right; node fill is green
  (`story-reel-graph-node-ready`) or amber
  (`story-reel-graph-node-issues`) straight from `page.ready`/
  `page.dependencies.issues.length` -- satisfying "dependency status
  in Graph mode" with the exact same status Book Studio computes,
  not a parallel notion of readiness. Clicking a node drives the
  shared selection.
- `PlayMode.tsx` -- full-bleed published artwork with a bottom
  gradient caption overlay (narration text + narrative-beat/mood
  badges), Play/Pause/Previous/Next transport, and an autoplay
  interval that advances `selectedPageId` on a timer. The crossfade
  between scenes is the same `.numeria-fade-in` reveal Timeline mode
  uses, re-keyed by scene id.
- `StoryReel.tsx` -- the top-level component. Holds `selectedBookId`,
  `selectedPageId`, and `viewMode` ("timeline" | "graph" | "play") in
  one place, one level above all three mode components -- this is the
  entire mechanism behind "synchronized scene selection across all
  three modes": there is one selection, and each mode reads/writes it,
  rather than three selections kept in sync after the fact.
- `StoryReel.css` -- filmstrip, graph-node, and cinematic play-frame
  styling, all built from existing design tokens
  (`--numeria-success-*`/`--numeria-warning-*` for Graph mode's node
  states, `--numeria-radius-*`/`--numeria-shadow-small` throughout).

## Reduced motion

`hooks/useReducedMotion.ts` is new this release -- a subscribed read
of `prefers-reduced-motion` (earlier features like `useCountUp`
re-read `window.matchMedia(...).matches` once, inline, at their one
call site; this is the first release where Timeline, Graph, and Play
all need the same answer at once, so centralizing it removes real
duplication instead of adding an abstraction nothing else uses). Play
mode's autoplay still advances the story under reduced motion --
turning the feature off entirely isn't what the setting is asking for
-- but paces itself more slowly and leans on `.numeria-fade-in`'s own
existing `@media (prefers-reduced-motion: reduce)` rule (index.css,
v0.60.0) to skip the opacity/drift animation on each change. Timeline
mode's frame hover/select transition is disabled outright under
reduced motion via `StoryReel.css`'s own `@media` block.

## Verification

`npx tsc -b` passes clean across every new and edited file.

`storyReelProfile.ts`, `bookProfile.ts`, and `storyProfile.ts` are
pure, side-effect-free, framework-free TypeScript (no JSX, no React
imports), so rather than trusting the resolution logic by inspection,
they were compiled standalone with `tsc` and run for real, in Node,
against a live snapshot of the actual Canon (1,043 real entities read
directly from `knowledge/`) -- not synthetic fixtures. Real assertions
that passed:

- `resolveReels()`'s book count matches `resolveBooks()`'s
  ready-book count (1 real book: NUM-BOOK-000001).
- Book 1's six scenes resolve in the exact order the release asked
  for: Derivative Meets Delta, The Silver Delta, The Book of Change
  Awakens, The First Clue of Change, Measuring the Change, The
  Pattern Appears.
- Every one of the 6 real pages resolves `ready: true` with zero
  unresolved dependencies (the real v0.70.0 proof-of-concept content:
  every Narration approved, every ArtworkTake published and approved).
- Scene 1's real `narrative_beat` (`origin`) and `atmosphere.mood`
  (`Curious`, `Hopeful`) come through unchanged from Story Studio's
  v0.63.0 content.
- All 6 published ArtworkTake ids resolve to real entities with a
  real `image.path` -- proving `mediaUrl("artwork-take", id)` will
  not 404 for any frame Timeline or Play mode renders.

This gives the Book Composition Pipeline's real six-scene origin story
a way to be watched, not just read -- three different lenses on the
same page data Book Studio already resolves, with nothing duplicated
underneath.
