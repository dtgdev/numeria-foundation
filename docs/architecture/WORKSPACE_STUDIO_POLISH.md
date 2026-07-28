# Workspace Studio Polish (v0.93.0)

## What this is

A user review of Project Studio's `ProjectOverview` screen (9.4/10,
with five concrete "eventually I'd" suggestions) asked for the same
kind of read-only-to-navigable evolution Production Studio went
through in v0.90-91.0: turn a page of statistics into a page you can
click through. This release implements all five suggestions, scoped
to the Project-level view the review was actually about:

1. Canon Summary chips are clickable -- each opens the entity type's
   own Studio, filtered to exactly this Project.
2. Referenced Canon gets a dependency-flow visual instead of a bare
   count.
3. Books render as production-status cards, not name-and-Open rows.
4. Stories (Scenes) render as cards with Artwork/Voice/Animation
   readiness.
5. Last Build gains a real health-indicator read: time-ago, entity
   count, and an "Open Report" link.

No planner changes, no new backend data model beyond what the
existing `resolve_book()`/graph-traversal machinery already knows --
this release surfaces information that was either already computed
(`entity_counts_by_type`) or one graph walk away
(`resolve_book()`, `HAS_REEL`, `HAS_ANIMATION_DIRECTION`), not new
domain logic.

## 1. Clickable Canon Summary / Referenced Canon chips

`ProjectDetail` gains `entity_ids_by_type: dict[str, list[str]]` (the
same grouping `entity_counts_by_type` already computes, minus the
step that used to throw the ids away) and `referenced_ids_by_type`
(same idea, scoped to `for_project().referenced` instead of the
broader visible set). Clicking a chip in `ProjectOverview.tsx` calls
`handleChipClick(entityType, ids)`, which:

