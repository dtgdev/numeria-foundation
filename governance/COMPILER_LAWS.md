# The Laws of the Compiler

Where `CANON_LAWS.md` records the binding rules the Canon's *data*
must obey, this document records the binding rules the Forge
*Compiler* itself must obey -- properties of the compilation process,
not the content being compiled.

---

## Compiler Law #1 — Compilation Is Deterministic

> Same Canon + Same Compiler Version = Identical Output.

Concretely:

- No timestamps in generated output or reports.
- No random IDs.
- No hidden AI calls during compilation.
- No network dependence.
- Everything reproducible: compiling the same Canon twice, on the same
  compiler version, produces byte-identical output.

### Why

This is what makes versioned educational content, reproducible builds,
CI/CD, and eventually certification or regulated educational workflows
possible. A compiler whose output depends on *when* or *where* it ran
can't be trusted to answer "did this content actually change" -- every
diff would be suspect.

### Enforcement

Two layers:

1. **Code audit.** No networking library (`requests`, `urllib`,
   `httpx`, `aiohttp`, raw `socket`) and no `random`/`secrets` appear
   anywhere under `numeria_forge`. `time`, `uuid`, and `datetime` *are*
   imported, but only for two narrowly-scoped, non-content fields that
   are explicitly excluded from every determinism comparison (see
   below), never for anything that affects generated output or
   diagnostics: `foundation_compiler.py` imports `time` (since v0.19.0)
   solely for `CompilationReport.duration_seconds` wall-clock timing,
   and `uuid`/`datetime` (since v0.23.0) solely for
   `CompilationProvenance.compilation_id`/`compiled_at`. Neither field
   is read by any stage, validator, or artifact generator -- they exist
   purely as human-facing metadata on the report itself. No AI provider
   (`numeria_forge.ai`) is wired into `FoundationCompiler`'s pipeline --
   AI-assisted generation is a separate, explicitly-invoked path
   (`forge new concept`, etc.), never something `forge compile`
   triggers on its own. Every place that groups or looks up canonical
   data by a derived key uses a `dict` (Python dicts preserve insertion
   order) or a `list`, never a `set`/`frozenset` whose contents are
   iterated directly into output -- `set` iteration order depends on
   `PYTHONHASHSEED` and is *not* guaranteed stable across process runs,
   unlike `dict`. Where a `set` is used at all (e.g.
   `SemanticGraph.adjacency`'s `wanted` type filter), it's used only
   for membership testing, never iterated. File system walks
   (`CanonLoader`) sort paths explicitly rather than relying on
   OS-reported directory order.
2. **A regression test that proves it, not just asserts it.**
   `tests/integration/test_compiler_determinism.py` builds an identical
   fixture Canon in two independent directories, compiles both, and
   asserts the `CompilationReport` JSON, every generated artifact's
   content, the topological order, and every byte written under
   `build/` are identical between the two runs -- after excluding
   `compilation_id`/`compiled_at`/`duration_seconds`, the same three
   fields the code audit above carves out. A second test compiles the
   same directory twice in a row and asserts the same. If a future
   change introduces non-determinism anywhere else, this is where it
   fails.

### Verified (as of 2026-07-23)

Audited the full `numeria_forge` compiler and semantics packages
against the above; found no violations. Ran the determinism test
against both a synthetic fixture and the real 123-entity knowledge
base (two consecutive `FoundationCompiler().compile()` calls,
comparing `report.to_json()`) -- identical both times. Re-verified
after v0.25.0's `KnowledgeQuery` refactor (`GenerateMissingAssetsStage`,
`PublishPackagesStage`, `PackageSelector`, `PackagePlanner`) -- no
change in outcome.

### Parallel compilation (v0.37.0)

`LoadCanonStage` can now read and parse every `entity.yaml` across a
thread pool (`FoundationCompiler.compile(parallel=True)`, opt-in,
default `False`) instead of one file at a time. This does not weaken
Law #1: the threaded work is a pure, stateless per-file read+parse
step with no shared mutable state; applying each result to the
`Canon` (including the order-dependent duplicate-id check) always
happens afterward, in a single-threaded pass over the same sorted
path order the non-parallel path always used. Which thread finishes
first never reaches that pass. See
`docs/architecture/PARALLEL_COMPILATION.md` for the full argument and
verification (a 20-trial duplicate-id race test, five independent
real-repo compiles, and a golden `parallel=True` vs `parallel=False`
byte-identical-output test).

### Persistent Canon caching (v0.38.0)

`LoadCanonStage` can also skip re-parsing a file entirely when its
exact byte content (SHA-256 of the raw bytes) was already parsed in a
previous `cache=True` compile, reusing the cached parsed dict instead
(`FoundationCompiler.compile(cache=True)`, opt-in, default `False`).
The raw bytes are still always read and hashed on every compile --
nothing here trusts a filesystem timestamp, only actual content. What
gets parsed never changes; only whether the parse actually has to run
does, exactly the same shape of argument v0.37.0's parallel loading
already established. See `docs/architecture/LOAD_CACHE.md` for the
full argument and verification (a corrupted-cache fail-open test, a
real-content-change invalidation test, and a golden `cache=True` vs
`cache=False` byte-identical-output test).

### Compiler profiling (v0.41.0)

`FoundationCompiler.compile(profile=True)` wraps the *entire* existing
compile call in `cProfile.Profile()` without altering a single line of
what that call does -- the profiler only observes function calls and
returns; it reads no state the pipeline's own logic depends on and
writes nothing the pipeline reads back. Two golden tests confirm this
isn't just an argument: `profile=True` vs `profile=False` produce
byte-identical `CompilationReport` JSON, and byte-identical `build/`
output (excluding `build/reports/`, where `profile.txt` itself only
exists when profiling). See `docs/architecture/COMPILER_PROFILING.md`.

### Stage metrics (v0.42.0)

`StageTiming.metrics` (files read, cache hit rate, entities rendered/
reused, bytes written, ...) is read-only bookkeeping about counts
already produced as a side effect of work a stage was already doing --
nothing new is read to compute a metric, and no metric value ever
feeds back into what gets rendered, skipped, or published. Metric
*values* legitimately differ between different flag configurations or
compile histories (a warm cache reports different `cache_hits` than a
cold one, by design) the same way `duration_seconds` always has --
metric *presence and structure* is what Law #1 actually governs here,
and every determinism test that compares two configurations excludes
metric values the same way it already excludes `duration_seconds`. See
`docs/architecture/STAGE_METRICS.md`.

### Known gap (not a Law #1 violation, but adjacent)

`build/` is never cleared before a compile, only overwritten
file-by-file. If a Canon change *removes* an entity (or a manifest
output), the previously-generated file for it is not deleted --
`build/` can accumulate stale, orphaned files across runs with
different Canon content. This doesn't break determinism (recompiling
the *same* Canon still produces identical output), but it does mean
`build/` isn't a strict function of "the current Canon" the way this
Law's spirit implies. Worth a `--clean` flag or a full `build/` wipe
before every compile, if that becomes a real problem.
