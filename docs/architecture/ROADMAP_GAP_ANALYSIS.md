# Forge Roadmap Gap Analysis: v0.25 - v0.29

## What this is

A proposal was put forward for five future releases: a `CanonGraph`
semantic layer (v0.25), automatic dependency resolution (v0.26),
incremental compilation (v0.27), a plugin ecosystem (v0.28), and live
Studio integration (v0.29) -- diagnosing the compiler's biggest gap as
"it understands files, not knowledge."

This document checks that diagnosis against the actual codebase,
module by module, before any of it becomes a build plan. The honest
finding: the diagnosis is directionally right, but the prescription
overshoots. Most of what v0.25 and v0.26 ask for already exists,
under different names, built incrementally across v0.15.0 through
v0.22.0. The real, unbuilt gaps are narrower and different from what
was described -- and v0.27 (incremental compilation) is the one item
on the list that is both entirely correct as stated and the highest-
leverage thing to build next.

Every claim below was checked directly against the current source,
not recalled from memory -- see the specific files and `grep` results
cited in each section.

## v0.25 "Canon Graph": mostly already built

> **Status: shipped as v0.25.0 "Graph-Driven Compilation".** The
> rescoped version below -- close the two graph-bypass gaps rather
> than build a new layer -- is exactly what was built:
> `KnowledgeQuery.non_relationships()`, `PackageSelector.select()`,
> `PackagePlanner.plan()`, `PublishPackagesStage.execute()`, and
> `GenerateMissingAssetsStage.execute()` all now resolve entities
> through `CanonicalKnowledgeModel`/`KnowledgeQuery` instead of
> `Canon` directly. See `docs/architecture/FORGE_COMPILER.md`'s "The
> KnowledgeQuery refactor (v0.25.0)" section for the mechanical
> details.

The proposal's `Loader -> Graph Builder -> CanonGraph -> Compiler`
layering is, almost verbatim, `numeria_forge.knowledge`:

- **Graph Builder**: `BuildKnowledgeModelStage` (v0.16.0) wraps the
  loaded `Canon`, a `SemanticGraph` (built by `DependencyGraphStage`,
  v0.15.0), and the relationship ontology into one
  `CanonicalKnowledgeModel`, attached to `context.knowledge_model`.
- **CanonGraph**: that's `CanonicalKnowledgeModel` itself --
  `Character -> depends_on -> Concept -> Relationship -> Graph` is
  exactly the shape `SemanticGraph`'s nodes/edges already model, over
  whatever relationship types `ontology/relationship-types.yaml`
  declares (`REQUIRES`, `TEACHES_CONCEPT`, `REPRESENTED_BY`, ...).