- Sets `StudioContext`'s new `projectFilter` state -- `{ projectId,
  projectName, entityType, entityIds: Set<string> }`.
- Sets `selectedType` to the clicked type (so Canon Studio, which
  already has a type filter, lands on the right one).
- Navigates via `sectionForEntityType()` -- Artwork/Book/Reel/
  AnimationDirection go to their own specialized Studio; everything
  else goes to Canon Studio, which already renders `filteredEntities`
  and needed zero changes to inherit the new filter.

`StudioContext.tsx` adds `scopedEntities` -- `entities` narrowed to
`projectFilter.entityIds` when a filter is active, unchanged
otherwise -- and threads the same check into the existing
`filteredEntities` memo. Four content Studios (`ArtworkStudio`,
`BookStudio`, `StoryReel`, `AnimationStudio`) were the ones reading
raw `entities` directly rather than a further-derived list; each now
reads `scopedEntities` instead -- a one-line destructure change per
file, since the rest of each component was already written against
whatever `entities` happened to contain.

**Deliberately not touched**: `CharacterStudio`/`StoryStudio`/
`WorldStudio` derive their own `characters`/`worlds`/`regions` lists
centrally in `StudioContext` rather than reading `entities` directly;
teaching those three lists to also respect `projectFilter` would work
identically but wasn't needed for this review's own worked example
(Artwork) and was left out to keep this release's `StudioContext`
diff small. A Character/Scene/World chip still navigates and still
filters -- just via Canon Studio's `filteredEntities`, not their own
specialized gallery view. `WorkspaceOverview.tsx`'s own "Canon Entity
Counts" badges (the Workspace-level, not Project-level, equivalent)
are also left as plain badges -- the review was specifically about
`ProjectOverview`.

A `StudioApplication.tsx`-level banner (next to "Refresh Canon", so
it survives navigating away from Workspace Studio) shows which filter
is active with a one-click "Clear filter".

## 2. Referenced Canon as a dependency flow

`ProjectOverview.tsx`'s `ReferencedFlow` component replaces the old
flat `ReferencedList` with `Project -> references -> (one clickable
chip per entity type)`, grouped from `referenced_ids_by_type`. Each
chip uses the exact same `handleChipClick` path as the Canon Summary
chips -- clicking "Character (3)" here opens Character-filtered Canon
Studio, scoped to just the Project's *referenced* Characters, not
every visible one. (Detective Derivative's own Project currently has
zero declared references -- `for_project()` returns an empty set --
so the empty-state message is what actually renders against real
data today; the flow visual itself was verified against a
synthetically non-empty `referenced_ids_by_type` dict during
development.)

## 3-4. Books and Stories as production-status cards

Backend: `BookCard`/`StoryCard` Pydantic models replace `ProjectRef`
on `ProjectDetail.books`/`.stories`. `workspace_studio_service.py`'s
new `_book_cards()`/`_story_cards()` call `resolve_book()` once per
visible Book (cached and shared between both, since a Scene's card
needs the same resolution its owning Book's card already ran) and
read real fields off `ResolvedPage`:

- `scene_count` = `len(resolved.pages)`.
- `artwork_ready_count`/`narration_ready_count` = pages whose
  `artwork_take`/`narration` resolved (meaning: an approved+published
  ArtworkTake / an approved Narration -- `resolve_book()`'s own
  validation already enforces that; a `None` here means it didn't
  pass that bar).
- `animation_ready` = the Book's Reel (`HAS_REEL`) has at least one
  `AnimationDirection` (`HAS_ANIMATION_DIRECTION`) -- read directly,
  not through `resolve_animation()`, since only existence is needed.

A Book with no `page_ids` yet (three of Detective Derivative's four
real Books are still outline-only, per the "Stories" content epic)
can't be `resolve_book()`'d -- `BookCard.resolvable=False` for those,
rendered as "Not composed yet" rather than hidden or crashing.

`StoryCard` (one per Scene) walks `COMPOSES_SCENE` (incoming) to find
the owning `BookPage`, then `HAS_BOOK_PAGE` (incoming) to find the
owning Book, then looks up that Book's already-cached `ResolvedBook`
for the matching page. `animation_ready` is **inherited from the
owning Book** -- Animation Direction is authored once per Reel/Book,
not per Scene, so every Scene card in the same Book legitimately
shows the same flag. This is a real architectural fact about how
Animation Studio works (v0.84.0), not an approximation -- documented
in both the backend model's docstring and the frontend card's.

Verified against real Detective Derivative data: Book 1 (the only
composed one) resolves to 6 scenes, 6/6 artwork-ready, 6/6
narration-ready, animation-ready (it has an authored
`AnimationDirection`); Books 2-4 correctly report
`resolvable=False`; 6 of the Project's 18 total Scenes (the ones
belonging to Book 1) report real per-scene readiness, the other 12
report `book_id=None`/all-false, honestly reflecting that they're not
yet composed into any Book.

## 5. Last Build as a health indicator

No new backend field: `compiler_service.get_report()`'s payload
already includes `provenance.compiled_at` (present since v0.19.0's
PassManager work) and `entity_counts` (a per-type dict) -- neither
was previously read by `LastBuildCard.tsx`. This release adds:

- A hand-rolled `formatTimeAgo()` (no date library in this codebase)
  reading `provenance.compiled_at`.
- Total entity count, summed from `entity_counts`.
- An "Open Report" button calling `setActiveSection("build")` --
  Compiler Studio already has the full diagnostics breakdown; this
  is navigation, not a new report view.

`LastBuildCard` now calls `useStudio()` directly for
`setActiveSection` rather than needing the callback threaded through
`WorkspaceStudio`/`StudioRouter` as a prop -- it's a React context
hook, callable from anywhere in the tree.

## What stays out

- **Per-Workspace/per-Project build history** -- `last_build` is
  still "the Foundation's one compile this backend session," per
  `_last_build()`'s own pre-existing docstring. A real history would
  need the v0.32.0 Build Explorer's `history.jsonl` scoped and
  surfaced per-Workspace, which this release doesn't do.
- **The four-section Workspace Studio IA** (Overview/Canon/Content/
  Operations) and the **"Visualize Project" dependency-graph button**
  from the same review -- both were explicitly the "longer-term
  evolution" / "architectural recommendation" sections of the
  feedback, not the five near-term suggestions this release scopes
  to.
- **Production Assets / Publishing Studio / AI Producer / Project
  Graph** roadmap (v0.94-96 in the review) -- out of scope by design;
  this release is Workspace Studio polish only.

## Verification

- **`npx tsc -b --force`**: zero errors across
  `apps/studio/frontend` after all nine changed/new `.tsx`/`.ts`
  files.
- **`ast.parse`**: `workspace_studio.py` (models) and
  `workspace_studio_service.py` parse cleanly.
- **Real runtime execution against Detective Derivative** (via a
  standalone script importing `numeria_forge` directly -- the same
  "no typer/fastapi/pydantic dependency" verification path v0.92.0
  established, since the backend's own Pydantic models can't be
  imported in this sandbox): replicated `_book_cards()`/
  `_story_cards()`/`_ids_by_type()`'s exact logic against the real
  Canon and confirmed every number quoted above (24 Artworks, 6/6
  Book-1 scenes ready, 3 unresolvable Books, 0 referenced entities)
  matches what the real graph actually contains.
- **`git status --porcelain`**: only the 13 intended files touched,
  plus the four pre-existing untracked leftovers from earlier
  content-authoring sessions (unrelated to this release).
- `npx vite build` could not run in this sandbox (missing native
  `@rolldown/binding-linux-arm64-gnu`, an environment gap unrelated
  to these changes -- the same category of limitation as this
  sandbox's missing `pydantic`/`fastapi`); `tsc -b` is the strongest
  available static check and passed clean.
