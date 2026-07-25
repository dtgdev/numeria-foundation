# Plugin API v1 (v0.39.0)

## Where this fits

User request: "Stable public plugin API (v1). Freeze extension points
for validators, artifact generators, publishers, and stages so third
parties can build against Forge without worrying about internal
refactors." Research going into this version found more already built
than expected: `CompilerStage`, `CanonValidator`, `Publisher`, and
`Artifact`/`ArtifactDefinition`/`ArtifactRegistry` are all already
clean, minimal, ABC-or-dataclass-based extension points, and v0.28.0's
"Extension System" already built a working, proven, entry-point-based
distribution mechanism (`Extension`, `ExtensionContext`,
`forge-summary-extension` as a real installed-and-verified reference
plugin). What was missing wasn't design -- it was a *promise*: nothing
said which of these module paths were safe for a third party to
depend on versus incidental to today's package layout, and nothing
would fail a build if one of them changed shape by accident.

Scoped, per the user's confirmed choice among three options
presented, to **documentation and enforcement only** -- no code
behavior changes, and no resolution of the one known gap this
research surfaced (see "What's deferred"). The four interfaces named
were already correct; freezing them didn't require redesigning them.

## What "v1" actually is

A single, deliberate import surface: `numeria_forge.api`. Every
symbol it re-exports already existed somewhere else in `numeria_forge`
before this version -- nothing about *how* Forge works changed.
What's new is the commitment attached to importing from this specific
module: Forge will not break your code across a minor or patch release
if you only ever import from here.

```python
from numeria_forge.api import (
    PLUGIN_API_VERSION,      # "1.0.0"

    # Stages
    CompilerStage, CompilerContext,

    # Validators (Canon)
    CanonValidator, ValidationContext, ValidationResult,

    # Publishers
    Publisher, PublishContext, PublishResult,
    PublisherGranularity, PublisherTypeRegistry,

    # Artifact generation
    Artifact, ArtifactDefinition, ArtifactRegistry,

    # Shared
    Diagnostic, Severity,

    # Distribution mechanism
    Extension, ExtensionContext, HookPoint, CompilerHook,
)
```

Before this version, the same functionality required reaching into
internal module paths directly --
`numeria_forge.domain.canon.validation.base.CanonValidator`,
`numeria_forge.publishing.publisher.Publisher`, and so on -- which
worked, but gave no signal about which of those paths Forge considers
part of its public contract. `numeria_forge.api` is that signal, and
now the *only* import path this project's own documentation and
tests treat as stable.

## The four extension points, and what "frozen" means for each

Two different kinds of guarantee are in play, and conflating them
would overstate what's actually frozen:

**ABC method signatures are frozen exactly.** `CompilerStage.name`/
`.execute(context)`, `CanonValidator.name`/`.validate(context)`,
`Publisher.name`/`.publish(value, context)`, and `Extension.name`/
`.register(context)` will not gain a required parameter, lose a
parameter, or change a return type within v1. A subclass written
against today's `numeria_forge.api` will still satisfy the ABC after
any future v1.x release.

**Companion dataclasses split into two groups with different
guarantees**, because that's how they were already built, not a new
distinction invented for this version:

- **Growth-designed contexts** -- `ValidationContext` (its own
  docstring: "the point of a dedicated context object... is that
  future validators can need more... without changing every
  validator's signature again") and `PublishContext` (carries an
  open `metadata: dict[str, Any]` field specifically for this). A
  future version can add a field to either without that being a
  breaking change for existing plugin code, which only ever reads the
  fields it already knows about.
- **Plain result/value dataclasses** -- `ValidationResult`,
  `PublishResult`, `Artifact`, `ArtifactDefinition`. No escape hatch:
  these are constructed by Forge itself (a validator returns a
  `ValidationResult`; `GenerateMissingAssetsStage` reads an
  `ArtifactDefinition`) and read by plugin code on the other side.
  Adding a required field to one of these *is* a breaking change,
  full stop, and treated as a major-version event under this
  contract.

**`CompilerContext` is deliberately not frozen the same way.** It's
re-exported (a `CompilerStage.execute(context: CompilerContext)`
implementation needs the type to type-check against), but its field
set has grown in nearly every version this session shipped
(`stage_timings` in v0.36.0, `loaded_extensions` in v0.28.0, ...) and
freezing it would either be dishonest about that trend or would block
future compiler features from ever reaching `context`. `CompilerContext`
follows the same **additive-only** policy `REPORT_SCHEMA` already
established for `CompilationReport` (`BUILD_REPORTS.md`): existing
fields don't change meaning or get removed within v1, new fields can
appear in any release, and a `CompilerStage` should only ever read the
fields it specifically needs, never assume the field set it saw today
is exhaustive.

## Change policy

- **Patch/minor** (`1.0.x`, `1.x.0`): new symbols added to
  `numeria_forge.api`; new fields added to a growth-designed context
  or to `CompilerContext`; new `HookPoint`s. Existing code keeps
  working unchanged.
- **Major** (`x.0.0`): a signature change to any of the four ABCs, or
  a field change to a plain result/value dataclass. Requires: a
  deliberate edit to `tests/api/test_plugin_api_v1.py`'s lock
  assertions (the enforcement mechanism -- see "Verification"), a
  changelog entry in this document, and a bump to
  `numeria_forge.api.PLUGIN_API_VERSION`. No major bump has happened
  yet; v1.0.0 is this version's baseline.
