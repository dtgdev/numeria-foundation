# Build Reports (v0.36.0)

## Where this fits

The last of the user's "Forge Compiler Maturity" roadmap's four
workstreams -- Validation (v0.33.0), Incremental compilation
(v0.34.0), Diagnostics (v0.35.0), Build reports (this version). Unlike
Validation, this bullet had no user-provided sub-list to work from, so
this version's own gap analysis (read `compiler/report.py`,
`compiler/build_reports.py`, `foundation_compiler.py`'s stage
sequence, `cli.py`, and `docs/architecture/VISUAL_BUILD_EXPLORER.md`'s
own account of what Studio had to work around) found six concrete
gaps, scoped down to a "core" of four with the user's confirmation
(see "What's deferred" below for the other two).

## No per-stage timing

`CompilationReport.duration_seconds` (v0.19.0) has always been
compile-wide only -- a single number bracketing the entire
`FoundationCompiler.compile()` call. With eleven `CompilerStage.execute()`
calls now running inline every compile (`LoadCanonStage` through
`PublishPackagesStage`), plus whatever `extra_stages`/extensions add,
there was no way to tell which stage a slow compile actually spent its
time in.

The fix is deliberately the smallest mechanism that answers this: no
`PassManager`, no stage-registry rework (the pipeline is still eleven
literal, ordered calls in `foundation_compiler.py` -- that didn't
change). `numeria_forge.compiler.timing` adds `StageTiming` (a frozen
`name`/`duration_seconds` pair -- as of v0.42.0, also a `metrics` dict;
see below) and `execute_timed(context, stage)`, a
thin wrapper around `stage.execute(context)` that records how long the
call took onto `context.stage_timings`. Every inline stage call in
`foundation_compiler.py` was rewritten to go through it, and
`Compiler.compile()`'s generic stage loop (used for `extra_stages` and
the legacy per-manifest.yaml package pipeline) was too -- one
mechanism, not two. `CompilationReport.stage_timings` carries it
through to both `to_dict()` (machine-readable) and
`format_human_readable()` (a new "Stage timings:" section, sorted
slowest-first).

`StageTiming` lives in its own module rather than `context.py` or
`report.py`: `context.py` needs it as a real (non-`TYPE_CHECKING`)
import for the `stage_timings` field, and `execute_timed()` needs
`CompilerContext` for its own signature -- putting both in either of
those two modules would create an import cycle.

