# Compiler Profiling (v0.41.0)

## Where this fits

User request: "Compiler observability, including structured timing,
stage metrics, and build provenance to make optimization
data-driven. Compiler profiling and tracing (`forge compile
--profile`) to show where time is spent across [the pipeline]."
Research going into this version found the observability half largely
already built -- v0.36.0 ("Build Reports") added per-stage wall-clock
timing (`stage_timings`) and a per-artifact manifest
(`published_artifacts`); v0.23.0 added compile-wide provenance
(`CompilationProvenance`: project/forge/schema versions,
`compilation_id`, `compiled_at`). What none of that answers is the
literal second half of the request: *why* a slow stage is slow, at
function granularity, not just "`LoadCanonStage` took 8ms." Scoped, per
the user's confirmed choice among three options presented, to exactly
that: `forge compile --profile`. A compile-history log and richer
per-stage metrics (cache hit rate, worker counts, ...) remain
deliberately deferred -- see "What's deferred."

## What `stage_timings` can't answer

`StageTiming` (v0.36.0) is one wall-clock number per top-level
`CompilerStage.execute()` call -- accurate, cheap, and exactly the
right granularity for "which of the ~11 stages should I look at
first." It cannot say anything about what happens *inside* that call:
whether `LoadCanonStage`'s time went to disk I/O, YAML parsing, SHA-256
hashing (v0.37.0-v0.40.0's `CanonLoader`), or something else entirely.
Answering that needs a real profiler -- a tool that records, for every
function call made during the profiled period, how many times it was
called and how long it took, both on its own and including everything
it called.

## What `--profile` does

`FoundationCompiler.compile(profile=True)` runs the entire compile
under Python's built-in `cProfile`, then writes a plain-text report to
`build/reports/profile.txt`. Two ranked views over the same
underlying call statistics (`numeria_forge.compiler.profiling`):

* **By cumulative time** (`cumtime`) -- includes time spent in
  functions a given function called. The closest thing to "where did
  the wall clock actually go" -- a thin wrapper function that itself
  does almost nothing but calls into something expensive still shows
  up high here, which is usually where you want to start looking.
* **By own time** (`tottime`) -- excludes time spent in called
  functions. Once cumulative time has pointed at a broad area (e.g.
  "most of it's under `LoadCanonStage`"), this answers which specific
  function's *own* code, not something it calls, is actually slow.

Both are exactly the two sorts `python -m cProfile -s cumulative` /
`-s tottime` already offer -- deliberately familiar to anyone who has
profiled a Python program before, rather than a bespoke format someone
has to learn.

```
$ forge compile --profile
...
Profile written to /path/to/project/build/reports/profile.txt
```

```python
FoundationCompiler().compile(root, profile=True)
```

## How this relates to `stage_timings`

Deliberately *not* merged into one report, and deliberately not
attributed back to individual stages. `cProfile` records call
statistics for the whole profiled period; correlating a given
function call with "which `CompilerStage` was running at the time"
would mean either instrumenting every stage boundary with its own
`Profile.enable()`/`disable()` pair (real, multiplied overhead -- ~11
stage-boundary pairs instead of one profiled region) or guessing from
qualified function names alone, which is unreliable: `Path.read_bytes`,
PyYAML's C parser, and Jinja2's renderer are all called from multiple
stages, not uniquely identifying any one of them. Reading
`stage_timings` (which stage) alongside `profile.txt` (which function,
across the whole compile) answers both questions without conflating
them into a report that gets either one wrong.

## Why this is safe under Compiler Law #1

Purely observational, by construction, not just in practice:
`profiler.enable()`/`disable()` bracket the *existing* compile call
(renamed to `FoundationCompiler._compile_impl` so the public
`compile()` method could become a thin wrapper) without touching a
single line of what that call does. `cProfile` reads the interpreter's
own call/return events; it never reads or writes anything the compile
pipeline's actual logic depends on. Two verifications, not just this
reasoning: a determinism-style golden test
(`test_profile_produces_identical_report_to_no_profile`,
`tests/integration/test_compiler_determinism.py`) compiles the same
fixture Canon once with `profile=False` and once with `profile=True`
in independent directories and asserts byte-identical
`CompilationReport` JSON (after the same duration/provenance/
stage-timing normalization every other flag's determinism test in this
file already applies); a second test
(`test_profile_true_and_false_produce_the_same_build_output`) compares
every file actually written under `build/` (excluding `reports/`,
which legitimately differs -- `profile.txt` itself only exists when
profiling) between the two runs.

`profile=True` never fails a compile that would otherwise succeed: a
profiled `_compile_impl` that raises still has its profiler disabled
(the `try`/`finally` around the call), and simply propagates the
exception exactly as an unprofiled compile would -- there is no
`result.context` to write a profile report against in that case, so
(matching every other report this compiler writes) nothing is written,
same as an unprofiled compile that never got far enough to produce a
`CompilationReport` either.

## Overhead

`cProfile` is a real profiler, not a sampling one -- it instruments
every function call, which has real (if usually modest) overhead.
That's why `profile=` follows the same opt-in, default-`False` shape
every other observability/performance flag this session has added
(`incremental=`, `parallel=`, `cache=`): worth having, not worth
paying for on every compile.

## Verification

`tests/compiler/test_profiling.py` -- `format_profile_report`/
`write_profile_report` directly against a real, small `cProfile.Profile`
run: both ranked sections are present and named correctly, the `limit`
argument is respected, the report is written under
`build/reports/profile.txt`, and an existing report is overwritten
rather than appended to (matching every other `build/reports/` file's
unconditional-overwrite convention). `tests/compiler/test_foundation_compiler.py`
-- `profile=False` never writes a report; `profile=True` writes one
containing both section headers; the two flags produce identical
`build/` output. `tests/test_cli_compile.py` -- `forge compile
--profile` writes the report and prints where; `forge compile` without
the flag never does. `tests/integration/test_compiler_determinism.py`
-- the two golden tests described above. 659 of 665 executable tests
pass (649 prior + 10 new); the 6 failures are the same pre-existing,
unrelated CLI-output-formatting issues confirmed untouched by this
version.

## What's deferred

- **Compile history / trend tracking across many compiles.** Each
  compile's `profile.txt` (like `compile.json`) is overwritten by the
  next one -- there is no append-only log correlating profiling data,
  timing, or provenance across a series of compiles, which is what
  "make optimization data-driven" (the other half of the user's
  original request) really needs: a single compile's numbers are a
  snapshot, not a trend. This was the middle option (of three
  presented) the user did not choose for this version -- left for a
  dedicated future version rather than folded in here unannounced.
- ~~**Richer per-stage metrics on the report itself.**~~ Built in
  v0.42.0 -- "Stage Metrics": cache hit/miss rate, parallel worker
  count, incremental entities/bands rendered vs. reused, bytes read/
  written, each attributed to the specific stage that produced it, on
  `StageTiming.metrics`. See `docs/architecture/STAGE_METRICS.md`.
- **No raw `.prof` dump.** `pstats.Stats.dump_stats()` can write the
  profiler's raw binary data for tools like `snakeviz` or
  `gprof2dot` to visualize -- not built here, to keep this version's
  surface to a single, dependency-free, human-readable text report.
  A real, concrete request for a specific downstream tool would be
  the natural trigger to add it, rather than speculatively supporting
  every possible consumer.
- **`--profile` on no other command.** `forge validate`, `forge
  graph`, etc. have no equivalent flag -- `forge compile` is by far
  the most expensive command in this CLI and the one the user's
  request was actually about; extending the same pattern elsewhere is
  straightforward if a real need for it shows up.
