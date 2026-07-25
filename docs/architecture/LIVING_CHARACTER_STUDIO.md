# Living Character Studio (v0.51.0)

Epic 1's brief: "every character should feel alive." Concretely, seven
bullets -- hero header redesign, a large hero artwork panel, character
status/completeness, a power summary, story participation, lesson
participation, relationship counts -- all landing in Character Studio
as an enhancement of the existing `HeroBanner`/`CharacterStudio.tsx`
(v0.30.0-era), not a rewrite.

## What research found

Before building anything, every one of the 19 real characters in
`knowledge/characters/` was read in full (a 20th directory,
`NUM-CHR-000001-derivative/`, has no `entity.yaml` and doesn't load --
a harmless leftover, not a duplicate id). That reading turned up real,
load-bearing schema variance the UI needed to account for rather than
paper over:

- **`power` (the literal field the original `HeroBanner` was written
  to read) exists on exactly one character** -- `Captain Chain Rule`,
  the oldest demo-era entry, which also still uses `nickname`,
  `color_theme`, and `educational_mission` the way the original UI
  expected. Every other character's power is real, documented content
  -- just filed under `signature_abilities` (a list) instead. 15 of 19
  characters have it; the four characters that predate the Character
  Canon epic (Delta, Function, Variable, Constant) have neither, which
  is a genuine gap, not a reading bug.
- **`personality` is a `{trait: true, ...}` dict for every one of the
  17 characters that has it, never a plain array.** (Correction to
  this doc's own first draft, which claimed only `Captain Chain Rule`
  used the dict shape without checking the other 16 -- verified
  directly in v0.52.0's research. `readTraitList` already handled
  both shapes, so nothing about the actual behavior was wrong, only
  this description of it.) A naive array-only reader would have
  reported every character with a `personality` field as having none
  at all.
- **Character 1 (Detective Derivative) predates the snake_case
  convention** the rest of the Canon settled on -- it still carries
  `educationalMission`/`mathematicalDomain` (camelCase) and has no
  `summary` or `personality` field at all (it uses `coreValues`
  instead, a different, values-oriented list this release doesn't
  attempt to fold into `personality`).
