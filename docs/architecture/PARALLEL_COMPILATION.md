# Parallel Compilation (v0.37.0)

## Where this fits

Not part of either of the user's two prior roadmaps -- both the
original v0.14.0-v0.32.0 plan and "Forge Compiler Maturity"
(v0.33.0-v0.36.0) are now fully built. Every version since v0.27.0
flagged "parallel compilation" as deferred, each time for the same
reason: it's a real performance feature with real risk against
Compiler Law #1 (determinism), deserving its own careful design pass
rather than being squeezed into an unrelated version. This is that
version. User-confirmed scope: `LoadCanonStage` only, out of the two
options presented (the other being LoadCanonStage plus the generation/
publish stages).

## Why this stage, and why it's safe

`CanonLoader.load()`'s per-file read+parse loop is the proven,
measured dominant cost of a compile at scale -- the v0.34.0 benchmark
script's own `cProfile` findings (`docs/architecture/INCREMENTAL_COMPILATION.md`)
already established that every compile, incremental or not, re-reads
and re-parses every `entity.yaml`, since content-hash diffing needs
each entity's current content to know what changed. Every other stage
(`GenerateMissingAssetsStage`, `PublishGeneratedAssetsStage`, ...) can
be skipped or filtered by incremental compilation; this one can't.

The read+parse work is also embarrassingly parallel *in the part that
actually matters*: reading one `entity.yaml` and parsing its YAML is
completely independent of every other file's. The only place order
matters is the duplicate-id check (`if entity_id in canon.entities`),
which requires knowing what's already been loaded -- and that's
exactly the part that stays sequential.

`CanonLoader.load()` is now two phases:

1. **`_read_and_parse(path)`** -- pure, stateless, safe to call from
   any thread. Returns either a `CanonEntity` or a `CanonLoadError`,
   never touches a `Canon`.
2. **`_merge(result, canon)`** -- always sequential, one call at a
   time, over `sorted(knowledge_root.rglob("entity.yaml"))` -- the
   exact same order `parallel=False` always used. This is the only
   step that mutates `canon`, and the only step whose order affects
   the outcome (which file wins a duplicate id, and what the resulting
   error message cites as "already used by").

`parallel=True` runs phase 1 across a `ThreadPoolExecutor`, collected
via `executor.map()` -- which returns results in *input* order (the
order `paths` were submitted in), not completion order, regardless of
which thread actually finished first. Phase 2 then runs exactly as it
always has. **Compiler Law #1 holds by construction**: nothing about
which thread wins a race, or how many threads ran, can reach the
merge step, because the merge step never asks.

Threads, not processes: no pickling of `CanonEntity`/`Canon`/
`CompilerContext` across a process boundary, no IPC complexity. This
matters because the two things a compile actually waits on --
`Path.read_text()`'s disk I/O, and PyYAML's C-accelerated parser (see
below) -- both release the GIL, so threads get real benefit without
multiprocessing's overhead and risk.

## A second, larger, unconditional win: `CSafeLoader`

While benchmarking, a separate, more consequential finding: `yaml.safe_load()`
*always* uses PyYAML's pure-Python `SafeLoader`, even when the
C-accelerated `CSafeLoader` (a binding over libyaml, confirmed
installed in this environment) is available -- this is not a
`parallel=` concern at all, it's a preexisting inefficiency in how
every version since v0.14.0 called PyYAML. `CSafeLoader` is a
behaviorally-identical, equally-safe drop-in -- confirmed empirically
by parsing every one of this repository's 123 real `entity.yaml`
files with both loaders and diffing the results: zero mismatches.
`CanonLoader` now picks `CSafeLoader` once at import time (module
constant `_YAML_LOADER`), falling back to the pure-Python `SafeLoader`
when libyaml isn't installed (not guaranteed in every environment) --
correctness never depends on which one runs, only speed. Used
identically by both the sequential and parallel code paths, so
`parallel=` never changes *what* gets parsed, only how the work is
scheduled.

