# The Curriculum Compiler (v0.22.0, scoped core)

## What this is, and what it deliberately is not

The v0.22 proposal was large: eleven new modules (`compiler.py`,
`planner.py`, `sequencing.py`, `pacing.py`, `differentiation.py`,
`standards.py`, `prerequisites.py`, `units.py`, `lessons.py`,
`assessments.py`, `rubrics.py`) plus `exports/`, producing a full
`build/curriculum/{kindergarten,grade-1,...,calculus}/` tree with
standards mappings (CCSS, TEKS, NGSS, IB, Cambridge), six
differentiation tracks (Advanced, On-Level, Intervention, ELL, Gifted,
Special Education), diagnostic/formative/summative/challenge
assessments, and rubric generation.

A gap analysis against the real Canon found the real content behind
that vision doesn't exist yet: exactly one Lesson and one Assessment
entity exist in the whole Canon (the latter always
`assessment_type: formative` -- no diagnostic/summative/challenge
examples to model against), no `Standards` or `Unit` entity type
exists at all, and `grade_band` is set on only 5 of 123 entities. The
proposal's own output tree (`kindergarten/grade-1/.../calculus/`)
doesn't even match the grade taxonomy the real Canon already declares
(`knowledge/curriculum/grade-bands.yaml`'s six bands -- Early,
Explorer, Adventurer, Investigator, Scholar, Master -- which,
independent of this compiler, no Forge code had ever read before
v0.22.0).

v0.22.0 ships a scoped core instead: `CurriculumPlanner`,
`sequencing.py`, and `pacing.py`, answering exactly "what should
students learn, when, in what order" for one grade band at a time,
built entirely on machinery that already existed
(`KnowledgeQuery.prerequisites_of`, `context.topological_order`,
`resolve_lesson`/`CompiledLesson`) plus one new, small piece of
domain modeling: finally wiring in `knowledge/curriculum/
grade-bands.yaml`. Standards mapping, differentiation, rubrics, Units,
and `exports/` are explicitly deferred -- the same discipline v0.20.0
("Lesson Compiler, scoped core") applied to the original nine-output-file
Lesson Compiler vision, and the same reasoning: building the
differentiation/standards/rubric machinery now, against a Canon with
no Standards or Unit data and one Assessment, would be speculative
scaffolding shaped by guesses rather than real content.

## What already did most of the work

`KnowledgeQuery.learning_path()` and `.prerequisites_of()` (v0.18.0)
already do ontology-driven, deterministic dependency resolution over
`REQUIRES` -- there is no separate "Dependency Resolver" in this
package, because there was nothing left to build there.
`TopologicalOrderStage` (v0.15.0) already computes a whole-Canon
topological order over every acyclic-declared relationship type, every
`forge compile` run, unconditionally; `curriculum.sequencing` sorts a
grade band's Lessons by where their taught Concept falls in that same
order rather than computing a second one. `CompiledLesson`/
`resolve_lesson` (v0.20.0) already resolve a Lesson's Concept,
LearningObjective, prerequisite Concepts, Scenes, Characters,
Activities, and Assessments in one pass, with `grade_band` and
`estimated_duration_minutes` already exposed as properties --
`CurriculumPlanner` reuses `resolve_lesson` directly rather than
re-deriving any of that.

This is deliberate, not incidental: a Curriculum Compiler that
reimplemented graph traversal or dependency resolution would be a
second, parallel query layer next to the one that already exists --
exactly the duplication ADR-0008 and the "views over one Canon"
design (`CANONICAL_KNOWLEDGE_MODEL.md`) argue against.

## `knowledge/curriculum/` -- a real model that was never wired in

`knowledge/curriculum/grade-bands.yaml`, `curriculum.yaml`, and
`prerequisite-rules.yaml` all predate v0.22.0 and contain real,
hand-authored domain content -- but a grep across `src/` before this
package existed found zero references to any of the three from any
Forge code. `curriculum.grade_bands` (`load_grade_bands`) is the first
real consumer of any of them, and only of `grade-bands.yaml`.

`curriculum.yaml` (guiding principles) and `prerequisite-rules.yaml`
are deliberately **not** wired in by v0.22.0. `prerequisite-rules.yaml`
in particular is a second, hand-authored prerequisite graph, parallel
to and independent of the ontology-driven `REQUIRES` relationships
`KnowledgeQuery.prerequisites_of` already reads -- wiring both in
would create two prerequisite sources that could silently drift apart
with no validator catching it. `CurriculumPlanner` reads prerequisites
exclusively through `KnowledgeQuery`, the same single source of truth
every other v0.18.0+ feature uses; `prerequisite-rules.yaml` remains
unread, and reconciling or retiring it is a decision for whoever
authored it, not something this compiler should silently paper over by
picking one source.

## `CurriculumPlanner`

`CurriculumPlanner.plan(canon, query, topological_order,
target_grade_band)` answers the three questions from the original
proposal, for one grade band:

* **What should students learn?** Every Lesson entity in the real
  Canon tagged `grade_band: <target>`.
* **In what order?** `curriculum.sequencing.sequence_lessons`, sorting
  Lessons by their taught Concept's position in `topological_order`.
  `REQUIRES` edges point from the dependent Concept to its
  prerequisite (`Derivative REQUIRES Limit` is an edge *from*
  Derivative *to* Limit), so raw `topological_sort` output lists the
  dependent first -- `sequence_lessons` reverses it internally, the
  same correction `KnowledgeQuery._ordered_path` already applies for
  `.learning_path`/`.story_path`.
