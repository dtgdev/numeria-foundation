# Hero Command Deck (v1.24.0)

## What prompted this

A creative-director vision document, "Hero Forge v2.0," proposing that
Character Studio stop looking like "an enterprise CRUD application with
cards" and instead feel like entering a "Hall of Heroes" -- a cinematic,
holographic "Hero Command Deck" built around a large living portrait,
glowing information panels, a Living Canon Ring for completion, a real
Story Timeline, and a cinematic voice control, all without becoming a
literal 3D/WebGL production this codebase has no pipeline for.

## What shipped

### Cinematic Portrait Viewport

`HeroBanner`'s small circle-in-a-white-card portrait is now framed inside
a dark, character-accent-tinted viewport (`.hero-forge-viewport`) -- the
same deliberate dark-surface language the Relationship Galaxy already
established as the app's one other cinematic instrument (v0.58/v0.62),
now extended to a second one instead of reskinning the whole page. Inside
it: a larger portrait (up to 200px, was 160px), the existing orbit rings
restyled to glow in the character's accent color, and a deterministic
scatter of small accent-tinted "atmosphere" dots seeded by the character's
own id (`buildAtmosphereParticles()`) -- the vision doc's "each hero has a
recognizable atmosphere," achieved honestly from data that already exists
(the accent color) rather than requiring bespoke per-character
illustration. The real portrait image gets a slow 5s breathing scale
animation -- real motion on real artwork, the honest equivalent of
"subtle breathing" without fabricating a 3D model.

### Living Canon Ring

New shared `components/ui/ProgressRing` (SVG, `stroke-dashoffset`
animated, character-accent colored) replaces the plain "N/8 authored"
badge in the Hero's completeness indicator. The exact real fraction still
renders as text, centered inside the ring -- nothing is hidden, only
re-presented as the vision doc's "instead of '6/8', show an animated
progress ring."

### Cinematic Voice Control

The "Hear {name}" pill now doubles as a small dark instrument: while the
real `<audio>` element is actually playing (tracked via its own
`onPlay`/`onPause`/`onEnded` events, not a fabricated timer), the pill
darkens and five waveform bars pulse beside it, and the character's real
fallback/signature line fades in as a subtitle -- previously that text
only appeared for characters with no audio at all.

### Story Beat Timeline

A new horizontal rail beneath the Story Participation scene chips shows
each Scene's own already-authored `narrative_beat` (the same 8-beat
vocabulary Story Studio's Timeline and Animation Studio's Director's
Assistant, v1.23.0, both already read), in Scene-id order. New
`getCharacterStoryBeats()` in `characterProfile.ts` computes this purely
from data already loaded -- no new backend endpoint, no invented sequence
field. Scenes without an authored beat are simply omitted, never shown
with a placeholder.

### Hero Command Deck

The Hero gained a small eyebrow line, "Hero Command Deck," above the
character's name -- the user's own favorite naming idea from the vision
doc, applied where it's true today (the Hero surface) rather than
renamed everywhere at once.

## Deliberately declined for this release

Live 3D portrait rotation, blinking, cloth simulation, and volumetric
lighting are not implemented: portraits are real, static 2D artwork
images, and there is no 3D/WebGL asset pipeline in this codebase to back
a "rotate the model" control honestly. A fabricated rotate/animate button
over a flat image would be decorative theater, not a real capability --
so instead this release leans on real motion (breathing scale, drifting
atmosphere, waveform pulse, hover glow) applied to real assets.

The "Character Journey" milestone concept (Student -> Detective -> Master
-> Guardian) is not implemented: no Canon field authors a character's
narrative stage, and inventing one would mean showing a fabricated status
rather than a real one -- consistent with this project's standing
anti-fabrication discipline. A full dark reskin of every panel (not just
the two new instrument surfaces) was also declined, to keep the existing,
deliberately-chosen Living White design system (v0.53.2-v0.56) intact
rather than fighting it release over release.

## Verification

`npx tsc -b --force` in `apps/studio/frontend`: clean (exit 0).

Real-data check: Detective Derivative (`NUM-CHR-000001`) appears
(`FEATURES_CHARACTER`) in all 18 real Book 1 scenes, spanning all 8
narrative beats (`origin`, `call`, `mentor`, `discovery`, `victory`,
`lesson`, `first_failure`, and back through the cycle) -- confirming the
Story Beat Timeline renders a real, rich 18-dot rail for the app's
flagship character, not just an empty or trivial case.

## Files

- `apps/studio/frontend/src/components/ui/ProgressRing/ProgressRing.tsx` (new)
- `apps/studio/frontend/src/components/ui/ProgressRing/ProgressRing.css` (new)
- `apps/studio/frontend/src/components/ui/index.ts`
- `apps/studio/frontend/src/studios/CharacterStudio/characterProfile.ts`
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.css`
- `apps/studio/frontend/src/studios/CharacterStudio/components/HeroBanner/HeroBanner.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/components/HeroBanner/HeroBanner.css`
