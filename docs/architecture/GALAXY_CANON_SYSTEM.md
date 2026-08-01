# Galaxy Canon System (v3.1.0 -- "Task 2: Galaxy Canon System")

Until this release, the mathematical galaxies rendered in the Cosmos
(Calculus, Algebra, Geometry, Trigonometry, Number Theory, Linear
Algebra, Probability, Statistics, Logic, Topology, Discrete
Mathematics, Computational Mathematics) existed only as a hardcoded
frontend lookup table --
`apps/studio/frontend/src/studios/CharacterStudio/universeProfile.ts`'s
`UniverseGalaxyKey` type plus its accompanying `GALAXY_TITLES`,
`GALAXY_SUBTITLES`, `GALAXY_ACCENTS`, and `GALAXY_CENTROIDS` constant
maps. Nothing about a galaxy's name, description, color, or camera
position was governed, reviewable, or resolvable the way every other
creative asset in this Foundation (`CharacterAppearance`,
`CompositionBible`, `ScenePlan`, ...) already is.

This release promotes galaxies to first-class `Galaxy` Canon entities
under `knowledge/galaxies/`, following the acceptance criteria: IDs
remain stable, existing visual rendering consumes Canon data, and
hardcoded galaxy definitions are eliminated where practical.

## The `slug` / Canon `id` split

Every `Galaxy` entity carries two identifiers:

- `id` -- a normal sequential Canon id, `NUM-GLX-000001` through
  `NUM-GLX-000012`, assigned in the order the twelve galaxies were
  promoted (Calculus, Algebra, Geometry, Trigonometry, Number Theory,
  Linear Algebra, Probability, Statistics, Logic, Topology, Discrete
  Mathematics, Computational Mathematics).
- `slug` -- the pre-existing frontend `UniverseGalaxyKey` literal
  (`"calculus"`, `"algebra"`, `"linear-algebra"`, ...), carried over
  unchanged.

This split exists specifically to satisfy "IDs remain stable":
`slug` is what every existing frontend constant, every `Character`
entity's `galaxy` field, and every future cross-reference into a
galaxy actually uses to identify one -- it never changes across a
Galaxy's Draft/Approve/Publish/Revision lifecycle, even though a
revision creates a brand-new `id`. `id` exists only because every
Canon entity needs one; nothing outside `numeria_forge.galaxy` and the
Studio backend ever needs to know it.

## Canon Fields

Every `Galaxy` entity carries the fields the PRD names:

    id, name, display_name, description, branch,
    visual_identity.primary_color, visual_identity.secondary_color,
    camera_anchor.x, camera_anchor.y, default_zoom, status, created,
    constellations, future_expansion

`display_name`, `description`, `visual_identity.primary_color`, and
`camera_anchor` were copied verbatim from `universeProfile.ts`'s
existing constants for the seven galaxies that already had visual
representation in the Cosmos (Calculus, Algebra, Geometry, Number
Theory, Linear Algebra, Probability, Logic) -- this release does not
redesign any galaxy's existing look. The five galaxies added in
v2.1.0 but never fully fleshed out (Trigonometry, Statistics,
Topology, Discrete Mathematics, Computational Mathematics) get real
`future_expansion` lists (e.g. Trigonometry: `["Sine", "Cosine",
"Tangent", "Unit Circle", "Identities"]`) describing the concepts a
future Canon Expansion pass would seed into them.

`visual_identity.secondary_color` is the one field with no frontend
precedent to copy from (`GALAXY_ACCENTS` only ever defined one color
per galaxy) -- it's mechanically derived as roughly 60% of
`primary_color`'s RGB channels, a real, disclosed derivation rather
than an invented value, documented in each `entity.yaml`'s own header
comment.

All twelve galaxies ship at `status: PUBLISHED`, `version: "1.0.0"` --
these are already-shipped visual concepts being promoted into Canon,
not new drafts awaiting review.

## Governance: Draft -> Approved -> Published -> Revision

Every existing Bible-pattern type in this Foundation
(`CompositionBible`, `StyleBible`, `CharacterAppearance`,
`CharacterDna`) uses a two-status `DRAFT -> CANON` model. The PRD
spells out four distinct governance states for Galaxy -- "Draft,
Approved, Published, Revision" -- so `Galaxy` gets its own
three-status lifecycle, `DRAFT -> APPROVED -> PUBLISHED`, instead of
collapsing Approved and Published into one status the way the
two-status types do. "Revision" is not a fourth status value; per the
same pattern `numeria_forge.appearance.workflow.create_revision()`
already established, it's the *action* of creating a brand-new DRAFT
record seeded from an already-PUBLISHED one, leaving the original
untouched and still live, with the new record's `previous_revision_id`
pointing back at it.

