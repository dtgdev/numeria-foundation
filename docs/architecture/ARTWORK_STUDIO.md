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

## v5.6.0 -- "The Art Department"

### The problem

A producer's own critique of this Studio, verbatim: "it feels like a
database browser instead of an art production studio." Specific,
verified complaints, each checked directly against the pre-release
code before any of this was scoped:

1. Browse's detail view, for a record already on screen, told the
   producer "No image generated yet... Use the Generate tab above" --
   sending them away from the exact record they came to work on
   (`ArtworkStudio.tsx`, pre-release lines 265-269).
2. Generate and Browse were two disconnected experiences behind a
   mode toggle (`v1.6.1`) -- a producer looking at a record in Browse
   had no way to act on it without first re-finding it in Generate's
   own Target picker.
3. "What's Next?" (`resolveArtworkStudioWorkflow`, `artworkWorkflow.ts`)
   surfaced exactly one recommendation at a time ("Publish artwork --
   Detective Derivative -- Pose (Mid-Stride)" / "13 of 27 Artwork
   records have no published take" -- both strings confirmed present
   verbatim in the pre-release code), with no view of everything else
   still needing work.
4. Status was buried inside each record's detail card (`approval_status`
   text + a `Badge`) -- invisible from the thumbnail grid.
5. The wording ("Source Prompt", "Notes", "Version History") read as
   database field labels, not creative-studio language.
6. There was no visible production-stage model at all -- a record was
   either "draft" or "approved" with no sense of where it sat between
   concept and a finished, live illustration.

### What shipped

**One workspace, three columns**, replacing the Generate/Browse mode
toggle entirely: **Artwork Queue** (left, every record grouped exactly
as Browse's gallery always grouped them, now with a status icon per
row) | **Preview** (center, the artwork itself as large as the layout
allows, with a 6-step stage ladder underneath) | **Production**
(right, the same `ArtworkGenerationPanel` this Studio has generated
real takes through since v1.6.4, now anchored to whichever record is
selected on the left). Selecting a Queue item calls `selectEntity`
(the same StudioContext mechanism Book Studio's Scene deep-links have
used since v1.9.2) so Production immediately targets that record --
clicking a card is now the *only* action needed to go from "look at
this" to "work on this." Browse's old detail view is gone along with
its "use the Generate tab" copy; there is no other tab.

**A real, data-derived lifecycle stage per record**
(`resolveArtworkStage`, `artworkProfile.ts`): `missing (○) ->
generated (🟡) -> needs-revision (🔴) -> published (🟢) -> live
(🔵)`, computed entirely from existing `ArtworkTake` fields already in
the Canon (`approval_status`, `published`, `quality.status`) plus
`Artwork.portrait_slot` -- no new schema, no new backend endpoint, no
fabricated field. This exact vocabulary and icon set is used
everywhere a record appears: the Queue rows, the Preview header
badge, and the Production Queue below.

