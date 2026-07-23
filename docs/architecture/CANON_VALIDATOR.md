# The Canon Validator (v0.21.0)

## Goal

"Forge can determine whether a Canon is structurally valid before it
is compiled." That goal was already true as of v0.14.0's Canon
Validation Engine. v0.21.0 extends it: Forge can now also determine
whether a Canon is *educationally complete*, not just internally
consistent. Every check added or promoted in this release answers a
question a structural check can't: not "is this well-formed," but
"is this actually ready to teach from."

## What v0.21.0 turned out to be

The starting spec proposed a `forge validate` covering seven checks:
duplicate IDs, missing references, cyclic prerequisites, invalid
learning paths, missing illustrations, missing educational
objectives, unreachable concepts — plus a `Validator`/
`ValidationContext`/`Diagnostic`/`ValidationReport` framework, and
`forge compile` invoking validation first and aborting on errors.

A gap analysis (done before writing any code, the same discipline
every release since v0.19.0 has applied) found the framework already
existed in full — `CanonValidator`, `ValidationContext`, `Diagnostic`,
and `CanonValidationReport` — under names that don't match the
proposal but are otherwise exactly that framework, built in v0.14.0.
Four of the seven checks already existed too: duplicate IDs, broken
references, and schema/required-fields were already default; cyclic
prerequisites and unreachable concepts existed but were opt-in
(`forge graph validate`), not part of `forge validate`'s default set.
"`forge compile` aborts on errors" was also already mostly true, with
one deliberate exception: `DependencyGraphStage`, `TopologicalOrderStage`,
`BuildKnowledgeModelStage`, and `PublishKnowledgeGraphStage` all run
*unconditionally*, even on a validation failure, specifically so the
knowledge graph is always available for inspection (Studio, `forge
graph query`) even when the Canon that produced it is invalid. That
behavior was kept, not changed — a compiler that collects every
diagnostic in one pass and *then* decides whether to publish is a
better developer experience than one that stops at the first error
and makes an author fix issues one at a time across repeated runs.

So v0.21.0's real scope turned out to be: promote two opt-in checks
into the default set, and build the two checks that were genuinely
new.

## Structural vs. educational vs. creative

The five new-or-promoted validators fall into three categories, worth
naming explicitly because they represent three different kinds of
claim a diagnostic can make about a Canon:

**Structural** (already existed, unchanged in v0.21.0): duplicate IDs,
duplicate slugs, broken references, schema validation, required
fields. Answers "is this Canon well-formed." All ten of the v0.14.0
validators are structural in this sense.