- **Queries, not filesystem walks**: `KnowledgeQuery` (v0.16.0-v0.18.0)
  already answers exactly the query list the proposal gives as
  "impossible today":
  - "Find every lesson using Chain Rule" -> `query.related(concept_id,
    "TEACHES_CONCEPT", direction="incoming")`.
  - "Find every prerequisite missing" -> `query.prerequisites_of(id)`,
    plus `CompiledLesson`/`resolve_lesson` (v0.20.0) already turning a
    missing prerequisite into a build ERROR ("no orphan lessons
    allowed" -- see `LESSON_COMPILER.md`).
  - "Detect circular learning paths" -> `TopologicalOrderStage`
    (v0.15.0) already fails the build on a cycle in any
    `acyclic: true` relationship type.
  - "Recommend the next concept" / "generate a curriculum
    automatically" -> `query.learning_path()` (v0.18.0) and
    `CurriculumPlanner` (v0.22.0) already do this, the latter scoped
    to one grade band per run.
  - "Find every story teaching limits" -- the one genuine gap in this
    list, but not a graph problem: there is no literal `Story` Canon
    entity type (`Scene`/`Book` are the closest -- see
    `GenerateMissingAssetsStage`'s routing table). The graph could
    answer this the moment a `Story` concept exists to query for.

### The real v0.25 gap: inconsistent adoption, not absence

Checked directly (`grep -rn "canon\." compiler/stages/*.py packaging/
selector.py`): of the stages that select or generate output from Canon
entities, exactly two go through the graph
(`compile_lessons.py`, `compile_curriculum.py`, both via
`context.knowledge_model.query`). Two others bypass it and walk the
flat Canon directly:

- `GenerateMissingAssetsStage.execute()` --
  `context.loaded_canon.non_relationships()`, no query layer involved.
- `packaging/selector.py`'s `PackageSelector.select()` -- also
  `canon.non_relationships()` directly. This is v0.23.0's own code,
  written in the same style as the stage it's structurally closest to
  (`GenerateMissingAssetsStage`), and inherits the same gap.

Neither is wrong today -- both only need flat entity iteration for
what they currently do -- but it means "the compiler" doesn't
uniformly speak one graph. **A scoped v0.25 is: make `PackageSelector`
and `GenerateMissingAssetsStage` resolve entities through
`CanonicalKnowledgeModel`/`KnowledgeQuery` instead of `Canon`
directly**, so there is exactly one way any stage looks up canonical
data, and a real `Story` type (or any future type) becomes queryable
everywhere at once rather than needing each stage taught about it
separately. That is a real, bounded change -- not a new layer.

## v0.26 "Dependency Resolution": also mostly already built

> **Status: shipped as v0.26.0 "Unified Semantic API".** Added four
> new `KnowledgeQuery` methods (`dependents`, `descendants`,
> `ancestors`, `impact_analysis`), all built on the existing
> `traverse()` primitive -- no new graph engine. Of the five
> pre-existing implementations catalogued below, two
> (`DuplicateIdValidator`/`DuplicateSlugValidator`) turned out to be
> Canon-integrity checks with no graph traversal to unify, and three
> (`TopologicalOrderStage`, `DependencyGraphValidator`,
> `OrphanedEntityValidator`) legitimately run before
> `context.knowledge_model` exists in the compile pipeline, so
> rewriting them to consume `KnowledgeQuery` isn't possible without
> reordering the pipeline itself -- out of scope here. Also closed a
> concrete graph-bypass gap found while implementing this:
> `CurriculumPlanner.plan()` still took a raw `Canon` alongside
> `KnowledgeQuery`, the same pattern v0.25.0 fixed for
> `PackageSelector`/`GenerateMissingAssetsStage`. See
> `docs/architecture/CANONICAL_KNOWLEDGE_MODEL.md`'s "Unified Semantic
> API" section for the full account.

Checked item by item against existing validators and stages:

| Proposed | Already exists |
| --- | --- |
| Automatic topological ordering | `TopologicalOrderStage` (v0.15.0), unconditional every compile |
| Cycle detection | Same stage -- a cycle is an ERROR diagnostic, not a crash |
| Missing prerequisite detection | `resolve_lesson` (v0.20.0, ERROR) + `CurriculumPlanner`'s "unfilled prerequisite" WARNING (v0.22.0) |
| Duplicate concept detection | `DuplicateIdValidator` / `DuplicateSlugValidator` (v0.14.0) |
| Unused concept detection | `OrphanedEntityValidator` (`canon.semantics.orphaned-entity`, v0.21.0) |

The real gap here is presentation, not capability: these are five
separate implementations living in five different files
(`compiler/stages/topological_order.py`, `lessons/resolver.py`,
`curriculum/planner.py`, two validators under
`domain/canon/validation/`), each answerable only by knowing which one
to go look at. There is no single, general "ask the dependency graph a
question" entry point comparable to `cargo tree` or `cargo check`.
Consolidating these into one queryable surface (plausibly a `forge
graph query` CLI extension, or a handful of new `KnowledgeQuery`
methods that the existing validators/stages are rewritten to call
instead of re-deriving the same checks) is real, scoped work -- but it
is "unify five things," not "build dependency resolution from zero."

## v0.27 "Incremental Compilation": the one genuine, fully-unbuilt gap

> **Status: shipped as v0.27.0 "Incremental Compilation" (scoped
> core).** `forge compile --incremental` now skips regenerating output
> for entities unaffected since the last incremental compile, exactly
> along the lines sketched below: content-hash change detection
> (`numeria_forge.compiler.incremental`) plus graph expansion via
> `KnowledgeQuery.ancestors()` (v0.26.0). Scoped to
> `GenerateMissingAssetsStage`/`CompileLessonsStage` --
> `CompileCurriculumStage` and `PublishPackagesStage` are deliberately
> deferred (they aggregate many entities into one artifact, a
> different kind of check than this version's per-entity filter). See
> `docs/architecture/INCREMENTAL_COMPILATION.md` for the full design
> and what's deferred.

Checked directly: no file under `numeria_forge` references caching,
`mtime`, content hashing for skip-decisions, or partial rebuilds
(`grep -rln "cache\|incremental\|mtime\|st_mtime" .` -- zero hits
outside this search itself). `RepositoryWriter.write()`'s `overwrite`
flag is a safety guard against clobbering hand-authored content, not a
change-detection mechanism -- every real call site already passes
`overwrite=True` and rewrites unconditionally.

This is exactly as unbuilt as the proposal states, and it is the
highest-leverage item on the whole list, for a specific reason: the
information needed to do it well already exists. `SemanticGraph` (via
`DependencyGraphStage`) already knows exactly what depends on what;
`context.topological_order` already knows the build order. Incremental
compilation is "diff the Canon since the last compile, walk the
existing dependency graph outward from what changed, only regenerate
those artifacts" -- the graph traversal is solved, the missing piece
is content-hash-based change detection plus a persisted
last-build-state to diff against (which itself has to be built
carefully to not violate Compiler Law #1's determinism guarantee for
a *full* `forge compile --clean` run).

## v0.28 "Plugin System": real groundwork exists, nothing is wired up

`numeria_forge.extensions` (checked directly: `extension.py`,
`loader.py`, `manager.py`, `hooks.py`, `hook_registry.py`,
`registries.py`, `context.py`) already implements almost exactly what
was proposed:

- `Extension` ABC (`name` + `register(context)`).
- `ExtensionLoader.discover()` -- entry-point-based discovery via
  Python's standard `importlib.metadata.entry_points(group=
  "numeria_forge.extensions")`, the same mechanism a real `forge
  install <plugin>` distribution story would sit on top of.
- `ExtensionManager` -- register/load installed extensions.
- `CompilerHookRegistry` + six `HookPoint`s (`AFTER_LOAD_MANIFEST`,
  `AFTER_REGISTER_ARTIFACTS`, `BEFORE_RENDER`, `AFTER_RENDER`,
  `BEFORE_PUBLISH`, `AFTER_PUBLISH`) -- lifecycle hooks an extension
  can attach to.
- `ForgeRegistries`/`ExtensionContext` -- lets a registering extension
  add artifact definitions, template roots, and validators.

None of it is wired up. Checked directly: zero references to
`ExtensionManager`, `CompilerHookRegistry`, or any `HookPoint` outside
the `extensions/` package itself -- not in `cli.py`, not in
`foundation_compiler.py`, nowhere. It is dead code today, in exactly
the same state the `Publisher[T]` ABC was in before v0.23.0 wired it
up. Two more things worth knowing before building on it: its six hook
points are named after the *legacy* per-`manifest.yaml` pipeline
stages (`LoadManifestStage`, `RegisterBuiltinArtifactsStage`,
`RenderTemplatesStage`, `PublishArtifactsStage`) -- there is no hook
point anywhere in the foundation-wide pipeline (Canon load, validation,
knowledge model, lesson/curriculum compilation, or the new v0.23
package publishing). A real v0.28 needs new hook points for that
pipeline before extensions can do anything with the parts of Forge
that actually matter today. The real work here is two-thirds
"wire up and add hook points for the real pipeline," one-third
"build a `forge install` distribution/registry story" -- not building
a plugin architecture from scratch.

## v0.29 "Studio Integration": the two systems don't talk yet

Checked directly: `apps/studio/backend`'s Python code (`app/main.py`,
`app/services/world_service.py`, `app/services/creator_service.py`,
`app/routers/*.py`) has zero imports of `numeria_forge` anywhere
except one pre-existing, currently-uncommitted test file
(`app/routers/test.py`) that exercises the old manifest compiler in
isolation -- not through any live service path. Studio's backend reads
and writes Canon YAML directly via its own `world_service`/
`creator_service` layer; it never invokes `FoundationCompiler` at all,
watch mode or otherwise. There is no websocket, no file watcher, no
compile-on-save anywhere in the backend today.

So "Studio edits -> compiler watches -> incremental compile -> live
preview" isn't missing one link (a watcher). It's missing the whole
chain: Studio has no path to the compiler in the first place. The
honest ordering is v0.27 first (there is no point building a live
watcher that triggers a full, several-second rebuild on every
keystroke-adjacent edit), then a first real integration point
(Studio's backend calling `FoundationCompiler` at all, even
synchronously, on save), then a watcher, then incremental rebuilds,
then whatever "live preview" means for a compiler whose output today
is Markdown/YAML/JSON files, not a renderable scene.

## A related finding, worth a small housekeeping pass regardless of order

`governance/COMPILER_LAWS.md`'s Compiler Law #1 enforcement section
currently states, as a code-audit rule: "no module under
`numeria_forge` imports `datetime`/`time`... `uuid`/`random`/
`secrets`." This has been inaccurate since v0.19.0, which added
`import time` to `foundation_compiler.py` for `duration_seconds`
timing, and is now also inaccurate for `uuid`/`datetime` after
v0.23.0's `CompilationProvenance.compilation_id`/`compiled_at`. Both
are legitimate, narrowly-scoped exceptions -- both fields are already
excluded from every determinism comparison the same way
(`tests/integration/test_compiler_determinism.py`) -- but the
document's own enforcement text was never updated to say so
explicitly, the way it already does for the separate "`build/` is
never cleared" known gap. Worth a one-paragraph update to
`COMPILER_LAWS.md` regardless of which roadmap item ships next.

## Recommended sequencing, given the above

1. **v0.25, rescoped -- shipped.** Closed the two graph-bypass gaps
   (`PackageSelector`, `GenerateMissingAssetsStage`) rather than build
   a new layer. Small, bounded, immediately useful.
2. **v0.26, rescoped -- shipped.** Added `dependents`/`descendants`/
   `ancestors`/`impact_analysis` to `KnowledgeQuery`, and closed
   `CurriculumPlanner`'s graph-bypass gap. Did not force the three
   pipeline-order-constrained validators/stages onto the query
   surface -- see the v0.26 section above for why.
3. **v0.27, as proposed -- shipped.** Built on the graph traversal
   that already existed (`KnowledgeQuery.ancestors()`, v0.26.0) plus
   new content-hash change detection. Scoped to the two most
   entity-direct generation stages; curriculum and package publishing
   are deferred follow-ons.
4. **v0.28, rescoped**: wire up the existing (currently dead)
   extension system into the real foundation-wide pipeline, add hook
   points that actually matter, before investing in distribution
   (`forge install`).
5. **v0.29, reordered**: build the first Studio <-> Forge integration
   point at all (even a synchronous "compile on save" call), after
   v0.27 makes that cheap enough to be worth doing.