Cross-checked directly against the real Canon (not just trusted from
the TypeScript): a standalone Python script re-implemented the same
stage rule against every real `knowledge/artwork/*/entity.yaml` and
`knowledge/artwork-takes/*/entity.yaml` file. Detective Derivative's 5
records resolve to `{live: 1, published: 2, missing: 2}`; across all
27 Artwork records in the Canon the breakdown is `{missing: 13, live:
10, published: 4}` -- 13 records with no published take, exactly
matching the "13 of 27" figure the old single-recommendation resolver
quoted, confirming the new per-record stage logic agrees with the
resolver it replaces. Vector's one Artwork record (a turnaround)
correctly resolves to `live` (its latest take is both `published` and
the character's `portrait_slot`).

**A real multi-item Production Queue**
(`resolveArtworkProductionQueue`, `artworkProfile.ts`) replacing the
single-recommendation `WhatsNextCard`/`resolveArtworkStudioWorkflow`
that used to sit above the gallery. Every record still needing work
(everything except `published`/`live`) is ranked
`needs-revision -> missing -> generated`, id-ascending within each
bucket, and rendered as a numbered list -- each entry names a real
computed next action (`Generate`/`Regenerate`/`Review`/`Publish`)
against a real record, clicking it selects that record the same way a
Queue card does. Against the real Detective Derivative Canon today,
the queue is uniformly 2 "Generate" entries (both currently-`missing`
records) since no record is presently in `needs-revision` or
unpublished-`generated` state -- a real, if currently simple, queue
rather than a fabricated one; it will surface richer entries the
moment a take is generated-but-unpublished or rejected.

**A 6-step visual stage ladder** (`ARTWORK_LADDER_STEPS` +
`resolveArtworkLadderStep`, `artworkProfile.ts`) rendered under the
Preview image: Concept -> Generated -> Reviewed -> Approved ->
Published -> Live. This is the one piece of the critique's 6-stage
wishlist not identical to the 5-stage status badge above -- "Reviewed"
and "Approved" are sub-steps of the badge's single `generated` stage,
distinguished here by whether the latest take's `quality` block has
run and whether its `approval_status` is `approved`, so the ladder can
show finer-grained progress than the compact badge does without
inventing a `reviewed`/`approved` Canon field that doesn't exist.

**Wording pass**, applied only in the Production column since that's
where these labels lived: "Source Prompt" -> "Creative Direction",
"Notes" -> "Art Director Notes", "Version History" -> "Creative
History". No underlying data changed, only the label.

**Upload wired into Production** -- `uploadArtworkTake` (the real
`POST /api/artwork-authoring/artwork/{id}/takes/upload` endpoint
v1.28.0 "Artwork Take Studio" already built) is now reachable directly
from the Production column via a hidden file input, refreshing the
Studio and the selected Character's neighbor data on success. Manual
Edit (the old opt-in `ArtworkAuthoringPanel`) is preserved, collapsed
by default, for direct field editing when needed.

**`ArtworkGenerationPanel` extended, not rewritten** -- its existing
cross-Studio-selection `useEffect` (previously only consumed
`SceneArtwork` selections from Book Studio) now also recognizes a
plain `Artwork` selection: reading `character` and `category` off the
selected entity, setting `mode="character"`, and clearing the
selection once consumed. The panel's own 2000+ lines of Target/Brief/
Provider/Result Card/Take Gallery/Publish machinery are otherwise
untouched -- this was a deliberate low-risk integration point rather
than a rewrite of already-mature, already-shipped production code.

### Declined, with reasons

- **A literal `reviewed`/`approved` Canon field.** The critique's
  6-stage wishlist (Concept/Generated/Reviewed/Approved/Published/
  Live) doesn't map 1:1 onto the real schema -- `ArtworkTake` has
  `quality.status` and `approval_status`, not a dedicated
  "reviewed"/"approved" boolean pair a producer explicitly sets.
  Rather than add new write paths this release didn't otherwise need,
  the ladder derives those two intermediate steps from the fields
  that already exist. If a future release wants an explicit
  human-driven Review/Approve action distinct from
  Generate-then-Publish, that's new backend surface, not a frontend
  relabeling -- correctly out of scope here.
- **"Live in Books" as a literal cross-reference to Book/Scene
  usage.** For portrait-slot records, `live` genuinely does mean "this
  is the Character's current live portrait," which does flow into
  every Book that uses that Character. For non-portrait categories
  (turnaround/pose/costume/prop), there's no real per-Book "in use"
  relationship in the Canon to report, so those stay `published`
  rather than being force-labeled `live` -- reporting less than the
  wishlist implies is more honest than inventing a relationship that
  isn't real.
- **A live browser render.** As with every prior Artwork Studio
  release, no browser was available in this environment. Verification
  below is static (tsc, className cross-reference, real-Canon-data
  replication of every new resolver), same standard as v0.54.0 and
  v1.6.1-v1.6.8 before it.

### Files changed

- `apps/studio/frontend/src/studios/ArtworkStudio/artworkProfile.ts`
  -- new `ArtworkStage`/`ArtworkStageInfo` types, `resolveArtworkStage`,
  `ArtworkQueueItem`/`resolveArtworkProductionQueue`,
  `ARTWORK_LADDER_STEPS`/`resolveArtworkLadderStep`,
  `resolveArtworkPreviewSource`. Existing `resolveArtworkRecords`/
  `groupArtworkRecords`/`buildVersionChain` untouched.
- `apps/studio/frontend/src/studios/ArtworkStudio/ArtworkStudio.tsx`
  -- full rewrite: the Generate/Browse mode toggle and both view
  components are gone, replaced by the single 3-column workspace
  described above.
- `apps/studio/frontend/src/studios/ArtworkStudio/ArtworkStudio.css`
  -- new classes for the workspace shell, Production Queue, Queue
  column items, Preview frame/ladder, and Production column. Every
  pre-existing `.artwork-studio-*` detail/field/version-chain class
  is reused unchanged inside the new Production column.
- `apps/studio/frontend/src/components/authoring/ArtworkGenerationPanel/ArtworkGenerationPanel.tsx`
  -- new local `pointerId` helper + a second cross-Studio-selection
  `useEffect` handling plain `Artwork` entity selection (additive,
  alongside the existing `SceneArtwork` effect).

### Verification performed

- `npx tsc -b --force` -- clean, exit 0, across all four changed
  files plus their dependents.
- className cross-reference: every class referenced in
  `ArtworkStudio.tsx` confirmed present in `ArtworkStudio.css` (script-
  checked; two apparent misses were false positives from compound
  selectors and a `mediaUrl("artwork-take", ...)` string literal, not
  actual missing classes).
- Real-Canon data verification (Python, reading the actual
  `knowledge/artwork/` and `knowledge/artwork-takes/` YAML files, not
  mocked fixtures): confirmed the new stage resolver's aggregate
  "no published take" count (13) matches the old resolver's "13 of 27"
  figure exactly; spot-checked Detective Derivative (5 records,
  mixed missing/published/live) and Vector (1 record, live) by hand
  against the resolver's rules.

### What's deferred

- **Live browser/visual QA** of the new 3-column layout at real
  viewport sizes -- no browser available in this environment, same
  limitation as every prior Artwork Studio release.
- **Explicit human Review/Approve actions** distinct from the
  existing Generate -> approve-in-Result-Card -> Publish flow --
  correctly out of scope, see "Declined" above.
- **Per-Book "in use" cross-references** for non-portrait artwork
  categories -- no real relationship exists in the Canon to surface
  yet; see "Declined" above.