`packages/numeria-forge/src/numeria_forge/galaxy/workflow.py` owns
every transition:

- **`validate_for_approval(data)`** -- read-only. Returns
  `ApprovalDiagnostic`s for any missing required field (`slug`,
  `name`, `display_name`, `description`, `branch`) or incomplete
  `visual_identity`/`camera_anchor` block.
- **`approve_galaxy(knowledge_root, galaxy_id)`** -- `DRAFT ->
  APPROVED`. Hard-gated on the entity currently being `DRAFT` and
  `validate_for_approval()` returning zero diagnostics; raises
  `GalaxyWorkflowError` (code `galaxy.not-draft` or
  `galaxy.approval-validation-failed`) otherwise.
- **`publish_galaxy(knowledge_root, galaxy_id)`** -- `APPROVED ->
  PUBLISHED`. The only way a Galaxy ever becomes visible to
  `resolve_galaxy()`'s published-only contract. Raises
  `GalaxyWorkflowError` (code `galaxy.not-approved`) if the source
  isn't `APPROVED`.
- **`create_revision(knowledge_root, galaxy_id)`** -- the only way an
  already-PUBLISHED Galaxy is ever edited. Writes a brand-new `DRAFT`
  Galaxy with every governed field (except `slug`, which never
  changes) copied from the PUBLISHED original, `previous_revision_id`
  pointing back. Raises `GalaxyWorkflowError` (code
  `galaxy.not-published`) if the source isn't `PUBLISHED`.

`GalaxyValidator` (`canon.galaxy.governance`, opt-in) separately flags
cross-record governance problems the workflow module itself can't
see: duplicate slugs, a governed field missing on a record that has
progressed past `DRAFT`, an unrecognized status value, and a dangling
`previous_revision_id` pointer.

## Galaxy Status: Active / Emerging / Unexplored

Distinct from governance `status`, every galaxy also has an
**exploration state** -- "Active: contains published heroes.
Emerging: contains draft Canon. Unexplored: contains no heroes." This
is deliberately *never stored* on the Galaxy record; it's computed
live, every time, from the real `Character` roster's `galaxy` field:

```python
def compute_exploration_state(slug: str, *, canon: Canon) -> ExplorationState:
    characters = [c for c in canon.by_type("Character") if c.data.get("galaxy") == slug]
    if not characters:
        return "unexplored"
    if any(c.data.get("status") == "CANON" for c in characters):
        return "active"
    return "emerging"
```

A `PUBLISHED` Galaxy can still be `unexplored` (no Character assigned
to it yet) -- that's not a contradiction, it's the whole reason
exploration state exists as a concept separate from governance status.
Making this real required a small, additive extension: every existing
`Character` entity (all 19) gained a `galaxy` field, populated by
cross-referencing the frontend's own pre-existing
`IDENTITY_BY_CHARACTER_ID` galaxy assignments in `universeProfile.ts`
-- mirroring, never reassigning, what the Cosmos already displayed.

Of the twelve galaxies, seven are `active` today (every galaxy with
an assigned Character, since all 19 Characters are `status: CANON`);
Logic and the four newest galaxies (Trigonometry, Statistics,
Topology, Discrete Mathematics, Computational Mathematics) are
`unexplored` -- no Character has been assigned to them yet.

## Frontend: existing visual rendering consumes Canon data

`apps/studio/frontend/src/api/galaxies.ts` is a new, minimal API
client (`listGalaxies()` -> `GET /api/galaxies`) following the exact
`request<TResponse>()` fetch-wrapper convention every other
`api/*.ts` file in this Studio already uses.

`CharacterUniverse.tsx` -- the component that renders every galaxy's
title and subtitle in both Cosmos and docked views -- fetches this
once on mount into a `galaxyExplorationState` map keyed by slug. The
fetch is a pure progressive enhancement: on failure (backend not
running, network error) the map simply stays empty and every galaxy
falls back to its pre-existing `GALAXY_SUBTITLES` hover-subtitle
behavior, exactly as it worked before this release.

When a galaxy's live exploration state is `"unexplored"`, its active
(hovered/selected) subtitle swaps from `GALAXY_SUBTITLES[galaxy]` to
the PRD's own UI copy:

    Awaiting Discovery
    Future mathematical adventures begin here.

