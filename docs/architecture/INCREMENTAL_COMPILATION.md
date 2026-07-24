# Incremental Compilation (v0.27.0, scoped core)

## What this is, and what it deliberately is not

`docs/architecture/ROADMAP_GAP_ANALYSIS.md`'s v0.27 section identified
this as the one genuinely unbuilt gap on the whole proposed roadmap:
nothing under `numeria_forge` cached anything or detected what changed
between compiles. Every `forge compile` regenerated every artifact
from scratch, every time, regardless of how much of the Canon actually
changed.

This version closes that gap for the two most direct,
one-entity-to-its-own-output compiler stages:
`GenerateMissingAssetsStage` (`readme`/`character_card`) and
`CompileLessonsStage` (`lesson.md`/`teacher-guide.md`/`metadata.yaml`).
`forge compile --incremental` skips rewriting output for any entity
that (a) hasn't changed since the last incremental compile and (b)
isn't reachable from anything that did change, via the dependency
graph.

What this deliberately does not do: change default `forge compile`
behavior at all (no flag means full regeneration, exactly as before
this version existed), filter `CompileCurriculumStage` or
`PublishPackagesStage`'s output, or delete stale `build/` files for
removed entities. See "What's deferred" below for why each of those
is out of scope here rather than silently unhandled.

## Why this was the right thing to build next

`docs/architecture/ROADMAP_GAP_ANALYSIS.md` called this "the
highest-leverage item on the whole list, for a specific reason: the
information needed to do it well already exists." That held up:

- `SemanticGraph` (via `DependencyGraphStage`, v0.15.0) already knows
  exactly what depends on what.
- `KnowledgeQuery.ancestors()` (v0.26.0 -- "Unified Semantic API")
  already answers "everything that transitively points at this
  entity" -- exactly the graph-expansion step incremental compilation
  needs to find everything a changed entity could have affected.

The only genuinely new piece this version had to build was
content-hash-based change detection plus a persisted last-build-state
to diff against -- `numeria_forge/compiler/incremental.py`.

## The algorithm

`numeria_forge.compiler.incremental.plan_incremental_compile()`, in
one pass:

1. **Hash every entity's source file.** SHA-256 of the raw bytes at
   `CanonEntity.source_path`, not a hash of `CanonEntity.data` --
   `.data` is a parsed, already-lossy view (comments, key order,
   formatting are gone), so hashing the real file is the only signal
   that can't disagree with what a human diffing the file on disk
   would see changed.
2. **Diff against the previous compile's persisted state:** added /
   changed / removed entity ids (`diff_entity_hashes`).
3. **Resolve relationship entities to their endpoints.** A
   relationship entity (`REQUIRES`, `TEACHES_CONCEPT`, ...) has no
   rendered output of its own -- what's actually affected by adding,
   changing, or removing one is the two real Canon entities it
   connects. Added/changed relationships resolve their *current*
   endpoints (read straight from the Canon); removed relationships
   resolve their *previous* endpoints, which is why
   `IncrementalState.relationship_endpoints` is persisted alongside
   the hashes -- that information no longer exists anywhere else once
   the relationship is gone from the current Canon.
4. **Expand through the graph.** Every directly-changed entity id is
   expanded via `KnowledgeQuery.ancestors(entity_id)` (every
   relationship type, not just `REQUIRES` -- any of them can mean a
   changed entity's data is embedded in another entity's rendered
   output, e.g. a Lesson's `lesson.md` embeds its taught Concept's
   name via `TEACHES_CONCEPT`).

The result -- `IncrementalPlan.affected_entity_ids` -- is either
`None` ("no filtering, generate everything") or a `frozenset[str]`
("only these ids need regenerating").

## Where the persisted state lives, and why

`build/.forge-incremental-state.json` -- deliberately *inside*
`build/`, not a separate hidden directory elsewhere. This ties the
cache's lifetime to the build output's lifetime on purpose: if the
cache lived independently of `build/` and a user ran `rm -rf build`
without also deleting the cache, the next `--incremental` compile
would think most entities were unchanged and skip "regenerating" them
-- except their `build/` output wouldn't exist anymore, silently
producing an incomplete build. Co-locating the two means wiping
`build/` is already a correct, complete "give me a clean rebuild"
action, with no separate cache-invalidation step to remember.

