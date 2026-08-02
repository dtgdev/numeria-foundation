# Constellation Framework (v3.2.0)

## Objective

"Separate galaxies from constellations. Galaxies become mathematical worlds.
Constellations become mathematical ideas." (Task 3 PRD, verbatim.)

Before this release, a Galaxy Canon entity (v3.1.0, `NUM-GLX-...`) was the
only mathematical grouping in the Cosmos. This release introduces
`Constellation` as a second, finer-grained Canon entity type, scoped one
level below Galaxy: a Galaxy is a mathematical *world* (Calculus, Statistics,
...); a Constellation is a named mathematical *idea* within that world
(Optimization, Distribution, ...).

## The three-way "constellation" naming collision

"Constellation" already meant two different things in this codebase before
this release. This framework is a *third*, distinct meaning. None of the
three share a type, a component, a CSS class, or a data file.

1. **The per-hero relationship web** (`UniverseConstellationEdge`,
   `constellationMode`, "Reveal Constellation" / "Constellation Map" UI --
   all in `CharacterUniverse.tsx`, `RelationshipGraph.tsx`,
   `FocusCosmosShell.tsx`, `universeProfile.ts`). This is a hero's own web
   of relationship bonds to other heroes, rendered as connecting lines in
   the Cosmos. Untouched by this release.

2. **`CharacterDna.identity.constellation`** -- a pre-existing, optional,
   freeform text field on a Character's identity block, protected by the
   Identity Lock (v2.7.0). A narrative flourish a character's own bio can
   name, not a governed Canon entity. Untouched, no schema changes.

3. **The `Constellation` Canon entity type** (this release) -- a
   Galaxy-scoped, governed grouping of mathematical ideas. New in v3.2.0.

The v2.5.1 "Trigonometry constellation identity" precedent (in
`universeProfile.ts`) established the guiding restraint principle this
release follows: "A galaxy's constellations become real the same way
Calculus's or Algebra's would: when a Character, Concept, or other Canon
entity actually names one" -- never fabricated groupings. That precedent is
left untouched, not merged into this framework; it predates governed
Constellation entities and still describes the *pre-Canon* Trigonometry
special case.

## Schema

`Constellation` (prefix `NUM-CST`), stored under `knowledge/constellations/`:

| Field | Type | Notes |
|---|---|---|
| `id` | string | `NUM-CST-000001` etc. |
| `name` | string | Internal name |
| `type` | string | Always `Constellation` |
| `status` | string | `DRAFT` / `APPROVED` / `PUBLISHED` |
| `version` | string | Semver |
| `slug` | string | Stable identity, e.g. `optimization` |
| `galaxy` | string | Pointer to the parent Galaxy's own `slug` (e.g. `calculus`) -- not a relationship entity, mirrors `Character.galaxy`'s convention from v3.1.0 |
| `display_name` | string | e.g. "Optimization Constellation" |
| `description` | string | |
| `camera_anchor` | `{x, y}` | Data-ready for future click-to-travel |
| `created` | string | ISO date |
| `themes` | list[string] | Deliberately excluded from required-fields enforcement (see below); legitimately empty for a freshly-authored record |
| `previous_revision_id` | string (optional) | Set by `create_revision()` |

`themes` is intentionally left out of `REQUIRED_FIELDS_BY_TYPE["Constellation"]`
to avoid the `EntitySchemaValidator` empty-list-as-missing bug already fixed
once for `Galaxy.constellations`/`Galaxy.future_expansion` in v3.1.0 -- an
empty list is a legitimate, common state for this field, not a missing one.

## Governance

A Constellation is governed exactly the way its parent Galaxy is: three
explicit statuses, `DRAFT -> APPROVED -> PUBLISHED`, with "create a
revision" as an action (not a fourth status) that seeds a new `DRAFT` from
an already-`PUBLISHED` record. `numeria_forge.constellation.workflow`
mirrors `numeria_forge.galaxy.workflow` field-for-field:

- `validate_for_approval()` -- read-only diagnostics Approve blocks on
  (missing governed field, malformed `camera_anchor`, `galaxy` pointer that
  names no real Galaxy).
- `approve_constellation()` -- `DRAFT -> APPROVED`.
- `publish_constellation()` -- `APPROVED -> PUBLISHED`. The only way a
  Constellation becomes visible to `resolve_constellation()`'s
  published-only contract.
- `create_revision()` -- `PUBLISHED -> new DRAFT`, `previous_revision_id`
  pointing back, original untouched.