Recorded by class name (`type(stage).__name__`), not the
`CompilerStage.name` property some stages override -- matches every
other stage reference in this codebase (log lines, docstrings, this
doc's own stage list) and stays stable even for a stage whose `name`
is computed.

**v0.42.0 -- "Stage Metrics"**: `duration_seconds` alone can say
*which* stage was slow, not *why*. `StageTiming.metrics` (structured
counters -- cache hit rate, worker count, entities rendered/reused,
bytes read/written, ...) fills that gap for five of the eleven stages.
See `docs/architecture/STAGE_METRICS.md` for the full design; this was
the "richer per-stage metrics" item explicitly deferred by
`COMPILER_PROFILING.md`'s own "What's deferred" section.

## No per-artifact manifest

`context.published_assets` (populated by every publish-adjacent stage)
already carries real per-file data -- `PublishResult(publisher, path,
media_type)` -- but `CompilationReport` only ever aggregated it into
counts (`published_by_format`). A caller wanting "which exact files
did this compile write" had no report-level answer; `build_explorer_service.py`
(Studio, v0.32.0) works around this today by re-scanning `build/` by
directory-naming convention instead of reading it off the report.

`CompilationReport.published_artifacts` fixes this: every
`PublishResult` from `context.published_assets`, sorted by path for a
stable, scannable manifest, added to `to_dict()`'s
`"published_artifacts"` key. Built from `published_assets` (what
actually landed on disk this compile), not `generated_assets` (what
was queued before publishing) -- the manifest describes real output,
not intermediate state.

Deliberately **not** rendered in `format_human_readable()`. A real
Canon's compile can publish hundreds of files; a wall of paths would
clutter the terminal summary for a compile that already reports
`published_by_format` counts there. Same precedent `packages` already
established (`format_human_readable()` shows package status/artifact
*counts*, full artifact detail is `to_dict()`-only) -- consistent, not
a new pattern.

## The on-disk diagnostics.md wasn't sorted

v0.35.0 ("Diagnostics") added `sorted_diagnostics_for_display()` and
wired it into `CompilationReport.format_human_readable()` and
`CanonValidationReport.format_human_readable()` -- but not into either
report's *file writer*. `compiler/build_reports.py`'s
`_format_diagnostics_markdown()` and its twin in
`domain/canon/validation/build_reports.py` both iterated
`report.diagnostics` directly, so the terminal output of `forge
compile`/`forge validate` was sorted (errors before warnings, then by
code) while the `build/reports/diagnostics.md` /
`validate-diagnostics.md` files those same commands write to disk
were still in raw producer order -- an inconsistency within v0.35.0's
own scope, not something new this version introduced. Both writers now
call `sorted_diagnostics_for_display()` too, so all four
diagnostics-facing surfaces (two terminal outputs, two on-disk files)
agree.

## Report schema: additive, not versioned up

`CompilationReport.REPORT_SCHEMA` has been the literal string
`"numeria.compile-report.v1"` since v0.23.0, unchanged through four
subsequent versions that each added real new top-level keys:
`incremental`/`affected_entity_count` (v0.27.0), `validators`/
`categories` (v0.35.0), and now `stage_timings`/`published_artifacts`
(this version). Nothing in this codebase or `apps/studio`'s backend
gates behavior on the schema string's value -- both places that
reference it (`test_report.py`, `apps/studio/backend/tests/test_compiler_router.py`)
only assert it equals the v1 literal.

Bumping to `v2` was considered and deliberately not done: every change
since v0.23.0 has been strictly additive (new keys; no existing key
was renamed, retyped, or removed), which is exactly the kind of change
a versioned schema is meant to *not* require a bump for -- a consumer
that ignores unknown keys keeps working unmodified. What was missing
wasn't a version number, it was a changelog. This document is that
changelog for `v1`:

| Version | Change |
|---|---|
| v0.14.0 | `stages_executed`, `characters_processed`, `assets_published`, `generated_assets`, `diagnostics`, `errors`/`warnings`/`success` |
| v0.17.0 | `graph_statistics` |
| v0.19.0 | `duration_seconds`, `entity_counts`, `relationship_count`, `published_by_format` |
| v0.23.0 | `schema` key + `REPORT_SCHEMA` (`v1`), `packages`, `provenance` |
| v0.27.0 | `incremental`, `affected_entity_count` |
| v0.35.0 | `validators`, `categories` |
| v0.36.0 | `stage_timings`, `published_artifacts` |

A real breaking change to any existing key (a rename, a type change, a
removal) is what should trigger a `v2` -- that's a decision for
whenever it's actually needed, not a preemptive one to make now.

## Verification

Real, executed `FoundationCompiler` runs against both a synthetic
fixture and the real repository's actual Canon: `stage_timings`
correctly records six stages (the real Canon still fails validation on
the same 13 pre-existing errors from v0.33.0, so generation-stage
execution never begins -- expected, unchanged from before this
version) in the correct order with real wall-clock durations;
`published_artifacts` correctly lists the three knowledge-graph export
files. Two independent full compiles of the real Canon: stage *names*
and their *order* match exactly; the artifact manifest matches exactly
once each run's own absolute build directory is normalized away (the
same expected non-determinism source diagnostic `location` paths
already had before this version); the full `to_dict()` matches once
`duration_seconds`, `stage_timings[*].duration_seconds`, and
`provenance.compilation_id`/`compiled_at` are excluded, same as every
determinism check since v0.19.0. 592 of 598 executable tests pass (15
new tests added this version, all passing); the 6 failures are the
same pre-existing, unrelated CLI-output-formatting issues documented
since v0.34.0's regression run, confirmed via `git diff` untouched by
this version.

Two existing golden determinism tests
(`test_incremental_stable_output.py`, `test_compiler_determinism.py`)
needed updating, not because they found a real regression, but because
their existing normalization allowlists (fields that legitimately,
correctly differ between two compiles by design -- wall-clock timing,
fresh UUIDs) needed the same two new fields added to them:
`stage_timings[*].duration_seconds` (per-entry wall-clock, same
treatment as the top-level `duration_seconds` they already excluded)
and, in the full-vs-incremental comparison specifically,
`published_artifacts` as a whole key (an incremental compile
legitimately republishes fewer artifacts than a full one -- the same
category `published_by_format`/`assets_published`/`generated_assets`
were already excluded for, for the identical reason).

## What's deferred

Two of the six original gap-analysis findings, left for a later
version (user-confirmed scope: "Core only: items 1, 3, 4, 6" from the
six presented):

- **Compile history at the compiler/CLI layer.** `build/` (including
  `build/reports/`) is unconditionally overwritten every compile --
  confirmed directly in `write_build_reports`'s own docstring, and
  independently by `VISUAL_BUILD_EXPLORER.md`'s admission that
  `numeria_forge` "has no notion of compile history," which is why
  Studio had to build its own separate, backend-only mechanism
  (`build/studio/history.jsonl`) instead of the compiler having one.
  Anyone using the CLI directly, not through Studio, still has zero
  history/trend capability after this version. Real, substantial new
  feature scope (a persisted, append-only history format; retention/
  rotation questions Studio's own "What's deferred" section already
  flagged) -- not a natural extension of this version's report-shape
  enrichments.
- **A `forge report` CLI command family** (re-print the last report,
  list/diff compile history). Explicitly dependent on the history
  mechanism above existing first; deferred alongside it for that
  reason.