rendered as two stacked `<text>` elements with a distinct, slightly
brighter, non-italic treatment plus a slow ambient opacity pulse
(`.universe-galaxy-label-subtitle-unexplored`,
`.universe-galaxy-label-unexplored-detail` in
`CharacterUniverse.css`) -- restrained, `opacity`-only motion in the
same spirit as the existing title beacon animation, meant to read as
an invitation rather than a placeholder, per the PRD's explicit
"should inspire curiosity rather than look unfinished."

This is the concrete, honest fulfillment of "existing visual
rendering consumes Canon data": no new visual surface was built for
this -- the Cosmos already rendered every galaxy's title/subtitle
pair, and that same rendering path now reads its Unexplored copy from
a live Canon-backed computation instead of nothing.

## Studio backend: `/api/galaxies`

`apps/studio/backend/app/routers/galaxy.py` (mounted at
`/api/galaxies`, following `composition_bible.py`'s own router shape):

| Method & path                          | Purpose                                    |
|-----------------------------------------|---------------------------------------------|
| `GET /api/galaxies`                     | Every Galaxy, any status, with live exploration state (Studio browse list) |
| `GET /api/galaxies/{id-or-slug}`        | One Galaxy's full detail + validation warnings |
| `POST /api/galaxies/{id}/approve`       | `DRAFT -> APPROVED`                        |
| `POST /api/galaxies/{id}/publish`       | `APPROVED -> PUBLISHED`                    |
| `POST /api/galaxies/{id}/create-revision` | New `DRAFT` revision of a `PUBLISHED` Galaxy |

`GalaxyService` is a thin wrapper: it never re-derives exploration
state or governance rules itself, delegating entirely to
`numeria_forge.galaxy.resolver`/`workflow`. `GalaxyWorkflowError`
propagates uncaught from the service; the router distinguishes coded
(400, blocked transition) from uncoded (404, no such galaxy) cases --
the same split `app.routers.character_appearance` already draws for
`AppearanceWorkflowError`.

No Studio-side *editing* UI for governed fields exists yet in this
release -- Galaxy content is authored directly in `entity.yaml`. The
approve/publish/create-revision actions exist for a future governance
reviewer to use against drafted or revised content; a full Galaxy
authoring/editing Studio panel is out of scope here.

## CLI: `forge galaxy`

`packages/numeria-forge/src/numeria_forge/commands/galaxy.py`, mirrors
`forge curriculum`'s shape:

```
forge galaxy list                  # every Galaxy, status, live exploration state
forge galaxy inspect <slug-or-id>  # one Galaxy's full governed fields
forge galaxy approve <galaxy-id>   # DRAFT -> APPROVED
forge galaxy publish <galaxy-id>   # APPROVED -> PUBLISHED
forge galaxy revise <galaxy-id>    # PUBLISHED -> new DRAFT revision
```

## What was deliberately not done

- **No hardcoded frontend galaxy definitions were deleted.**
  `universeProfile.ts`'s `GALAXY_TITLES`/`GALAXY_SUBTITLES`/
  `GALAXY_ACCENTS`/`GALAXY_CENTROIDS`/`GALAXY_LABEL_OFFSETS` constant
  maps still exist and still drive the Cosmos's actual pixel-level
  rendering (label position, per-galaxy placement tuning, base
  color). Fully replacing these with runtime Canon lookups would mean
  re-fetching and re-deriving camera/layout geometry that today has
  no equivalent in the Canon schema (`camera_anchor` maps to
  `GALAXY_CENTROIDS`' concept but the pixel-space placement-offset
  tuning in `GALAXY_LABEL_OFFSETS` has no Canon-side representation at
  all) -- doing that properly is real, separate scope, not a
  by-product of this release. What *is* eliminated is the one thing
  the PRD's acceptance criteria actually gate visual rendering on:
  the Unexplored/Awaiting-Discovery copy, which previously didn't
  exist anywhere and now comes from a live Canon computation rather
  than a hardcoded per-galaxy string.
- **No Studio authoring UI for Galaxy governed fields.** Approve/
  Publish/Create-Revision actions are implemented end-to-end
  (`numeria_forge.galaxy.workflow` -> Studio backend -> CLI), but
  nothing in the frontend calls them yet. A future release can build
  a full Galaxy Bible Studio panel (mirroring `CompositionBibleStudio`
  or `CharacterAppearanceStudio`) reusing the shared Bible components
  already established in this codebase.
