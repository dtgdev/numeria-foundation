# Canon Authoring (v0.30.0, Phase 2: Canon Authoring)

## What this is, and what it deliberately is not

v0.29.0 ("Compiler Integration") gave Studio a real, read-only
connection to `numeria_forge` -- Build Studio can browse the Canon
tree and run `forge compile` -- but left every write path untouched.
`/api/creator/*` (Character, Relationship) still validated drafts with
hand-rolled, per-service ad hoc checks: duplicate display names, "does
this ID exist." None of the sixteen real Canon validators `forge
validate` runs against every compile -- ID format, required fields,
Canon Law #1 (id/slug/directory agreement), Canon Law #3 (ID-only
references), relationship endpoint/type checking, business rules,
semantic/illustration warnings -- had ever run against a draft before
it was published. A person could publish a Character with a malformed
ID, or a Relationship with an endpoint of the wrong ontological type,
and Studio would happily write it to `knowledge/` with no warning; the
mistake would only surface the next time someone ran `forge compile`.

This version is Phase 2 of the user's four-phase roadmap (Compiler
Integration, Canon Authoring, AI-Assisted Authoring, Visual Build
Explorer) and closes that specific gap for the write paths that
existed, plus adds the two entity types Studio couldn't author at all
(Concept, Scene), plus one visualization: a dependency graph. Phases 3
(AI-Assisted Authoring) and 4 (Visual Build Explorer) are separate,
future versions -- not attempted here.

What this deliberately does not do: touch `/api/graph/*`
(`graph_service`, the fast read-only Canon browser) or migrate
`app/core.load_canon()` itself onto `numeria_forge`. Both still work
exactly as before. Real-time validation is additive -- a new module
creator/relationship services call into, not a replacement for the
existing read path.

## Real-time validation: `canon_validation.validate_draft()`

`apps/studio/backend/app/services/canon_validation.py` is the shared
mechanism every creator service (Character, Relationship, Concept,
Scene) now calls before allowing a publish. The problem it solves:
Studio needs to know whether a draft is valid Canon *before* writing
it to disk, using the same rules `forge validate` would apply *after*.

It does this without ever touching the filesystem or the real
`knowledge/` tree:

1. Load the real, current Canon fresh via `CanonLoader().load()` --
   deliberately not `CompilerService`'s cached knowledge model, which
   can be stale relative to whatever's on disk right now.
2. Construct one phantom `CanonEntity` (the real
   `numeria_forge.domain.canon.entity.CanonEntity`, not a Studio-local
   stand-in) for the draft, with a `source_path` that doesn't exist on
   disk. Validators only ever read `.data`/`.source_path`/`.type` --
   never the filesystem -- so a nonexistent path is safe.
3. Merge that entity into a copy of the real Canon's `entities` dict
   and build a `ValidationContext` over the merged Canon.
4. Run every validator from `create_default_canon_validators()` -- the
   same sixteen validators `forge validate`/`ValidateCanonStage` use --
   against the merged Canon.
5. Filter the resulting diagnostics down to only those whose
   `.location` equals the draft's phantom path. Everything else is
   pre-existing noise elsewhere in the Canon, irrelevant to "is this
   draft okay."

Each creator service's `validate()` calls `validate_draft()`, folds
`diagnostics` into its response alongside the pre-existing ad hoc
checks, and treats any `severity == "error"` diagnostic as blocking
(`valid = not errors and not has_error_diagnostic`). The ad hoc checks
stay -- they cover authoring-UX concerns that aren't Canon rules at
all ("give this character some personality traits," "no real-world
examples were supplied") -- `validate_draft()` adds what the real
compiler would actually enforce.

One deliberate ordering choice: `RelationshipCreatorService.validate()`
only calls `validate_draft()` once its own ad hoc source/target
existence checks have already passed. `RelationshipValidator` assumes
both endpoints exist; running it against an unresolvable endpoint would
just produce a second, more confusing "invalid type 'None'" diagnostic
stacked on top of the clearer "does not exist" one the ad hoc check
already gives. `ConceptCreatorService` and `SceneCreatorService` follow
the same pattern for their own ad hoc existence checks.

## A real bug this caught: relationship endpoints had no `type`

Building `validate_draft()` and running it against `publish()`'s
existing relationship payload immediately surfaced a real,
pre-existing defect: `RelationshipCreatorService.publish()` wrote
`source: {"id": draft.source}` and `target: {"id": draft.target}` --
no `type` key. `RelationshipValidator` requires both `id` and `type`
on each endpoint to check the declared type against the endpoint's
actual Canon type; `IdOnlyReferenceValidator` (Canon Law #3) only even
recognizes a mapping as a reference at all when it has both keys. Every
relationship Studio had ever published was invisible to both
validators.

This was never caught before because Studio never ran real Canon
validation prior to this version -- the ad hoc checks only confirmed
the endpoint IDs existed, not that the published shape was valid.

Fixed in `_entity_dict()`: each endpoint's type is now resolved via
`graph_service.get_entity(id).type` and included alongside `id`.
Confirmed as a real fix, not just a plausible one, by bypass-testing
both shapes against the real Canon: a `LIVES_AT` (Character → Location)
draft with the old `{"id": ...}`-only shape produced 4 real
`RelationshipValidator` ERROR diagnostics (`invalid source type 'None'
for LIVES_AT; expected one of ['Character']`, and the symmetric error
for the target); the same draft with the new `{"id": ..., "type":
...}` shape produced zero diagnostics.

## New entity types: Concept and Scene

Studio could previously author Characters and Relationships only.
This version adds the other two entity types with real content in the
Canon: `ConceptCreatorService` and `SceneCreatorService`
(`apps/studio/backend/app/services/{concept,scene}_creator_service.py`),
each following the exact shape of `CharacterCreatorService`: next-ID
generation (`NUM-CON-######` / `NUM-SCN-######`), ad hoc authoring-UX
checks, `validate_draft()`, then `publish()`.

**"Story" has no literal Canon entity type.** Scene is the real
narrative unit (per `FORGE_COMPILER.md`), so the "Story editor" from
the original roadmap bullet is built around Scene entities -- labeled
"Story Forge" / "Forge a Story Scene" in the UI to match
`StoryStudio.tsx`'s existing branding. Building this also surfaced and
fixed an unrelated pre-existing gap: `StoryStudio`'s own declared
`onCreateStory` prop was never actually passed by `StudioRouter`, so
its "create" affordance was dead. `StudioRouter` and
`StudioApplication.tsx` now wire it through to open
`SceneCreatorDialog`.

**A documented, deliberately-not-fixed gap**: `IdOnlyReferenceValidator`
(Canon Law #3) only recognizes `{id, type}`-shaped dict values as
references. Scene's `participants` and `concepts` fields are flat ID
lists (matching every real Scene's existing on-disk shape -- this
wasn't something to "fix" by changing the schema), so the real
validator pipeline does zero existence-checking on them; this is a
pre-existing gap in `numeria_forge` itself, not something introduced
this version. `SceneCreatorService.validate()` mitigates it at the
Studio layer with its own ad hoc existence checks against
`graph_service.get_entities()` for `book`, `participants`, and
`concepts` -- `book` is stored as a proper `{id, type}` reference
specifically so Canon Law #3 checking *does* apply to it.

Concept creation has no dedicated "Concept Studio" section in the
frontend (unlike Character/World/Story, which each have one) --
deliberately, to avoid over-expanding the navigation for one entity
type. "+ Create Concept" is wired into the existing Canon Explorer
toolbar instead, alongside "+ Create Character" and "+ Add
Relationship."

## Diagnostics surfaced in the UI

`CanonDiagnostic` (`severity`/`code`/`message`/`location`) is now a
field on every validation result (`CharacterValidationResult`,
`RelationshipValidationResult`, `ConceptValidationResult`,
`SceneValidationResult`), both backend (`app/models/creator.py`) and
frontend (`src/api/canon-diagnostic.ts`, re-exported from each
relevant API module). A new shared component,
`CanonDiagnosticsList` (`src/components/creator/CanonDiagnosticsList/`),
renders the list as `StatusMessage`s with the same severity → tone
mapping Build Studio already established (`error` → danger, `warning`
→ warning, `info` → info), and is dropped into every creator dialog
(`CharacterCreatorDialog`, `RelationshipCreatorDialog`,
`ConceptCreatorDialog`, `SceneCreatorDialog`) alongside each dialog's
pre-existing ad hoc error/warning `StatusMessage`.

A real, informational finding worth calling out: `CanonRulesValidator`
(`canon.business-rules`) requires `FRIEND_OF`-type relationships to
set `relationship_properties.bidirectional = true`. This is real Canon
policy, surfaces correctly as a diagnostic, and is left for the person
publishing to act on -- it's not something the creator flow works
around or silently satisfies by default.

## Dependency graph: `GET /api/compiler/entity/{entity_id}/dependencies`

The last of the six original roadmap bullets: graph visualization of
an entity's dependencies. Backed entirely by existing machinery --
v0.26.0's `KnowledgeQuery.ancestors()` / `.descendants()` facade --
plus one addition: those methods return node lists with no edge
information, so `CompilerService.get_dependency_graph()` cross-
references the collected node-id set against `model.graph.edges` (all
`GraphEdge`s in the knowledge model) to reconstruct the induced
subgraph's edges. The response (`DependencyGraphResponse`: `entity_id`,
`nodes`, `edges`) is a real, drawable subgraph, not just a flat list.

Supports `direction` (`ancestors` / `descendants` / `both`, default
`both`) and an optional `max_depth`; 400 for an invalid direction, 404
when `entity_id` isn't in the Canon at all (distinguished from "valid
entity with zero neighbors," which returns 200 with empty `nodes` /
`edges` beyond the root).

`CompilerService`'s knowledge-model caching was restructured to
support this without a second, independent cache: `_cached_knowledge_model()`
(new, `lru_cache(maxsize=1)`) now holds the full
`CanonicalKnowledgeModel`, and the pre-existing Canon-tree summary
cache (`_cached_knowledge_model_summary()`) derives from it instead of
loading independently. `_clear_knowledge_model_cache()` clears both
together, called from the same two places the summary cache was
already cleared from (`get_canon_tree(refresh=True)`, after a
`compile()`).

Frontend: `DependencyGraph.tsx` (new,
`src/components/DependencyGraph.tsx`) follows the `RelationshipGraph.tsx`
reference pattern already established in Canon Studio -- `@xyflow/react`,
a custom node component, `Background`/`Controls`. BFS over the
returned nodes/edges classifies each node as ancestor or descendant
relative to the root and lays the graph out in three columns
(ancestors left, root center, descendants right). Wired into Build
Studio: a new entity `<select>` picker plus a "Dependency Graph" card
with direction toggle buttons; clicking a node in the graph re-centers
the picker on that entity.

## What's deferred

- **Phase 3 (AI-Assisted Authoring) and Phase 4 (Visual Build
  Explorer)** -- separate future versions, per the user's roadmap and
  this session's one-phase-per-version pattern.
- **`IdOnlyReferenceValidator` doesn't check flat-list references**
  (Scene's `participants`/`concepts`) -- a real gap in `numeria_forge`
  itself, mitigated at the Studio layer with ad hoc checks, not fixed
  at the source. Fixing it properly would mean deciding whether to
  change `IdOnlyReferenceValidator`'s recognition rules for every
  consumer of the real Canon (`forge validate`, `forge compile`,
  Studio) -- a `numeria_forge`-level change, out of scope for a
  Studio-authoring version.
- **No dedicated Concept Studio section.** Concept creation lives in
  the Canon Explorer toolbar rather than a new studio -- deliberate,
  to avoid over-expanding the frontend's navigation for one entity
  type.
- **`/api/graph/*` still uses `app/core`, not `numeria_forge`.**
  Migrating the read-only Canon Studio / Relationship Graph views onto
  the real Canon loader remains a separate, larger refactor of
  already-shipped code, unchanged since it was first deferred in
  v0.29.0.
- **No editor for existing entities.** All four creator flows are
  create-only; editing or deleting a previously-published entity
  through Studio is not part of this version.

## Tests and verification

- `apps/studio/backend/tests/test_creator_router.py` -- a
  `fastapi.testclient.TestClient` suite covering Concept validate
  (accept / reject-unknown-related-concept) and publish-with-cleanup,
  Scene validate (accept / reject-unknown-book-or-participant) and
  publish-with-cleanup, confirmation that Character validation now
  surfaces real `diagnostics`, and
  `test_publish_relationship_now_includes_type_on_endpoints`, which
  publishes a real relationship, re-reads the written YAML, and
  asserts `source["type"]` / `target["type"]` are both present and
  correct -- the concrete regression test for the bug fix above.
- `apps/studio/backend/tests/test_compiler_router.py` -- extended with
  four tests for `GET /entity/{entity_id}/dependencies`: the induced
  subgraph for a real entity, 404 for an unknown entity, 400 for an
  invalid `direction`, and `direction=ancestors` returning only
  ancestor nodes.
- Same sandbox limitation as v0.29.0: this session's environment has
  no network access and cannot install `fastapi`/`pydantic`/`httpx`
  (the real backend `.venv`'s `pydantic_core` is a macOS-compiled
  extension, unusable here regardless), so the FastAPI/Pydantic layer
  itself could not be executed in-session. What *was* verified
  directly, via standalone bypass scripts replicating the exact
  `numeria_forge` call sequences with no `app.*` imports (which would
  chain into pydantic through `app.models`), run against the real
  repo: `validate_draft()`'s merge-and-filter logic against real
  Canon entities; the relationship type-fix's before/after diagnostic
  counts (4 errors → 0, quoted above); Concept and Scene draft
  validation against real related-concept/participant/book IDs; and
  the dependency-graph endpoint's node/edge reconstruction against a
  real entity's real ancestors and descendants. Run
  `cd apps/studio/backend && .venv/bin/pip install -r requirements.txt
  && .venv/bin/pytest tests/` locally to execute the full suite,
  including the two new/extended test files above.
- `packages/numeria-forge`'s own 506-test suite is untouched by this
  version (no changes to `packages/numeria-forge` itself) and was
  re-run to confirm zero regressions.
- Frontend: `tsc -b` passed with zero errors across every changed and
  new TypeScript file. `node_modules` in this sandbox is
  `darwin-x64`-compiled, so `vite build`/`oxlint` (native Rust
  bindings) could not run in-session, matching the same limitation
  noted in v0.29.0.
