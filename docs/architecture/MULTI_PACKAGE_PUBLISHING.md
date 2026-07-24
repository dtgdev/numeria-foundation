# Multi-Package Publishing (v0.23.0, scoped core)

## What this is, and what it deliberately is not

The governing spec (`Numeria_Forge_v0.23_Multi-Package_Publishing_
Requirements.pdf`) is a formal, MoSCoW-prioritized requirements
document: fifteen functional requirements (MP-001 through MP-015),
ten diagnostic codes (PKG001-PKG010), a four-state package status
model, a required nine-field provenance record per artifact,
determinism/security requirements, and a golden-path acceptance
scenario. v0.23.0 ships exactly the **Must**-priority scope: MP-001
through MP-008 and MP-012 through MP-015. Three Should-priority
requirements are explicitly deferred, with no partial or speculative
implementation of any of them:

- **MP-009** (`forge compile --dry-run`) -- validate and print package
  plans without writing artifacts.
- **MP-010** (`forge compile --package <name>`) -- compile one named
  package only.
- **MP-011** (syntactic validation of *disabled* packages) -- this one
  comes almost entirely "for free," since `PackagePlanner` already
  validates every package's structural shape (PKG002-PKG006)
  regardless of `enabled`... except it doesn't, on purpose: a disabled
  package is skipped before planning even starts (see "Status model"
  below), so it is never checked. Implementing MP-011 properly would
  mean running planning-only validation against disabled packages too
  -- a real, scoped addition, not something already covered, and it is
  left for a future release rather than half-built here.

This mirrors the "scoped core" discipline of v0.20.0 (Lesson Compiler)
and v0.22.0 (Curriculum Compiler): build the Must-priority
requirements against real, existing machinery, and defer anything
without a real precedent to justify it now.

## Architecture: what maps to what

| Spec component (section 6) | This implementation |
| --- | --- |
| PackageDefinition | `packaging.definition.PackageDefinition` / `PublisherSpec` |
| PackageSelector | `packaging.selector.PackageSelector` / `SelectorRule` |
| PackagePlanner | `packaging.planner.PackagePlanner` |
| PackageExecutor | `packaging.executor.PackageExecutor` |
| ArtifactRecord | `packaging.record.ArtifactRecord` / `SourceObjectRef` |
| PackageResult | `packaging.result.PackageResult` |
| CompilationReport | `compiler.report.CompilationReport` (extended, not replaced) |

All new domain modeling lives in a new top-level package,
`numeria_forge.packaging`, distinct from both `numeria_forge.
publishing` (the existing `Publisher[T]`/`PublishContext`/
`PublishResult` triad, reused unmodified) and `numeria_forge.domain.
manifests` (the legacy, per-directory `manifest.yaml` pipeline, which
this feature runs *alongside*, not instead of -- see "Coexistence with
the legacy manifest.yaml pipeline" below).

The pipeline (`compiler.stages.publish_packages.PublishPackagesStage`)
matches the spec's own sequence almost exactly: `Discover Project` (=
`FoundationLoader`, extended -- see below) `| Load + Validate Canon`
(`LoadCanonStage`/`ValidateCanonStage`, pre-existing, run once,
foundation-wide) `| Load + Validate Package Definitions` +
`Build Package Plans` + `Detect Path Conflicts` (all three folded into
one `PackagePlanner.plan()` call) `| Execute Packages` +
`Collect Artifact Records` (`PackageExecutor.execute()`, once per
package) `| Write Unified Report` (`CompilationReport`, extended with
`packages`/`provenance` fields, written to `build/reports/
compile.json` exactly as it always was).

## What already did most of the work

The existing `Publisher[T]` ABC (`publish(value, context) ->
PublishResult`) was, before this release, effectively dead code: the
one concrete implementation (`CharacterYamlPublisher`) was never wired
into `FoundationCompiler`. Its shape matched the spec's own
"Publisher" glossary term closely enough that all three new publisher
types (`"yaml"`, `"markdown"`, `"json-index"`) implement it directly,
with zero changes to the ABC itself -- see "Publisher options without
changing the ABC" below for the one place this needed care.
`PublishContext`/`PublishResult` are reused completely unmodified,
satisfying the spec's own Definition-of-Done requirement ("existing
publisher APIs remain backward compatible") by construction rather
than by migration shim.