This alone measured a **~4-6x** sequential speedup at synthetic scale
(see "Verification" below) -- a free, unconditional win, independent
of the `parallel=` flag entirely.

## Verification

Correctness (the part that actually matters for Compiler Law #1):

- Every `SafeLoader`/`CSafeLoader` output compared across this
  repository's real 123 entity files: identical.
- A synthetic 3-way, then 5-way duplicate-id race, run 20 times each
  with `parallel=True, max_workers=8`: the winner (sorted-first path)
  and the exact duplicate-id error message were identical across
  every single run.
- Five independent full compiles of the real repository's Canon with
  `parallel=True`: identical `CompilationReport` content (after the
  same timestamp/UUID/wall-clock normalization every determinism check
  since v0.19.0 already applies).
- A golden test (`test_parallel_load_produces_identical_output_to_sequential`)
  compiling the same fixture Canon once with `parallel=False` and once
  with `parallel=True`, in two independent directories: byte-identical
  `CompilationReport` JSON.
- 601 of 607 executable tests pass (9 new tests added this version,
  all passing); the 6 failures are the same pre-existing, unrelated
  CLI-output-formatting issues confirmed untouched by this version.

Performance (measured honestly, not assumed):

At 10,000 synthetic entities (`scripts/benchmark_incremental_compilation.py`'s
fixture builder, `--entities 2000` → 5 files per Concept):

| Configuration | Time |
|---|---|
| `SafeLoader`, sequential | 3.706s |
| `SafeLoader`, `parallel=True` | 4.255s (**slower**) |
| `CSafeLoader`, sequential | 0.521s |
| `CSafeLoader`, `parallel=True` | 1.212s (**slower**) |

`CSafeLoader` alone is an unconditional ~6.4x win. `parallel=True`
measured **consistently slower than sequential** in this sandbox, at
this scale, with or without `CSafeLoader` -- thread-pool overhead
(creation, GIL handoff between threads) outweighed any benefit from
overlapping disk reads, most likely because this environment's
filesystem I/O is already fast enough (low-latency, probably cached)
that there was little wait-time to actually overlap in the first
place. This is not a claim that threading never helps here -- a
real disk with real seek latency, a much larger Canon, or a different
host's scheduler could tip this the other way -- but it's not
something this version can respectably claim without measuring, so
it's reported as measured, not asserted.

This is why `parallel=True` is opt-in and defaults to `False`
(`FoundationCompiler.compile(parallel=False)`, `forge compile
--parallel`), the same shape `incremental=` (v0.27.0) already
established: a real, correct feature, worth having available, but not
assumed to help everywhere -- worth benchmarking against a real
Foundation and a real deployment target before turning it on. The
unconditional `CSafeLoader` swap needs no such flag or caveat, since
it has no measured downside anywhere.

## What's deferred

- **Parallelizing `GenerateMissingAssetsStage`/`PublishGeneratedAssetsStage`.**
  The scoping option not chosen -- deliberately left for a later
  version if `LoadCanonStage`'s parallelism (or `CSafeLoader` alone)
  turns out not to be enough. The same map/sequential-reduce pattern
  established here would apply directly; the risk is in getting three
  stages' worth of reduce-ordering right instead of one.
- **Process-based parallelism.** Not attempted -- threads already
  capture the available GIL-releasing work (disk I/O, `CSafeLoader`'s
  C-level parsing) without multiprocessing's pickling/IPC complexity.
  Worth reconsidering only if a future stage's bottleneck turns out to
  be genuinely CPU-bound pure-Python work that doesn't release the
  GIL.
- **Auto-tuning or auto-enabling `parallel=`** based on Canon size or
  a measured benchmark. `--parallel` is a manual opt-in; the compiler
  doesn't try to guess when it would help, consistent with this
  version's own finding that the answer is genuinely
  environment-dependent.