**Educational** (promoted or new in v0.21.0): `DependencyGraphValidator`
(cyclic prerequisites), `LearningPathValidator` (invalid learning
paths), `LessonValidator` (missing educational objectives). Answers
"does this Canon actually teach what it claims to teach, in an order
that makes sense." `OrphanedEntityValidator` sits at the boundary —
it's really "is every entity reachable from somewhere," which is
educational in spirit (an unreachable Concept can't be learned) but
structural in mechanism (pure graph connectivity, no lesson/learning
semantics involved).

**Creative** (new in v0.21.0): `IllustrationValidator`, and, as of
the Registry follow-up below, `StoryValidator` too — narrative
wholeness (does a story have a beginning and an ending) sits closer to
"is this ready to be a finished creative product" than to "is this
correctly ordered for learning," the same reasoning that puts
`IllustrationValidator` here rather than under Educational.

This taxonomy was informal prose for exactly as long as it took to
find a real need for it in code: see "The Canon Validator Registry"
below, built in the same v0.21.0 release once it became clear `forge
validate` and `ValidateCanonStage` both wanted to ask "what should run
by default" as a real question, not a hardcoded tuple.

## The Canon Validator Registry

The initial v0.21.0 pass above shipped fifteen validators as a literal
tuple returned by `create_default_canon_validators()`. That was
already showing strain: `StoryValidator` existed, was a fully-formed
`CanonValidator`, and simply wasn't in the tuple -- not because of a
decision recorded anywhere, but because nobody had gone back and added
it. The taxonomy above lived only in this document's prose, not in
any code a caller could actually query. `CanonValidationRunner`
already accepted an arbitrary validator tuple (so `forge validate` and
`ValidateCanonStage` were, in a narrow sense, already
"registry-driven" -- they never depended on how the default tuple was
assembled), but nothing about *how* that tuple was built was
introspectable.

`ValidatorDescriptor` (`domain/canon/validation/descriptor.py`) makes
each validator self-describing: `id` (reuses the validator's own
`name`/diagnostic code -- deliberately not a second, newly-invented
identifier, since every diagnostic that validator produces already
carries this string), a human-readable `name` (new -- `"Dependency
Graph Validator"`, not `"canon.semantics.dependency-cycle"`),
`category`, `default_enabled`, and `dependencies` (an ordering hint;
no validator shipped today has a real data dependency on another's
`ValidationResult`, so this is infrastructure for a future validator
that does, not something exercised by the current sixteen).

`CanonValidatorRegistry` (`domain/canon/validation/registry.py`) holds
a set of descriptors and assembles pipelines from them via
`active_pipeline(include=..., exclude=...)`, ordered by a stable
topological sort over `dependencies` (stable in the sense that
descriptors with no ordering constraint between them -- true of all
sixteen today -- keep their registration order, so nothing about the
existing default pipeline's order changed). Not named
`ValidatorRegistry`: `domain/validators/registry.py` already defines a
class with that exact name for a completely unrelated, pre-existing
"Forge extensions" concept (plain string-message validators). Reusing
the name would collide with that import surface for no benefit.

`build_default_registry()` registers all sixteen validators --
`StoryValidator` included, now `default_enabled` rather than a
separate opt-in special case, verified clean against the real Canon
first (zero diagnostics) the same way every other v0.21.0 promotion
was. `create_default_canon_validators()` still exists, unchanged in
signature and return shape, now implemented as
`build_default_registry().active_pipeline()` -- every existing caller
(`CanonValidationRunner`, `ValidateCanonStage`, `forge validate`) kept
working with zero changes to their own code.

### The structured report

`CanonValidationRunner.run()` used to build a `ValidationResult` per
validator, flatten every result's diagnostics into one list, and then
discard the per-validator structure entirely -- `report.validator`
(the id) was right there and never used for anything past that point.
`ValidatorSummary` (`domain/canon/validation/report.py`) captures it:
one summary per validator (id, human-readable name, category, error
count, warning count), looked up against the registry so `forge
validate --json` and a future Studio validation panel can both answer
"which category found the most problems" or "did the creative
validators pass" without re-parsing every diagnostic's code by hand.
`CanonValidationReport.category_summary()` aggregates those into
`{category: {error_count, warning_count}}`, and both are included in
`to_dict()`/`to_json()` (and therefore in `build/reports/validate.json`,
via the same `write_validation_reports` this release already added)
under new `"validators"` and `"categories"` keys -- purely additive to
the JSON shape, so nothing that already parsed `error_count`/
`warning_count`/`diagnostics` needs to change.

A validator passed directly to `CanonValidationRunner(validators=...)`
that isn't in the registry (a test double, or a future plugin run
before it's formally registered) still gets a summary -- category
`"custom"`, name falls back to its id -- rather than the runner
crashing or silently dropping it from the structured report.

## LearningPathValidator: what it actually catches

`KnowledgeQuery.learning_path()` and `.prerequisites_of()`
(`CANONICAL_KNOWLEDGE_MODEL.md`) both silently return `()` — not an
error — when the relationship type they're walking isn't correctly
scoped by `traversal` in the ontology. A Concept can have a perfectly
valid `REQUIRES` edge to another Concept and still produce an empty
learning path, with zero diagnostics anywhere, if the ontology entry
for `REQUIRES` is missing `traversal: learning`.

The first version of this validator flagged *every* ontology entry
declared `category: learning` without a `traversal` — which sounds
right but isn't: verified against the real Canon's own ontology, this
flagged 15 relationship types (`TEACHES_CONCEPT`, `PART_OF_LESSON`,
`EVALUATES_LESSON`, ...) that are membership/instance edges queried
via `related()`, not ordered dependency chains — they were never
meant to need `traversal` at all, and flagging them would have been
15 false alarms on a Canon with zero real defects, breaking `forge
compile` on the real repo the moment this validator shipped. The
correct scope, confirmed against real data before finalizing: only
relationship types marked *both* `acyclic: true` (the same flag
`DependencyGraphValidator` checks for cycles) *and* `category:
learning`. Only `REQUIRES` and `FOLLOWS_SCENE` are `acyclic: true` in
the real Canon today, and both already declare `traversal` correctly
— so this validator reports zero diagnostics against real content,
exactly as it should.

A second, narrower check catches a more direct symptom: a Concept with
at least one outgoing learning-traversal edge in the raw
`SemanticGraph`, where `prerequisites_of()` nonetheless returns
nothing — the query layer disagreeing with the graph it's supposed to
be querying. This has no natural failure case reachable through normal
ontology authoring (if `traversal` is missing, the first check already
catches it, and the query-vs-graph paths agree by construction once
`traversal` is present); it exists as a defensive consistency check,
not because a known bug produces it today.

## IllustrationValidator: a genuinely new domain concept

Unlike the other four validators, "missing illustrations" had no
existing logic to lift — it required a real domain-modeling decision
before any validation code could be written. That decision was made
by surveying the real Canon rather than inventing a schema: `artwork_prompt`
is the only illustration-adjacent field with real precedent. It
already exists in practice (1 of 10 real Character `entity.yaml`
files has it), and it's already a first-class, API-enforced field in
Numeria Studio's Character creation flow (`creator_service.py` rejects
a Character draft with no `artwork_prompt`). Nothing else came close
— no `image_prompt`/`art_prompt` field exists anywhere in the repo,
and `visual_identity` (used by two non-Character entity types) is an
unstructured, inconsistently-shaped dict with no real convention to
validate against yet.

Scoped to Character only, for the same reason the Lesson Compiler
(`LESSON_COMPILER.md`) shipped three of nine proposed output files:
build what maps to real, already-in-use data. Deciding what
"illustration" means for a Scene, an Artifact, or a Region is real,
separate design work, not assumed here.

WARNING, not ERROR: 9 of the real Foundation's 10 Characters don't
have `artwork_prompt` today. An ERROR-severity default would have
failed `forge validate`/`forge compile` against the real repo
immediately — the same mistake `LESSON_COMPILER.md`'s "no orphan
lessons" design was careful to avoid for Scenes, and the same
reasoning `OrphanedEntityValidator` already applied to orphaned
entities. An illustration prompt is something worth surfacing, not
something that should block a build.

## "Clean" no longer means "zero diagnostics"

Before v0.21.0, a handful of tests (the golden integration test, a few
minimal fixtures) asserted a valid Canon produces `diagnostics == ()`
literally. That's no longer generally true, by design: a structurally
perfect, single-entity Canon can still be missing an illustration
prompt or have no relationships yet, and both are legitimately
worth surfacing without being defects. "Valid" / "clean" now means
`report.success is True` — zero ERROR-severity diagnostics — the same
definition the real Foundation itself has always satisfied (`forge
validate` against the real Canon today: 0 errors, 12 warnings,
`success: True`). Every test that previously asserted literal
diagnostic emptiness was updated to assert `success is True` plus the
*specific* expected warning codes, rather than either forcing every
fixture into artificial full-connectedness or silently loosening the
assertions to "anything goes."

## `forge validate` writes reports to disk

`forge compile` has always written `build/reports/{compile.json,
diagnostics.json,diagnostics.md}` unconditionally. Before v0.21.0,
`forge validate` printed its report to the terminal (text or `--json`)
but never wrote anything to disk. `write_validation_reports`
(`domain/canon/validation/build_reports.py`) closes that gap, writing
`build/reports/{validate.json,validate-diagnostics.json,
validate-diagnostics.md}` — deliberately different filenames from
`forge compile`'s, so running both against the same Foundation never
causes one to silently overwrite the other's report. Only written when
the validated path is a Foundation root (has `numeria.yaml`); a bare
knowledge root passed directly has no natural `build/` location, so
disk output is skipped in that case and stdout-only behavior is
unchanged.

## Tests

`tests/domain/canon/validation/test_registry.py` pins the full
fifteen-validator default set by name, so an accidental removal is
caught immediately rather than surfacing as a silent coverage gap.
`tests/semantics/test_learning_path_validator.py`,
`tests/domain/canon/validation/test_illustration.py`, and
`tests/lessons/test_validator.py` cover the three new validators in
isolation. `tests/domain/canon/validation/test_build_reports.py`
covers the new report-writing path, including the no-filename-collision
guarantee. The golden integration test and a handful of "clean canon"
fixtures across `tests/compiler/`, `tests/domain/canon/validation/`,
and `tests/integration/` were updated to assert `success is True` plus
specific expected warning codes, per the "clean no longer means zero
diagnostics" section above.