`domain.artifacts.ArtifactRegistry` (register-once, raise-on-duplicate,
keyed by name) is the direct structural precedent for `packaging.
registry.PublisherTypeRegistry` (keyed by publisher *type* string
instead of template name). `CanonValidatorRegistry`'s alternative,
immutable-functional shape was considered and rejected -- publisher
types have no category/dependency/ordering concerns to justify the
extra complexity that shape exists for.

`GenerateMissingAssetsStage`'s `_entity_view(entity)` (a
template-friendly dict with `title`/`slug` fallbacks so Jinja2's
`StrictUndefined` never raises on the ~90 real entities that predate
Canon Law #1's slug requirement) is duplicated, not imported, into
`packaging.publishers.entity_markdown` -- it is a private helper of a
compiler stage, not a public API, so the "markdown" publisher type
gets its own copy rather than reaching into that module. Both copies
render the same `concept/README.md.j2` template identically for the
same entity.

## Deliberate deviations from the spec's literal text

Every deviation below is a considered engineering call, not an
oversight -- each is also called out at the point it happens in the
relevant module's docstring.

### `numeria.yaml` schema: additive, not replaced

The spec's example manifest uses `schema: numeria.project.v1` /
`project: {name, version}` as top-level keys. The real, already-in-use
`numeria.yaml` schema (in this repository and any Foundation `forge
init` has already scaffolded) uses `schema_version: "1.0"` /
`foundation: {id, name, version}` / `knowledge_root` / `workspaces`.
Adopting the spec's literal key names would have meant renaming a
production schema out from under every existing Foundation. Instead,
v0.23.0 adds a new `publishing:` block *additively*:

```yaml
publishing:
  output_root: build/packages       # optional, defaults to build/packages
  packages:
    canon:                          # package name = the mapping key
      version: "1.0.0"
      enabled: true                 # optional, defaults to true
      output: canon                 # relative to output_root
      selectors:
        include: {types: [...], ids: [...], tags: [...], realms: [...], statuses: [...]}
        exclude: {...}              # same shape, optional
      publishers:
        - type: yaml
          options: {preserve_order: true}
      policy:
        on_error: fail-fast         # or "continue"
      metadata: {}
```

A Foundation with no `publishing:` block (every real repository today)
parses to an empty `PublishingManifest` (`packages=()`), and
`PublishPackagesStage` is a no-op when `packages` is empty -- verified
directly: compiling this repository's own `numeria.yaml` before and
after this feature produces identical `context.published_packages ==
()` and zero behavior change anywhere else in the pipeline.

The package-name-as-mapping-key idiom (`packages: {canon: {...}}`, not
`packages: [{name: canon, ...}]`) matches both the spec's own example
manifest and this codebase's existing convention for the same shape
(`knowledge/curriculum/grade-bands.yaml`, `ontology/relationship-
types.yaml`).

### Provenance: factored onto one `CompilationProvenance`, not repeated per artifact

Section 8 lists nine provenance fields "required per artifact,"
including project name/version, Forge version, and schema version --
identical across every artifact in one compile. Repeating six
invariant fields on every single `ArtifactRecord` (a real compile can
produce dozens) would be pure duplication with no informational gain.
`CompilationProvenance` (`packaging.record`) holds those six fields
once, attached to `CompilationReport.provenance`; each `ArtifactRecord`
carries the three fields that actually vary per artifact (source
object IDs/versions, resolved path, checksum, etc.). A consumer
reconstructs the full nine-field record described in the spec by
combining `provenance` with any one `ArtifactRecord` -- nothing is
dropped, only de-duplicated.

`compilation_id`/`compiled_at` are, by construction, never
reproducible between two separate compiles of identical input --
exactly the same category of field `CompilationReport.
duration_seconds` already was (v0.19.0). They are excluded from
determinism comparisons the same way (see `tests/integration/
test_compiler_determinism.py`'s `_report_dict_excluding_duration`,
extended in this release to also strip these two fields).