- **Every character's inline `relationships: [{character, dynamic}]`
  field** -- the character-to-character narrative bonds authored
  during the Character Canon epic -- was, before this release,
  rendered nowhere in Studio. It's real, per-pair descriptive text
  (e.g. "Delta taught him to notice differences before he ever learned
  to measure them instantly") and is a much richer signal than the
  formal Canon graph: only 2 of 580 relationship entities in the whole
  Canon are `GUIDED_BY`/`FRIEND_OF` edges between two characters, while
  15 of 19 characters carry 1-4 inline bonds each.

These findings directly shaped the "Power summary" and "Relationship
counts" bullets below -- both read real, already-authored content that
the pre-v0.51.0 UI was either missing entirely or reading from the
wrong field.

## What got built

**No backend changes.** `GET /api/graph/relationships` (with an
optional `?type=` filter) already existed and was already unused by
the frontend -- Character Studio operates on the live Canon-authoring
graph (`useStudio()`'s `entities`/`neighborData`, from `/api/graph/*`),
not Build Explorer's compiled artifacts, so no new query surface was
needed. The only client change is one new wrapper function,
`getRelationships()`, in `api.ts`.

**`characterProfile.ts`** (new) -- pure functions computing every
"liveness" signal from a `CanonEntity`, with the field-alias handling
described above: `readTextMulti` (checks known key aliases in order),
`readTraitList` (array-or-dict), `getCharacterBonds`,
`computePowerSummary` (prefers `power`, falls back to
`signature_abilities`), `computeCompleteness` (8 fields chosen
specifically because they're the ones that vary across real
characters -- scoring against `role`/`walk_cycle`/etc., which every
character already has, would always read 100% and tell a user
nothing), `getStoryAppearances` (`FEATURES_CHARACTER`, resolvable from
the character's own 1-hop `neighborData` -- no extra fetch),
`getLessonAppearances` (`USES_SCENE` two hops out through a Scene the
character already appears in -- the one relationship type that isn't
1-hop from the character, fetched once via the new `getRelationships`
wrapper since there are only 4 in the whole Canon).

**Hero header redesign + large hero artwork panel.** `HeroBanner.tsx`
keeps its existing orbit-ring visual identity but grows meaningfully:
the portrait frame goes from 245px to 300px at desktop width (280px
under the layout's own "responsive containment" tier, which is what
actually governs most viewport widths), image/placeholder from 185px
to 230px/214px, with orbits and the smaller breakpoints scaled to
match. The static "Canon" status pill is replaced with a live
completeness badge (`X/8 authored`, tone-coded success/warning/danger,
with a title tooltip listing exactly which fields are missing), a
power headline is added directly under the summary, and a new
full-width stats row spans the bottom of the banner with four
clickable stats -- Character Bonds, Canon Relationships, Story
Appearances, Lesson Appearances -- each an anchor link scrolling to
its full section below.

**Character status/completeness.** A new "Profile Completeness" card
right under the banner lists all 8 tracked fields with a check/open
marker each, driven by the same `computeCompleteness` the header badge
uses. The character library sidebar also gets a per-character `X/8`
badge next to the existing role badge, so completeness is visible
while browsing, not just after selecting.

**Power summary.** The existing "Mathematical Power" card now renders
`computePowerSummary`'s output instead of a raw `power` field read:
the headline (whichever of `power`/`signature_abilities[0]` is real)
plus the rest of `signature_abilities` as a supporting list, or an
honest "not yet documented" message for the four characters that
genuinely have neither.

**Story participation / Lesson participation.** Two new cards,
each with a count badge and a chip list. Clicking a Scene or Lesson
chip calls the new `onOpenEntity` prop (threaded through
`StudioRouter` -> `CharacterStudio` exactly the way `BuildStudio`
already receives it) -- Scenes route to Story Studio, Lessons fall
through to the existing default ("canon") case, both real,
pre-existing routing paths, no new navigation logic needed.

**Relationship counts.** Two counts, deliberately kept distinct rather
than merged into one number: a new "Character Bonds" card (the rich
inline `relationships` data, clickable chips jumping hero-to-hero
within Character Studio itself) and the pre-existing "Hero
Relationship Galaxy" card (the formal Canon graph, unchanged, now
just also summarized as a header stat and given an anchor id so the
header's stat pill can jump to it).

## Verification

Same sandbox constraint as every round since v0.29.0 -- no network,
and neither `.venv` in this repo is usable in this Linux sandbox, so
the FastAPI layer couldn't run in-session. What was verified directly:

- **`tsc -b` (this project's own typecheck step) passes clean, exit
  0** against the real project `tsconfig` -- `characterProfile.ts`,
  the rebuilt `HeroBanner.tsx`/`CharacterStudio.tsx`, the `api.ts`
  addition, and the `StudioRouter.tsx` wiring all typecheck together.
- **The completeness/power/participation logic itself was ported to a
  standalone Python harness and run against the real Canon YAML**
  (parsing `knowledge/characters/*/entity.yaml` and
  `knowledge/relationships/*/entity.yaml` directly, mirroring exactly
  what `graph_service.py` would serve) -- not just logic-reviewed.
  Results matched the research findings exactly: Delta/Function/
  Variable/Constant scored 1-2/8 (only `summary`, nothing else),
  fully-authored characters scored 8/8, `Captain Chain Rule` correctly
  resolved its power through the `power` field rather than
  `signature_abilities`. Story/lesson participation resolved
  correctly too: Detective Derivative and Delta -- the recurring pair
  across the whole 18-scene series -- correctly appear in all 18
  Scenes and reach all 4 Lessons; Lady Limit and Captain Integral,
  each scoped to one book, correctly resolve to only their own book's
  4 Scenes and 1 Lesson.

## What's deferred

- **Fixing the underlying key-naming inconsistencies in the Canon
  itself** (Character 1's camelCase legacy keys, Chain Rule's
  `power`/`nickname`/`color_theme` demo-era fields, the four
  unenriched characters). This release makes the UI honest and robust
  about the variance that exists; it doesn't rewrite `knowledge/`
  data, which is a content decision for a person, not a Studio-wiring
  round.
- **A dedicated Lesson Studio section** -- Lesson chips currently
  route to the generic "canon" section (the same fallback Concept/
  Asset/etc. already use), same as before this release; a real Lesson
  Studio surface remains a separate, larger, future scope.
- **Editing bonds/power/completeness fields from Studio.** Everything
  in this release is read-only against the live Canon-authoring graph,
  consistent with how Character Studio's narrative fields have always
  worked -- writes still go through hand-edited Canon YAML.
