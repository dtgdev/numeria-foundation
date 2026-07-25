# Persistent Canon Caching (v0.38.0)

## Where this fits

A direct, user-proposed follow-on to v0.37.0 ("Parallel Compilation"):
that version's own honest benchmark found `parallel=True` unreliable
(measured *slower* than sequential in this sandbox), while switching
to PyYAML's `CSafeLoader` was an unconditional, substantial win. The
user's observation motivating this version: a thread pool can only
ever shuffle *when* work happens within one compile; it can't make a
compile skip work it didn't need to redo at all. Persistent, cross-run
caching of parsed Canon data can -- and, cache-hit for cache-hit, at
a much lower fixed cost than spinning up threads.

## What gets cached, and what doesn't

`CanonLoader.load()`'s only truly reusable-across-runs output is the
*parsed* form of a file's content -- the `dict` `yaml.load()` returns.
Everything else (the resulting `CanonEntity`, `Canon.entities`, every
downstream validator/stage's output) is cheap to rebuild from that
dict and *must* be rebuilt fresh every compile regardless, since it
depends on the whole Canon, not one file in isolation. So the cache is
narrowly scoped: `{content_hash: parsed_data}`, nothing more.

Keyed by **SHA-256 of the file's raw bytes**, not by path -- the same
hash semantics `numeria_forge.compiler.incremental._hash_entity`
already established for v0.27.0's change-detection state ("the most
faithful 'did this change' signal, since it reflects the actual bytes
on disk"). Two files with byte-identical content share one cache
entry; a file that's moved or renamed without its content changing
still hits the cache under its new path, since the key never mentions
a path at all. **Every file's raw bytes are still always read and
hashed, cache hit or not** -- there's no cheaper way to know a file is
unchanged that's still trustworthy. An mtime-only check (skip reading
entirely if `mtime`/size match a remembered value) was considered and
rejected: mtime is not a reliable stand-in for content on every
filesystem or through every workflow (a same-second edit, a `git`
checkout that doesn't preserve mtimes, a build running inside a
container with a different clock), and Compiler Law #1 doesn't budget
room for "usually correct." What the cache actually removes is the
UTF-8 decode and YAML parse -- the CPU-bound part v0.37.0 already
identified as the dominant cost, not the I/O read.

Only **successful** parses are cached. A `CanonLoadError` (bad YAML,
wrong shape, missing `id`/`type`) is never cached -- these are rare,
cheap to re-detect, and there's no real value in remembering a
transient error state across runs.

## Where it lives, and why it can't grow forever

`build/.forge-load-cache.json`, alongside `.forge-incremental-state.json`
(v0.27.0) -- same reasoning: tying it to `build/` means a deliberate
clean rebuild (wiping `build/`) also wipes the cache, so a stale cache
can never survive a rebuild a person explicitly asked for.

Self-pruning by construction, not by any explicit cleanup step: every
compile persists a **fresh** cache containing only the hashes it
actually encountered *this run* (whether served from the previous
cache or freshly parsed) -- never a running accumulation of every hash
ever seen. Rename a file, edit it, or delete it, and its old hash
simply doesn't appear in the next saved cache. Confirmed directly by
`test_cache_is_self_pruning_after_a_file_is_removed`.

Unlike `IncrementalState`, this cache carries **no `forge_version`
gate**. A cached entry is a fact about PyYAML and the file's raw
bytes ("this is what `yaml.load()` returned for this exact content"),
not about `numeria_forge`'s own version -- there's nothing a compiler
upgrade could invalidate here the way an upgrade could invalidate
`IncrementalState`'s affected-set logic.

## Compiler Law #1: no weaker than v0.37.0's argument, for the same reason

The correctness argument mirrors v0.37.0's parallel-loading one almost
exactly, because it's the same shape of change: **what** gets parsed
never changes, only **whether the parse actually has to happen**.
`_read_and_parse(path, previous_cache)` is still a pure function (of a
path plus a read-only previous-cache dict); `_merge` is still the only
step that mutates the `Canon`, still sequential, still in the same
sorted-path order it always used. `cache_path=` composes with
`parallel=True` without conflict for the same reason: `previous_cache`
is read-only, so concurrent lookups from multiple threads need no
locking.

