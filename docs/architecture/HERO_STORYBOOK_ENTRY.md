# Hero Storybook Entry (v3.9.0)

## Vision

Before v3.9.0, reaching a hero's stories meant clicking a generic "Stories"
tab and landing on a dashboard. The PRD's goal: make it feel like the hero
is inviting the learner into their own story -- a single hero-flavored
invitation, a short cinematic transition, and a book cover before the
working Story Forge, all carrying the hero's identity (accent, mathematical
domain, portrait) with them the whole way.

## What shipped, task by task

**Task 1 -- Story Invitation.** `HeroBanner.tsx` renders a single
accent-filled pill button (`.hero-forge-story-invitation`) in place of
generic "Stories" navigation, using the hero's already-resolved
`primaryBook` (from `getPrimaryBook()`, v3.8.0) as the target and a
personality-flavored invitation line from the new `heroNarrative.ts` table
(e.g. "Follow My First Case" for a calculus hero, "Uncover the Pattern" for
algebra). Only renders when both a primary Book and a mathematical
signature resolve -- never a dead-end button.

**Task 2 -- Cinematic Book Transition.** `BookTransition.tsx` is a new
full-screen overlay, architecturally mirroring `HeroIntroduction.tsx`'s own
staged `useState` + `setTimeout` choreography (established v3.7.0,
hardened v3.8.1): veil fade-in, hero settles into frame, an accent glow
ring grows, a CSS book appears and opens (`perspective`/`rotateY` flip),
the whole scene scales up to simulate a camera push-in, then hands off to
real navigation. Skip is always available. `prefers-reduced-motion`
collapses the whole sequence to a single ~550ms fade, matching
`HeroIntroduction.tsx`'s own reduced-motion contract. Total run time ~4.1s,
inside the PRD's 3-5s window.

**Task 3 -- Living Storybook Cover.** `StorybookCover.tsx` is the first
thing `StoryStudio.tsx` renders for a Book once per session (unless the
learner has already opened it -- see `storybookSession.ts`): an illustrated
cover with the Book's title, subtitle, cast, mathematical symbol, age
group, reading time, and learning theme. Every field is real Canon data --
symbol from the featured character's own DNA (`readStorybookCoverMeta()`
never fabricates), age group and learning theme from the Book's own
`target_age`/`educational_concepts` fields, reading time an honestly
labeled estimate from `page_ids.length`. Opening the cover reveals the
existing Story Forge dashboard underneath, unchanged in substance.

**Task 4 -- Hero Narration.** A single greeting line (from the same
`heroNarrative.ts` family table) plays as a dismissible banner
(`.story-forge-greeting`) the moment the cover opens, with a persistent
"Replay Greeting" control afterward -- the same replay convention
`HeroIntroduction.tsx` established in v3.8.1, applied consistently rather
than invented twice.

**Task 5 -- Living Story World.** The Story Forge canvas now carries a
quiet per-mathematical-domain-family backdrop (`.story-atmosphere-<family>
.forge-layout-canvas`) instead of a flat white background -- eight subtle,
fixed radial washes (one per `SignatureEffectFamily`, the same v3.8.0
"family not fabrication" grouping used everywhere else in this release),
deliberately low-opacity and motion-free so it supports reading and
editing rather than competing with it.

**Task 6 -- Story Progress as a Journey.** A 7-stage journey strip
(`.story-forge-journey`, visually modeled on `HeroBanner.tsx`'s own
Evolution Journey track) sits above the existing "Story Timeline" card:
Cover, Chapter One, Discovery, Challenge, Solution, Understanding,
Celebration. `mapBeatsToJourney()` in `storyProfile.ts` is a different lens
on the *same* real per-scene `narrative_beat` data the existing 8-beat
Timeline card already renders (see "Declined, with reasons" below for why
the Timeline card was kept rather than replaced).

**Task 7 -- Smooth Return.** A "← Return to My Hero" toolbar action
appears once inside a Book a Story Invitation actually carried the learner
into (tracked per-Book, per-session, in `storybookSession.ts`). It calls
`selectEntity()` + `setActiveSection("characters")` to land back on the
same hero. See "Declined, with reasons" for the scope decision on *how*
this return is presented.