`ConstellationValidator` (opt-in, `id="canon.constellation.governance"`,
mirrors `GalaxyValidator`) separately flags semantic governance problems
across the whole roster: duplicate slugs, incomplete non-`DRAFT` records,
unrecognized status values, dangling `previous_revision_id` pointers, and
(a check `GalaxyValidator` has no equivalent of, since a Galaxy has no
parent of its own) a `galaxy` pointer that names no real Galaxy --
`constellation.orphaned-galaxy`.

## "Which constellations does this galaxy have" -- always computed live

`Galaxy.constellations` (a list of slugs on the Galaxy record) is
informational/cache only. The live, authoritative answer is always
`numeria_forge.constellation.list_constellation_summaries(canon=canon,
galaxy=slug)`, a reverse lookup over every `Constellation`'s own `galaxy`
pointer -- mirroring `compute_exploration_state()`'s "always recomputed,
never cached on the parent" principle from v3.1.0. The Studio backend
(`/api/constellations?galaxy=<slug>`) and CLI (`forge constellation list
--galaxy <slug>`) both call this function directly; neither ever reads
`Galaxy.constellations`.

## Initial Release: framework only, no fabricated heroes

Per the PRD: "Only create the framework. Do not invent heroes merely to
populate constellations. Current heroes remain assigned exactly as today."

Three proof-of-concept `Constellation` records exist under the Calculus
Galaxy, using the PRD's own literal given names, all `status: DRAFT`:

- `NUM-CST-000001` -- Great Calculus Constellation (`great-calculus`)
- `NUM-CST-000002` -- Optimization Constellation (`optimization`)
- `NUM-CST-000003` -- Differential Equations Constellation
  (`differential-equations`)

No `Character` entity was created, modified, or assigned to any
Constellation. `Character.galaxy` fields are untouched. No relationship
entities were created or modified. Confirmed by inspection of `git diff`
before this release's commit.

## Navigation (PRD's five bullets)

- **Search** -- automatic. `GraphService.get_entities()` (backing
  `/api/entities`, `CanonService.list()`, `SearchEngine.searchUniverse()`,
  `GlobalSearch.tsx`) has no entity-type allowlist, so `Constellation`
  records became searchable the moment they exist and
  `graph_service.refresh()` runs (already wired into
  `ConstellationService`'s approve/publish/create-revision methods). No
  bespoke Search code was needed.
- **Camera travel** -- data-ready, minimally surfaced. Every Constellation
  carries its own `camera_anchor: {x, y}`, the same shape a Galaxy's own
  `camera_anchor` uses. This release surfaces a Constellation *count* label
  under an Active galaxy's title in the Cosmos (`CharacterUniverse.tsx`,
  `.universe-galaxy-label-constellation-count`) as a minimal, additive
  proof the framework is live. Full click-to-travel into a Constellation's
  own `camera_anchor` (a dedicated camera state below the Galaxy level) is
  deferred to a future release -- it's a materially larger change to the
  Cosmos's existing camera state machine than this release's scope covers.
- **Story Mode** -- deferred. No Scene/Story entity currently references a
  Constellation; wiring that in without inventing content would require a
  real authored Scene naming a Constellation first.
- **Hero discovery** -- deferred. Per the PRD's own "current heroes remain
  assigned exactly as today," no Character currently names a Constellation,
  so there is nothing to surface yet. This becomes live automatically once
  a future release has a Character's own Canon record reference one.
- **Future curriculum navigation** -- explicitly deferred, per the PRD's
  own wording ("Future releases gradually author new constellations").

## What this release deliberately did not touch

- `UniverseConstellationEdge`, `constellationMode`, "Reveal Constellation" /
  "Constellation Map" UI, and all of `RelationshipGraph.tsx` /
  `FocusCosmosShell.tsx`'s relationship-web machinery.
- `CharacterDna.identity.constellation` and its Identity Lock protection.
- The v2.5.1 Trigonometry constellation identity special case in
  `universeProfile.ts`.
- Any `Character` entity, any relationship entity, and `Character.galaxy`
  assignments.
- The Cosmos's existing Galaxy-level camera/travel state machine.

## Acceptance criteria

- **Every galaxy supports multiple constellations.** The schema and
  resolver place no cardinality limit on `Constellation.galaxy` pointing at
  one Galaxy slug; the three Calculus proof-of-concept records demonstrate
  it directly.
- **Existing constellation rendering migrates cleanly.** Nothing migrated,
  because nothing needed to: the pre-existing relationship-web
  "constellation" rendering and the Trigonometry identity special case are
  a different concept from this framework's `Constellation` entity type (see
  disambiguation above) and were never going to be replaced by it. They
  continue to render exactly as before.
- **Hero relationships remain unchanged.** No `Character` or relationship
  entity was created, modified, or reassigned by this release; verified by
  `git diff` inspection before commit.