One correctness detail specific to caching, not parallelism: a cache
hit returns a **deep copy** of the cached dict, never the cached
object itself. Nothing in `numeria_forge` mutates `CanonEntity.data`
in place today (`CanonEntity` is `frozen=True`, and a repository-wide
grep for in-place mutation of `.data` found zero call sites before
this was written) -- but without the copy, two files sharing one
cache entry would also share one dict *object* in memory, an aliasing
hazard a future change could trip over silently. The copy costs
little next to a full YAML parse and removes the hazard entirely
rather than documenting around it.

## Verification

Correctness: a cold-then-warm round trip on a 10-entity fixture
confirms identical parsed data; a real content edit between runs
confirms the cache correctly misses and reparses; a corrupted cache
file falls back to a fresh parse rather than crashing (fail-open,
matching `load_state`'s v0.27.0 precedent); a golden test compiling
the same fixture once with `cache=False` and once with `cache=True`
in independent directories produces byte-identical `CompilationReport`
JSON; a second golden test compiles the same directory twice with
`cache=True` and confirms the warm-cache run matches the cold-cache
run exactly. 623 of 629 executable tests pass (22 new tests added
this version, all passing); the 6 failures are the same pre-existing,
unrelated CLI-output-formatting issues confirmed untouched by this
version.

Performance, measured honestly (same discipline as v0.37.0-- reported
as measured, not assumed):

At 10,000 synthetic entities (`scripts/benchmark_incremental_compilation.py`'s
fixture builder, `--entities 2000`):

| Configuration | Time |
|---|---|
| No caching | 0.633s |
| Cold cache (first run, writes the cache) | 0.771s |
| Warm cache (second run, all unchanged) | 0.377s |

**Warm-cache speedup: 1.68x** over no caching at all -- on top of
v0.37.0's own ~4-6x `CSafeLoader` win, which this version's numbers
already include (both benchmarks share the same loader). A cold-cache
run is measurably *slower* than no caching (hashing every file plus
writing the cache file back is pure overhead the first time, with
nothing yet to skip) -- expected, and the reason this feature's value
is specifically about repeated compiles of a mostly-unchanged Canon
(the common case during real authoring), not a one-off compile.

Combining `cache=True` with `parallel=True` was also measured, not
assumed to compose well just because both are individually correct:
it doesn't help here. With caching already making each file's
per-file work cheaper, a thread pool's fixed overhead (already a net
loss on its own per v0.37.0's findings) becomes a *larger* fraction of
the now-smaller remaining work, not a smaller one. `cache=True`
sequential (0.356s) meaningfully outperformed `cache=True` +
`parallel=True` (1.063s) on the same warm-cache run. The two flags
remain independently available and independently opt-in --
`parallel=` may still be worth trying in a different, higher-I/O-
latency environment -- but they are not presented as complementary.

## What's deferred

- **Reusing this cache's hash inside `numeria_forge.compiler.incremental`.**
  `compute_state()`'s `_hash_entity()` re-reads and re-hashes every
  entity's `source_path` a *second* time, entirely independently of
  this cache -- an already-loaded `Canon` gets its files re-read once
  more just to compute the change-detection hash. Since this version's
  `CanonLoader` now computes that exact same SHA-256 as part of
  reading each file anyway, a future version could thread the hash
  computed during loading through to `IncrementalState` and eliminate
  the second read+hash pass entirely. Not attempted here: doing it
  well means either changing `CanonEntity` to optionally carry its own
  content hash, or changing `compute_state()`'s signature to accept
  hashes from the caller -- a real interface change to a module this
  version's own scope was deliberately kept independent of, not a
  natural side-effect to bundle in unannounced.
- **Cache warming/pre-population tooling.** No `forge cache warm` or
  similar -- the cache only ever grows organically, one real compile
  at a time. Not asked for, and speculative without a concrete use
  case (e.g. CI wanting to seed a cache before the first real compile)
  actually surfacing one.
- **A cache size or entry-count limit.** Self-pruning keeps the cache
  bounded by "however many distinct file contents exist in the Canon
  right now," which is already bounded by the Canon's own size -- a
  separate cap wasn't judged to solve a problem this version actually
  has.
