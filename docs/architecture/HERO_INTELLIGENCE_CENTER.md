# Hero Intelligence Center (v1.25.0)

## What prompted this

A formal 24-section PRD, "Hero Forge v2.0 -- Hero Intelligence Center,"
specifying a full architectural redesign of Character Studio into a
tabbed, cinematic "command deck" for understanding every character: a
Character Readiness/Canon Health engine with a defined status
vocabulary, a deterministic "Character Intelligence" insight engine
(explicitly rules-based, never a model call), a Relationships Galaxy
distinguishing authored bonds from the formal graph, per-tab empty
states, a Library redesign, and more. The PRD's own "Recommended
Release Scope" section splits the work into Core / Follow-up / Later
releases -- this release ships the Core Release, sub-scoped further
against what this codebase can honestly build in one pass (see
"Deliberately declined," below).

## What shipped

### Tabbed workspace

`CharacterStudio.tsx` is no longer one long scroll. A persistent tab
bar sits under the Hero: **Overview / Relationships / Stories /
Learning / Voice / Artwork / Animation**, each with a real count badge
(scene count, lesson count, voice line count, artwork count, animation
field ratio). Tab state is local component state, reset to "Overview"
whenever the selected hero changes. This is a deliberate scoping
decision, not an oversight: grepping the entire frontend found no
React Router, no `useSearchParams`, and no URL-query-param navigation
pattern anywhere in this app -- every Studio navigates via local/
`localStorage`-backed state, not per-page URLs. The PRD's literal
`/characters/NUM-CHR-000001?view=relationships` deep link has no
infrastructure to build on here; building that infrastructure
app-wide was out of scope for a Character Studio release. The gap is
real and explicitly deferred, not silently dropped.

Two tabs from the PRD's own tab-list mockup are also deliberately not
included: **Production** (would need real cross-studio job/render
diagnostics this component has no access to -- Production Studio
already owns that data, and wiring it in here is cross-studio
integration work bigger than this pass) and **Journey** (no Canon
field authors a character's narrative stage -- the PRD's own
"Later Release" scope, gated on "only when governed models support
them," which this app's Character entity schema doesn't yet).

### Character Readiness engine

Replaces the old plain "N/8 authored" completeness card with 14 real
dimensions (Summary, Personality, Mathematical Power, Educational
Mission, Visual Identity, Symbol/Visual Design, Curriculum Mapping,
Character Bonds, Voice Identity, Portrait Artwork, Primary Voice Line,
Story Participation, Lesson Participation, Animation Canon), each
carrying the PRD's richer status vocabulary (`authored` / `missing` /
`in_progress` / `resolved` / `published`) instead of a flat boolean --
"a portrait exists in draft" now reads differently from "no portrait
at all" or "an approved portrait is live." One honest "next
recommended action" surfaces the first missing (then first
in-progress) dimension; a fully-authored, fully-resolved hero
correctly shows no next action rather than a fabricated "100% ready."
See `computeReadiness()` in `characterProfile.ts`.

### Character Intelligence

A deterministic, rules-based insight engine (`getCharacterIntelligence()`)
-- never a model call -- producing observation/reason/action cards from
real cross-references already resolvable on this page:

- **Underused relationship**: an authored Character Bond whose two
  characters never share a Scene (`participants` cross-check).
- **Unpublished artwork**: artwork records exist, none approved.
- **Unpublished voice**: VoiceLines exist, none has generated audio.
- **Unused curriculum mapping**: curriculum mapping is authored, but
  no Lesson reaches this character through `USES_SCENE`.

Every insight names the exact real fields compared in its `reason`
text. Nothing here claims personality inconsistency, emotional
balance, narrative quality, popularity, or teaching effectiveness --
the PRD's own section 15.2 prohibition list -- because the function has
no access to any signal that would let it make those claims.

### Voice Identity tab + take counts

New Voice tab shows the authored `voice:` block fields (archetype, age
impression, energy, pace, warmth) plus real generated/approved/
published take counts. `getCharacterVoiceTakeSummary()` scans the full
Canon `entities` list already loaded by `useStudio()` for `VoiceTake`
records pointing at this character's VoiceLines (`voice_line: {id}`,
the same "resolve by scanning, no denormalized pointer" convention
`StoryReel/storyReelProfile.ts` already uses) -- no new fetch, no
invented number.

### Library redesign

Search-by-name, role filter, and name/readiness sort added to the
Character Library header -- three real, client-side operations over
the same roster the grid already renders. An explicit "No heroes match
this search and filter combination" empty state replaces a silently
empty grid.

### Richer empty states

Stories and Learning tabs now explain *why* a section is empty and
what would make it populate ("Once a Scene's participants list
includes them, it will appear here automatically") instead of a bare
"0 scenes."

## Deliberately declined for this release

**URL deep-linking** (PRD section 4's `/characters/{id}?view=...`
example): no routing infrastructure exists anywhere in this app to
build on; tab state is local and resets per hero instead. **Character
Journey** milestones (Student/Detective/Master/Guardian): no Canon
field authors a narrative stage -- same reasoning v1.24.0 already
applied to this exact concept. **Production tab**: needs real
cross-studio job/render diagnostics this component doesn't load.
**Full-Screen Hero Mode, artwork comparison mode, richer graph
transitions**: the PRD's own "Follow-up Release" scope, not this
pass's Core Release. **A full dark "futuristic" reskin** (deep-navy
base palette, section 16): the existing Living White design system
(v0.53.2-v0.56) stays intact outside the two dark instrument surfaces
(Hero Portrait Viewport, Relationship Galaxy) already established in
v0.58/v0.62/v1.24.0 -- extending the dark reskin to every panel was
declined for the same reason v1.24.0 declined it.

## Verification

`npx tsc -b --force` in `apps/studio/frontend`: clean (exit 0).

Real-data check against the live Canon:

- Detective Derivative (`NUM-CHR-000001`): all 4 authored Character
  Bonds (Delta, Lady Limit, Tangent, Captain Integral) share at least
  one Scene with him -- correctly produces **zero** "underused
  relationship" insights for the flagship, fully-realized character.
- Lady Limit (`NUM-CHR-000006`) has an authored bond with Captain
  Integral (`NUM-CHR-000008`) but the two never share a Scene --
  correctly triggers a real "underused relationship" insight.
- Captain Chain Rule (`NUM-CHR-000009`) and 10 other newer characters
  (`NUM-CHR-000009` through `NUM-CHR-000019`) have authored
  `curriculum_mapping` but zero Scene appearances at all --
  correctly triggers the "curriculum mapping unused" insight and
  shows `missing` for Story/Lesson Participation in Readiness, a real
  and expected result for characters introduced ahead of their story
  content.

## Files

- `apps/studio/frontend/src/studios/CharacterStudio/characterProfile.ts`
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.css`
- `docs/architecture/HERO_INTELLIGENCE_CENTER.md` (new)
