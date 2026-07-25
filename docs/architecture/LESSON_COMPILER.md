# The Lesson Compiler (v0.20.0)

## What this is, and what it deliberately is not

The original Lesson Compiler proposal was large: a fourteen-field
canonical `Lesson` model, nine synchronized output files (`lesson.md`,
`teacher-guide.md`, `worksheet.md`, `assessment.yaml`, `activities.md`,
`slides.md`, `tutor.md`, `animation.md`, `metadata.yaml`), curriculum
standard mappings (Common Core, TEKS, IB, Cambridge, Custom),
audience-specific variants, multi-language support, and AI-generated
examples/stories/activities.

v0.20.0 ships a scoped core instead. A gap analysis against the real
Canon found that curriculum-standard data exists but nothing reads it,
no i18n infrastructure exists anywhere in Forge, and -- more
fundamentally -- nothing in Forge calls AI today, so wiring AI
generation into a compile pass would have been new architecture, not
an extension of existing architecture. Rather than build all of that
speculatively, v0.20.0 builds the part that composes cleanly with
what already exists: dependency resolution via `KnowledgeQuery`, and
publishing via the existing artifact-registry pattern. Three of the
nine output files shipped at first (`lesson.md`, `teacher-guide.md`,
`metadata.yaml`); curriculum mappings, multi-language, and
AI-authored content remain explicitly deferred to later,
separately-scoped passes, but `worksheet.md` and three further
hand-authored artifacts (`practice-questions.md`,
`challenge-problems.md`, `discussion-prompts.md`) shipped in v0.43.0
-- "Lesson Content Generation" (see below) -- bringing the total to
seven of the original nine.

This mirrors the same discipline ADR-0008 ("Compiler Hardening")
applied to the compiler's internals: finish what's load-bearing,
don't build speculative surface area ahead of real demand.

## The AI/determinism boundary

Compiler Law #1 (`governance/COMPILER_LAWS.md`) is: same Canon + same
compiler version = identical output. AI generation is, by its nature,
not that -- the same prompt can produce different wording on different
days, from different model versions, with different sampling. If the
compiler called AI mid-compile, every future recompile of the same
Canon could produce different `lesson.md` content, and Compiler Law #1
would no longer hold for anything AI touched.

The resolution is architectural, not procedural: AI never appears
between the compiler and its output. Content flows one direction only:

```
AI
 |
 v
Studio
 |
 v
Canon Commit
 |
 v
Git Review
 |
 v
Compiler
 |
 v
Outputs
```

There is no arrow from Compiler back to AI, ever. An AI-assisted
authoring tool (Numeria Studio, or any future equivalent) may use AI
to help a human draft an example, a story beat, or activity wording --
but that draft becomes Canon content only after a human commits it and
it passes git review, exactly like any other Canon edit. From that
point on it is ordinary, versioned, deterministic Canon data, and the
compiler treats it exactly like any hand-written entity: it has no
idea, and no way to know, whether a given field was originally
AI-assisted. This is why `CompileLessonsStage` (see below) has no AI
dependency of any kind -- it only ever reads already-committed Canon
entities through `KnowledgeQuery`, the same as every other compiler
stage.

