# Incremental Compilation (v0.27.0 core; completed in v0.34.0)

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
this version existed). At v0.27.0, filtering `CompileCurriculumStage`
or `PublishPackagesStage`'s output and deleting stale `build/` files
for removed entities were also out of scope -- **v0.34.0 closed all
three of those gaps**; see "v0.34.0: Incremental Compilation
Completion" below. "What's deferred" now lists only what's still
genuinely out of scope after both versions.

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
   would see changed. As of v0.40.0, this is usually not a second
   read at all -- see "v0.40.0: Hash Unification" below.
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

As of v0.34.0, after `CompileCurriculumStage` filtering,
`PublishPackagesStage` filtering, and stale-artifact deletion were all
built (see below), what remains genuinely out of scope:

- **The legacy per-`manifest.yaml` pipeline**
  (`infrastructure/manifest_loader.py`, `LoadManifestStage`,
  `RenderTemplatesStage`). Its `EntityDefinition` model has its own
  `id`/`slug`/`title`/`type` fields, entirely disconnected from the
  real Canon's `NUM-XXX-######` identity scheme this module's
  `IncrementalState.entity_hashes` is keyed by -- there is no
  `CanonEntity.id` to look up a manifest entity's hash *by*. Extending
  incremental filtering here isn't a smaller version of the same
  feature, it's a second, differently-shaped feature keyed by a
  different identity system entirely. Also worth noting for scoping
  purposes: zero real `manifest.yaml` files exist anywhere in this
  repository (`find . -name manifest.yaml` returns nothing) -- this
  pipeline is present in the codebase but currently unused by the real
  Foundation, unlike `PublishPackagesStage`'s `publishing.packages`
  mechanism, which v0.34.0 did extend (see below) despite the same
  "zero real data to verify against" situation, because it *does*
  share the Canon's real entity-id scheme and so could be extended
  correctly and tested with synthetic fixtures.
- **A dedicated `--clean` flag.** Not needed -- `--incremental`'s
  absence is already a full, unfiltered compile (unchanged default
  behavior), and deleting `build/` (or just the state file inside it)
  already forces a full incremental rebuild on the next run.
- **Rename-invalidation.** If an entity is deleted and a *different*
  entity is added with new content that happens to render to the same
  destination path, v0.34.0's artifact invalidation still correctly
  deletes the old file (it's keyed by the old entity's id, which is
  gone) and the new entity's own generation step writes its own
  output fresh -- so renames are not actually broken. What's
  genuinely unhandled: if a grade band is renamed with no content
  change (same Lessons, same plan, different band name), the old
  band's curriculum destinations are deleted (its pseudo-id vanishes
  from `grade_bands`) and the new name's are regenerated -- correct,
  but as a full delete-and-regenerate rather than a detected rename,
  which only matters as a distinction if this module ever grows
  rename-specific optimizations. It doesn't today.

## v0.34.0: Incremental Compilation Completion

v0.27.0 shipped the core change-detection algorithm and applied it to
two stages. v0.34.0 finished the job: every artifact-producing stage
now respects the affected-entity set (with one architecturally-sound
exception, the disconnected legacy manifest pipeline above), removed
entities' stale output is actually deleted, a golden test proves the
result is byte-identical to a full compile, and a benchmark script
gives real numbers instead of a plausible-sounding guess.

### Band-level filtering for `CompileCurriculumStage`

A curriculum plan aggregates every Lesson in a grade band into one
pair of artifacts (`markdown`, `yaml`) -- there's no 1:1
entity-to-artifact mapping the way `GenerateMissingAssetsStage`/
`CompileLessonsStage` have. v0.34.0's filter is therefore coarser by
necessity, and correctly so: for each grade band, `execute()` collects
the ids of every Lesson currently tagged with that band
(`query.entities_of_type("Lesson")` filtered by `grade_band`) and
skips regenerating the band's plan only if that whole set is disjoint
from `context.incremental_affected_entity_ids`. Add, remove, or change
*any* Lesson in a band, and the whole band's plan regenerates --
correct, since the plan's content is a function of every Lesson in the
band, not any single one.

