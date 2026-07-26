# The Forge Compiler

The Forge Compiler is the engine that turns a Numeria Foundation's raw
knowledge base into validated, generated, published, and packaged
output. This document describes what it is made of and how a
compilation actually runs, as of v0.17.0 ("Knowledge Graph").

## The pipeline, end to end

At the root of a Foundation sits `numeria.yaml`: schema version, a
`foundation` block (id, name, version), a `knowledge_root` (normally
`knowledge/`), and a list of `package_workspaces` (package directories
the compiler should also process -- renamed from `workspaces:` in
v0.78.0 "Workspace Foundation" to free up the unqualified term
"workspace" for the new multi-tenant Canon entity type, see
WORKSPACE_FOUNDATION.md). `FoundationLoader` reads this file into a
`FoundationManifest`.

`FoundationCompiler.compile(foundation_root)` is the top-level entry
point:

```
numeria.yaml
    |
    v
Project Discovery         (FoundationLoader: manifest + package_workspaces)
    |
    v
Load Canon                 (LoadCanonStage)
    |
    v
Validate                   (ValidateCanonStage -- sixteen CanonValidators
                             as of the v0.21.0 "Canon Validator Registry"
                             follow-up: schema, relationship,
                             semantic, and educational-quality checks)
    |
    v
Resolve Dependencies        (DependencyGraphStage + TopologicalOrderStage,
                             v0.15.0 -- builds the graph, orders it,
                             fails the build on a dependency cycle)
    |
    v
Build Knowledge Model        (BuildKnowledgeModelStage, v0.16.0 --
                             wraps the Canon + SemanticGraph +
                             RelationshipOntology into one
                             CanonicalKnowledgeModel, queryable via
                             context.knowledge_model.query)
    |
    v
Publish Knowledge Graph      (PublishKnowledgeGraphStage, v0.17.0 --
                             exports the graph to build/graph/
                             knowledge.{json,yaml,graphml})
    |
    v
Generate Missing Assets      (GenerateMissingAssetsStage, v0.15.0 --
                             renders readme/character_card/
                             scene_production_card directly from
                             every Canon entity)
    |
    v
Compile Lessons              (CompileLessonsStage, v0.20.0 -- resolves
                             every Lesson's Concept/LearningObjective/
                             Scenes/Characters/Activities/Assessments
                             via KnowledgeQuery and queues lesson.md,
                             teacher-guide.md, worksheet.md,
                             practice-questions.md,
                             challenge-problems.md,
                             discussion-prompts.md (four added in
                             v0.43.0), and metadata.yaml; a Lesson
                             missing its Concept or LearningObjective
                             fails the build -- see LESSON_COMPILER.md)
    |
    v
Compile Curriculum           (CompileCurriculumStage, v0.22.0 --
                             "Curriculum Compiler, scoped core";
                             discovers every distinct grade_band among
                             Lesson entities, sequences and paces each
                             into a CurriculumPlan via
                             CurriculumPlanner, and queues
                             curriculum-plan.md / .yaml per band -- see
                             CURRICULUM_COMPILER.md)
    |
    v
Compile Books                 (CompileBooksStage, v0.70.0 -- "Book
                             Composition Pipeline"; for every Book
                             with a non-empty page_ids, resolves each
                             BookPage's Scene/SceneArtwork/
                             ArtworkTake/Narration/PageLayout via
                             KnowledgeQuery, composes them, and writes
                             book.html, pages/*.html, book.pdf, and
                             manifest.json directly to
                             build/books/<book_id>/ -- a Book with no
                             page_ids is silently skipped, not an
                             error; see BOOK_COMPOSITION_PIPELINE.md)
    |
    v
Compile Reels                 (CompileReelsStage, v0.75.0 -- "Reel
                             Composition Pipeline"; for every Reel
                             entity, resolves its underlying Book via
                             books.resolver.resolve_book() (not a
                             second graph walk), plus each page's
                             optional Narration -> VoiceLine ->
                             published VoiceTake, computes a real,
                             cumulative per-frame timeline from each
                             take's own duration_seconds, and writes
                             reel.html and manifest.json (plus copied
                             artwork/voice assets) directly to
                             build/reels/<reel_id>/ -- see
                             REEL_COMPOSITION_PIPELINE.md. A separate, opt-in `forge reel export` CLI action -- not a pipeline stage -- can then compile that manifest into a publishable MP4; it deliberately does not run as part of `forge compile` since video encoding costs seconds, not milliseconds, unlike every other stage here. See REEL_EXPORT_PIPELINE.md, v0.76.0)
    |
    v
Publish                     (PublishGeneratedAssetsStage writes those
                             to build/; PublishArtifactsStage writes
                             per-package manifest output next to each
                             manifest.yaml)
    |
    v
Publish Packages              (PublishPackagesStage, v0.23.0 --
                             "Multi-Package Publishing"; plans and
                             runs every package declared in
                             numeria.yaml's publishing.packages block
                             against the validated Canon, independent
                             of and alongside the legacy manifest.yaml
                             pipeline above -- see
                             MULTI_PACKAGE_PUBLISHING.md. A no-op when
                             no packages are declared.)
    |
    v
Package                      (write_build_reports writes
                             build/reports/{compile.json,
                             diagnostics.json, diagnostics.md} --
                             compile.json now also includes each
                             package's PackageResult and compile-wide
                             provenance)
    |
    v
Compilation Report
```

"Resolve Dependencies" in the target architecture is one conceptual
step; in code it's still the two separate v0.15.0 stages
(`DependencyGraphStage` builds the graph, `TopologicalOrderStage`
orders and cycle-checks it) documented individually below and in
`SEMANTIC_LAYER.md`, since they have distinct, independently useful
outputs (`context.semantic_graph` vs. `context.topological_order`).

Concretely, `FoundationCompiler.compile` does this:

1. Load `numeria.yaml` via `FoundationLoader` into a `FoundationManifest`.
2. Build one `CompilerContext` for the whole Foundation, with
   `build_directory` set to `foundation_root / "build"`.
