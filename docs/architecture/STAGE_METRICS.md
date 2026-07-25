# Stage Metrics (v0.42.0)

## Where this fits

User request, verbatim: richer per-stage metrics -- files discovered/
read/parsed/restored from cache, load-cache hits/misses/invalidations,
incremental entities affected/skipped/regenerated/removed, parallel
worker count and execution mode, artifacts rendered/reused/published/
deleted, bytes read and written where practical -- chosen explicitly
*before* compile-history tracking, the option v0.41.0's scoping
question left on the table: "This has higher immediate value because
it explains why a stage took the time reported by `stage_timings`."

`stage_timings` (v0.36.0) already says *which* of the ~11 stages took
how long. It cannot say *why*: `LoadCanonStage` took 0.8s -- was that
10,000 cache misses doing real I/O and YAML parsing, or 10,000 cache
hits that should have been instant? A single wall-clock number can't
tell the two apart. `--profile` (v0.41.0) answers a related but
different question -- which *function*, across the whole compile, ate
the time -- deliberately not attributed back to individual stages (see
`COMPILER_PROFILING.md`). Stage metrics answer the question `--profile`
doesn't: structured, stage-scoped counters explaining *what a stage
did*, cheap enough to compute on every compile, not just profiled
ones.

## What counts as a metric

A metric is a plain `int`, `float`, or `str` a stage reports about its
own `execute()` call -- not a new artifact type, not something that
changes what gets built. Every metric this version adds:

- **`LoadCanonStage`** (folded from `CanonLoader.last_load_metrics`):
  `files_discovered`, `files_read`, `cache_hits`, `cache_misses`,
  `cache_hit_rate`, `cache_invalidations`, `workers`, `execution_mode`
  (`"parallel"` or `"sequential"`), `bytes_read`.
- **`GenerateMissingAssetsStage`**: `entities_considered`,
  `entities_rendered`, `entities_reused`, `bytes_written`.
- **`CompileLessonsStage`**: `entities_considered`,
  `entities_rendered`, `entities_reused`, `entities_invalid`,
  `bytes_written`.
- **`CompileCurriculumStage`**: `bands_considered`,
  `bands_regenerated`, `bands_reused`, `bands_invalid`,
  `bytes_written`.
- **`PublishGeneratedAssetsStage`**: `artifacts_published`,
  `bytes_written`.