The "Teacher Notes" section left as a placeholder in
`teacher-guide.md` (see the template's own comment) is a direct
consequence of this: Forge does not generate that content because
generating it would require either inventing it outright (not
"Numeria decides," a human does) or calling AI mid-compile (breaks
Compiler Law #1). It stays a placeholder until a human authors it into
the Canon through the Studio -> Commit -> Review path above.

## Why resolution reuses KnowledgeQuery instead of a new traversal layer

The original spec described "resolve concepts / resolve characters /
resolve story / resolve relationships / validate dependencies" as
Lesson Compiler responsibilities. That is exactly what
`KnowledgeQuery` (`docs/architecture/CANONICAL_KNOWLEDGE_MODEL.md`)
was already built to answer across v0.16.0-v0.19.0: `related()` for
one-hop traversal in either direction, `prerequisites_of()` for the
transitive REQUIRES chain. A Lesson Compiler that reimplemented graph
walking on top of the same Canon would be a second, parallel query
layer sitting next to the one that already exists -- exactly the kind
of duplication ADR-0008 and the "views over one Canon" design (the
v0.19.0 section of `CANONICAL_KNOWLEDGE_MODEL.md`) argue against.

`numeria_forge.lessons.resolve_lesson(lesson, query)` is therefore a
thin composition, not a new traversal engine:

```
lesson.concept              = related(lesson.id, "TEACHES_CONCEPT")[0]
lesson.learning_objective   = related(lesson.id, "TEACHES_OBJECTIVE")[0]
lesson.prerequisite_concepts = prerequisites_of(concept.id)
lesson.scenes                = related(lesson.id, "USES_SCENE")
lesson.characters            = related(scene.id, "FEATURES_CHARACTER")
                                for each resolved scene, deduped + sorted
lesson.activities             = related(lesson.id, "PART_OF_LESSON", incoming)
lesson.assessments            = related(lesson.id, "EVALUATES_LESSON", incoming)
```

Every one of those relationship types is declared in the ontology
(`knowledge/ontology/relationship-types.yaml`) exactly like any other
relationship type -- there is nothing Lesson-Compiler-specific about
the ontology or the graph itself, only about which relationship types
`resolve_lesson` happens to ask for.

## The CompiledLesson model

`numeria_forge.lessons.model.CompiledLesson` is a frozen dataclass
wrapping the real `Lesson` `CanonEntity` plus everything reachable
from it: `concept`, `learning_objective`, `prerequisite_concepts`,
`scenes`, `characters`, `activities`, `assessments`, and a tuple of
`diagnostics` (the one shared `numeria_forge.diagnostics.Diagnostic`
type, not a second diagnostic system).

It deliberately does not model the richer fields the original
proposal sketched (`teacher_notes`, `student_notes`, `extensions`,
curriculum-standard mappings, per-audience variants) because none of
that exists as real Canon data yet. Adding placeholder fields for data
that doesn't exist would just be speculative schema -- the same thing
this scoping decision avoided everywhere else.

## No orphan lessons allowed

A Lesson missing its Concept or its LearningObjective cannot be
published: `resolve_lesson` records an ERROR-severity diagnostic
(`canon.lessons.orphan`) for either gap, and `CompiledLesson.success`
is `False` whenever any ERROR diagnostic is present. `CompilerContext.
success` is `False` whenever any diagnostic on the context is an
ERROR, which means a Lesson missing its Concept or LearningObjective
fails the whole compile -- the same "no orphan lessons allowed" rule
`SEMANTIC_LAYER.md` already applies to orphaned Concepts, extended to
Lessons.

A Lesson with no Scene (`USES_SCENE`) is different: that gets a
WARNING, not an ERROR. Not every lesson needs a story context, so a
missing one is worth surfacing but should not block a build.

## CompileLessonsStage

`numeria_forge.compiler.stages.compile_lessons.CompileLessonsStage`
wires `resolve_lesson` into the compiler pipeline. For every Lesson
entity in the loaded Canon (`context.loaded_canon.by_type("Lesson")`):

1. Resolve it via `resolve_lesson(lesson, context.knowledge_model.
   query)`.
2. Record its diagnostics on `context.diagnostics` regardless of
   outcome -- even a skipped, orphaned Lesson's ERROR diagnostics
   surface in the Compilation Report.
3. If resolution failed (`not compiled.success`), skip publishing for
   that Lesson and move on -- other Lessons in the same Canon still
   compile independently.
4. If resolution succeeded, render `lesson_body` and `teacher_guide`
   (two new `ArtifactDefinition`s registered in
   `domain.artifacts.builtin.create_builtin_registry`, templated the
   same way every other builtin artifact is) plus a directly
   `yaml.safe_dump`'d `metadata.yaml` -- structured data, not prose,
   so it is written directly rather than templated, avoiding the risk
   of a templating mistake producing malformed YAML.

`CompileLessonsStage` requires `LoadCanonStage` and
`BuildKnowledgeModelStage` (which itself requires `DependencyGraphStage`)
to have already run, matching the same "requires the stages before it"
contract every other stage in `FORGE_COMPILER.md`'s pipeline follows.
It is wired into `FoundationCompiler`'s default pipeline, gated behind
`if context.success:`, immediately after `GenerateMissingAssetsStage`
and before `PublishGeneratedAssetsStage` -- see `FORGE_COMPILER.md`
for the full pipeline diagram.

## Lesson Content Generation (v0.43.0)

The original nine-output-file proposal's `worksheet.md` is no longer
deferred, and three further hand-authored artifacts joined it:
`worksheet.md`, `practice-questions.md`, `challenge-problems.md`, and
`discussion-prompts.md`. Each is templated from six new plain fields
on the Lesson entity itself -- `teacher_notes`, `worksheet_
instructions`, `worksheet_items`, `practice_questions`,
`challenge_problems`, `discussion_prompts` -- read the same way
`summary`/`grade_band` already are (`CompiledLesson` properties in
`numeria_forge.lessons.model`, no relationship traversal involved).
`teacher-guide.md`'s "Teacher Notes" section, previously always a
static placeholder, now renders `teacher_notes` when present and
lists which companion materials exist for that Lesson.

This is still hand-authored content, not AI-generated -- the same
determinism boundary described above applies unchanged. A lesson
author writes `teacher_notes: >` and the rest directly into the
Canon, in `knowledge/lessons/<id>/entity.yaml`, the same way they
already write `summary`. `CompileLessonsStage` never invents this
content; it only renders whatever the Canon actually contains, and
falls back to a "Not yet authored in the Canon" placeholder in each
template when a field is empty -- exactly as `teacher_notes` already
did before this version, extended to the four new artifacts.

All four Numeria lessons (`NUM-LESSON-000001` through `NUM-LESSON-
000004`) have this content authored as of v0.43.0, drawing on their
respective Concept/Character/Scene graph (e.g. Lesson 3's practice
questions and discussion prompts reference the "halfway walk"
demonstration from Book 3's Scene 12 and Lady Limit's own words).

## What's deferred

Left for later, explicitly-scoped passes, not forgotten:

- The remaining output files from the original nine-file proposal:
  `assessment.yaml`, `activities.md`, `slides.md`, `tutor.md`,
  `animation.md`.
- Curriculum-standard mappings (Common Core, TEKS, IB, Cambridge,
  Custom) -- the data model for these was surveyed during the v0.20.0
  gap analysis and found unused by any code; wiring it in is future
  work, not dropped scope.
- Multi-language support -- no i18n infrastructure exists anywhere in
  Forge yet; this is a foundation-wide concern, not something to
  bolt onto the Lesson Compiler alone.
- Audience-specific variants (student/teacher/parent framing beyond
  the documents already produced).
- Any AI-generated content -- blocked architecturally, not just
  practically, by the AI/determinism boundary above, until an
  AI-assisted authoring surface exists in Studio. v0.43.0's content is
  entirely hand-authored, matching this boundary rather than crossing
  it.

## Tests

`tests/lessons/` (`test_resolver.py`, `test_model.py`) cover
`resolve_lesson` and `CompiledLesson` in isolation, against a small
synthetic fixture Canon built the same way `tests/knowledge/conftest.
py` builds its own (`_write_entity` / `_write_relationship` helpers
writing real `entity.yaml` files under a `tmp_path`, loaded through
the real `CanonicalKnowledgeModel.build_from_root`, not a mock).
`tests/compiler/test_compile_lessons_stage.py` covers the stage
itself: the `RuntimeError` guards, that a valid Lesson publishes
exactly seven artifacts (v0.43.0 -- up from three), that missing
hand-authored content renders each template's placeholder rather than
erroring, that present hand-authored content actually reaches all
four new artifacts plus the Teacher Notes/Companion Materials sections
of `teacher-guide.md`, and that an orphan Lesson is skipped while
still recording its diagnostics. `tests/lessons/test_model.py` also
covers `CompiledLesson`'s six new hand-authored-content properties:
sensible empty defaults, stripping, and reading lists/dicts as
immutable tuples. `tests/integration/test_learning_
path.py`, `test_knowledge_model.py`, and `test_compiler_determinism.
py` all include a real Lesson entity that now resolves cleanly end to
end through the full `FoundationCompiler` pipeline (each fixture's
Lesson was extended with a `LearningObjective`/`TEACHES_OBJECTIVE`
pair -- and, for the determinism fixture, a `Scene`/`USES_SCENE` pair
too -- specifically so `CompileLessonsStage` has no orphan diagnostics
to trip over).
