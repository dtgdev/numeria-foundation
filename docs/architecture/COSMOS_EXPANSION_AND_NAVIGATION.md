# Cosmos Expansion and Navigation (v3.3.0)

## Objective

"Rebalance the Living Cosmos for the larger universe." (Task 4 PRD,
verbatim.) The Cosmos's camera framing and search topology were both
built and tuned for the galaxy count that existed when they shipped.
This release makes Reset Camera's frame a real computation instead of
a hardcoded coincidence, and extends in-Cosmos search to recognize the
Constellation entities Task 3 introduced.

## Camera: Reset Camera now computes a real fit

Before this release, the Cosmos's unfocused default camera was the
identity view: `VIEW_CENTER` (a fixed point) at `DEFAULT_ZOOM` (a flat
`1`). That was correct for exactly the galaxy layout that existed when
it was written, but it was a coincidence, not a computed fit -- nothing
would have re-centered or re-zoomed it if a future galaxy landed
further out on the grid.

`computeCosmosFit()` (`CharacterUniverse.tsx`) replaces that fallback
with a real bounding-box fit over the galaxies actually being
rendered -- `activeGalaxies(stars)`'s own output, not the full static
list of every possible galaxy key, so Reset Camera's frame never
reserves space for a galaxy that isn't drawn (e.g. `uncharted`, which
only renders once a star is actually assigned there).

The fit follows the same shape the pre-existing `traceBounds` "Reveal
Constellation" logic already established: compute a bounding box,
pad it, fit it into the viewBox, clamp the resulting zoom. Applied
here to "the whole sky" instead of one traced hero subgraph:

- **Horizontal margin** -- `GALAXY_NEBULA_MAX_RADIUS` (260, the
  largest a nebula cloud ever renders) plus `COSMOS_FIT_MARGIN` (90,
  fixed breathing room) on both left and right edges.
- **Top margin** -- `GALAXY_LABEL_CLEARANCE_TOP` (260, the tallest a
  galaxy's own label stack ever gets above its centroid -- the
  largest selected-state tier offset plus room for
  subtitle/exploration-detail/constellation-count lines) plus
  `COSMOS_FIT_MARGIN`, so a top-row galaxy's title is never clipped.
- **Bottom margin** -- nebula radius plus the same fixed margin.
- **Zoom clamp** -- `MIN_COSMOS_FIT_ZOOM` (0.55) to
  `MAX_COSMOS_FIT_ZOOM` (1.0), so a small active-galaxy set never
  zooms in past the classic single-screen view, and a much larger
  future galaxy count never zooms out past a readability floor.

`cosmosFit = useMemo(() => computeCosmosFit(galaxies), [galaxies])`
recomputes only when the active galaxy set itself changes. It feeds
both the default focus point (`basePoint`'s final fallback, replacing
`VIEW_CENTER`) and the default zoom (`baseZoom`'s final fallback,
replacing `DEFAULT_ZOOM`) -- but only in Cosmos mode; the docked
Studio-View camera is untouched.

**Acceptance criteria, addressed directly:**

- *Frame every galaxy* -- the bounding box is computed over every
  galaxy in `activeGalaxies(stars)`, not a fixed subset.
- *Maintain consistent margins* -- `COSMOS_FIT_MARGIN` is a single
  fixed constant applied identically on every edge, every time.
- *Avoid clipping labels* -- `GALAXY_LABEL_CLEARANCE_TOP` is sized to
  the tallest actual label stack the renderer produces.
- *Preserve readability* -- the zoom clamp keeps the frame within a
  sane range regardless of how sparse or dense the active galaxy set
  is.
- *Camera framing adapts automatically* -- the fit is a pure function
  of the live galaxy list, recomputed via `useMemo`; no per-release
  hand-tuning of `VIEW_WIDTH`/`VIEW_HEIGHT` is required as the roster
  grows.

## Search: the Constellation stop

