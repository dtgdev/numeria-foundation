# Production Planning Canon (v0.48.0)

## What this is

v0.46.0 ("Story Experience Expansion") gave Scene seven production
fields and compiled them into a Scene Production Card. v0.47.0 wired
that card into Build Explorer for review. Both releases treated Scene
as the ceiling: everything the Canon knew about a Scene's production
lived on the Scene entity itself.

Production Planning Canon breaks that ceiling. Scene remains the one
shared canonical unit -- the thing every medium's production plan
hangs off of -- but what happens *below* Scene is now medium-specific,
and modeled as its own Canon entities rather than more fields bolted
onto Scene:

```
Book
  |
Scene                     <- the shared canonical unit
  |
  +-- Shot     (animation: camera, duration, focus character,
  |             transition, motion, dialogue reference)
  +-- Page     (books: layout, illustration prompt, reading flow,
  |             page turn, panel count)
  +-- Sequence (groups Shots: pacing, transitions, emotional arc)
  |
Asset          (reusable across Shots/Pages: background, prop,
               effect, artwork, sound cue -- not owned by one Scene)
```

Four new first-class Canon entity types -- `Shot`, `Page`, `Asset`,
`Sequence` -- each with their own ID prefix, required fields, and
relationship types, following the exact registration pattern every
other Canon entity type already uses (see "How a new entity type gets
registered" below). Nothing about Scene itself changed.

## Scope, honestly stated

This release registers the entity types, the ontology, and the
compiler wiring, and proves all of it end-to-end with one real
proof-of-concept: Scene 1 ("Derivative Meets Delta") gets 4 Shots, 2
Pages, 1 Sequence, and 3 Assets, fully wired with real relationship
entities. The other 17 Scenes in the real Canon have none yet -- this
is the same "scoped core, not a re-population of the entire Canon"
discipline v0.20.0's Lesson Compiler and v0.44.0's Animation Canon
both followed (one lesson, then all four; one book's worth of
characters enriched, then ten more). Populating Shots/Pages/
Sequences/Assets for the remaining 17 scenes is real, separate
content-authoring work, not implied by this release.

Also explicitly out of scope, per the same "build the Canon/compiler
capability first, wire into Studio UI in a later round" precedent
v0.45.0 and v0.47.0 both followed: no Studio frontend exposes these
four types yet. They compile into `build/production/` and validate
like any other Canon entity, but there is no Shot/Page/Asset/Sequence
tab in Build Explorer or a Production Studio to author them in. That
would be the natural next round, mirroring what v0.47.0 did for Scene
Production Cards.

Panel and Frame -- the two finest-grained levels in the user's
original `Book -> Scene -> Page -> Panel -> Shot -> Frame` sketch --
are not modeled as entities. `panel_count` is a field on `Page`
(a Page's layout already records how many panels it has); a bare
count is what's actually needed today, and a dedicated `Panel` entity
with its own identity would be new complexity with no real content
driving it yet, the same reasoning that kept Assessment without a
dedicated template in v0.20.0. `Frame` (Shot -> Camera -> Timing's
finest grain) has no real precedent to model against at all --
deferred entirely rather than guessed at.

## The four entity types

### Shot

Animation's unit: one continuous camera take. Fields: `scene`
(pointer to its parent Scene), `shot_number` (int, its position within
the Scene), `camera_framing`, `duration_seconds`, `transition`,
`motion`, `dialogue_reference` (free text, not a structured pointer
into Scene dialogue -- no structured dialogue model exists yet to
point into), and optionally `sequence` (which Sequence groups it).
Required: `id`, `name`, `type`, `status`, `version`, `slug`, `scene`,
`shot_number`, `camera_framing`.

### Page

Books' unit: one page or spread. Fields: `scene`, `page_number`,
`layout`, `illustration_prompt`, `reading_flow`, `page_turn`,
`panel_count`. Required: `id`, `name`, `type`, `status`, `version`,
`slug`, `scene`, `page_number`, `layout`.

### Sequence

Groups Shots for pacing purposes -- the "grouping shots" item is the
first thing the user's own spec asked of it. Fields: `scene`,
`pacing`, `transitions`, `emotional_arc`. Required: `id`, `name`,
`type`, `status`, `version`, `slug`, `scene`.

Shot order within a Sequence is carried by each Shot's own
`shot_number` field, not by a new ordered relationship type. Unlike
`FOLLOWS_SCENE`/`REQUIRES`, no `KnowledgeQuery` traversal needs a
topological order over Sequence membership -- declaring `ordered`/
`acyclic` on `PART_OF_SEQUENCE` would be flags nothing consumes.

### Asset

Reusable production content -- backgrounds, props, effects, artwork,
sound cues -- referenced by Shots and Pages rather than owned by one
Scene. Fields: `asset_type` (free-form string: `background`, `prop`,
`effect`, `artwork`, `sound`, ...), `description`, `reusable` (bool),
`sound_cue` (only meaningful when `asset_type` is `sound`). Required:
`id`, `name`, `type`, `status`, `version`, `slug`, `asset_type`.

`asset_type` is a plain string field, not five separate entity
subtypes -- the "Responsible for" list (background, prop, effect,
reusable artwork, sound cue) reads as categories of one concept
(reusable production material), not five different shapes of data.
An Asset deliberately has no required `scene` field and no validator
ever flags an unused one: assets are explicitly reusable/library
content, and authoring one ahead of the Shot that will eventually use
it is the healthy case, not a gap -- the same reasoning that let
`Realm` (`domain/canon/prefixes.py`) get registered ahead of any Realm
content existing.

## How a new entity type gets registered

Every Canon entity type is registered in exactly the same handful of
places, and this release is a clean instance of that pattern rather
than a special case:

1. **`domain/canon/prefixes.py`** -- `PREFIX_BY_TYPE` (`Shot` ->
   `NUM-SHOT`, `Page` -> `NUM-PAGE`, `Asset` -> `NUM-ASSET`,
   `Sequence` -> `NUM-SEQ`) and `REQUIRED_FIELDS_BY_TYPE` (see field
   lists above). `IdentityValidator` and `EntitySchemaValidator` cover
   the four new types automatically the moment they're added here --
   no new validator code needed for basic ID-format and required-field
   coverage.
2. **`domain/canon/loader.py`** -- needed no changes at all. It walks
   any directory under `knowledge/` generically, with no folder-name
   whitelist, so `knowledge/shots/`, `knowledge/pages/`,
   `knowledge/assets/`, `knowledge/sequences/` are picked up for free.
3. **`knowledge/ontology/relationship-types.yaml`** -- six new
   relationship types, all `category: production`:
   - `HAS_SHOT` (Scene -> Shot), `HAS_PAGE` (Scene -> Page),
     `HAS_SEQUENCE` (Scene -> Sequence) -- Scene's three children.
   - `PART_OF_SEQUENCE` (Shot -> Sequence) -- a Shot's optional
     Sequence membership.
   - `USES_ASSET` (Shot or Page -> Asset) -- what a Shot/Page borrows
     from the reusable Asset library.
   - `FOCUSES_ON` (Shot -> Character) -- distinct from the existing
     `FEATURES_CHARACTER` (Scene -> Character, "this character
     appears somewhere in the scene"): `FOCUSES_ON` is Shot -> Character,
     "this specific shot's camera is on this character."
4. **`domain/canon/validation/production_planning.py`** --
   `ProductionPlanningValidator`, new. Registered opt-in
   (`default_enabled=False`) in `build_default_registry()`'s
   "creative" category, promotable to default once Production Planning
   content covers more than one scene, the same promotion path
   `StoryValidator` itself took in v0.21.0's follow-up pass. See its
   own module docstring for exactly what it checks and why: whether
   each Shot/Page's embedded `scene` field and the corresponding
   `HAS_SHOT`/`HAS_PAGE` relationship entity agree, and whether every
   Sequence groups at least one Shot.
5. **`compiler/stages/generate_missing_assets.py`** -- the four new
   types render a `production_element` artifact (in addition to the
   `readme` every entity gets), routed to `build/production/` via
   `TYPE_DIRECTORY_BY_ENTITY_TYPE`. `_entity_view` resolves each
   type's graph-connected fields through `KnowledgeQuery.related()`
   the same way Scene's `characters_present`/`concepts_taught`/
   `setting`/`lesson` already do -- reusing the one stable query
   surface rather than re-implementing graph traversal a fourth time.
6. **`domain/artifacts/builtin.py`** -- one new `ArtifactDefinition`,
   `production_element`, template `concept/PRODUCTION_ELEMENT.md.j2`.
   One shared template for all four types (each renders its own
   section based on `entity.type`) rather than four near-identical
   templates -- the sections differ in which fields they show, not in
   overall structure.

## The dual-model convention

Every parent/child link here is deliberately modeled twice: as an
embedded pointer field on the child (`scene: {id: ...}`, the same
lightweight `{id: ...}` shape Scene's own `book`/`location` fields
already use) and as a relationship entity for graph traversal
(`HAS_SHOT`, etc.). This is not new to this release -- it is the same
convention Scene itself already follows (a Scene has both an embedded
`participants`/`concepts`/`location` field set and FEATURES_CHARACTER/
INTRODUCES_CONCEPT/OCCURS_AT relationship entities saying the same
thing) -- but Production Planning Canon is the first release where a
validator checks that both halves were actually authored. A Shot with
a `scene` field but no `HAS_SHOT` relationship entity would still
render fine directly, but would silently be unreachable from any
graph-walking consumer -- exactly what `ProductionPlanningValidator`
flags.

## The `build/production/` layout

```
build/production/
    shot/<id-or-id-slug>/{README.md,PRODUCTION_ELEMENT.md}
    page/<id-or-id-slug>/{README.md,PRODUCTION_ELEMENT.md}
    asset/<id-or-id-slug>/{README.md,PRODUCTION_ELEMENT.md}
    sequence/<id-or-id-slug>/{README.md,PRODUCTION_ELEMENT.md}
```

## Verification

- New unit tests: `tests/domain/canon/validation/test_production_planning.py`
  (6 tests -- the validator's WARNING/clean cases for Shot, Page,
  Sequence, and the "Assets are never flagged unused" case) and four
  new tests appended to
  `tests/compiler/test_generate_missing_assets_stage.py` (bucket
  routing for all four types, Shot's full graph resolution, Asset's
  `used_by` resolution, Sequence's shot-list resolution).
- Two existing tests in `tests/domain/canon/validation/test_registry.py`
  needed updating, not because anything broke but because they counted
  *every registered descriptor* (now 21, not 20 -- the opt-in
  `ProductionPlanningValidator` is registered but not
  `default_enabled`) rather than the default pipeline (still exactly
  20 -- `EXPECTED_IDS` and `test_default_validators_are_exactly_the_
  expected_twenty` are unchanged).
- Full package regression: 661 tests passing (via the sandbox's
  manual pytest-shim harness -- `pytest`/`pydantic`/`typer` are not
  installable in this sandbox; CLI-dependent test files fail to import
  for that pre-existing reason, unrelated to this release).
- Real compile against a full scratch copy of this repository:
  `FoundationCompiler().compile()` succeeds, 0 errors, 72 warnings
  (identical to the pre-existing baseline -- the new Scene 1 content
  introduces none), and `build/production/` contains all 20 rendered
  files (4 Shots + 2 Pages + 1 Sequence + 3 Assets, README.md and
  PRODUCTION_ELEMENT.md each) with every graph-resolved field
  (Scene, focus Character, Sequence, Asset `used_by`) populated
  correctly.
- Determinism: two full compiles of the same Canon produce
  byte-identical `build/` output outside `build/reports/compile.json`
  (whose `compilation_id`/`compiled_at`/`duration_seconds` fields are
  expected to vary run to run -- Compiler Law #1 covers build content,
  not run metadata; this is the same pre-existing scope every prior
  determinism check in this repository has used).
- Running the new opt-in `ProductionPlanningValidator` directly
  against the real Canon: 0 diagnostics -- the Scene 1 proof-of-concept
  content is fully wired on both the embedded-field and
  relationship-entity sides.

## What's deferred

- Content: Shots/Pages/Sequences/Assets for the other 17 scenes. **Done in
  v0.49.0** -- see `docs/architecture/PRODUCTION_PLANNING_EXPANSION.md` for
  the classification scheme, density rubric, and the Studio-design
  recommendations that full coverage made possible.
- Studio: no frontend for authoring or browsing these four types yet
  (no Production Studio, no Build Explorer tab).
- `Panel` and `Frame` as dedicated entities (see "Scope, honestly
  stated" above).
- Structured dialogue: `Shot.dialogue_reference` is free text because
  no structured Scene-dialogue model exists to point into yet.
- Promoting `ProductionPlanningValidator` to `default_enabled=True`
  once more than one scene has Production Planning content.
