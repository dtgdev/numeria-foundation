# Cosmos Exploration Experience (v2.7.0)

## Objective

Feedback on the expanded 13-galaxy Cosmos (Geometry, Trigonometry,
Statistics, Topology, Discrete Mathematics, Computational Mathematics
alongside the original disciplines) asked for four things: real
exploration-state differentiation between galaxies, more breathing
room in the bottom row, a per-galaxy visual signature, and a
click-to-discover info panel. This release reconciles the request
against what had already shipped in earlier releases -- most of it
turned out to already exist -- and builds the genuine gaps.

## What was already real (verified before writing any code)

- **Exploration states** (`"active" | "emerging" | "unexplored"`)
  have existed since Task 2 "Galaxy Canon System" (v3.1.0),
  computed server-side by
  `numeria_forge.galaxy.resolver.compute_exploration_state()` from
  the real Character roster. `CharacterUniverse.tsx` already
  consumed it for the galaxy label's "Awaiting Discovery" subtitle
  swap on Unexplored galaxies.
- **Per-galaxy signature animations** already existed for 10 of the
  12 governed disciplines: Calculus (spiral), Algebra (crystalline
  facets), Number Theory (dense clusters), Linear Algebra (vector
  grid), Probability (particle drift), Trigonometry (orbital rings +
  sine wave), Statistics (histogram bars + curve), Topology
  (lemniscate ribbon), Discrete Mathematics (graph nodes/edges),
  Computational Mathematics (pixel grid). The feedback's own worked
  examples for Trigonometry, Statistics, Discrete Mathematics, and
  Computational Mathematics were already exactly what's on screen.

## What was genuinely missing

**1. Exploration states had no visual effect on the nebula itself.**
Only the label subtitle changed for Unexplored galaxies -- the nebula
cloud rendered at identical brightness regardless of Active/Emerging/
Unexplored. `CharacterUniverse.tsx`'s nebula-cloud `<g>` now carries
one of three state classes (`universe-galaxy-nebula-cloud-active` /
`-emerging` / `-unexplored`), computed from the same
`galaxyExplorationState` map already fetched. Explored stays at
today's unchanged baseline; Emerging dims and adds a slow, sparse
pulse (`universe-nebula-emerging-pulse`, 9s cycle, mostly flat);
Unexplored stays low (`brightness(0.5) saturate(0.55)`) with no pulse
of its own -- the "Awaiting Discovery" label text is what carries the
mystery, not a fabricated animation. A new `EXPLORATION_STATE_LABELS`
map in `universeProfile.ts` renders the underlying `"active"` value as
"Explored" wherever a learner-facing label needs it (the discovery
panel), without touching the value itself.

**2. Geometry had no signature -- the one real content gap.**
`GalaxyAtmosphereDetail()` covered 10 of 12 disciplines; Geometry
(0 characters today, like Logic) had never gotten one. Added: three
concentric regular-polygon outlines (hexagon/pentagon/square,
geometry's own visual grammar of shape), each rotating at its own
slow rate via CSS (`universe-geometry-rotate`, 19-34s per revolution),
alternating direction between layers.

**3. Row 3 (Logic/Topology/Discrete Mathematics/Computational
Mathematics) column spacing widened.** From 520px to 560px between
centroids, recentered on the same x=1160 midpoint rows 1-2 already
share. A real, bounded increase -- checked against `VIEW_WIDTH` (2320)
before committing to it: the widened row's edges (60px / 2260px) both
clear the canvas with room to spare, the same margin discipline
`COSMOS_EXPANSION_AND_NAVIGATION.md`'s `computeCosmosFit()` already
established.

**4. Galaxy discovery panel -- entirely new.** Clicking a galaxy
title already set `focusedGalaxy` (travels the camera there); it never
opened an info panel. New `GalaxyInfoPanel` component, mounted in
`FocusCosmosShell`'s existing `.focus-cosmos-inspector` glass-panel
slot -- the same slot `UniverseHeroInspector` occupies for a selected
hero, mutually exclusive with it. Shows:

- **Status** -- Explored / Emerging / Unexplored, from the same
  `galaxyExplorationState` fetch.
- **Heroes** -- real count of `UniverseStar`s in that galaxy, via new
  `summarizeGalaxyDiscovery()` in `universeProfile.ts`.
- **Constellations** -- real count from the same `constellations` list
  `FocusCosmosShell` already fetches for its own search.
- **Stories** -- summed `storyCount` across the galaxy's own stars.
- **Lessons** -- honestly `0` for every galaxy today. No `Lesson`
  Canon record carries a `galaxy` field (confirmed via
  `grep -rn "galaxy" packages/numeria-forge/src/numeria_forge/
  lessons/*.py` -- no match). Zero is the true count, not a
  placeholder; a future release that adds that link can replace the
  literal `0` without changing the function's shape.
- **Explore Galaxy** -- a real action: selects the first hero actually
  in that galaxy (sorted by id, deterministic), handing off to the
  same Hero Inspector a direct star click already opens. Hidden
  entirely (not shown disabled) when the galaxy has zero heroes --
  "No heroes have arrived here yet" reads instead.

## What this release deliberately did not touch

- The 10 disciplines that already had real signatures -- verified by
  reading the code directly, not modified.
- `numeria_forge.galaxy.resolver.compute_exploration_state()` and the
  underlying `"active"/"emerging"/"unexplored"` values -- only a new
  display-label map was added on top, in the frontend.
- Row 1 and Row 2 centroid spacing -- unchanged, only Row 3 widened.
- Any Studio-side "explore this galaxy's whole roster" filtered view --
  the PRD's "Explore Galaxy" wording could imply that, but no
  galaxy-scoped Studio filter exists today (Workspace/Project scoping
  from v0.78-v0.93 is a different axis entirely). "Explore Galaxy"
  ships as the honest, real subset: jump to the first hero here.

## Verification

- `tsc -b --force` in `apps/studio/frontend` -- clean, exit code 0.
- Brace-balance check on both edited/new CSS files (`CharacterUniverse.css`,
  `GalaxyInfoPanel.css`) -- equal open/close counts.
- `git status` scoped to exactly 4 modified files
  (`CharacterUniverse.css`, `CharacterUniverse.tsx`,
  `FocusCosmosShell.tsx`, `universeProfile.ts`) plus one new directory
  (`components/GalaxyInfoPanel/`) -- pre-existing uncommitted
  background-job artifacts under `knowledge/artwork-takes/` and
  `knowledge/scene-artwork/` excluded, as in every prior release this
  session.
- Row 3 centroid bounds checked by hand against `VIEW_WIDTH` (2320)
  before applying: 320-260=60 and 2000+260=2260, both within canvas.

## Acceptance criteria

- **Exploration states are visually real, not just textual.** Nebula
  opacity/pulse now differs by state; label text differed before this
  release too.
- **Bottom row has more room.** Column spacing +40px (520->560),
  bounded and verified against the canvas.
- **Geometry has a signature.** Rotating polygon outlines, matching
  the feedback's own description almost verbatim.
- **Galaxies are discoverable, not just decorative.** Click -> real
  Status/Heroes/Constellations/Stories/Lessons/Explore Galaxy panel,
  every number sourced from the same data the map itself renders.