* **When?** `curriculum.pacing.build_pacing_schedule` -- a greedy bin
  pack of already-sequenced Lessons into weeks of at most
  `weekly_minutes` (default 225 = 45 min x 5 days, a documented
  default, not a canonical fact -- no `knowledge/curriculum/` file
  declares an official instructional-minutes-per-week figure).
  Lessons are never split across weeks; a Lesson missing
  `estimated_duration_minutes` is still scheduled (excluding it would
  silently drop content) but contributes 0 minutes and produces a
  WARNING.

Diagnostics `CurriculumPlanner` can produce, all using the one shared
`Diagnostic`/`Severity` type:

| Code | Severity | Meaning |
|---|---|---|
| `curriculum.grade-band-catalog-error` | ERROR | `grade-bands.yaml` is missing or malformed. |
| `curriculum.unknown-grade-band` | ERROR | `target_grade_band` isn't declared in the catalog. |
| `curriculum.empty-grade-band` | WARNING | No Lesson is tagged with this (validly declared) grade band. |
| `curriculum.unfilled-prerequisite` | WARNING | A scheduled Lesson's prerequisite Concept has no Lesson teaching it in this same grade band -- it may be taught elsewhere, or not yet at all. |
| `curriculum.pacing.missing-duration` | WARNING | A scheduled Lesson has no `estimated_duration_minutes`. |
| (from `resolve_lesson`) `canon.lessons.orphan` | ERROR/WARNING | A Lesson is missing its Concept/LearningObjective (ERROR) or Scene (WARNING) -- the same diagnostics `CompileLessonsStage` already surfaces. |

`CurriculumPlan.success` is `False` only when an ERROR is present
(grade-band-catalog-error, unknown-grade-band, or a bubbled-up
`resolve_lesson` ERROR) -- "no orphan curricula allowed," the same
standard `CompiledLesson.success` and `CanonValidationReport.success`
already apply at their layers.

## `CompileCurriculumStage`

Runs immediately after `CompileLessonsStage` in `FoundationCompiler`,
gated the same way (only runs if Canon validation succeeded).
Discovers every distinct `grade_band` value present among Lesson
entities -- there is no separate "which grades does this Foundation
teach" declaration to read instead; the Lessons that actually exist
define it -- and compiles one `CurriculumPlan` per band via
`CurriculumPlanner`.

For each band whose plan succeeds, queues `curriculum-plan.md`
(human-readable, built via a plain string builder, the same pattern
`build_reports.py`'s diagnostics Markdown uses -- not a Jinja
template) and `curriculum-plan.yaml` (structured, `yaml.safe_dump`,
the same pattern `CompileLessonsStage`'s `metadata.yaml` uses) into
`context.generated_assets`, landing at
`build/curriculum/<grade-band-slug>/` once
`PublishGeneratedAssetsStage` writes them. A band whose plan fails --
in practice, only a Lesson dependency ERROR from `resolve_lesson` --
is skipped entirely, "no orphan curricula allowed," while its ERROR
diagnostic still surfaces and fails the build. A band that's merely
undeclared in the grade band catalog still publishes, with a WARNING
attached.

## `forge curriculum plan`

A read-only CLI entry point mirroring `forge learn`'s shape: `forge
curriculum plan <grade-band> [path] [--weekly-minutes N] [--json]`
prints the same `CurriculumPlan` a full `forge compile` would produce
for that band, without running the rest of the pipeline or writing to
`build/`.

## What's deferred

Explicitly not built in v0.22.0, and why:

* **Standards mapping** (`standards.py` -- CCSS, TEKS, NGSS, IB,
  Cambridge). Zero Standards entities or mappings exist in the real
  Canon. Building five frameworks' worth of mapping logic with nothing
  real to map would be pure speculation about a shape no one has
  confirmed yet.
* **Differentiation** (`differentiation.py` -- Advanced, On-Level,
  Intervention, ELL, Gifted, Special Education). No per-track content
  exists anywhere in the Canon to select or generate from.
* **Rubric Generator** (`rubrics.py`). No rubric data or precedent
  exists; the one real Assessment has `success_criteria` and `items`,
  not rubric levels (Beginning/Developing/Proficient/Mastery).
* **Assessment Planner** (`assessments.py` -- diagnostic/formative/
  summative/challenge). The one real Assessment is `assessment_type:
  formative`; there's nothing to plan a *mix* of assessment types
  from yet.
* **Units** (`units.py`). No `Unit` entity type exists; Lesson is
  currently the only instructional-content entity type.
* **`exports/`**. No second output format has been requested; the two
  formats `CompileCurriculumStage` ships (Markdown, YAML) already
  cover "human-readable" and "machine-readable."

Building any of these now would mean guessing at a shape with no real
content to validate the guess against -- the same trap `CompiledLesson`
avoided in v0.20.0 by not inventing placeholder fields for
`activities`/`teacher_notes`/`student_notes`/`extensions` until real
Canon data existed to resolve them from.

## Tests

Unit tests for `grade_bands`, `sequencing`, `pacing`, and `planner`
(`tests/curriculum/`), stage-level tests for `CompileCurriculumStage`
(`tests/compiler/test_compile_curriculum_stage.py`), and CLI tests for
`forge curriculum plan` (`tests/test_cli_curriculum.py`). Verified
against the real Canon: `forge compile` produces
`build/curriculum/early/{curriculum-plan.md,curriculum-plan.yaml}`
(the only grade band any real Lesson is tagged with today), zero new
diagnostics beyond the pre-existing 12 warnings, deterministic across
independently-built directories.