The PRD's topology example -- "Universe -> Calculus Galaxy -> Great
Calculus Constellation -> Detective Derivative" -- describes the
navigation *shape* search should support, not a literal single query
(searching "Topology" doesn't itself match "Calculus"). This release
reads it as: extend the existing Galaxy-name search match with a new,
more specific Constellation-name match, one level below it.

Search already recognized two stops:

- **Galaxy** (v3.0.0) -- `galaxyMatch` in `FocusCosmosShell.tsx`,
  matching a query against each galaxy's short title.
- **Hero** (pre-existing) -- character-name substring match, driving
  `highlightedIds`.

This release adds the middle stop:

- **Constellation** (new) -- `constellationMatch`, matching a query
  against a Constellation's own `display_name`/`name` (fetched via
  `listConstellations()` on mount, the same progressive-enhancement
  contract other Cosmos data fetches already use -- a failed fetch
  just means the Constellation stop never matches, not a hard
  dependency for the Cosmos to render). A match travels the camera to
  that Constellation's own `camera_anchor` (Task 3's data-ready field,
  now actually consumed) at a new intermediate zoom tier,
  `CONSTELLATION_FOCUS_ZOOM = 1.45` -- visibly closer than a bare
  galaxy match (`1.35`) but not as tight as a single-hero focus
  (`1.55`). It also implies the parent galaxy (`constellationMatch.galaxy`),
  so `focusedGalaxy` and the new `focusedConstellationAnchor` are set
  together. `constellationMatch` takes precedence over a plain
  `galaxyMatch` when both match, since it's the more specific
  destination.

Reset Camera clears `focusedConstellationAnchor` alongside
`focusedGalaxy`, exactly the same way, so it always returns to the
real full-cosmos frame from `computeCosmosFit()` rather than a stale
Constellation anchor.

The Hero stop itself is unchanged -- it was already live before this
release and needed no new wiring.

### Plumbing

`camera_anchor_x`/`camera_anchor_y` were threaded end-to-end so the
Studio's search box can travel there without a second round-trip:

- `numeria_forge.constellation.resolver.ConstellationSummary` -- two
  new fields, populated via the same `_camera_anchor()` helper
  `resolve_constellation()` already used for the single-record detail
  lookup.
- `ConstellationSummaryModel` (backend Pydantic) and
  `ConstellationService.list_constellations()` -- pass the two fields
  through to the `/api/constellations` response.
- `ConstellationSummary` (frontend TS interface, `api/constellations.ts`)
  -- extended to match.
- `FocusCosmosShell.tsx` -- consumes them directly in
  `constellationMatch`.

Verified against real data: `list_constellation_summaries()` against
the actual Calculus Galaxy roster returns the three Task 3
proof-of-concept records with their correct anchors --
`great-calculus` at `(380, 280)`, `optimization` at `(420, 260)`,
`differential-equations` at `(340, 300)`.

## Labels: verified as already-satisfied, no code changes

Each galaxy already renders: a permanent title (unconditional, not
hover-gated), an atmospheric identity (per-galaxy accent color +
nebula), an exploration status (Task 2's Active/Emerging/Unexplored
states), and a hover interaction (`isHoveredGalaxy`). This section of
the PRD reads as a regression checklist against work already shipped,
not a request for new behavior -- confirmed by reading the label
rendering block directly rather than assuming, and left untouched.

## Nebulae: verified as already-satisfied, no code changes

`hashSeed(galaxy)` (an FNV-1a-style hash of each galaxy's own key
string) feeds `buildNebulaBlobPath()`/`buildNebulaWispPath()`,
producing a distinct, fully deterministic point-jitter pattern per
galaxy -- not `Math.random()`, so it's also stable across renders.
Confirmed by reading the implementation directly: all 13 galaxy keys
produce structurally distinct nebula shapes. No duplicated shapes, no
code changes needed.

## What this release deliberately did not touch

- The docked Studio-View camera (`isCosmos` gates every new branch;
  the non-Cosmos camera fallback stays `VIEW_CENTER`/`DEFAULT_ZOOM`).
- Hero-level search (`highlightedIds`), already live and unchanged.
- The pre-existing per-hero relationship-web "constellation" (Reveal
  Constellation / `traceBounds`), untouched -- a different concept
  from the Task 3 `Constellation` Canon entity this release's search
  extension targets. See `CONSTELLATION_FRAMEWORK.md` for the full
  three-way disambiguation.
- Galaxy label rendering and nebula generation -- verified correct,
  not modified.

## Acceptance criteria

- **Expanded universe remains readable.** `computeCosmosFit()`'s
  margins and zoom clamp hold regardless of active galaxy count.
- **Camera framing adapts automatically.** The fit is a pure function
  of the live galaxy list, recomputed via `useMemo`; no hand-tuning
  required as the roster grows.
- **Performance remains smooth.** The fit computation is O(galaxy
  count) arithmetic, memoized on the galaxy list reference; no new
  per-frame work.
- **Existing interactions continue working.** Verified via `tsc -b
  --force` (clean) and direct reading of the Galaxy-match, Hero-match,
  Reveal Constellation, and label/hover code paths -- none were
  restructured, only the final camera fallback and the search
  precedence chain were extended.