The state also records `forge_version`. A version mismatch is treated
exactly like "no previous state" -- Compiler Law #1
(`governance/COMPILER_LAWS.md`) only guarantees identical output for
the *same* compiler version, so a cache built by a different version
can't be trusted to describe which entities are actually unaffected
under this version's rendering logic. The first incremental compile
after an upgrade is always a full one.

## Diagnostics are never gated on this

`CompileLessonsStage` still calls `resolve_lesson()` for *every*
Lesson entity on every incremental compile, regardless of whether it's
in the affected set -- diagnostics (missing Concept, missing
LearningObjective, missing Scene) are cheap, in-memory graph queries
with no file I/O, and skipping them would mean an incremental compile
under-reports problems that a full compile would have caught. Only the
render-and-queue step -- the part that actually costs something, and
the part `PublishGeneratedAssetsStage` would rewrite -- is
conditionally skipped, after diagnostics have already been collected.
`GenerateMissingAssetsStage` has no diagnostic logic of its own, so
its unaffected entities are skipped in full.

This means `context.diagnostics` (and therefore
`CompilationReport.diagnostics`/`.success`) is always exactly as
complete on an incremental compile as on a full one. Only
`context.generated_assets` (and the report's `generated_assets`/
`affected_entity_count` fields) reflects the filtering.

## A failed compile never becomes the new baseline

State is only persisted (`FoundationCompiler.compile()`, right before
returning) when `context.success` is `True` at the end of the whole
pipeline. If it were persisted regardless, a broken Canon's snapshot
could get baselined -- then fixing the error on a later compile could
be misread as "nothing changed" for whatever was already broken before
the fix, since the pre-fix and post-fix hashes might not differ for
entities the fix didn't touch. Skipping persistence on failure means a
failed incremental compile always leaves the previous, known-good
baseline in place for the next attempt to diff against.

## What's deferred

- **`CompileCurriculumStage`.** A curriculum plan aggregates many
  Lessons into one artifact -- there's no 1:1 entity-to-artifact
  mapping the way there is for `GenerateMissingAssetsStage`/
  `CompileLessonsStage`. "Regenerate this plan if *any* Lesson in its
  grade band changed" is a coarser, different kind of check than what
  this version's entity-level filter does, and folding it in would
  have doubled the scope of an already-substantial version. Every
  curriculum plan is still regenerated in full on every incremental
  compile, same as a full compile.
- **`PublishPackagesStage`.** A package's `PackagePlan.selected_entities`
  can span many types via `PackageSelector`'s include/exclude rules --
  applying incremental filtering there is a natural follow-on, but
  adds a second dimension (which packages does a changed entity
  affect, not just which rendered files) that this scoped core didn't
  take on.
- **Removed non-relationship entities.** Their own stale `build/`
  output isn't deleted -- the same pre-existing, already-documented
  gap `governance/COMPILER_LAWS.md` notes for `build/` in general
  ("never cleared, only overwritten"). A removed entity has no further
  effect traced by this module: anything that referenced it must have
  had the connecting relationship entity also removed in the same
  edit, which the algorithm's relationship-endpoint handling already
  accounts for.
- **A dedicated `--clean` flag.** Not needed -- `--incremental`'s
  absence is already a full, unfiltered compile (unchanged default
  behavior), and deleting `build/` (or just the state file inside it)
  already forces a full incremental rebuild on the next run.

## Tests

- `tests/compiler/test_incremental.py` -- the change-detection module
  in isolation: hashing, diffing, relationship-endpoint resolution
  (added/changed/removed), state file round-tripping and fail-open
  behavior on a missing/malformed/unrecognized-schema file, and
  `plan_incremental_compile()`'s end-to-end decision logic including
  the forge-version-mismatch fallback.
- `tests/compiler/test_incremental_compilation.py` -- the real
  pipeline through `FoundationCompiler.compile(incremental=True)`:
  first run generates everything and saves a baseline; an unchanged
  second run touches zero files; changing one Concept regenerates it
  and its `REQUIRES` dependent but not an unrelated Concept; a
  non-incremental compile ignores any existing state and regenerates
  everything regardless; a failed compile never persists state; a
  forge-version mismatch falls back to a full compile. A dedicated
  test proves incremental-mode output is byte-for-byte identical to
  what a full compile of the same final Canon content produces --
  the direct Compiler Law #1 concern this version had to satisfy.
