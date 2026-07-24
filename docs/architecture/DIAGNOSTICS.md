# Diagnostics (v0.35.0)

## Where this fits

The user's "Forge Compiler Maturity" roadmap lists four workstreams --
Validation, Incremental compilation, Diagnostics, Build reports -- each
its own version, v0.33.0 through v0.36.0
(`docs/architecture/VALIDATION_HARDENING.md`). This is the third:
Diagnostics. Rather than build new diagnostic *machinery* from
scratch, this version's own gap analysis (read every diagnostic-
producing module in `numeria_forge` before writing any code) found
that the machinery -- one shared `Diagnostic`/`Severity` type since
v0.14.0, JSON and human-readable output on both `forge validate` and
`forge compile`, a per-validator/per-category breakdown on
`CanonValidationReport` since v0.21.0 -- was already solid. What was
missing was *precision*: most validators could report several
genuinely different kinds of problem under one shared code, half of
that breakdown machinery never made it onto `forge compile`'s report,
and neither report's terminal output showed the breakdown it computed.
Six concrete, verified gaps came out of that read, scoped down to a
"core" of the first five with the user's confirmation (see "What's
deferred" below for the two left out).

## The problem: one code, many findings

Before this version, `RelationshipValidator` could report nine
distinct kinds of problem -- a missing ontology file, invalid YAML, an
unknown relationship type, a source or target of the wrong type, a
missing source or target entity, a source or target type mismatch --
and every single one carried the code `canon.relationships`, because
every `Diagnostic(...)` call site in the validator used
`code=self.name`. That pattern -- `code=self.name` at every
diagnostic-construction site -- was found (via `grep`, not assumed)
across roughly forty call sites in sixteen files. A caller that wanted
to programmatically distinguish "the ontology file is missing" (fix:
add the file) from "a relationship references a nonexistent entity"
(fix: fix the Canon) had no way to do it short of pattern-matching
free-text `message` strings -- exactly the kind of brittleness a
`code` field exists to avoid. `PublishPackagesStage`'s `PKG001`-`PKG011`
(`docs/architecture/MULTI_PACKAGE_PUBLISHING.md`) was the one existing
counter-example in the codebase: real, stable, per-finding codes with
their own documented catalog.

Not every `code=self.name` site was actually a problem, though --
eight of the twenty default validators (`DuplicateIdValidator`,
`DuplicateSlugValidator`, `CharacterLifecycleValidator`,
`EntitySchemaValidator`, `IdOnlyReferenceValidator`,
`IllustrationValidator`, `DependencyGraphValidator`,
`OrphanedEntityValidator`) only ever produce *one* kind of finding,
so `code == self.name` was already correct for them; splitting a code
that has nothing to distinguish itself from would just be
unnecessary indirection. Design work here meant reading every
validator's actual `validate()` body and counting genuinely distinct
findings, not mechanically replacing every occurrence of the pattern.

The fix, applied to the eleven validators that needed it: a small
class-level constant per finding kind
(`_BAD_ID_FORMAT = "canon.identity.bad-id-format"`, etc.), each new
code still starting with the validator's own `self.name` so the
relationship between a code and its owning validator stays directly
readable from the string. `self.name` itself -- the validator's
registry id, used by `ValidatorSummary`/`CanonValidatorRegistry` for
category/display-name lookups -- was deliberately never touched; only
what gets passed as `code=` to individual `Diagnostic(...)` calls
changed. `LoadIntegrityValidator` needed no new constants at all --
it already had a natural per-kind source it was discarding
(`CanonLoadErrorCode`, e.g. `missing-root`/`parse-error`/
`invalid-shape`), so its fix is `code=f"{self.name}.{error.code.value}"`,
deriving the code from data that already existed. See
`docs/architecture/DIAGNOSTIC_CODES.md` for the full catalog of every
code now in use.

## Breakdown parity: `forge compile` catches up to `forge validate`

`CanonValidationReport` (the `forge validate` report) has had a
per-validator/per-category breakdown since v0.21.0 --
`ValidatorSummary`, `category_summary()`. `CompilationReport` (the
`forge compile` report) never got the equivalent, for a structural
reason: `ValidateCanonStage.execute()` ran every validator, then threw
away each `ValidationResult`'s `.validator` field the moment it
flattened diagnostics into `context.diagnostics`
(`context.diagnostics.extend(result.diagnostics)`, discarding
`result` itself right after). There was no per-validator structure
left by the time `CompilationReport.from_context()` ran to build a
breakdown from.

