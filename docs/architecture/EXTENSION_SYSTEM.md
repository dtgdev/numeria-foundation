# Extension System (v0.28.0, scoped core)

## What this is, and what it deliberately is not

`docs/architecture/ROADMAP_GAP_ANALYSIS.md`'s v0.28 section found a
complete, well-designed `numeria_forge.extensions` package --
`Extension`, `ExtensionContext`, `ForgeRegistries`,
`CompilerHookRegistry`, `HookPoint`, `ExtensionLoader`,
`ExtensionManager` -- that nothing in the real compiler pipeline ever
called. `FoundationCompiler.compile()` had no notion of extensions at
all; the six existing `HookPoint`s were named after a legacy,
per-`manifest.yaml` pipeline (`LoadManifestStage` /
`RegisterBuiltinArtifactsStage` / `RenderTemplatesStage` /
`PublishArtifactsStage`) that itself never invoked them either. The
package was dormant, not missing.

This version revives it rather than inventing a second mechanism:
`FoundationCompiler` now discovers and registers extensions at the
start of every `compile()` call, and runs their hooks at six *new*
`HookPoint`s named after the pipeline that actually matters --
`FoundationCompiler.compile()` itself, the one every real Foundation
(including this monorepo's own `knowledge/`) goes through.

What this deliberately does not do: give extensions write access to
`domain.canon.validation.CanonValidator`'s real validation pipeline
(see "What's deferred" below), change default compiler behavior when
zero extensions are installed, or replace `extra_stages` (the
v0.19.0 "Compiler Hardening" extension point for adding whole
`CompilerStage`s). Hooks and `extra_stages` solve different problems
-- see "How this relates to `extra_stages`" below.

## Why this was the right thing to build next

Per the user's own framing going into this version: "revive it rather
than invent another mechanism... keep the core small and let the
ecosystem grow through extensions." Building a second plugin
mechanism alongside an existing, unused one would have been the
opposite of that -- more surface area, not less, and a second thing
for a future contributor to wonder "which one do I use?" about.
Reviving the dormant package meant the actual new work was narrow:
new `HookPoint`s naming the real pipeline, a resilient way to run
hooks without one broken extension taking down a compile, and wiring
both into `FoundationCompiler.compile()`.

## The two kinds of `HookPoint`

```python
class HookPoint(str, Enum):
    # Legacy per-manifest.yaml pipeline (v0.19.0). Defined, not wired.
    AFTER_LOAD_MANIFEST = "after_load_manifest"
    AFTER_REGISTER_ARTIFACTS = "after_register_artifacts"
    BEFORE_RENDER = "before_render"
    AFTER_RENDER = "after_render"
    BEFORE_PUBLISH = "before_publish"
    AFTER_PUBLISH = "after_publish"

    # Foundation-wide pipeline (v0.28.0). Wired into
    # FoundationCompiler.compile().
    AFTER_LOAD_CANON = "after_load_canon"
    AFTER_VALIDATE_CANON = "after_validate_canon"
    AFTER_BUILD_KNOWLEDGE_MODEL = "after_build_knowledge_model"
    BEFORE_GENERATE = "before_generate"
    AFTER_GENERATE = "after_generate"
    AFTER_COMPILE = "after_compile"
```

The first six were left exactly as they were -- still defined (so
nothing importing them breaks), still unwired (nothing in the legacy
per-package `Compiler` pipeline calls `CompilerHookRegistry.run()`
today, and this version doesn't change that pipeline). Wiring those in
too was explicitly out of scope: that pipeline runs once per
`manifest.yaml`, not once per Foundation, and giving it hooks is a
separate, smaller design question that didn't need to block this one.

The six new points are placed around the stages of
`FoundationCompiler.compile()` that produce state an extension would
plausibly want to read or react to:

| HookPoint | Fires... | Gated on `context.success`? |
|---|---|---|
| `AFTER_LOAD_CANON` | right after `LoadCanonStage` | No |
| `AFTER_VALIDATE_CANON` | right after `ValidateCanonStage` | No |
| `AFTER_BUILD_KNOWLEDGE_MODEL` | right after `BuildKnowledgeModelStage` | No |
| `BEFORE_GENERATE` | before `GenerateMissingAssetsStage`, after incremental planning | Yes |
| `AFTER_GENERATE` | after `CompileCurriculumStage`, before publishing | Yes |
| `AFTER_COMPILE` | at the very end, before the `CompilationReport` is built | No (always fires) |

The first three fire unconditionally because the stages they follow
already run unconditionally -- an extension reacting to "Canon loaded"
or "knowledge model built" shouldn't need the Canon to have been fully
valid first. `BEFORE_GENERATE`/`AFTER_GENERATE` only fire inside the
`if context.success:` block, matching that generation itself is
skipped for an invalid Canon. `AFTER_COMPILE` always fires, including
on failure -- and is placed so that anything a hook mutates on
`context` (diagnostics, generated assets) is still reflected in the
`CompilationReport` built immediately afterward, rather than being
silently dropped by running after report construction.

## Failure isolation

Two failure modes are handled, both fail-open (become a WARNING
diagnostic, never crash an otherwise-successful compile):

**A broken `register()`.** `FoundationCompiler._register_extensions`
wraps registering `self._explicit_extensions` and (if
`discover_extensions=True`) `ExtensionManager.load_installed()` in one
try/except. Anything registered before the failure stays registered;
the exception becomes one `extensions.registration-error` diagnostic
and stops *further* registration for that compile.

**A broken hook.** `CompilerHookRegistry.run()` (pre-existing, used by
the legacy pipeline) is untouched -- still stops on the first
exception, since the legacy pipeline's own tests already depend on
that. A new method, `run_collecting_errors()`, isolates each hook from
the others: every hook at a `HookPoint` runs regardless of whether an
earlier one raised, and every failure is collected as a `HookError`
(`hook_point`, `hook_name`, `exception`) instead of propagating.
`FoundationCompiler._run_hooks()` calls this new method and turns each
`HookError` into an `extensions.hook-error` WARNING diagnostic.

This means one badly-behaved extension's hook can never take down a
compile that would otherwise succeed, and can never silently prevent
a *different* extension's hook at the same `HookPoint` from running.

## `context.loaded_extensions`

`CompilerContext.loaded_extensions: tuple[str, ...]` is set once per
compile, to `ExtensionManager.names` -- every extension that
registered successfully this run, sorted. Empty when no extensions are
installed/passed, or when registration failed before any succeeded.
Surfaced on `FoundationCompilationResult.context`, not (yet) on
`CompilationReport` itself -- see "What's deferred".

## Two ways an extension reaches a compile

```python
FoundationCompiler(
    extensions=[MyExtension()],   # explicit -- always registered
    discover_extensions=False,    # skip entry-point discovery entirely
)
```

- **Explicit (`extensions=[...]`).** Mainly for tests and embedders
  that want one specific extension without depending on what's
  installed in the environment. Used throughout
  `tests/compiler/test_extension_wiring.py`.
- **Discovered (`discover_extensions=True`, the default).**
  `ExtensionLoader.discover_entry_points()` reads every entry point
  registered under the `numeria_forge.extensions` group via
  `importlib.metadata.entry_points()` -- i.e. every real Python
  package installed in the environment that declares one. This is the
  real distribution mechanism: an extension is just a pip-installable
  package.

Both can be used together; explicit extensions register first, then
discovered ones.

## Proven end to end

To confirm entry-point discovery actually works (not just constructor
injection), this version built a real, separate, pip-installable
package: `packages/forge-summary-extension/`. Its
`pyproject.toml` declares:

```toml
[project.entry-points."numeria_forge.extensions"]
summary = "forge_summary_extension:SummaryExtension"
```

`SummaryExtension` registers hooks at `AFTER_BUILD_KNOWLEDGE_MODEL`
(captures entity/relationship counts), `AFTER_GENERATE` (captures
generated asset count), and `AFTER_COMPILE` (writes
`build/reports/extension-summary.json`).

It was `pip install`ed into this sandbox (non-editable, since the
sandbox's outdated local `setuptools` can't do PEP 660 editable
installs), and `importlib.metadata.entry_points(group=
"numeria_forge.extensions")` was confirmed to return it. A bare
`FoundationCompiler()` -- zero constructor overrides, the exact call
site any existing embedder already uses -- then compiled a fixture and
produced `result.context.loaded_extensions == ('summary',)` plus a
real `build/reports/extension-summary.json`:

```json
{
  "diagnostic_count": 1,
  "entity_count": 1,
  "extension": "summary",
  "extension_version": "0.1.0",
  "generated_asset_count": 1,
  "relationship_count": 0,
  "success": true
}
```

The package was uninstalled immediately afterward, to keep every
other test/verification run in this session's sandbox hermetic
(`discover_extensions=True` is the default, so a leftover install
would otherwise silently affect unrelated regression runs). Its three
committed files (`pyproject.toml`, `README.md`,
`src/forge_summary_extension/__init__.py`) remain in the repo as a
real, working reference extension -- not a fixture, an actual
installable package.

## How this relates to `extra_stages`

v0.19.0 ("Compiler Hardening") already gave `FoundationCompiler` an
extension point: `extra_stages: Sequence[CompilerStage]`, run via the
existing `Compiler` pass-runner right after
`PublishKnowledgeGraphStage`. That mechanism and this version's hooks
solve different problems and are both kept:

- **`extra_stages`** is for adding a whole new pipeline *stage* --
  something with its own `execute(context)` that reads/writes
  `context` at one fixed point (after the knowledge graph is built,
  before generation). It requires writing a `CompilerStage`.
- **Hooks** are for reacting to *existing* stages at several points
  across the whole pipeline, packaged as a distributable, discoverable
  `Extension` -- no `CompilerStage` subclass needed, and not limited
  to one insertion point.

An extension's `register()` can also call
`ExtensionContext.register_artifact`/`register_template_root` (existing,
pre-v0.28.0 `ForgeRegistries` capabilities) -- this version didn't
change those, only added `register_compiler_hook`'s real wiring.

## Related: Plugin API v1 (v0.39.0)

`Extension` and `ExtensionContext`, along with `HookPoint`, are now
part of the frozen `numeria_forge.api` surface -- re-exported there
unchanged, alongside `CompilerStage`, `CanonValidator`, `Publisher`,
and the artifact-generation types. See
`docs/architecture/PLUGIN_API.md` for the compatibility contract and
change policy this adds on top of everything below, which is
otherwise unchanged by that version.

## What's deferred

- **The legacy six `HookPoint`s remain unwired.** The per-`manifest.yaml`
  pipeline (`LoadManifestStage`/`RegisterBuiltinArtifactsStage`/
  `RenderTemplatesStage`/`PublishArtifactsStage`, run once per package
  inside `FoundationCompiler.compile()`'s package-workspace loop) still
  never
  calls `CompilerHookRegistry.run()`. Wiring those in is a smaller,
  separate design question -- that pipeline runs N times per compile
  (once per `manifest.yaml`), so "which compile's hooks fire, and with
  what context" needs its own answer rather than reusing this
  version's per-compile registration.
- **`register_validator` doesn't reach real Canon validation.**
  `ExtensionContext.register_validator()` populates
  `domain.validators.ValidatorRegistry` -- a pre-existing,
  already-disconnected interface (`validate(value) -> tuple[str,
  ...]`) that nothing in the real Canon validation pipeline
  (`domain.canon.validation.CanonValidator`, used by
  `ValidateCanonStage`, interface `validate(context:
  ValidationContext) -> ValidationResult`) ever reads. This gap
  predates v0.28.0; this version did not close it, since doing so
  would mean designing a second, compatible validator interface (or
  changing `CanonValidator`'s own interface) rather than "wiring up
  what already exists" -- a materially bigger change than this
  version's scope.
- **`context.loaded_extensions` isn't on `CompilationReport`.** It's
  available on `FoundationCompilationResult.context` (in-process
  callers, including all of this version's tests) but not serialized
  into `build/reports/compile.json`. Extensions that need to record
  their own presence/output can do so themselves (as
  `forge-summary-extension` does), which was sufficient proof for this
  version; a first-class report field is a small, natural follow-on
  if a real need for it shows up.
- **No CLI surfacing.** `forge compile` doesn't yet print which
  extensions loaded, or expose `--no-extensions`. `discover_extensions`
  is a constructor argument today, reachable by any Python embedder,
  not yet threaded through to a CLI flag.

## Tests

- `tests/extensions/test_new_hook_points.py` -- the six new
  `HookPoint` members exist and the six legacy ones are unchanged;
  `run_collecting_errors` isolates one hook's failure from the rest
  registered at the same point, and returns an empty tuple when
  nothing's registered or everything succeeds; `run()` (the
  pre-existing method) is confirmed unchanged -- still stops on first
  exception.
- `tests/compiler/test_extension_wiring.py` -- `FoundationCompiler`
  integration, via `extensions=[...], discover_extensions=False`
  (hermetic against whatever's installed in the environment running
  the tests): all six new `HookPoint`s fire in the correct pipeline
  order; `context.loaded_extensions` reflects registered names (and is
  empty with none registered); a hook can read real pipeline state
  (`AFTER_BUILD_KNOWLEDGE_MODEL` sees the knowledge model,
  `AFTER_GENERATE` sees `context.generated_assets`); a broken hook
  becomes exactly one `extensions.hook-error` WARNING diagnostic
  without failing an otherwise-successful compile, and doesn't block
  other extensions' hooks at the same point; a broken `register()`
  becomes exactly one `extensions.registration-error` diagnostic;
  `FoundationCompiler(discover_extensions=False)` (no `extensions=`)
  behaves exactly as a pre-v0.28.0 compile would -- empty
  `loaded_extensions`, no `extensions.*` diagnostics.
- `tests/extensions/test_extension_loader.py` -- pre-existing;
  exercises `ExtensionLoader` against mocked entry points. One test in
  this file (`test_loader_discovers_extensions`) is skipped by this
  session's custom test harness, which doesn't understand
  `unittest.mock.patch` decorators -- a harness limitation, not a
  source or coverage gap (the test itself, and the underlying
  `ExtensionLoader` behavior it covers, are both unaffected by
  v0.28.0).