**Task 8 -- Hero-Story Continuity.** Holds by construction rather than as
a separate pass: `BookTransition`, `StorybookCover`, the Story Forge
greeting/journey, and the atmosphere backdrop all resolve accent color via
the same `getEntityAccent()` function `HeroBanner.tsx` already uses, and
all resolve narrative family via the same `heroNarrativeFamily()` /
`resolveHeroNarrative()` pair. There is one accent source and one
narrative-family source for the whole flow, not per-component copies.

## Declined, with reasons

- **Task 7, reversed cinematic.** The PRD's "leaving Story Forge should
  feel like returning from an adventure" is delivered as a real, immediate
  navigation action rather than a second, reversed `BookTransition`
  cinematic. Building and tuning a mirrored fly-out sequence under this
  release's time budget carried real risk of shipping something broken or
  janky; a correct, simple "Return to My Hero" action was judged the safer
  trade. A future pass could add a short reversed transition using the
  same `BookTransition` component with an `inverse` stage order.
- **3D camera / character rig.** As with every prior Hero Command Deck
  release, this Foundation has no 3D/WebGL pipeline and no character rig.
  "The camera flies into the page" is a CSS `scale()` push-in; "the book
  opens" is a `perspective`/`rotateY` flip on two cover-half divs; "the
  hero turns toward the learner" is a portrait scale/tilt settle. These are
  the same class of honest 2D substitutes `HeroIntroduction.tsx` already
  uses and documents.
- **Task 6, parallel Journey data.** Rather than inventing a second,
  fabricated 7-stage dataset, the Journey is a mapping over the existing
  real 8-beat `NARRATIVE_BEATS` data (`origin`/`call` → Chapter One,
  `discovery` → Discovery, `first_failure`/`mentor` → Challenge,
  `victory` → Solution, `lesson` → Understanding,
  `next_adventure` → Celebration). The existing, more granular Story
  Timeline card is kept as-is beneath it for anyone who wants the
  scene-level detail.
- **Per-hero narration copy.** The PRD names specific heroes (Detective
  Derivative, Vector, etc.) but this Foundation has no per-character
  narrative-writing pipeline. Following the v3.8.0 "family not fabrication"
  precedent, `heroNarrative.ts` provides one invitation/greeting/atmosphere
  entry per `SignatureEffectFamily` (8 entries) rather than 19 bespoke,
  effectively-invented character lines.

## Files changed

New:
- `apps/studio/frontend/src/theme/heroNarrative.ts`
- `apps/studio/frontend/src/studios/CharacterStudio/components/BookTransition/BookTransition.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/components/BookTransition/BookTransition.css`
- `apps/studio/frontend/src/studios/StoryStudio/storybookSession.ts`
- `apps/studio/frontend/src/studios/StoryStudio/components/StorybookCover/StorybookCover.tsx`
- `apps/studio/frontend/src/studios/StoryStudio/components/StorybookCover/StorybookCover.css`

Modified:
- `apps/studio/frontend/src/studios/CharacterStudio/components/HeroBanner/HeroBanner.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/components/HeroBanner/HeroBanner.css`
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.tsx`
- `apps/studio/frontend/src/studios/StoryStudio/storyProfile.ts`
- `apps/studio/frontend/src/studios/StoryStudio/StoryStudio.tsx`
- `apps/studio/frontend/src/studios/StoryStudio/StoryStudio.css`

## Verification

- `npx tsc -b --force` (with `node_modules/.tmp/*.tsbuildinfo` cleared
  first, per the v3.8.1-established standing command) -- clean, zero
  errors.
- Manual structural re-read of `StoryStudio.tsx`'s render tree after the
  multi-step edit sequence, confirming the three-way
  cover/dashboard/empty-state branch nests and closes correctly.
- Every new data point traced back to a real Canon field or an
  already-established shared resolver (`getPrimaryBook`,
  `readHeroMathematicalSignature`, `signatureEffectFamily`,
  `getEntityAccent`, `mapScenesToBeats`) -- no fabricated character copy or
  invented Book fields.