- **`FoundationCompiler`** (not stage-scoped -- see "Why this one
  isn't a stage metric" below): `stale_artifacts_deleted`, on
  `CompilationReport` directly.

"Considered" always means every entity/band the stage looked at
(candidates for rendering, whether or not rendering actually
happened); "rendered"/"regenerated" means output was actually written
this run; "reused" means v0.27.0/v0.34.0's incremental filtering
skipped it (unaffected since the last incremental compile);
"invalid" means the entity/band failed to resolve at all (missing
Concept, unknown grade band, ...) and was never a rendering candidate
in the first place -- these four counts are mutually exclusive and sum
to "considered."

## How a stage reports a metric without a signature change

v0.39.0's Plugin API v1 froze `CompilerStage.execute(context) -> None`
-- third-party stages built against that contract must keep working.
Metrics could not become a new parameter or a new return value without
breaking that freeze. Instead, they go through
`CompilerContext.last_stage_metrics` (`dict[str, int | float | str]`),
a field on `CompilerContext` itself -- explicitly *not* frozen,
additive-only by the same policy that lets `CompilerContext` keep
growing.

`execute_timed()` (`numeria_forge.compiler.timing`), which every stage
in `FoundationCompiler`'s pipeline already runs through to get its
`StageTiming` entry, resets `context.last_stage_metrics = {}`
immediately before calling `stage.execute(context)`, then snapshots
whatever the stage wrote into that dict onto the `StageTiming` it
builds:

```python
def execute_timed(context: CompilerContext, stage: CompilerStage) -> None:
    context.last_stage_metrics = {}
    started = time.perf_counter()
    stage.execute(context)
    context.stage_timings.append(
        StageTiming(
            name=type(stage).__name__,
            duration_seconds=time.perf_counter() - started,
            metrics=dict(context.last_stage_metrics),
        )
    )
```

Reset-before/snapshot-after means metrics never leak between stages
and a stage that reports nothing simply gets `metrics == {}` -- no
base-class support, no new abstract method, nothing a third-party
`CompilerStage` subclass has to opt into. A stage that wants to report
metrics writes `context.last_stage_metrics["thing"] = value` at the
end of its own `execute()`, exactly the same shape every stage in this
version already uses.

## Why `stale_artifacts_deleted` isn't a per-stage metric

`FoundationCompiler._invalidate_stale_artifacts` (v0.34.0) isn't a
`CompilerStage` -- it's a step `FoundationCompiler.compile()` runs
directly, between `LoadCanonStage` and `GenerateMissingAssetsStage`,
because it needs the incremental plan's `stale_destinations`, computed
outside any single stage's `execute()`. Its count therefore lands on
`CompilerContext.stale_artifacts_deleted` (a plain field, not routed
through `last_stage_metrics`/`execute_timed()`) and surfaces on
`CompilationReport.stale_artifacts_deleted` directly, alongside the
per-stage `stage_timings`, rather than nested under one.

v0.42.0 also tightened what this counts: `path.exists()` is checked
*before* `path.unlink(missing_ok=True)`, so a stale-destination
candidate that was already gone (e.g. someone wiped `build/` by hand)
doesn't inflate the count of files this compile actually deleted.

## Real output

```
$ forge compile . --cache
```

First compile, cold cache:

```
  - LoadCanonStage: 0.001s
      files discovered: 3
      files read: 3
      cache hits: 0
      cache misses: 3
      cache hit rate: 0.0%
      cache invalidations: 0
      workers: 1
      execution mode: sequential
      bytes read: 280
```

Second compile of the same, unchanged Canon, warm cache:

```
  - LoadCanonStage: 0.001s
      files discovered: 3
      files read: 3
      cache hits: 3
      cache misses: 0
      cache hit rate: 100.0%
      cache invalidations: 0
      workers: 1
      execution mode: sequential
      bytes read: 280
```

Every other instrumented stage nests its own metrics the same way,
directly under its `stage_timings` entry -- e.g. a `CompileLessonsStage`
run: `entities considered: 2`, `entities rendered: 1`,
`entities reused: 1`, `entities invalid: 0`, `bytes written: 4,213`.

## Rendering conventions

`format_human_readable()` renders each stage's metrics indented
beneath its timing line, in the order the stage wrote them (dicts
preserve insertion order -- not alphabetized, so a stage can put its
most-telling metric first). Two small, deliberately generic formatting
rules (`_format_metric_key`/`_format_metric_value` in `report.py`)
apply to every metric this version reports, not a bespoke formatter
per metric name:

- A key ending in `_rate` whose value is a `float` renders as a
  percentage (`0.994` -> `"99.4%"`).
- A plain `int` renders with thousands separators (`10000` ->
  `"10,000"`); any other `float` renders to 3 decimals; anything else
  renders via `str()`.
- Keys render with underscores turned to spaces (`cache_hit_rate` ->
  `"cache hit rate"`).

`to_dict()`'s JSON shape (`build/reports/compile.json`) is unaffected
in structure -- each `stage_timings[*]` entry gains one new key,
`"metrics"` (a plain `dict`, `{}` for a stage that reports none), and
the report gains one new top-level key, `"stale_artifacts_deleted"`.
Both are additive, matching every other report-schema change this
compiler has made (see `BUILD_REPORTS.md`'s "Report schema: additive,
not versioned up").

## Why this is safe under Compiler Law #1

Every metric here is read-only bookkeeping about counts and byte sizes
already being computed as a side effect of work the stage was already
doing -- nothing new is read from disk or the Canon to produce a
metric, and no metric value ever feeds back into what gets rendered,
skipped, or published. `execute_timed()`'s reset happens *before* the
stage runs and the snapshot happens *after*, so metrics cannot
influence the stage's own behavior mid-execution, and cannot leak
across stage boundaries.

Two categories of existing golden/determinism tests needed
(anticipated, not reactive) normalization once metric *values* started
varying legitimately between different flag configurations, even
though metric *presence and structure* stayed deterministic --
`timing.pop("metrics", None)` was added at 6 sites (5 in
`tests/integration/test_compiler_determinism.py`'s flag-pair
comparisons -- `parallel` vs sequential, `cache` vs no-cache,
`profile` vs no-profile, full vs incremental, and the standard
same-Canon-twice golden test; 1 in
`tests/compiler/test_incremental_stable_output.py`), the same
treatment `duration_seconds` already gets at every one of those sites.
`stale_artifacts_deleted` was added to
`test_incremental_stable_output.py`'s `_EXCLUDED_TOP_LEVEL_REPORT_FIELDS`
for the same reason `published_artifacts`/`assets_published`/
`generated_assets` already are there: an incremental compile
legitimately deletes real files a fresh full compile of the same final
state never had to create in the first place (there was nothing to
delete), which is the feature working correctly, not output drifting.

## Verification

`tests/compiler/test_timing.py` -- `execute_timed()`'s reset/snapshot
mechanism directly: a stage that reports no metrics gets `{}`; a stage
that reports metrics gets exactly those on its own `StageTiming`; one
stage's metrics never leak into the next stage's; `last_stage_metrics`
is reset before every stage, not accumulated across stages.

`tests/compiler/test_load_canon.py`,
`test_generate_missing_assets_stage.py`,
`test_compile_lessons_stage.py`, `test_compile_curriculum_stage.py`,
`test_publish_generated_assets_stage.py` -- each instrumented stage's
metrics directly, including the cases that exercise every branch:
cold vs. warm cache, sequential vs. parallel `workers`/
`execution_mode`, a content change producing `cache_invalidations`,
incremental filtering producing `entities_reused`/`bands_reused`, and
an orphan Lesson / unresolvable grade band producing
`entities_invalid`/`bands_invalid`.

`tests/compiler/test_incremental_stable_output.py`'s existing
"incremental after a removal matches a fresh full compile" golden test
now also asserts directly on the new field:
`full_result.report.stale_artifacts_deleted == 0` (nothing to delete
in a fresh compile) and `incremental_result.report.stale_artifacts_deleted
> 0` (the incremental compile actually removed the disappeared
Lesson's files from `build/`).

`tests/compiler/test_report.py` -- `CompilationReport.from_context`
carries `stage_timings[*].metrics` and `stale_artifacts_deleted`
through unchanged.

679 of 685 executable tests pass (659 prior + 20 new: 6 timing + 4
LoadCanonStage + 2 GenerateMissingAssetsStage + 3 CompileLessonsStage
+ 3 CompileCurriculumStage + 2 PublishGeneratedAssetsStage); the 6
failures are the same pre-existing, unrelated CLI-output-formatting
issues confirmed untouched by every version this session.

## What's deferred

- **`PublishPackagesStage` metrics.** Deliberately out of scope for
  this version: unlike the five stages instrumented here,
  `PublishPackagesStage`'s unit of work is a multi-package,
  multi-publisher structure (`PackagePlan` -> `PackageExecutor` ->
  one `PackageResult` per declared package, each with its own
  artifacts and its own publisher type -- see
  `MULTI_PACKAGE_PUBLISHING.md`), not a flat count of entities or
  bytes. A metrics shape that did this stage justice would need its
  own per-package breakdown, not the same five-counter convention
  every other stage here uses -- a genuinely separate design task
  rather than a natural extension of this version's pattern.
- **Compile history / trend tracking across many compiles.** Called
  out explicitly by the user's own framing of this version ("richer
  per-stage metrics *before* compile-history tracking") as the
  deliberately-not-chosen alternative. Every metric in this version is
  still a single-compile snapshot -- `build/reports/compile.json` is
  overwritten every run, same as before. Nothing here appends to a
  log or lets a caller ask "how did LoadCanonStage's cache hit rate
  trend over the last 20 compiles." `BUILD_REPORTS.md`'s "What's
  deferred" section already covers this gap in more detail (a
  persisted, append-only history format; a `forge report` CLI family)
  -- this version doesn't change that picture, only makes each
  individual snapshot richer.
- **No metrics on stages this version didn't touch.**
  `ValidateCanonStage`, `DependencyGraphStage`, `TopologicalOrderStage`,
  `BuildKnowledgeModelStage`, `PublishKnowledgeGraphStage` still report
  an empty `metrics: {}` -- `stage_timings`' wall-clock number is all
  they have. None of these were named in the user's request (files,
  cache, incremental entities, workers, artifacts, bytes), and none of
  them have an obviously analogous counter to add without inventing
  scope the request didn't ask for.