- `PLUGIN_API_VERSION` is independent of `numeria_forge.__version__`
  (currently `"0.1.0"`, unrelated to this project's own `vX.Y.0`
  per-feature roadmap numbering) -- it versions the contract in this
  document specifically, not the package as a whole.

## The distribution mechanism

Freezing the four interfaces doesn't by itself explain how a third
party's implementation reaches a real compile. That's
`numeria_forge.extensions` (v0.28.0, revived and wired that version --
see `EXTENSION_SYSTEM.md`), also re-exported here: an `Extension`
subclass's `register(context: ExtensionContext)` can call
`register_artifact`, `register_template_root`, `register_validator`,
and `register_compiler_hook`, and the extension reaches a real compile
either via `FoundationCompiler(extensions=[...])` (explicit) or by
declaring a `numeria_forge.extensions` entry point in its own
`pyproject.toml` (discovered automatically, the real pip-install
story, proven end to end by `packages/forge-summary-extension/`).

Publishers reach a real compile differently -- not through
`ExtensionContext` at all, but by being registered into a
`PublisherTypeRegistry` instance that's passed directly to
`PackagePlanner`/`PackageExecutor` (`numeria_forge.packaging`). This
version re-exports `PublisherTypeRegistry` as part of the frozen
surface precisely because that's the real, current mechanism -- it's
honestly documented here rather than implying `ExtensionContext`
covers it when it doesn't (see "What's deferred").

## Verification

`tests/api/test_plugin_api_v1.py` is the actual enforcement mechanism
behind every claim above, not just documentation of intent:

- Locks `PLUGIN_API_VERSION` and the exact `numeria_forge.api.__all__`
  set.
- For each of the four ABCs, locks `__abstractmethods__` and the
  exact `inspect.signature()` of every abstract method (including the
  `name` property) -- a signature change fails this test immediately,
  whether or not the change happens to be compatible with any real
  plugin.
- For each locked dataclass, locks the exact field list (name, type,
  whether it has a default, whether it has a default factory) via
  `dataclasses.fields()`.
- Implements a minimal, working subclass of `CompilerStage`,
  `CanonValidator`, `Publisher`, and `Extension` using *only* symbols
  imported from `numeria_forge.api` (never reaching into an internal
  module), and exercises each one -- proving the frozen surface is
  actually sufficient to build a real plugin, not just that the
  symbols happen to be importable. Also proves `PublisherTypeRegistry`
  and `ArtifactRegistry` are independently usable the same way.
- Confirms `Diagnostic`/`Severity`/`HookPoint` re-exported here are
  the *same* objects used internally (`is`, not just equal) -- a
  plugin's `isinstance` checks against a `Diagnostic` it didn't
  construct itself depend on that being true, not just structurally
  similar types by coincidence.

21 new tests, all passing. 644 of 650 executable tests pass overall
(623 prior + 21 new + 6 known-baseline failures, unchanged from every
prior version this session -- the same pre-existing, unrelated
CLI-output-formatting issues).

## What's deferred

- **The validator interface duplication.** Confirmed still open, not
  resolved this version (the user's chosen scope: "documented freeze
  only," not "freeze + resolve validator duplication," of the three
  options presented). Two competing interfaces exist:
  `CanonValidator` (`validate(context: ValidationContext) ->
  ValidationResult`, what `ValidateCanonStage` actually runs, and the
  one frozen as v1 here) and `numeria_forge.domain.validators.Validator`
  (`validate(value) -> tuple[str, ...]`, what
  `ExtensionContext.register_validator()` actually wires to --
  `EXTENSION_SYSTEM.md`'s own "What's deferred" already flagged that
  this second path never reaches real Canon validation). This version
  deliberately did not exclude, deprecate, or otherwise touch the
  second interface, and did not add it to `numeria_forge.api` either
  -- it's neither frozen nor formally discouraged by this document,
  just left exactly as found. A future version choosing the wider
  scope option would settle this by excluding
  `domain.validators.Validator` from the frozen surface explicitly
  (marking it legacy) or by closing the wiring gap so it reaches real
  validation too.
- **No `register_publisher` on `ExtensionContext`.** Publishers are
  frozen as an interface (`Publisher`, re-exported here) but aren't
  reachable through the same discoverable-extension mechanism
  artifacts/validators/hooks are -- a plugin author has to construct
  and pass a `PublisherTypeRegistry` directly today, which this
  document is honest about rather than implying otherwise. Closing
  that gap is a `numeria_forge.extensions` change, out of this
  version's documentation-and-tests-only scope.
- **No `forge plugin` CLI tooling** (list installed extensions, show
  the resolved `PLUGIN_API_VERSION`, scaffold a new plugin package).
  Not asked for; `forge-summary-extension`'s existing
  `pyproject.toml` remains the reference example for how to structure
  a real installable plugin.
- **No published/versioned package on PyPI.** `numeria_forge.api`
  exists inside this monorepo's `numeria_forge` package; a plugin
  today depends on `numeria_forge` itself being installed (as
  `forge-summary-extension` already does), not on a separately
  versioned "plugin SDK" package. Splitting one out wasn't asked for
  and would be a packaging change bigger than "freeze what already
  exists."

## Changelog

- **v0.39.0 -- 1.0.0.** Initial frozen v1: `CompilerStage`,
  `CanonValidator`, `Publisher`, `Artifact`/`ArtifactDefinition`/
  `ArtifactRegistry`, plus `Extension`/`ExtensionContext`/`HookPoint`
  and the shared `Diagnostic`/`Severity` type.