Each band's two destinations are recorded in
`context.entity_destinations` under a synthetic key,
`GRADE_BAND_PSEUDO_ID_PREFIX + grade_band` (e.g.
`"__grade_band__:Early"`) -- grade bands aren't Canon entities and
have no real id of their own, so artifact invalidation (below) needs
something to key their destinations by when a band's last Lesson is
removed and the band itself vanishes.

### `PublishPackagesStage` extended

`PackageExecutor.execute()` now accepts `affected_entity_ids:
frozenset[str] | None`. Two independent checks, matching the two
`publish_scope` policies a package definition can declare:

- **Per-entity publishers** (`publish_scope: "per-entity"`): each
  entity in `plan.selected_entities` is skipped individually if it's
  not in the affected set -- the direct analogue of
  `GenerateMissingAssetsStage`'s per-entity skip.
- **Per-package publishers** (`publish_scope: "per-package"`, one
  combined artifact for the whole package): the *package* is skipped
  only if none of its `selected_entities` are affected
  (`package_is_affected = any(entity.id in affected_entity_ids for
  entity in plan.selected_entities)`) -- same "any member changed
  invalidates the aggregate" logic as the curriculum band filter,
  applied to packages instead of grade bands.

`PublishPackagesStage.execute()` passes
`context.incremental_affected_entity_ids` straight through. As noted
above, the legacy per-`manifest.yaml` pipeline (a different,
Canon-id-disconnected mechanism) was deliberately not touched.

### Artifact invalidation for removed entities

v0.27.0 tracked what to *skip* regenerating; it never tracked what to
*delete*. v0.34.0 adds `entity_destinations: dict[str, tuple[str,
...]]` to `IncrementalState` -- every entity id (real or the grade-band
pseudo-id above) mapped to the relative `build/` paths its last
compile wrote. Every generating stage
(`GenerateMissingAssetsStage`, `CompileLessonsStage`,
`CompileCurriculumStage`) now also appends to
`context.entity_destinations: dict[str, list[str]]` (a new field on
`CompilerContext`) as it writes each artifact.

`plan_incremental_compile()` computes `IncrementalPlan.stale_destinations`
from two sources, both diffed against the *previous* persisted state
(since a removed entity or vanished grade band has no destinations
left to look up in the *current* one):

1. Every destination recorded for an entity id in
   `IncrementalPlan.removed_entity_ids`.
2. Every destination recorded under a grade-band pseudo-id whose band
   no longer appears in the current compile's `grade_bands` (i.e. that
   band's last Lesson was removed, renamed, or reassigned).

`FoundationCompiler._invalidate_stale_artifacts()` runs right after
the incremental plan is computed (before generation), `unlink()`s each
stale path, and best-effort `rmdir()`s the now-possibly-empty parent
directory. After the compile finishes, `finalize_incremental_state()`
builds the *next* persisted state's `entity_destinations` by starting
from the previous state, dropping every removed entity id and vanished
grade-band pseudo-id, then overlaying whatever
`context.entity_destinations` this compile actually wrote --
correctly handling entities that were unaffected and so never touched
`context.entity_destinations` this run (their old destinations carry
forward unchanged) alongside entities that were regenerated (their
destinations get refreshed, which matters if a changed entity's
render logic ever made it produce a *different* file than before).

Verified end-to-end against a real, executed `FoundationCompiler`
(this sandbox's compiler core has no `pydantic` dependency and runs
directly -- see "Tests" below): removing a Concept, its Lesson, and
both their relationships in one edit correctly deletes that Concept's
and Lesson's stale `build/` output, deletes the whole grade band's
stale curriculum plan once its only Lesson is gone, leaves an
untouched sibling Concept's output alone, and correctly drops the
removed ids from the next persisted state.