### Publisher options: threaded through `PublishContext.metadata`, not a new `publish()` parameter

`Publisher.publish(self, value: T, context: PublishContext) ->
PublishResult` is the existing, unmodified abstract method signature.
A manifest's `publishers: [{type: yaml, options: {...}}]` needs to get
those `options` to the publisher somehow, but adding an `options`
parameter to `publish()` would change the ABC every existing and
future `Publisher` implementation must satisfy -- exactly the kind of
breaking change the spec's own Definition of Done rules out.

`PublishContext` already carries a free-form `metadata: dict`.
`packaging.options.with_publisher_options()` builds a new
`PublishContext` with the resolved `PublisherSpec.options` stashed
under one reserved metadata key; `packaging.options.
publisher_options()` reads it back. `PackageExecutor` calls the former
before invoking any publisher; a publisher that wants its options
calls the latter (see `PackageEntityYamlPublisher`'s `preserve_order`
option). `CharacterYamlPublisher` and any other pre-v0.23 `Publisher`
never looks at this key, so the change is purely additive.

### PKG005 narrowed to what a planner can actually check

The spec's PKG005 meaning is "invalid selector field or unsupported
Canon type." This implementation checks only the second half: a
selector's `types` entry that names something not among the
non-relationship entity types actually present in the *loaded* Canon
(case-insensitively). It does not separately validate unrecognized
YAML keys inside a `selectors:` block -- no other manifest parser in
this codebase validates unknown keys either (`FoundationLoader`
silently ignores unrecognized top-level keys in `numeria.yaml` today),
so adding that check only for package selectors would be new,
unscoped surface area with no precedent to justify it.

### PKG006 scoped to package output directories, not individual artifact paths

The spec's PKG006 meaning is "resolved artifact path conflicts with
another package." Detecting conflicts at the level of individual
artifact paths would require knowing every publisher's exact
output-naming scheme ahead of actually running it -- not a generic
property `PackagePlanner` can query without executing (or simulating)
every publisher first. Two enabled packages resolving to the same
*output directory* is the unambiguous, tractable case this
implementation catches, at planning time, before any writes happen.
Finer-grained detection (e.g. two packages with different output
directories that still happen to collide via an unusual publisher) is
deferred.

### PKG008 not implemented

"Disabled package contains deprecated configuration" has no
corresponding concept anywhere in Forge -- no notion of "deprecated
package configuration" exists to check a package against. Implementing
this diagnostic would mean inventing a deprecation-tracking mechanism
with nothing real behind it yet. Not implemented, consistent with the
"don't build speculative machinery" discipline applied throughout this
release.

### PKG011 added, beyond the spec's PKG001-010 table

Section 7's diagnostic table enumerates ten codes but has no entry for
"a publisher raised an exception instead of returning a
`PublishResult`." This is a real, necessary failure mode --
`PackageExecutor` must do *something* when a publisher's `publish()`
call raises, and letting it crash the whole `forge compile` run would
contradict this feature's own "Trustworthy Failure" framing (section
7's title). `PKG011` (`ERROR`, "publisher raised an exception during
execution") fills this gap: the exception is caught, attributed to the
specific package and publisher, and handled by that package's
`on_error` policy exactly like PKG009/PKG010.

### `"tutor-json"` not implemented as a distinct publisher type

The spec's example manifest references a `tutor-json` publisher type
implying a specific AI-tutor consumption schema. No tutor-runtime
payload shape exists anywhere in Forge today to model that schema
against. The generic `"json-index"` type (an index of every selected
entity: id, type, title) is the precedent-justified shape actually
built. The golden-path acceptance scenario's "three packages" release
metric (section 10) is satisfied structurally by naming the third
package `tutor-runtime` and giving it a `json-index` publisher, rather
than inventing a fourth, speculative publisher type.

### CLI flags: `--clean` not implemented alongside `--dry-run`/`--package`

Section 9's CLI table lists `--dry-run`, `--package <name>`, and
`--clean` alongside plain `forge compile`. `--dry-run` and `--package`
map directly to the explicitly-deferred MP-009/MP-010. `--clean`
("remove each selected package output before publishing") has no
MP-number of its own in the confirmed Must scope either, and depends
on `--package`-style selection to have a "selected package" to clean
in the first place -- deferred alongside the other two rather than
built as an orphaned flag with no selection mechanism behind it.
`forge compile` (no flags) already runs every enabled package on every
invocation, satisfying the Must-priority CLI requirement.