3. Run `LoadCanonStage` against `manifest.knowledge_root` — this loads
   every `entity.yaml` under the knowledge root into a `Canon` object
   (see `CANON_MODEL.md`) and stores it on `context.loaded_canon`. As
   of v0.37.0 ("Parallel Compilation"), `FoundationCompiler.compile(parallel=True)`
   (`forge compile --parallel`) runs this stage's read+parse work
   across a thread pool instead of one file at a time -- output is
   identical either way (Compiler Law #1); see
   `docs/architecture/PARALLEL_COMPILATION.md` for the determinism
   argument and honest, measured performance results. As of v0.38.0
   ("Persistent Canon Caching"), `FoundationCompiler.compile(cache=True)`
   (`forge compile --cache`) additionally skips re-parsing any file
   whose exact byte content was already parsed in a previous `cache=True`
   compile, persisting a content-hash-keyed cache to
   `build/.forge-load-cache.json` -- see
   `docs/architecture/LOAD_CACHE.md`.
4. Run `ValidateCanonStage` — this runs the full Canon Validation Engine
   (all sixteen default validators, as of the v0.21.0 "Canon Validator
   Registry" follow-up) against `context.loaded_canon` and appends
   every resulting `Diagnostic` to `context.diagnostics`.
5. Run `DependencyGraphStage` — builds `context.semantic_graph` from
   `context.loaded_canon` (see `SEMANTIC_LAYER.md`).
6. Run `TopologicalOrderStage` — computes `context.topological_order`
   over whichever relationship types the ontology marks
   `acyclic: true` (`REQUIRES`, today). A cycle here appends an
   `ERROR` diagnostic instead of raising, so it's caught by the same
   gate as validation failures.
7. Run `BuildKnowledgeModelStage` (v0.16.0) — wraps `context.loaded_canon`,
   `context.semantic_graph`, and the ontology into one
   `CanonicalKnowledgeModel` on `context.knowledge_model`, without
   rebuilding the graph or re-reading the Canon (see
   `CANONICAL_KNOWLEDGE_MODEL.md`). Runs unconditionally, like steps 5
   and 6 — a Canon with validation errors or a dependency cycle still
   has a Canon and a graph worth querying.
8. Run `PublishKnowledgeGraphStage` (v0.17.0) — exports
   `context.knowledge_model`'s graph to `build/graph/knowledge.json`,
   `knowledge.yaml`, and `knowledge.graphml`. Also unconditional, same
   reasoning as step 7.
9. If `context.success` is `False` at this point (any diagnostic is an
   `ERROR` — from validation *or* from a dependency cycle), generation
   and publishing are skipped entirely: `package_results` stays empty,
   `context.published_packages` stays empty (v0.23.0 — a package can
   only be planned and run against an already-valid Canon), and
   nothing is written to `build/` except the graph export (step 8) and
   the reports (step 16 below still runs, so
   `build/reports/diagnostics.md` explains why).
   **Only a valid, acyclic Canon proceeds to generation.**
10. Otherwise: run `GenerateMissingAssetsStage` — renders `readme` (and
    `character_card` for Characters, `scene_production_card` for Scenes)
    directly from every non-relationship Canon entity into
    `context.generated_assets`.
11. Run `CompileLessonsStage` (v0.20.0) — resolves every Lesson
    entity's dependency graph (Concept, LearningObjective, Scenes,
    Characters, Activities, Assessments, prerequisite Concepts) via
    `context.knowledge_model.query`, and, for every Lesson that
    resolves without an ERROR, queues `lesson.md`, `teacher-guide.md`,
    `worksheet.md`, `practice-questions.md`, `challenge-problems.md`,
    `discussion-prompts.md` (the four hand-authored-content artifacts
    added in v0.43.0 -- "Lesson Content Generation"), and
    `metadata.yaml` onto `context.generated_assets` alongside whatever
    step 10 already queued. A Lesson missing its Concept or
    LearningObjective is skipped (not published) but still contributes
    its diagnostics to `context.diagnostics` — see
    `LESSON_COMPILER.md` for the full design and the "no orphan
    lessons allowed" rule.
12. Run `CompileCurriculumStage` (v0.22.0) — discovers every distinct
    `grade_band` value present among Lesson entities and, for each,
    runs `CurriculumPlanner` (sequencing via `context.topological_order`,
    pacing via `curriculum.pacing`) to produce a `CurriculumPlan`. A
    band whose plan succeeds gets `curriculum-plan.md` and
    `curriculum-plan.yaml` queued onto `context.generated_assets`; a
    band Forge can't resolve (unknown/unloadable grade band) is
    skipped, its ERROR diagnostic still contributing to
    `context.diagnostics` — see `CURRICULUM_COMPILER.md`.
13. Run `PublishGeneratedAssetsStage` — writes every one of those
    artifacts under `context.build_directory`, routed into
    `canon/`, `stories/`, `lessons/`, `curriculum/`, or `assessments/`
    by entity type or, for curriculum plans, by grade-band slug (see
    "The `build/` output layout" below).
13a. Run `PublishPackagesStage` (v0.23.0) — reads
    `manifest.publishing.packages` (empty for any Foundation without a
    `publishing:` block; a no-op in that case) and, for each declared
    package, plans it (`PackagePlanner`: selects Canon entities,
    resolves publishers, checks PKG001-PKG007) and, if planning
    succeeded, executes it (`PackageExecutor`: runs each publisher,
    checksums every artifact, checks PKG009-PKG011). One
    `PackageResult` per declared package — including disabled
    (`skipped`) and planning-failed (`failed`) ones — lands on
    `context.published_packages`; every `ERROR`/`WARNING` diagnostic
    from planning and execution is folded into `context.diagnostics`
    alongside every other stage's findings. See
    `MULTI_PACKAGE_PUBLISHING.md` for the full design.
14. Walk every package workspace listed in `numeria.yaml`'s
    `package_workspaces:`, and for each
    `manifest.yaml` found, run a per-package `Compiler` with
    `LoadManifestStage`, `RegisterBuiltinArtifactsStage`,
    `RenderTemplatesStage`, and `PublishArtifactsStage` (writing
    output next to that `manifest.yaml`), producing its own
    `CompilerContext` per package (collected as `package_results` —
    note this is the *legacy* per-`manifest.yaml` package system,
    distinct from `context.published_packages` above).
15. Build a `CompilationReport` from the foundation-wide context
    (every diagnostic accumulated across steps 4-6 and 13a), including
    `graph_statistics` computed from `context.knowledge_model`
    (v0.17.0), `packages` (from `context.published_packages`, v0.23.0),
    and `provenance` (a fresh `CompilationProvenance` — project/forge/
    schema versions plus a `compilation_id`/`compiled_at` pair, always
    built regardless of whether any packages are declared, v0.23.0),
    via `CompilationReport.from_context`.
16. **Package**: call `write_build_reports(context.build_directory,
    report)`, writing `build/reports/compile.json`,
    `diagnostics.json`, and `diagnostics.md` — always, whether or not
    the build succeeded.
17. Return a `FoundationCompilationResult` wrapping the foundation-wide
    context, the report, and the tuple of (legacy) package results.

Before v0.15.0, generation "legitimately compiled zero packages
against real content" because the real Canon (`entity.yaml`, IDs like
`NUM-CHR-000001`) and the manifest-driven package system (`manifest.yaml`,
IDs like `numeria:character:derivative`) were two disjoint identity
schemes, and only the latter had a generation path. `GenerateMissingAssetsStage`
closes that gap by rendering directly from Canon entities instead of
requiring every entity to also have a hand-authored manifest -- `forge
compile` against the real Foundation now reports 50 assets generated
(53 published, including the graph export) as of the current
123-entity knowledge base -- including the 3 lesson.md/teacher-guide.md/
metadata.yaml files `CompileLessonsStage` adds per Lesson (v0.20.0) and
the 2 curriculum-plan.md/curriculum-plan.yaml files `CompileCurriculumStage`
adds per discovered grade band (v0.22.0; the real Canon's one Lesson
is tagged `Early`, so exactly one band's worth ships today) -- still
`0 package(s) compiled` (no hand-authored `manifest.yaml` exists in the
real repo today), and `Build succeeded`.

## The stage abstraction

Every step of a compilation is a `CompilerStage`: a class with a `name`
property and an `execute(context: CompilerContext) -> CompilerContext`
method that mutates the shared context and returns it. `Compiler` is
just an ordered list of stages run against one context:

```python
class Compiler:
    def __init__(self, stages: list[CompilerStage]) -> None: ...
    def compile(self, target: CompilerContext | Path) -> CompilerContext:
        context = self._resolve_context(target)
        for stage in self._stages:
            stage.execute(context)
        return context
```

`compile()` accepts either an existing `CompilerContext` or a bare
`Path` (in which case it builds a fresh context with that path as both
`project_root` and `source_directory`). It always returns the same
mutated context it received or built — never a different object — so
callers can inspect `context.artifacts`, `context.diagnostics`, and
`context.success` afterward.

Stages shipped today: `LoadCanonStage`, `ValidateCanonStage`,
`DependencyGraphStage`, `TopologicalOrderStage`,
`BuildKnowledgeModelStage`, `PublishKnowledgeGraphStage`,
`GenerateMissingAssetsStage`, `CompileLessonsStage` (v0.20.0),
`CompileCurriculumStage` (v0.22.0), `PublishGeneratedAssetsStage`,
`PublishPackagesStage` (v0.23.0), `LoadManifestStage`,
`RegisterBuiltinArtifactsStage`, `RenderTemplatesStage`,
`PublishArtifactsStage`, `PublishCharactersStage` (not currently wired
into `FoundationCompiler` -- nothing populates `context.characters` in
that pipeline).

## CompilerContext

`CompilerContext` is the single mutable object threaded through every
stage. The fields that matter most:

- `project_root` / `source_directory` — where this compilation is
  rooted; `source_directory` defaults to `project_root` if not given.
- `build_directory` — set by `FoundationCompiler` to
  `foundation_root / "build"`; where `PublishGeneratedAssetsStage` and
  `write_build_reports` write.
- `loaded_canon` — the `Canon` object populated by `LoadCanonStage`.
- `diagnostics: list[Diagnostic]` — every diagnostic recorded by any
  stage.
- `artifacts` — per-package, manifest-driven output
  (`RenderTemplatesStage` → `PublishArtifactsStage`).
- `generated_assets` / `published_assets` — foundation-wide,
  Canon-driven output (`GenerateMissingAssetsStage` →
  `PublishGeneratedAssetsStage`). `published_assets` holds
  `PublishResult` objects (publisher name, path, media type), the same
  type `PublishCharactersStage` already used.
- `semantic_graph` / `topological_order` (v0.15.0) — populated by
  `DependencyGraphStage` and `TopologicalOrderStage` respectively.
  Typed loosely (`Any` / a bare `tuple[str, ...]`), matching
  `loaded_canon`'s existing style, rather than importing
  `numeria_forge.semantics.SemanticGraph` into `CompilerContext`.
- `published_packages` (v0.23.0) — populated by `PublishPackagesStage`.
  One `packaging.result.PackageResult` per package declared in
  `numeria.yaml`'s `publishing.packages` block; empty when none are
  declared. Typed loosely (`tuple[Any, ...]`) for the same reason as
  `semantic_graph`/`knowledge_model` above. Distinct from `artifacts`
  (the legacy, manifest.yaml-driven package output) — see
  `MULTI_PACKAGE_PUBLISHING.md`.
- `knowledge_model` (v0.16.0) — populated by `BuildKnowledgeModelStage`;
  a `CanonicalKnowledgeModel` wrapping `loaded_canon` + `semantic_graph`
  + the ontology behind one stable `query` API (see
  `CANONICAL_KNOWLEDGE_MODEL.md`). Typed loosely (`Any`), same
  reasoning as `semantic_graph` above.
- `context.success` — `True` only when no diagnostic in
  `context.diagnostics` has `Severity.ERROR`. This is the single
  source of truth a caller checks to know whether a compilation
  succeeded.

## Diagnostics

`Diagnostic` (severity, code, message, optional location) and
`Severity` (`INFO` / `WARNING` / `ERROR`) live in
`numeria_forge.diagnostics` — a neutral module with no dependency on
either the domain or compiler layers. Both the Canon Validation Engine
and the Compiler import this same type, so a diagnostic produced by a
`CanonValidator` and one produced by a compiler stage look identical
and can be reported together without translation.

As of v0.35.0 ("Diagnostics"), `code` is a stable, per-*finding*
identifier for every default Canon validator, not just a per-validator
one — see `docs/architecture/DIAGNOSTIC_CODES.md` for the full catalog
and `docs/architecture/DIAGNOSTICS.md` for why this changed. Both
`CanonValidationReport` (`forge validate`) and `CompilationReport`
(`forge compile`) also now carry a `validator_summaries`/
`category_summary()` breakdown and render it in their human-readable
text output (previously computed but only visible via `--json`, and
only on the validate-side report).

## ValidateCanonStage

`ValidateCanonStage` is the compiler-side integration point for the
Canon Validation Engine (full detail in `CANON_MODEL.md`). It requires
`context.loaded_canon` to already be populated (raises `RuntimeError`
otherwise — always run `LoadCanonStage` first), wraps it in a
`ValidationContext`, runs each configured `CanonValidator` (the default
set of twenty from `create_default_canon_validators()` unless
overridden -- see `CANON_MODEL.md`, `CANON_VALIDATOR.md`, and
`VALIDATION_HARDENING.md` for how that set grew), extends
`context.diagnostics` with every result's diagnostics, and (v0.35.0)
also builds `context.validator_summaries` from the same results, so
`CompilationReport` can report the identical per-validator/per-category
breakdown `CanonValidationReport` has had since v0.21.0.

## DependencyGraphStage and TopologicalOrderStage

Integrate the Semantic Layer (`numeria_forge.semantics` — full detail
in `SEMANTIC_LAYER.md`) into the compiler pipeline, running right after
`ValidateCanonStage`:

- `DependencyGraphStage` requires `context.loaded_canon` (raises
  `RuntimeError` otherwise) and builds `context.semantic_graph` — one
  node per non-relationship entity, one edge per relationship entity.
  It does not validate anything itself.
- `TopologicalOrderStage` requires `context.semantic_graph` (raises
  `RuntimeError` otherwise). It loads the ontology, restricts to
  whichever relationship types are marked `acyclic: true` (`REQUIRES`,
  today), and computes `context.topological_order`. If that subgraph
  has a cycle, it appends an `ERROR` diagnostic (code
  `canon.semantics.dependency-cycle`) to `context.diagnostics` instead
  of raising — so a dependency cycle blocks `FoundationCompiler` from
  generating output via the same `context.success` gate Canon
  validation failures use, without needing its own separate check.
  A missing or malformed ontology file is treated the same as "nothing
  to order" (empty `topological_order`, no diagnostic) rather than
  duplicating `RelationshipValidator`'s diagnostic for the same file.

This means dependency-cycle detection happens on every `forge compile`
run unconditionally — independent of whether
`DependencyGraphValidator` (the semantics package's own
`CanonValidator`) has also been added to the Canon Validation Engine's
default validator set, which, as of v0.21.0, it has (see
`CANON_VALIDATOR.md`) -- so a cycle is now reported twice, once by
`TopologicalOrderStage` directly and once by `ValidateCanonStage`
running `DependencyGraphValidator`. Both diagnostics carry the same
`canon.semantics.dependency-cycle` code; this is intentional
redundancy, not a bug -- `TopologicalOrderStage`'s check can never be
disabled (it's load-bearing for `context.topological_order`), so a
duplicate from the now-default validator is harmless.

`context.topological_order` is computed but not yet consumed by
anything downstream (e.g. generating in dependency order) -- it's
available on the context for a future stage to use.

## BuildKnowledgeModelStage

Wraps `context.loaded_canon`, `context.semantic_graph`, and the
ontology into one `CanonicalKnowledgeModel` on `context.knowledge_model`
(full detail in `CANONICAL_KNOWLEDGE_MODEL.md`). Requires both
`LoadCanonStage` and `DependencyGraphStage` to have already run (raises
`RuntimeError` otherwise); reuses both rather than rebuilding the
graph or re-reading the Canon from disk. Loading the ontology is
fail-open the same way `TopologicalOrderStage` is: a missing or
malformed `ontology/relationship-types.yaml` falls back to an empty
`RelationshipOntology` rather than raising, since
`RelationshipValidator` already reports that as a diagnostic
elsewhere.

Runs unconditionally, not gated on `context.success` -- a Canon with
validation errors or an unresolved dependency cycle still has a Canon
and a graph worth querying. `context.knowledge_model.query` is the
stable API downstream consumers (the compiler itself, Numeria Studio,
AI generators) use to ask things like "everything Concept X requires"
or "which Lessons teach Concept Y" without walking `SemanticGraph` or
`Canon` directly.

## PublishKnowledgeGraphStage

Exports `context.knowledge_model`'s graph to `build/graph/`, in three
formats (`numeria_forge.knowledge.export`): `knowledge.json`,
`knowledge.yaml` (the same data, both formats built from one shared
`to_dict()`), and `knowledge.graphml` (hand-written XML, no new
dependency -- for graph-analysis tools that expect the GraphML
standard). Requires `context.knowledge_model` (raises `RuntimeError`
otherwise -- run `BuildKnowledgeModelStage` first). Runs
unconditionally, same reasoning as `BuildKnowledgeModelStage`: even an
invalid or cyclic Canon has a graph worth exporting for inspection.
All three files are deterministic (nodes sorted by id, edges sorted by
`(type, id)`) -- Compiler Law #1 holds for graph exports too, verified
by `tests/integration/test_compiler_determinism.py`.

## GenerateMissingAssetsStage

Renders default output directly from Canon entities, closing the
generation gap described above. As of v0.25.0 ("Graph-Driven
Compilation"), requires `context.knowledge_model` in addition to
`context.loaded_canon` (raises `RuntimeError` otherwise -- run
`BuildKnowledgeModelStage` first, same contract `CompileLessonsStage`
already followed) and resolves entities via
`context.knowledge_model.query.non_relationships()` rather than
`context.loaded_canon.non_relationships()` directly -- see "The
KnowledgeQuery refactor (v0.25.0)" below. As of v0.27.0 ("Incremental
Compilation"), an entity whose id isn't in
`context.incremental_affected_entity_ids` (when that's not `None`) is
skipped entirely -- see `docs/architecture/INCREMENTAL_COMPILATION.md`.
For every entity returned that isn't skipped:

- Always renders the builtin `readme` artifact.
- Characters additionally get `character_card`.
- Scenes additionally get `scene_production_card` (v0.46.0 -- "Story
  Experience Expansion").
- Shot/Page/Asset/Sequence entities additionally get
  `production_element` (v0.48.0 -- "Production Planning Canon"; see
  `docs/architecture/PRODUCTION_PLANNING_CANON.md`).
- The template context is a plain dict, not the entity's raw data —
  `{"id", "type", "title", "slug"}` for every entity type (`title`
  falls back to `name` then `id`, and `slug` falls back to `id`, so
  rendering never fails on Jinja2's `StrictUndefined` for the majority
  of the real Canon that predates Canon Law #1's slug requirement).
  As of v0.44.0 ("Animation Canon"), Character entities get a much
  richer view merged in on top of those four base keys -- personality,
  symbol, visual_design, signature_abilities, weaknesses, catchphrases,
  teaching_objectives, artwork_prompt, voice_and_dialogue_style, and
  the seven Animation Canon dimensions (walk_cycle, expressions,
  gestures, voice_timing, signature_entrance, transformation,
  visual_effects) -- so `character_card` finally renders real Canon
  data instead of the static placeholder prose it shipped with at
  v0.15.0. `readme` is unaffected: it only ever reads the four base
  keys, and Jinja templates simply don't look at keys they don't
  reference, so the richer view is harmless for it. See
  `_entity_view` in `generate_missing_assets.py`.
- As of v0.46.0 ("Story Experience Expansion"), Scene entities
  similarly get a richer view: seven hand-authored production fields
  (emotional_beat, dialogue_objective, visual_action, animation_cues,
  misconception_addressed, transition_to_lesson, video_adaptation)
  read directly off the Scene's own Canon data, plus three
  graph-resolved fields -- characters_present, concepts_taught, and
  setting -- read via `context.knowledge_model.query.related()` off
  the FEATURES_CHARACTER/INTRODUCES_CONCEPT/OCCURS_AT relationships
  every Scene already carries (the same `KnowledgeQuery` surface
  `lessons/resolver.py` uses, not a new graph traversal), plus the
  Lesson that `USES_SCENE` this Scene (incoming direction), if any.
  `_entity_view` now takes an optional `query: KnowledgeQuery | None`
  parameter for this reason -- `execute()` always passes
  `context.knowledge_model.query`; the parameter defaults to `None`
  only so the function stays easy to call without a full compiler
  context. `readme` and `character_card` are unaffected for the same
  reason as above.
- As of v0.48.0 ("Production Planning Canon"), Shot/Page/Asset/
  Sequence entities get their own type-specific view, each resolving
  its graph-connected fields the same way -- Shot resolves its parent
  Scene (`HAS_SHOT`, incoming), focus Character (`FOCUSES_ON`),
  Sequence (`PART_OF_SEQUENCE`); Page resolves its parent Scene
  (`HAS_PAGE`, incoming); Asset resolves every Shot/Page that
  references it (`USES_ASSET`, incoming); Sequence resolves its parent
  Scene (`HAS_SEQUENCE`, incoming) and every Shot grouped into it
  (`PART_OF_SEQUENCE`, incoming, sorted by `shot_number`). See
  `docs/architecture/PRODUCTION_PLANNING_CANON.md` for the full field
  reference.
- Only the `readme`/`character_card`/`scene_production_card` templates
  (`domain.artifacts.create_builtin_registry`) are rendered here —
  this stage has no Lesson-specific output of its own. As of v0.20.0,
  `CompileLessonsStage` (below) runs immediately after this one and
  adds the dedicated `lesson_body`/`teacher_guide` templates for
  Lesson entities specifically; Assessment still has no dedicated
  template.
- **v0.20.0 packaging fix:** templates now ship inside the installed
  package (`numeria_forge/templates/`, declared as package data in
  `pyproject.toml`) and are located via `importlib.resources`
  (`FoundationCompiler._resolve_template_root`'s default), rather than
  resolved relative to the *target* project's directory. Before this
  fix, the default path only ever existed for this one monorepo
  checkout — `forge compile` on any standalone project created by
  `forge init` elsewhere raised an unhandled `TemplateNotFound` the
  moment it had one real entity to generate output for. See
  `tests/compiler/test_foundation_compiler.py::test_compile_works_standalone_with_no_template_root_override`
  and `tests/test_cli_compile.py`, which exercise exactly the
  previously-broken scenario.

Each rendered `Artifact`'s `destination` already encodes where
`PublishGeneratedAssetsStage` will write it:
`<bucket>/<type>/<id-or-id-slug>/<filename>`, where `<bucket>` is
`canon`, `stories`, `lessons`, `assessments`, or `production` (see
below).

## CompileLessonsStage (v0.20.0)

Runs immediately after `GenerateMissingAssetsStage`, still gated by
the same `if context.success:` block. For every Lesson entity in
`context.loaded_canon.by_type("Lesson")`:

- Resolves it via `numeria_forge.lessons.resolve_lesson(lesson,
  context.knowledge_model.query)` — a thin composition of existing
  `KnowledgeQuery.related()`/`prerequisites_of()` calls, not a new
  graph traversal layer. Requires `context.loaded_canon` and
  `context.knowledge_model` (raises `RuntimeError` otherwise, the same
  contract every other stage here follows).
- If the Lesson is missing its Concept (`TEACHES_CONCEPT`) or its
  LearningObjective (`TEACHES_OBJECTIVE`), that's an ERROR-severity
  diagnostic and the Lesson is not published — "no orphan lessons
  allowed." A missing Scene (`USES_SCENE`) is only a WARNING; not
  every Lesson needs a story context.
- Every diagnostic is appended to `context.diagnostics` regardless of
  outcome, so a broken Lesson still surfaces in the Compilation
  Report even though nothing is published for it.
- For a Lesson that resolves cleanly, queues `lesson.md`,
  `teacher-guide.md`, `worksheet.md`, `practice-questions.md`,
  `challenge-problems.md`, and `discussion-prompts.md` (six
  `ArtifactDefinition`s in `domain.artifacts.builtin` -- the first two
  from v0.20.0, the other four from v0.43.0 -- "Lesson Content
  Generation"), and `metadata.yaml` (written directly via
  `yaml.safe_dump`, not templated) onto `context.generated_assets` —
  published by the very next stage exactly like
  `GenerateMissingAssetsStage`'s output.

See `docs/architecture/LESSON_COMPILER.md` for the full design,
including why this scoped-down core exists instead of the original
nine-output-file proposal, and how the compiler is kept free of any
AI dependency by construction (Compiler Law #1).

As of v0.27.0 ("Incremental Compilation"), `resolve_lesson()` still
runs for *every* Lesson regardless of
`context.incremental_affected_entity_ids` -- diagnostics are never
skipped -- but the render-and-queue step below it is skipped for a
Lesson that resolved successfully and isn't in the affected set. See
`docs/architecture/INCREMENTAL_COMPILATION.md`.

## CompileCurriculumStage (v0.22.0)

Runs immediately after `CompileLessonsStage`, still gated by the same
`if context.success:` block. Discovers every distinct `grade_band`
value present among Lesson entities (there is no separate "which
grades does this Foundation teach" declaration to read instead), and
for each one:

- Runs `CurriculumPlanner.plan(query, context.topological_order,
  grade_band)` — sequences that band's Lessons by their taught
  Concept's position in `context.topological_order` and paces them
  into weeks (`curriculum.pacing`, default 225 minutes/week). As of
  v0.26.0 ("Unified Semantic API"), `plan()` takes only `query` --
  previously also took a raw `canon: Canon` alongside it, purely to
  call `canon.by_type("Lesson")`/`canon.root`, which
  `query.entities_of_type("Lesson")`/`query.canon.root` already
  cover -- the same graph-bypass gap v0.25.0 closed for
  `PackageSelector`/`GenerateMissingAssetsStage`, closed here for
  curriculum planning specifically.
- If the plan fails — in practice, only a Lesson dependency ERROR
  from `resolve_lesson` — the band is skipped entirely, "no orphan
  curricula allowed," the same standard applied to Lessons above,
  with its ERROR diagnostic still contributing to
  `context.diagnostics`. A band merely undeclared in
  `knowledge/curriculum/grade-bands.yaml` (or an unloadable catalog)
  is advisory only — WARNING, not ERROR — and still publishes; see
  `CURRICULUM_COMPILER.md` for why the catalog isn't load-bearing.
- For a band that resolves, queues `curriculum-plan.md` (human-readable)
  and `curriculum-plan.yaml` (structured) onto `context.generated_assets`,
  published by the very next stage exactly like `CompileLessonsStage`'s
  output.

See `docs/architecture/CURRICULUM_COMPILER.md` for the full design,
including the v0.22 gap analysis and why standards mapping,
differentiation, rubrics, and Units are explicitly deferred.

## PublishArtifactsStage

Writes `context.artifacts` to disk. Previously wrote
`artifact.destination` (a relative path like `"README.md"`) directly,
which resolved against the process's current working directory rather
than the package being compiled — effectively a no-op in practice,
since nothing exercised it. As of v0.15.0 it resolves each destination
against a base directory: an explicit `output_directory` constructor
argument, else `context.output_directory`, else
`context.source_directory`, else `context.project_root`. Defaults to
overwriting existing files (`overwrite=True`), since re-running
`forge compile` should regenerate output, not fail on a second run.

## PublishGeneratedAssetsStage

The `GenerateMissingAssetsStage` counterpart to `PublishArtifactsStage`:
writes `context.generated_assets` under `context.build_directory`
instead of a package directory, and always appends a `PublishResult`
(publisher `"publish-generated-assets"`) to `context.published_assets`.
Also always overwrites — `build/` is treated as a fully disposable,
regenerated-every-run directory, unlike hand-authored `knowledge/` or
`packages/` content.

## PublishPackagesStage (v0.23.0)

Runs immediately after `PublishGeneratedAssetsStage`, still gated by
the same `if context.success:` block, and immediately before the
legacy per-`manifest.yaml` loop. Constructed with three things
`FoundationCompiler` already has in hand:
`manifest.publishing.packages` (empty for any Foundation without a
`publishing:` block), `manifest.publishing.output_root`, and
`template_root` (for the `"markdown"` publisher type's `TemplateRenderer`).

A no-op when `packages` is empty — the common case for every
Foundation today. Otherwise:

1. `PackagePlanner.plan(...)` validates every declared package against
   `context.loaded_canon` and `PublisherTypeRegistry`, producing a
   `PackagePlan` for each package that's safe to run, plus which
   packages were skipped (`enabled: false`) and which failed planning
   outright (PKG001-PKG007).
2. `PackageExecutor.execute(plan, ...)` runs each planned package's
   publishers in declared order, honoring its `PackagePolicy.on_error`
   (`"fail-fast"`, the default, or `"continue"`), and returns one
   `PackageResult` (status, `ArtifactRecord`s with checksums,
   diagnostics).
3. One `PackageResult` — covering every declared package, not just the
   ones that ran — lands on `context.published_packages`, ordered to
   match manifest declaration order. Every planning-time and
   execution-time `ERROR`/`WARNING` diagnostic is folded into
   `context.diagnostics`, exactly like every other stage's findings —
   this is what makes a required package failure turn
   `context.success` (and therefore the eventual `CompilationReport.
   success`) `False`, with no special-casing anywhere else in the
   pipeline.

Selects Canon entities via `PackageSelector` over
`context.knowledge_model.query.non_relationships()` (as of v0.25.0 --
previously `context.loaded_canon.non_relationships()` directly, see
below), independent of whatever `GenerateMissingAssetsStage`/
`CompileLessonsStage`/`CompileCurriculumStage` already queued — a
package's output is not derived from `build/canon|lessons|curriculum/...`,
it's derived from the Canon itself. As of v0.25.0 this stage requires
`context.knowledge_model` rather than only `context.loaded_canon`
(raises `RuntimeError` otherwise), so it now has an implicit ordering
dependency on `BuildKnowledgeModelStage` having run — already
guaranteed, since `BuildKnowledgeModelStage` runs unconditionally at
step 7 of `compile()`, before the `if context.success:` gate this
stage lives inside.

See `docs/architecture/MULTI_PACKAGE_PUBLISHING.md` for the full
design: the `publishing:` manifest schema, the three builtin publisher
types (`"yaml"`, `"markdown"`, `"json-index"`), the PKG001-PKG011
diagnostic table, the four-state package status model, and every
deliberate deviation from the governing spec's literal text.

## The KnowledgeQuery refactor (v0.25.0 "Graph-Driven Compilation")

Before v0.25.0, two components resolved Canon entities two different
ways: most stages (`CompileLessonsStage`, `CompileCurriculumStage`)
already went through `context.knowledge_model.query`, but
`GenerateMissingAssetsStage` and `packaging.selector.PackageSelector`
(and by extension `PackagePlanner`/`PublishPackagesStage`, which call
it) walked `context.loaded_canon`/a raw `Canon` directly. Both paths
returned the same entities in practice -- `Canon.non_relationships()`
and `KnowledgeQuery.non_relationships()` are equivalent -- but it meant
there wasn't one single, uniform place every stage asked "give me the
Canon's entities."

v0.25.0 closes that gap without adding a new layer:

- `KnowledgeQuery.non_relationships()` -- a new one-line passthrough to
  `Canon.non_relationships()`, added purely so `KnowledgeQuery` covers
  every lookup `PackageSelector`/`GenerateMissingAssetsStage` needed.
- `PackageSelector.select()` now takes a `KnowledgeQuery` instead of a
  `Canon`.
- `PackagePlanner.plan()`/`_plan_one()` now take a `query:
  KnowledgeQuery` keyword instead of `canon: Canon`.
- `PublishPackagesStage.execute()` now requires
  `context.knowledge_model` (not just `context.loaded_canon`) and
  passes `context.knowledge_model.query` through to the planner.
- `GenerateMissingAssetsStage.execute()` now also requires
  `context.knowledge_model` and iterates
  `context.knowledge_model.query.non_relationships()`.

Both stages already only ever run inside `compile()`'s `if
context.success:` block, which is always reached after
`BuildKnowledgeModelStage` (step 7, unconditional) has already run --
so this tightened prerequisite changes nothing about real compiler
behavior, only what a stage is allowed to assume about `context` when
tested in isolation. See `docs/architecture/ROADMAP_GAP_ANALYSIS.md`'s
v0.25 section for the gap this closes and why it was scoped this way
rather than as a new semantic layer.

## Extensions (v0.28.0 "Extension System")

`FoundationCompiler` accepts `extensions: Sequence[Extension] = ()` and
`discover_extensions: bool = True`. At the start of every `compile()`
call it registers those explicit extensions, then (if
`discover_extensions`) auto-discovers every package installed under
the `numeria_forge.extensions` entry-point group
(`numeria_forge.extensions.ExtensionLoader`, backed by
`importlib.metadata.entry_points`) -- registration failures become an
`extensions.registration-error` WARNING diagnostic rather than
crashing the compile. `context.loaded_extensions` records the names
that registered successfully.

Registered extensions can then react to six `HookPoint`s fired at
specific moments in the pipeline above: `AFTER_LOAD_CANON`,
`AFTER_VALIDATE_CANON`, `AFTER_BUILD_KNOWLEDGE_MODEL`,
`BEFORE_GENERATE`, `AFTER_GENERATE`, and `AFTER_COMPILE` (the latter
fires even on a failed compile). A hook that raises becomes an
`extensions.hook-error` WARNING diagnostic and never blocks any other
hook, at that point or a later one, from running.

This revives a package (`numeria_forge.extensions`) that already
existed but that nothing in the real compiler pipeline ever called --
see `docs/architecture/EXTENSION_SYSTEM.md` for the full design, the
six legacy (still-unwired) `HookPoint`s this leaves untouched, what's
deferred, and a real, separately pip-installable reference extension
(`packages/forge-summary-extension/`) proving entry-point discovery
end to end. Default behavior (no extensions installed or passed) is
unchanged from every prior version.

v0.39.0 -- "Plugin API v1": `CompilerStage`, `CanonValidator`,
`Publisher`, `Artifact`/`ArtifactDefinition`/`ArtifactRegistry`, and
`Extension`/`ExtensionContext`/`HookPoint` are now formally frozen and
re-exported from a single blessed import surface,
`numeria_forge.api` -- see `docs/architecture/PLUGIN_API.md` for the
full contract and its change policy. Nothing above changed behavior;
this only adds a documented, tested compatibility promise on top of
interfaces that already existed.

## The `build/` output layout

```
build/
    reports/
        compile.json
        diagnostics.json
        diagnostics.md
    graph/
        knowledge.json
        knowledge.yaml
        knowledge.graphml
    canon/
        <type>/<id-or-id-slug>/README.md
        character/<id-or-id-slug>/{README.md,CHARACTER_CARD.md}
    stories/
        scene/<id>/README.md
        book/<id>/README.md
    lessons/
        lesson/<id>/README.md
    production/
        shot/<id-or-id-slug>/{README.md,PRODUCTION_ELEMENT.md}
        page/<id-or-id-slug>/{README.md,PRODUCTION_ELEMENT.md}
        asset/<id-or-id-slug>/{README.md,PRODUCTION_ELEMENT.md}
        sequence/<id-or-id-slug>/{README.md,PRODUCTION_ELEMENT.md}
    curriculum/
        <grade-band-slug>/
            curriculum-plan.md
            curriculum-plan.yaml
    assessments/
        assessment/<id>/README.md
```

`graph/` (v0.17.0) is written by `PublishKnowledgeGraphStage` and
always present, even when the rest of generation is skipped due to a
validation failure -- see "PublishKnowledgeGraphStage" above.

`curriculum/` (v0.22.0) is written by `CompileCurriculumStage`, one
subdirectory per distinct `grade_band` found among Lesson entities,
slugified (lowercased, spaces to hyphens) -- e.g. a Lesson tagged
`grade_band: Early` lands under `curriculum/early/`.

Routing is by entity type
(`compiler.stages.generate_missing_assets.TYPE_DIRECTORY_BY_ENTITY_TYPE`):
`Lesson` -> `lessons/`, `Assessment` -> `assessments/`, `Scene` and
`Book` -> `stories/` (the real Canon has no literal "Story" entity
type; Scene and Book are the closest narrative-adjacent types, so
they're mapped there to match the target layout), `Shot`/`Page`/
`Asset`/`Sequence` -> `production/` (v0.48.0 -- these are the
medium-specific production plan below Scene, routed to their own
bucket rather than folded into `stories/`), everything else ->
`canon/`.

**No `website/` directory is produced.** The target layout sketches
one, but nothing in this codebase generates a static site --
fabricating an empty directory would misrepresent that as done.

## FoundationCompilationResult: the compiler's artifacts

`FoundationCompiler.compile()` returns one `FoundationCompilationResult`
-- the top-level, caller-facing object. It wraps `context` (the raw,
mutable `CompilerContext` every stage wrote into) and
`package_results` (one `CompilerContext` per compiled package), but
callers shouldn't need to dig into `context` for the two things a
compilation actually *produces*:

- **`.report`** — the `CompilationReport` (diagnostics, counts,
  success/failure), pre-existing since v0.14.0.
- **`.knowledge_model`** — the `CanonicalKnowledgeModel` (v0.16.0),
  built by `BuildKnowledgeModelStage`. `None` only if compilation never
  reached that stage.

`result.context.loaded_extensions` (v0.28.0) is a `tuple[str, ...]` of
every extension that registered successfully this compile -- empty
when none are installed or passed. Not (yet) promoted to its own
`FoundationCompilationResult` property, since it's a compile-time
detail rather than a compiler artifact in the sense `.report`/
`.knowledge_model` are -- see `EXTENSION_SYSTEM.md`.

Both are formally compiler *artifacts*: durable, queryable output of a
compilation, not incidental pipeline bookkeeping -- which is why each
gets its own stable property on the result instead of requiring
`result.context.report` / `result.context.knowledge_model`. A caller
who just ran `forge compile` programmatically queries the Canon this
way, with no knowledge of `CompilerContext`'s internals:

```python
result = FoundationCompiler().compile(foundation_root)

if result.success and result.knowledge_model is not None:
    prereqs = result.knowledge_model.query.prerequisites_of("NUM-CON-000001")
```

`.success`, `.artifact_count`, and `.format_report(foundation_name)`
round out the result object (see below).

## CompilationReport

`CompilationReport` summarizes one compilation: `stages_executed`,
`characters_processed`, `assets_published`, `generated_assets`, the
full `diagnostics` list, plus derived `errors` / `warnings` /
`success` properties, and (v0.17.0) `graph_statistics` --
`GraphStatistics.from_model(context.knowledge_model)`
(`numeria_forge.knowledge.statistics`): node count, edge count, a
per-relationship-type edge breakdown, orphaned-entity count, and which
relationship types the ontology declares `acyclic`. `None`, not an
all-zero `GraphStatistics`, when compilation never reached
`BuildKnowledgeModelStage` -- so a caller can tell "no graph was
built" apart from "the graph was empty." This is what satisfies
v0.17.0's "produce compilation reports that include graph statistics
and semantic validation results" success criterion, without requiring
a separate command.

- `to_json()` — a machine-readable JSON document (`success`,
  `stages_executed`, counts, `error_count`, `warning_count`,
  `graph_statistics`, and the full diagnostics list with
  severity/code/message/location) for automation and CI. This is
  exactly what `build/reports/compile.json`
  contains.
- `format_human_readable()` — a short plain-text summary plus one line
  per diagnostic, ending in `Build succeeded.` / `Build failed.`

`CompilationReport.from_context(context, stages_executed)` builds a
report by summarizing a compiled `CompilerContext`; `FoundationCompiler`
uses this to produce the report returned inside
`FoundationCompilationResult`.

As of v0.36.0 ("Build Reports"), the report also carries
`stage_timings` (one `StageTiming` per `CompilerStage.execute()` call,
in execution order -- see `numeria_forge.compiler.timing`) and
`published_artifacts` (every file this compile actually published,
from `context.published_assets`, sorted by path) -- see
`docs/architecture/BUILD_REPORTS.md` for why these were missing and
what's still deferred (compile history, a `forge report` CLI).

As of v0.42.0 ("Stage Metrics"), each `StageTiming` also carries a
`metrics` dict -- structured counters (files read, cache hit rate,
worker count, entities rendered/reused, bytes written, ...) explaining
*why* a stage took the time `duration_seconds` reports, not just that
it did -- and the report itself carries `stale_artifacts_deleted`
(how many `build/` files an incremental compile actually removed). See
`docs/architecture/STAGE_METRICS.md`.

## write_build_reports (Package)

`numeria_forge.compiler.build_reports.write_build_reports(build_directory,
report)` is a plain function, not a `CompilerStage` -- it needs the
final `CompilationReport`, which only exists after every stage
(including the accounting for this step itself) has run, so forcing it
into the `execute(context)` shape would mean smuggling the report
through `context` just to satisfy an interface it doesn't need.
`FoundationCompiler` calls it directly, once, right before returning.

Writes three files under `build/reports/`, always overwriting:

- `compile.json` — `report.to_dict()`, identical to `forge compile --json`.
- `diagnostics.json` — just the diagnostics slice of that same data
  (`error_count`, `warning_count`, `diagnostics`), for tooling that
  only cares about problems.
- `diagnostics.md` — the same diagnostics, formatted for humans. As of
  v0.36.0, sorted the same way `format_human_readable()`'s terminal
  output is (errors before warnings, then by code) -- previously raw
  producer order, an inconsistency left over from v0.35.0's own scope.

Called unconditionally, even when `context.success` is `False` — a
failed build's `diagnostics.md` is exactly when it's most useful.

## The `forge compile` command

```
forge compile [path] [--json] [--incremental]
```

Runs the full pipeline (`FoundationCompiler().compile(target)`) against
`path` (defaulting to the current directory), then prints
`result.report.format_human_readable()` — or, with `--json`,
`result.report.to_json()`. Exits with code 1 if `result.success` is
`False`.

`--incremental` (v0.27.0 -- "Incremental Compilation"; extended to
every generating stage in v0.34.0 -- "Incremental Compilation
Completion") skips regenerating output for entities unaffected since
the last incremental compile -- see
`docs/architecture/INCREMENTAL_COMPILATION.md` for the full design.
Diagnostics are always fully recomputed regardless of this flag; the
render-and-write step is conditionally skipped for
`GenerateMissingAssetsStage`/`CompileLessonsStage` (entity-level,
v0.27.0), `CompileCurriculumStage` (grade-band-level, v0.34.0), and
`PublishPackagesStage` (per-entity or per-package depending on the
package's `publish_scope`, v0.34.0). As of v0.34.0, removed entities'
stale `build/` output is also deleted, not just left unregenerated.
The first `--incremental` run (or the first one after a `forge`
version change) behaves exactly like a normal compile and saves a
fresh baseline (`build/.forge-incremental-state.json`) for the next
run to diff against. Omitting `--incremental` is unchanged from every
prior version: full regeneration, every entity, every run.

`--profile` (v0.41.0 -- "Compiler Profiling") runs the whole compile
under `cProfile` and writes a function-level timing report to
`build/reports/profile.txt` -- purely observational, never changes
`build/` output or the `CompilationReport` itself. See
`docs/architecture/COMPILER_PROFILING.md` for the full design and how
it relates to `stage_timings`.

Unlike `forge validate`, `compile_command` does not yet have directory-
resolution smarts (`_resolve_knowledge_root`'s fallback logic): it
passes `target` straight to `FoundationCompiler().compile()`, which
requires `numeria.yaml` to exist exactly at that path. Run it from the
Foundation root, or pass the root's absolute path explicitly.

## Compiler Law #1: compilation is deterministic

`governance/COMPILER_LAWS.md` formalizes this: same Canon + same
compiler version = identical output, always -- no timestamps, random
IDs, hidden AI calls, or network dependence. Enforced by a code audit
plus `tests/integration/test_compiler_determinism.py`, which compiles
an identical fixture Canon twice (in independent directories, and
again in the same directory) and asserts the report, every generated
artifact, and every byte under `build/` are identical -- including,
as of v0.17.0, `build/graph/knowledge.{json,yaml,graphml}` and
`report.graph_statistics`, since both are covered by "every byte under
`build/`" and "the report" respectively without any test changes
required. Verified against the real knowledge base too.

## The CLI

`forge version`, `forge validate`, and `forge compile` are documented
above (or self-explanatory). Two more:

- `forge init [path] [--id] [--name]` — scaffold a new Foundation:
  `numeria.yaml` plus `knowledge/` subdirectories for every Canon
  category (characters, concepts, realms, stories, scenes, lessons,
  assessments, relationships, artifacts, ...) and a starter
  `knowledge/ontology/relationship-types.yaml`. This command already
  existed, but its original implementation predated `numeria.yaml`,
  the Canon domain model, and Canon Law #1-4 entirely -- it created
  `characters/`, `stories/`, etc. at the *repository root* and wrote a
  bespoke `.numeria` marker file, producing a tree `forge
  validate`/`forge compile` couldn't actually load. It's been rewritten
  to scaffold something those commands can load immediately (as an
  empty but internally consistent Canon), and is idempotent -- running
  it again on an already-initialized Foundation is a no-op.
- `forge doctor [path]` — a fast health-check checklist (Python
  version, `numeria.yaml`, knowledge root, ontology file presence, a
  Canon load pass, a Canon validate pass), each reported `OK`/`WARN`/
  `FAIL`. Not a replacement for `forge validate` -- it reports *that*
  the Canon fails to validate and how many errors/warnings, not the
  diagnostics themselves.

### `forge graph` (v0.17.0)

A command group (`numeria_forge/commands/graph.py`) that works
directly against `CanonicalKnowledgeModel.build_from_root` -- no
templates or full `forge compile` pipeline required at all, unlike
`forge compile` itself (which does need templates, but -- as of
v0.20.0 -- resolves them from the installed package rather than the
target project's directory, so it no longer matters where `forge
compile` is run from):

```
forge graph build [path] [--json]
forge graph validate [path] [--json]
forge graph export [path] [--output DIR] [--format json|yaml|graphml|all] [--stdout]
forge graph query get ENTITY_ID [path] [--json]
forge graph query related ENTITY_ID RELATIONSHIP_TYPE [path] [--direction outgoing|incoming] [--json]
forge graph query prerequisites ENTITY_ID [path] [--json]
forge graph query dependents ENTITY_ID [path] [--json]
forge graph query descendants ENTITY_ID [path] [--types t1,t2] [--max-depth N] [--json]
forge graph query ancestors ENTITY_ID [path] [--types t1,t2] [--max-depth N] [--json]
forge graph query impact ENTITY_ID [path] [--json]
forge graph query traverse ENTITY_ID [path] [--types t1,t2] [--direction] [--max-depth N] [--json]
forge graph query orphans [path] [--json]
forge graph query stats [path] [--json]
```

`dependents`/`descendants`/`ancestors`/`impact` (v0.26.0 -- "Unified
Semantic API") are thin CLI wrappers over `KnowledgeQuery`'s four new
façade methods -- see `docs/architecture/CANONICAL_KNOWLEDGE_MODEL.md`'s
"Unified Semantic API" section for what each one answers and why they
exist. `dependents` and `prerequisites` share the same
`REQUIRES`/`traversal: "learning"` scoping; `descendants`/`ancestors`
default to every relationship type, narrowed with `--types` the same
way `traverse` is. `impact` prints `ancestors ENTITY_ID`'s result
grouped by entity type.

- **`build`** — loads the Canon + ontology, builds the `SemanticGraph`,
  and checks every `acyclic`-declared relationship type for cycles
  (the same graph-building work `forge compile` does via
  `DependencyGraphStage`/`TopologicalOrderStage`/`BuildKnowledgeModelStage`,
  without also running full Canon validation or generating/publishing
  anything). Prints `GraphStatistics` and exits 1 on a cycle.
- **`validate`** — runs only the two semantics-package validators
  (`DependencyGraphValidator`, `OrphanedEntityValidator`) via
  `CanonValidationRunner` with an explicit validator set, rather than
  `forge validate`'s full sixteen-validator default. As of v0.21.0
  both are part of that default too (see `CANON_VALIDATOR.md`) -- this
  command is now a narrower, faster subset for callers that want just
  the graph-structural checks, not the only way to see them. Exits 1
  only on a cycle (ERROR) -- orphans are WARNING and don't fail the
  exit code.
- **`export`** — writes `knowledge.{json,yaml,graphml}` (default:
  `<path>/build/graph/`, same as `PublishKnowledgeGraphStage`), or a
  single format to `--stdout` for piping into another tool.
- **`query`** — one subcommand per `KnowledgeQuery` method
  (`get`/`related`/`prerequisites`/`traverse`/`orphans`) plus `stats`
  (`GraphStatistics`). E.g. `forge graph query related NUM-CON-000002
  TEACHES_CONCEPT --direction incoming` answers "which Lessons teach
  this Concept" directly from the command line -- the "Query Engine"
  use case from the v0.17.0 vision doc, without needing a Python
  session.

Every subcommand accepts `--json` (or, for `export`, writes files) for
scripting; every one works against a bare `knowledge_root`, a
Foundation root with `numeria.yaml`, or a directory containing
`knowledge/`, resolved the same way as every other `forge` command
(`commands/_shared.py:resolve_knowledge_root`, factored out from
`cli.py` so both share identical path-resolution behavior).

## What's still not built

The formal `tests/integration/{test_compile_project.py,
test_validate_project.py, test_publish_character.py,
test_compiler_report.py}` suite from the v0.15.0 "Compiler Completion"
spec doesn't exist as a separately-named suite -- the tests added in
this pass live under `tests/compiler/`, `tests/test_cli.py`, and
`tests/integration/test_semantic_layer.py`, following this codebase's
existing per-stage test organization rather than introducing a new,
differently-named top-level suite. That reorganization (if still
wanted) is a natural next step.

`RelationshipValidator` (v0.14.0, schema/type-checking for
relationship entities) has not been extended to understand the
v0.17.0 `subject`/`predicate`/`object` schema
(`schema: numeria.relationship.v1`) -- only `SemanticGraph` has (see
`CANONICAL_KNOWLEDGE_MODEL.md`). A relationship entity written in that
schema will appear correctly in the graph, query API, exports, and
graph statistics, but won't get the source/target type
cross-validation `forge validate` gives the existing `source`/`target`
schema. Extending `RelationshipValidator` to the new shape (it would
need to look up each endpoint's actual type from the Canon, since
`subject`/`object` don't carry type inline) is a natural next step if
the new schema sees real use.

`OrphanedEntityValidator` and `DependencyGraphValidator` (v0.17.0,
`numeria_forge.semantics`) were opt-in through v0.20.0 -- not part of
`create_default_canon_validators()`, so plain `forge validate` never
reported orphans or cycles. v0.21.0 ("Canon Validator") promoted both
into the default set (see `CANON_VALIDATOR.md` for the full
reasoning); orphans remain WARNING-severity, so this did not change
what "a valid Canon" means for `success`/exit-code purposes, only what
shows up in the diagnostics list. `forge graph query orphans` (just
the list) and `forge graph validate` (the same two validators, run
explicitly, narrower/faster than the full default set) both still
work as before.