### Why "dependency-aware rebuild ordering" was never a real gap here

The original roadmap bullet assumed stages might need to run in
dependency order so that regenerating entity A's output could safely
read entity B's *already-regenerated* output. That assumption doesn't
hold for this compiler: every generating stage renders each entity
from the live, fully-loaded `CanonicalKnowledgeModel` /
`KnowledgeQuery` -- never from another entity's previously-written
`build/` file. A Lesson's `lesson.md` embeds its taught Concept's
*current in-memory* name via `TEACHES_CONCEPT`, not by reading that
Concept's `build/` output back off disk. Because render is a pure
function of the in-memory model rather than of other artifacts'
build-time order, there is no ordering to get wrong -- every stage
could run in any order (or in parallel) against the same loaded model
and produce the same result. This was confirmed by reading every
generating stage in `compiler/stages/`, not assumed; no stage was
found to read from `context.build_directory` as an input anywhere in
the pipeline, only ever to write to it.

### Stable incremental output (the "build cache" property)

The roadmap's "Build cache" and "Stable incremental outputs" bullets
are, in this architecture, the same property: v0.27.0/v0.34.0's
content-hash skip mechanism *is* the cache (there's no separate blob
store), and its correctness criterion is exactly "every file an
incremental compile does or doesn't touch matches what a full compile
of the same final state would have produced." `tests/compiler/
test_incremental_stable_output.py` proves this directly, four ways,
each by running a real full compile and a real incremental compile of
equivalent Canon content side by side and diffing every file under
`build/` byte-for-byte (after normalizing the one legitimately
non-deterministic value, `compile.json`'s `provenance.compilation_id`/
`compiled_at`, and excluding fields that correctly and intentionally
differ by design, like `affected_entity_count`):

1. A first-ever incremental compile (nothing to diff against yet)
   matches a full compile.
2. A second, no-op incremental compile (nothing changed) matches a
   full compile.
3. An incremental compile after a real content change matches a
   *fresh* full compile of the new state.
4. An incremental compile after removing an entity matches a fresh
   full compile of the smaller Canon -- including the *absence* of
   the removed entity's build output on both sides, the direct
   artifact-invalidation proof at the output-comparison level rather
   than the state-file level.

### Performance benchmarking against full builds

`scripts/benchmark_incremental_compilation.py` builds a synthetic
Foundation at a configurable size (default 1,000 Concepts, ~5,000
entities total, same shape as the real Canon just more of it -- the
real Foundation's 123 entities compile in well under a second either
way and can't show a meaningful gap) and times a full compile, a
first ("baseline") incremental compile, and a steady-state incremental
compile after changing one entity.

Real, measured result at 500 Concepts (2,500 entities): a full compile
generates/publishes 3,012 artifacts; the steady-state incremental
recompile generates 7 -- a 99.8% reduction in generation work -- but
wall-clock speedup is only **~1.1x-1.7x**, not the order-of-magnitude
the generation-work reduction alone would suggest. A `cProfile` run
against the same fixture explains why: `LoadCanonStage` PyYAML-parses
every `entity.yaml` on *every* compile, incremental or not (computing
this compile's content hashes to diff against the previous state
requires reading every entity's current content), and
`write_build_reports` re-serializes a full `compile.json`/
`diagnostics.json` every run regardless of what was skipped. Neither
of those costs is something v0.27.0's or v0.34.0's skip mechanism was
ever meant to eliminate -- it skips regenerating and republishing
*unaffected artifacts*, not reloading the Canon or re-writing the
report. At the real repository's current size that distinction is
invisible (everything is fast); at synthetic scale it's the honest
ceiling on how much incremental compilation alone can speed up a
build, and is recorded here rather than left for someone to discover
by being confused about a smaller-than-expected speedup later.

(One fixture-building lesson worth keeping for anyone extending this
benchmark: give synthetic Concepts genuinely distinct names/summaries.
An early version of this script gave every Concept a templated summary
differing only by a number, which `DuplicateConceptValidator`'s
near-duplicate-text check correctly flagged pairwise -- O(entity_count²)
`WARNING` diagnostics that dominated both validation and report-JSON
serialization and had nothing to do with what the benchmark was
supposed to measure.)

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
- `tests/compiler/test_incremental_stable_output.py` (v0.34.0) -- the
  four-way full-vs-incremental golden comparison described above,
  covering `CompileCurriculumStage` and artifact invalidation as well
  as the two stages v0.27.0 already covered.
- `scripts/benchmark_incremental_compilation.py` (v0.34.0) -- not a
  `pytest` test (a benchmark asserting a specific speedup number would
  be flaky across machines), a standalone script producing the real
  numbers quoted above; re-run on demand with `python
  scripts/benchmark_incremental_compilation.py [--entities N]`.

## v0.40.0: Hash Unification

Closes the gap `docs/architecture/LOAD_CACHE.md`'s "What's deferred"
named when it shipped in v0.38.0: `compute_state()`'s step 1 above
used to read and hash every entity's source file itself, entirely
independently of `CanonLoader.load()`'s own read of the exact same
file moments earlier in the same compile -- meaning an incremental
compile always paid for two full passes over every `entity.yaml` just
to determine whether anything had changed.

`CanonLoader` has computed this exact SHA-256 unconditionally since
v0.37.0/v0.38.0's restructuring (originally only to key its parse
cache) -- it was being computed and then thrown away on every load
that didn't use `cache=True`. This version carries it forward instead:
`CanonEntity` gained an optional `content_hash: str | None = None`
field, populated by `CanonLoader._read_and_parse` for every entity a
real compile loads. `numeria_forge.compiler.incremental._hash_entity`
now prefers that field when it's present, and only falls back to
reading the file itself when it isn't -- which is every `CanonEntity`
built some other way (most test fixtures construct one directly
against a real file on disk, never through `CanonLoader`), so the
fallback path is exercised continuously by this project's own existing
test suite, not just a theoretical branch.

This has nothing to do with `cache=`/`parallel=` being enabled --
`CanonLoader` hashes every file regardless of either flag, so
`compute_state()` gets the benefit on every incremental compile,
including the common case of `incremental=True` alone.

**Verification:** the sharpest test of this
(`test_compute_state_reuses_a_loaded_entitys_content_hash_without_rereading`,
`tests/compiler/test_incremental.py`) loads a real entity through
`CanonLoader`, then overwrites the file *on disk* without touching the
in-memory `Canon`, then calls `compute_state()` and asserts it still
reports the hash `CanonLoader` originally saw -- proving the file
genuinely isn't read a second time, not just that the two hashes
happen to agree in the common case where the file hasn't changed
between reads. Measured in isolation (`compute_state()` alone, 5,000
synthetic entities, reused `content_hash` vs. the old
read-and-rehash-every-file behavior simulated by clearing the field):
**9.62x faster** for this specific pass. This is `compute_state()`'s
own share of a compile, not a whole-compile number -- on a compile
that ends up regenerating many entities, generation and publishing
still dominate total wall time; on a mostly-unchanged incremental
compile (the case incremental compilation exists for), this pass is a
much larger fraction of what's left to do, since almost nothing else
runs.

Determinism: unaffected by construction, not just by testing -- this
change only decides *where a hash value comes from*, never what value
is computed (both paths compute the same SHA-256 of the same bytes),
so every existing determinism/golden test in
`tests/compiler/test_incremental_compilation.py` and
`tests/compiler/test_incremental_stable_output.py` passed unchanged.
5 new tests this version (2 in `tests/domain/canon/test_loader.py`
confirming `content_hash` is populated with or without caching
enabled, 3 in `tests/compiler/test_incremental.py` covering the
preference/fallback behavior and the no-reread proof above).