## Status model

Four statuses, matching section 7 exactly:

- **`success`** -- every publisher ran and completed; no `ERROR`
  diagnostics.
- **`partial`** -- `on_error: continue` let execution finish despite
  at least one failed artifact/publisher.
- **`failed`** -- either `on_error: fail-fast` stopped the package
  after its first failure, or it never reached execution at all (a
  planning-time `ERROR`: unknown publisher type, path conflict, output
  escaping the output root, ...).
- **`skipped`** -- `enabled: false`. Since v0.23's Must scope has no
  `--package` CLI filtering (MP-010, deferred), this is the only way a
  package is skipped today.

`PackagePlanner.plan()` returns three buckets (`plans`, `skipped`,
`failed`) plus every diagnostic collected, grouped both as one flat
list and per-package (`diagnostics_by_package`) so `PublishPackagesStage`
can build a complete `PackageResult` for every declared package --
including ones that never got a `PackagePlan` at all.

## Determinism and Canon protection

Directly verified, not just asserted:

- **Canon immutability**: hashing every file under `knowledge/` before
  and after a compile that declares and runs three packages produces
  identical output. `PackageSelector` only ever reads `CanonEntity`
  objects already loaded into memory by `LoadCanonStage`; no package
  publisher is ever given a path under `knowledge/` to write to.
- **Cross-run determinism**: two clean compiles of the same fixture
  Canon (`shutil.rmtree(root / "build")` between them) produce byte-
  identical artifact checksums for every package, every time.
- **Stable ordering**: `PackageSelector.select()` sorts selected
  entities by id; `PackageExecutor` sorts each package's
  `ArtifactRecord`s by resolved path before returning; `Publish
  PackagesStage` orders `PackageResult`s by manifest declaration order
  (section 6: "packages execute in manifest order by default"), not
  execution or alphabetical order.
- **Atomic writes**: `packaging.atomic_write.write_atomic()`
  (`tempfile.mkstemp` in the destination's own directory + `os.
  replace()`) is a new, standalone helper -- deliberately not a change
  to the existing `RepositoryWriter` used throughout the rest of the
  compiler pipeline, which has different (non-atomic,
  overwrite-by-flag) semantics that other callers depend on.
- **Checksums after file closure**: `packaging.checksum.
  sha256_of_file()` always hashes bytes already written to disk, never
  an in-memory string -- no code path can compute a checksum before a
  write completes, by construction.

## Coexistence with the legacy `manifest.yaml` pipeline

The pre-existing per-directory `manifest.yaml` system (`LoadManifestStage`
/ `RegisterBuiltinArtifactsStage` / `RenderTemplatesStage` /
`PublishArtifactsStage`, one hardcoded `EntityDefinition` per package,
legacy `numeria:<type>:<slug>` id scheme) is structurally incompatible
with "select many Canon objects by type/tag/status into one
centrally-declared package" -- it was never a candidate to extend.
`PublishPackagesStage` runs independently, immediately after
`PublishGeneratedAssetsStage` and before the legacy per-`manifest.yaml`
loop, inside the same Canon-validity-gated block. Both coexist
unmodified; a Foundation using only the legacy system sees zero
behavior change, exactly as verified for this repository's own
`numeria.yaml`.

## Exit code rule

Section 7: "the overall command exits non-zero when any required
package fails." No special-casing was added to `forge compile` for
this. `PublishPackagesStage` folds every planning-time (`PKG001`-
`PKG007`) and execution-time (`PKG009`-`PKG011`) `ERROR` diagnostic
into `context.diagnostics`, the same list every other stage already
reports into. `CompilationReport.success` (and therefore `forge
compile`'s existing `if not result.success: raise typer.Exit(code=1)`)
was already wired to "no diagnostic in this list is an `ERROR`" before
this feature existed -- a required package failure makes it `False`
by the same mechanism an invalid Canon always has.
