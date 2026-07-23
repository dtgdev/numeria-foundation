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

**Creative** (new in v0.21.0): `IllustrationValidator`. Answers "does
this Canon have what it needs to become a finished, illustrated
educational product" — a different kind of completeness than either
of the above, closer to production-readiness than correctness.

This taxonomy isn't enforced anywhere in code — `CanonValidator` has
no `category` field, and none was added. Adding one would be
speculative infrastructure for a distinction that, so far, only
matters for how a human reads the validator list, not for how the
runner executes it. If a real need emerges (Studio wanting to filter
diagnostics by category, say), that's the point to add it, not now.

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
