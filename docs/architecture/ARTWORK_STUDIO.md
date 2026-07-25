# Artwork Studio (v0.54.0)

## What this is

A read-only, Figma/Lightroom-style browser over every `Artwork`
record in the Canon -- the natural next step after the Artwork
Pipeline Foundation (v0.52.0) gave the Canon a real entity type for
character art, and Character Studio's per-character gallery
(v0.52.0) proved the data out one character at a time. This release
gives Artwork its own dedicated Studio surface: a category-grouped
thumbnail rail plus a detail panel with preview, approval/portrait
status, source prompt, generation metadata, and version history.

Explicitly read-only against the live Canon-authoring graph, matching
every other Studio surface's own precedent (Character/Concept/Scene
creators all came well after their read-only display existed --
Artwork authoring from Studio is real, separate future work, not
something this release does halfway).

## No new backend

`GET /api/graph/entities` already supported an optional `?type=`
filter before this release (`app/routers/__init__.py`); the frontend
wrapper (`api.ts`'s `getEntities()`) just hadn't been given the
matching parameter yet. Rather than add a new parameter (or a new
endpoint) for a single consumer, Artwork Studio instead derives
everything it needs from `entities` -- the same full, unfiltered
Canon entity list `StudioContext` already loads once for the whole
app on startup. At this Canon's real size (302 entities, 8 of them
Artwork), filtering client-side is simpler than adding a query
parameter and a second code path for one screen, and it costs nothing
extra: no additional network round-trip, no new backend surface area
to keep in sync with the Canon schema.

Two Canon pointer fields already carried everything the Studio needed
to resolve without a graph traversal:

- `character: {id: ...}` -- Artwork's own embedded Character pointer
  (the same field `HAS_ARTWORK`'s orphan check, `ArtworkValidator`,
  exists to keep honest). Character Studio's gallery walks the formal
  `HAS_ARTWORK` graph edge outward *from* a selected Character;
  Artwork Studio has no single selected Character to walk from (it
  shows every record across the whole Canon at once), so reading the
  embedded pointer directly on each Artwork record is the more direct
  path to the same data, not a shortcut around it.
- `supersedes: {id: ...}` -- also a plain embedded pointer, not a
  separate registered relationship type (only `HAS_ARTWORK` is in
  `knowledge/ontology/relationship-types.yaml`). Version history is a
  direct scan over the resolved Artwork list rather than a graph
  query: walk `supersedes` backward for older revisions, and scan for
  any record whose `supersedes.id` points at the current one forward
  for newer ones.

## Frontend

`apps/studio/frontend/src/studios/ArtworkStudio/`:

- `artworkProfile.ts` -- pure, side-effect-free helpers, following
  the same shape `characterProfile.ts` established: `
  resolveArtworkRecords` (every Artwork entity, resolved with its
  character's display name), `groupArtworkRecords` (the seven gallery
  buckets), `buildVersionChain` (the supersedes chain, oldest first).
- `ArtworkStudio.tsx`/`.css` -- the Studio surface itself: a
  thumbnail rail on the left (grouped, with per-category counts) and
  a detail Card on the right for whichever record is selected.

**The seven gallery buckets**: Portrait, Turnaround, Expression, Pose,
Palette, Costume, Props. Six of these are real values of Artwork's
`category` field; "Portrait" is not a `category` value in the schema
at all -- it's a cross-cutting virtual group over every record with
`portrait_slot: true`, regardless of its real category (a portrait is
most naturally a `pose` shot, but the schema doesn't force that, and
today's real data proves the point: Detective Derivative's live
portrait is a `turnaround` record). A record can appear in both its
Portrait group and its category group at once, because in the Canon
it genuinely is both. Empty groups are omitted rather than rendered
as a permanent empty shelf.

No image exists for any real Artwork record yet (`image_path` is
empty across the board -- this release is the Canon foundation, not
image generation itself, same as v0.52.0's own scope note). The
preview panel and each thumbnail render an honest placeholder instead
of a broken `<img>` or a silently blank box.

## Registering a new Studio section

Wiring an eighth-turned-ninth entry into the nav touched four small,
mechanical spots, in this order:

1. `components/ui/Icon/Icon.tsx` -- a new `"artwork"` icon (frame +
   sun + mountain line, built from the same primitive-shape approach
   every other icon in the set uses).
2. `app/StudioRegistry.ts` -- `"artwork"` added to the `StudioSection`
   union and the `STUDIOS` array (nav renders from this automatically;
   no separate nav-item code to touch).
3. `app/StudioRouter.tsx` -- a `case "artwork":` returning
   `<ArtworkStudio />`.
4. `components/layout/StudioShell/StudioShell.tsx` -- a branch in the
   header's `<h1>` ternary so the toolbar title reads "Artwork Studio"
   rather than falling through to the generic "Canon Explorer"
   default every section not explicitly named in that ternary already
   falls through to (a pre-existing gap for `stories`/`build`/
   `canon`/`dashboard`/`explorer` too -- not something this release
   introduced or was in scope to fix).

## Verification

`tsc -b` clean, exit 0. Every `className` in `ArtworkStudio.tsx`
cross-checked against `ArtworkStudio.css` in both directions.

Grouping and version-chain logic verified against the real repo
directly (not just trusted from the TypeScript): a standalone Python
script parsed every real `knowledge/artwork/*/entity.yaml`, replicated
`groupArtworkRecords`'s exact rules, and confirmed all 7 groups
populate correctly against the 8 real records (Portrait: 3, Turnaround:
1, Expression: 3, Pose: 1, Palette: 1, Costume: 1, Props: 1 -- matching
the proof-of-concept content table in `ARTWORK_PIPELINE.md` exactly),
that `NUM-ARTWORK-000008`'s version chain correctly resolves back to
`NUM-ARTWORK-000002` (the draft it supersedes) with nothing superseding
it forward, and that character-name resolution correctly reads
"Detective Derivative" off the embedded pointer.

As with v0.53.x, no live browser render was available in this
environment -- every layout decision here was verified by static
review (selector/classname correspondence, brace balance, real-data
replication of the grouping/chain logic) rather than a screenshot.

## What's deferred

- **Authoring/editing Artwork from Studio.** This release is
  read-only, matching the "scoped core first" precedent every other
  Studio surface has followed.
- **Interactive approve/reject.** Approval status is a read-only
  display of the Canon's real `approval_status` field, not a UI
  action that writes back to disk -- a real scope decision, not an
  oversight (an interactive workflow would need a new backend
  mutation endpoint this release deliberately doesn't add).
- **Actual image generation / real preview thumbnails.** Unchanged
  from v0.52.0's own deferred list -- `image_path` exists on the
  schema and is exercised by nothing real yet.
