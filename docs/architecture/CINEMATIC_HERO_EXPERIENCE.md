# Cinematic Hero Experience (v1.26.0)

## What prompted this

A 33-section visual-polish PRD, "Cinematic Visual Polish and
Professional UX Requirements," explicitly scoped as a *presentation*
release on top of v1.25.0's Hero Intelligence Center: no new data
subsystem, only visual hierarchy, cinematic atmosphere, readiness
visualization, empty-state design, and interaction polish -- while
staying on the existing Living White system rather than a full
dark-theme rewrite.

## What shipped

### Cinematic Hero Stage

`HeroBanner` is no longer one centered column with the portrait
stacked under the name -- it's a real two-region stage (`.hero-forge-
stage`, a CSS grid: portrait viewport | identity column), matching the
PRD's own page-architecture diagram. The dark Cinematic Portrait
Viewport from v1.24.0 is unchanged in substance, just repositioned;
the identity column is left-aligned on desktop, centered again under
860px. The Living Canon Ring (readiness fraction) moved from a
whole-banner absolute badge into the viewport's own corner, reading
`--character-accent` consistently with the rest of the instrument.

### Readiness strip + real navigation actions

A new strip under the quote surfaces "Core Profile: N of M ready" plus
two real status chips (Portrait, Primary Voice Line) -- the exact
shape the PRD's section 7.2 example asks for, built entirely from
`computeReadiness()`'s existing v1.25.0 result, not a new calculation.

Separately, the six Hero stat tiles (Power/Stories/Lessons/
Relationships/Artwork/Animation) were `<a href="#character-...">`
anchors pointing at section ids that stopped existing once v1.25.0
moved that content behind tabs -- a real, previously-shipped dead-link
bug this release fixes by rewiring them (and two new "Open Artwork" /
"Relationships" secondary actions) into real `onNavigateTab()` calls
against `CharacterStudio`'s own tab state.

### Character Readiness visualization

The Overview tab's Readiness card now defaults to a summary (a real
ring + "N of M ready" + only the dimensions needing attention) instead
of always showing all 14 -- a "Show all 14" toggle reveals the full
set, grouped into the PRD's four clusters (Identity/Visual/Narrative/
Media). The grouping is computed once in `computeReadiness()`
(`ReadinessDimension.group`), not re-derived in JSX, so the summary
and expanded views can never disagree about which dimension belongs
where.

While wiring the readiness strip onto the Hero Stage, a real accuracy
gap surfaced: `computeReadiness()`'s "Primary Voice Line" dimension
called a VoiceLine "published" whenever it was `approved` + `line_slot`,
without checking whether it actually had audio. Detective Derivative's
own `NUM-VOICE-000001` is exactly this case -- approved and slotted,
`audio_path: ""`. Surfacing that as "published" on the Hero Stage
would have been a real, visible fabrication (implying a sample exists
when it doesn't), so this release tightens the dimension to require
`audioPath`, matching the same check `getCharacterIntelligence()`'s
"voice-unpublished" insight already used. A line that's approved and
slotted but silent now correctly reads "in progress."

### Character Intelligence cards

Insights now carry a `category` (Relationship Coverage / Artwork /
Voice / Learning Coverage) and a `severity` (all four of this engine's
current insight types are `"recommendation"` -- real, but never a hard
failure; `warning`/`blocker` styling exists for future insight types,
not currently reachable, matching the PRD's own "underused
relationship should normally be a recommendation" guidance). Cards get
a semantic left border and a small category label.

### Redesigned empty states

New shared `CharacterEmptyState` component (title + description + real
optional action) replaces every single-line italic placeholder in
Character Studio: the Library's no-match state (with a "Clear filters"
action), Character Bonds, Story Participation, Lesson Participation,
Voice Identity, and Artwork Gallery. Every action is real -- "Forge
Relationship" calls the existing `onAddRelationship`, "Open Voice
Authoring" opens the existing panel -- none invents a destination this
app doesn't have.

### Navigation, tab, and library polish

The tab bar is now sticky (`position: sticky`, the same pattern
`ScenePlanningStudio`/`AssetManagementStudio` already use for their own
rails) and the active tab gets a real accent underline layered on the
existing pill treatment. Switching tabs re-triggers a short (220ms)
fade + shift on the panel content, skipped under `prefers-reduced-
motion`. The Library's selected card gets a stronger accent glow ring
and a small elevation lift.

## Deliberately declined for this release

**Per-card readiness/story/voice/artwork status chips in the Library
grid** (section 21.1): every other Character's full data (bonds,
story appearances, voice lines, artwork) is only fetched for the
*selected* character (`neighborData`) -- computing real status for all
19 library cards simultaneously would mean 19 additional relationship
fetches on every render of the grid. The Library card keeps its
existing real 8-field completeness badge rather than fetching data it
doesn't have.

**Density modes (Gallery/Compact), Production readiness diagnostics,
a real audio waveform, Full-Screen Hero Mode, and URL deep-linking**
are all explicitly out of scope per the PRD's own section 3, and
remain so -- URL deep-linking in particular still has no routing
infrastructure anywhere in this app (confirmed again this release; see
v1.25.0's own note on this).

**A full dark "futuristic" reskin** was not applied outside the
existing two dark instrument surfaces (Hero Portrait Viewport,
Relationship Galaxy) -- the PRD's own section 5.3 asks for exactly
this ("Living White remains the foundation... cinematic depth should
come from layered translucent surfaces... not a total theme
replacement").

## Verification

`npx tsc -b --force` in `apps/studio/frontend`: clean (exit 0), after
every incremental change in this release (accent/readiness wiring,
HeroBanner restructure, empty-state component, tab transitions).

Real-data checks against the live Canon:

- Detective Derivative's 4 authored Character Bonds (Delta, Lady
  Limit, Tangent, Captain Integral) all share a Scene with him --
  Relationships tab correctly shows zero "underused relationship"
  insights for the fully-realized flagship character.
- Detective Derivative has 5 Artwork records, none `portrait_slot:
  true` -- Portrait Artwork readiness dimension correctly reads
  `in_progress`, not `missing` or `published`.
- Detective Derivative's primary VoiceLine (`NUM-VOICE-000001`) is
  `approved` + `line_slot: true` with `audio_path: ""` -- Primary
  Voice Line readiness dimension correctly reads `in_progress` after
  this release's audioPath fix (previously would have incorrectly
  read `published`).
- Lady Limit's authored bond with Captain Integral has no shared Scene
  -- still correctly surfaces as a real "Relationship Coverage"
  recommendation after adding category/severity.
- Captain Chain Rule (and 10 other newer characters, `NUM-CHR-000009`
  through `NUM-CHR-000019`) have zero Scene appearances -- Story/
  Lesson Participation dimensions correctly read `missing`, and the
  "curriculum mapping unused" insight still fires for characters with
  authored `curriculum_mapping`.

## Files

- `apps/studio/frontend/src/studios/CharacterStudio/characterProfile.ts`
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.css`
- `apps/studio/frontend/src/studios/CharacterStudio/components/HeroBanner/HeroBanner.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/components/HeroBanner/HeroBanner.css`
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterEmptyState/CharacterEmptyState.tsx` (new)
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterEmptyState/CharacterEmptyState.css` (new)
- `docs/architecture/CINEMATIC_HERO_EXPERIENCE.md` (new)