The fix: `summarize_validation_results()` (extracted from
`CanonValidationRunner.run()`'s own summarization logic into
`domain/canon/validation/report.py`, so both call sites share one
implementation instead of two copies drifting apart) builds a
`tuple[ValidatorSummary, ...]` from a list of results plus a registry.
`ValidateCanonStage` now keeps every `ValidationResult` around long
enough to call it, storing the result on a new
`context.validator_summaries` field before extending
`context.diagnostics` same as before. `CompilationReport` grew a
matching `validator_summaries` field and its own `category_summary()`
method (a second, small implementation rather than a shared base
class -- the two report types have too little else in common to be
worth the coupling), populated from `context.validator_summaries` in
`from_context()`. `to_dict()` gained `"validators"`/`"categories"`
keys in the same shape `CanonValidationReport.to_dict()` already uses,
so a caller that already knows how to read one report's breakdown
knows how to read the other's.

## The breakdown that existed was never actually shown to a human

A second, smaller gap in the same area: `CanonValidationReport`
computed `validator_summaries`/`category_summary()` since v0.21.0, but
`format_human_readable()` never rendered either -- the breakdown only
ever reached a caller through `--json`. Fixed by adding
`format_validator_breakdown()` (also in `domain/canon/validation/report.py`,
imported by `compiler/report.py` so both reports render it identically):
a short "Validators with findings:" section, listing only validators
with a nonzero error or warning count (silent when every validator is
clean, so a passing build's output doesn't grow a wall of "0 errors, 0
warnings" lines for validators that found nothing), inserted right
before the flat diagnostics list in both reports' terminal output.

## Diagnostics are now sorted for display

Neither report ever sorted its diagnostics list before this version --
diagnostics appeared in raw producer order (whichever order stages/
validators happened to run in), so on a Canon with many findings,
errors and warnings could interleave freely and a genuine build-
blocking error could be buried partway down a long list of warnings.
`sorted_diagnostics_for_display()` sorts errors before warnings before
info, then by code, then by location, breaking no determinism
guarantee because it's applied only inside `format_human_readable()`
-- `to_dict()`/`to_json()` still return diagnostics in producer
(stage-execution) order, which is itself meaningful and which an
existing JSON consumer may reasonably depend on.

## Verification

Real, executed `FoundationCompiler` runs (this sandbox's compiler core
has no `pydantic` dependency and runs directly -- confirmed and used
throughout v0.34.0 as well) against both a synthetic fixture and the
real repository's actual Canon: the real Canon's 13 pre-existing
`CrossReferenceIntegrityValidator` errors (from v0.33.0, still
unresolved -- out of scope for this version to fix) now report as
`canon.cross-reference-integrity.reference-not-found` instead of the
generic `canon.cross-reference-integrity`, with the terminal output's
new "Validators with findings" section correctly listing exactly the
three validators that found anything (Cross-Reference Integrity,
Orphaned Entity, Illustration) out of twenty that ran. Two independent
full compiles of the same real Canon produce byte-for-byte identical
`build/reports/` output (Compiler Law #1). 577 of 583 executable tests
pass; the 6 failures are the same pre-existing, unrelated CLI-output-
formatting issues documented in `docs/architecture/INCREMENTAL_COMPILATION.md`
("Verification" section) -- confirmed via `git diff` to be untouched
by this version.

## What's deferred

Two of the eight original gap-analysis findings, deliberately left for
a later version (user-confirmed scope: "Core only: items 1-6"):

- **CLI filtering** (`--severity`, `--only <code>`, `--exclude <code>`
  on `forge validate`/`forge compile`). Neither command has any
  filtering flag today beyond `--json`. A real, separate feature --
  argument parsing, a filtering layer between report construction and
  rendering, and a decision about whether filtering should also affect
  `success`/exit-code semantics (should a filtered-out error still
  fail the build?) -- not a natural extension of this version's code-
  taxonomy work.
- **`Diagnostic.location` precision.** Still a single `Path | None` --
  no line/column, and no support for a second "related" location for
  diagnostics that inherently involve two entities (a cross-reference
  or duplicate-concept finding can only cite one side today). Adding
  real line/column tracking needs either a position-aware YAML parser
  or a redesigned entity-loading path that threads source positions
  through parsing -- a bigger architectural change than this version's
  scope, and one worth its own careful design pass given it touches
  how every entity gets loaded, not just how diagnostics get
  constructed.

Also out of scope, not from the original gap analysis but noted during
design: this version did not touch `PKG001`-`PKG011` or the
`curriculum.*`/`extensions.*` codes, since those already had real,
documented per-finding codes before v0.35.0 started -- see
`docs/architecture/DIAGNOSTIC_CODES.md`'s closing section.
