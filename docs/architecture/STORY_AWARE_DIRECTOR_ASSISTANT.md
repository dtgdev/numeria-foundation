# Story-Aware Director's Assistant (v1.23.0)

## What prompted this

A creative-director vision document for "Animation Studio v2.0 -- Professional
Director's Workbench," organized around 10 pillars (Direct the Story, Think
Like a Film Director, Story-Aware Direction, Director's Assistant, Visual
Camera Editing, Professional Timeline, Frame Inspector, Full-Screen Director
Mode, Export as Publishing, Production Dashboard). Several pillars are
already substantially shipped by prior releases: the Animatic Player already
live-updates on camera/caption/transition edits (v1.19-v1.21), the timeline
is already duration-proportional with drag-to-select (v1.19-v1.20), icon
camera controls already exist (v1.19), and export platform presets already
exist (v1.19). This release scopes the two genuinely new asks -- Pillar 3
("Story-Aware Direction") and Pillar 4 ("Director's Assistant") -- since
they are this Foundation's real competitive advantage: no traditional video
editor can make these recommendations, because they require knowing the
Book, Characters, and Story, not just the pixels.

## What shipped

### Real story signals, not fabricated ones

Every signal below reads a real, already-authored Scene field -- no
computer-vision, no LLM call, no per-scene score invented for this release:

- **`narrative_beat`** -- the same 8-beat vocabulary (`origin`, `call`,
  `first_failure`, `mentor`, `discovery`, `victory`, `lesson`,
  `next_adventure`) Story Studio's own Timeline already renders (v0.63.0).
- **`participants`** -- Character ids, the same field
  `KnowledgeQuery.scenes_for_character()` reads server-side (v1.7.0).
- **`concepts`** -- Concept ids taught in that Scene.

`animationProfile.ts` extends `StoryboardFrame` with these three fields
(read off each frame's underlying Scene entity, already resolved by
`resolveReelStoryboard()`'s existing join over `storyReelProfile.ts`) -- no
new backend endpoint.

### Narrative importance, a documented editorial call over governed data

`NARRATIVE_BEAT_IMPORTANCE` marks `first_failure`/`discovery`/`victory` as
`"critical"` (real dramatic turning points) and the rest as `"standard"`
(connective beats) -- a real, documented judgment call applied uniformly
over the existing governed vocabulary, not a fabricated per-scene score.

### `buildStoryBeatContexts()`: the single source of truth

One function computes, per frame: the narrative beat and its importance,
which Characters make their first appearance in this Reel at this frame (by
walking frame order and taking each character's earliest `participantIds`
occurrence), and which Concepts are introduced at this frame (same rule).
Both the Director's Assistant notes and the Frame Inspector's Story Context
strip read this identical computed result -- never two independently
reimplemented algorithms.

### Director's Assistant (renamed from "Director's Notes")

Three new note types, each carrying a real `reason` string ("Character
introduction", "Critical narrative beat", "Educational moment") so the
panel reads as a production checklist with explanations, not an
unexplained hint list:

- First appearance of a Character at this frame -- suggests holding the
  beat longer for the introduction to land.
- A critical narrative beat with no camera movement yet -- suggests a
  slow push-in (reuses the existing one-click zoom Apply).
- A Concept introduced at this frame -- suggests keeping the caption
  visible longer.

Every pre-existing note (long static hold, fallback timing, continuity
issue, missing music/title cards) also gained a `reason` string for the
same "always explain why" requirement (Pillar 4).

### Frame Inspector Story Context strip

The "Camera -- Frame N" editor gained a compact strip showing the frame's
narrative beat (with a "critical" badge when applicable), first-appearing
Characters, and introduced Concepts -- reading the same
`buildStoryBeatContexts()` result, never recomputed.

## Deliberately declined for this release

Pillars 1, 2, 5, 6, 8, 9, 10 are either already substantially shipped by
prior releases (live-updating preview, duration-proportional timeline, icon
camera controls, export presets) or are large standalone redesigns (visual
crop-rectangle camera editing, full-screen mode, publish-framed export,
production-health dashboard) better scoped as their own future releases
rather than folded into this one alongside real new domain logic.

## Real-data verification

Detective Derivative's Reel (`NUM-REEL-000001`, 6 frames, Book 1) provides a
real, non-trivial test case:

| Frame | Scene | narrative_beat | importance | participants (first appearance here) |
|---|---|---|---|---|
| 1 | Derivative Meets Delta | origin | standard | Detective Derivative, Delta |
| 2 | The Silver Delta | call | standard | -- |
| 3 | Book of Change Awakens | mentor | standard | -- |
| 4 | First Clue of Change | **discovery** | **critical** | -- |
| 5 | Measuring the Change | **victory** | **critical** | -- |
| 6 | The Pattern Appears | lesson | standard | -- |

Frames 4 and 5 -- the real dramatic turning points of this book's opening
arc -- correctly resolve to `"critical"` and (with no camera override
authored) surface a real "critical narrative beat" note; frames 1-3 and 6
correctly do not, since `origin`/`call`/`mentor`/`lesson` are connective
beats by the documented rule above. Frame 1 correctly surfaces first
appearances for both Derivative and Delta (Scene 1's real `participants:`
list) and a concept introduction for the real `NUM-CON-000002` (Delta)
concept tied to that Scene.

`npx tsc -b --force` in `apps/studio/frontend`: clean.

## Files

- `apps/studio/frontend/src/studios/AnimationStudio/animationProfile.ts`
- `apps/studio/frontend/src/studios/AnimationStudio/AnimationStudio.tsx`
- `apps/studio/frontend/src/studios/AnimationStudio/AnimationStudio.css`
