"""Compiler stage: compile every Lesson entity into `lesson.md`,
`teacher-guide.md`, `worksheet.md`, `practice-questions.md`,
`challenge-problems.md`, `discussion-prompts.md`, and `metadata.yaml`
(v0.20.0 -- "Lesson Compiler"; the four content artifacts past
`teacher-guide.md` added in v0.43.0 -- "Lesson Content Generation").

v0.27.0 -- "Incremental Compilation": when
`context.incremental_affected_entity_ids` is not None, a Lesson is
still always resolved via `resolve_lesson` -- its diagnostics still
fully accumulate into `context.diagnostics` every run, so an
incremental compile's diagnostics are never less complete than a full
compile's. Only the render-and-queue step (the part that actually
costs anything and the part `PublishGeneratedAssetsStage` would
rewrite) is skipped for a Lesson whose id isn't in the affected set.
See `numeria_forge.compiler.incremental`.

    Canon
      |
      v
    LoadCanonStage / ValidateCanonStage / ... / BuildKnowledgeModelStage
      |
      v
    CompileLessonsStage  <- this stage
      |
      +-- for each Lesson entity:
      |     resolve_lesson(lesson, context.knowledge_model.query)
      |       -> CompiledLesson (concept, learning_objective,
      |          prerequisites, scenes, characters, activities,
      |          assessments, diagnostics)
      |     if CompiledLesson.success: render + queue lesson.md /
      |       teacher-guide.md / worksheet.md / practice-questions.md /
      |       challenge-problems.md / discussion-prompts.md /
      |       metadata.yaml into context.generated_assets
      |     always: extend context.diagnostics with this lesson's
      |       diagnostics -- an ERROR (missing Concept or
      |       LearningObjective) surfaces in the CompilationReport
      |       and fails the build ("no orphan lessons allowed"); a
      |       WARNING (no story Scene) does not.
      v
    PublishGeneratedAssetsStage (unchanged -- writes whatever this
      stage queued, the same way it writes GenerateMissingAssetsStage's
      output)

Deliberately reuses `KnowledgeQuery` (`numeria_forge.lessons.resolver`)
rather than implementing its own graph traversal, and reuses the
existing `ArtifactDefinition`/`TemplateRenderer` machinery
(`domain.artifacts.create_builtin_registry`, extended in v0.20.0 with
`lesson_body`/`teacher_guide` definitions) rather than a new rendering
path. `metadata.yaml` is written directly via `yaml.safe_dump` rather
than templated -- structured data, not prose, so a template adds risk
(malformed YAML from a templating mistake) without a real benefit.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from numeria_forge.compiler.context import CompilerContext
from numeria_forge.compiler.stage import CompilerStage
from numeria_forge.diagnostics import Diagnostic
from numeria_forge.domain.artifacts import Artifact, create_builtin_registry
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.lessons import CompiledLesson, resolve_lesson
from numeria_forge.rendering import TemplateEnvironment, TemplateRenderer

#: Where compiled lesson output lands under `build/`, matching
#: GenerateMissingAssetsStage's `TYPE_DIRECTORY_BY_ENTITY_TYPE["Lesson"]`.
LESSON_BUCKET = "lessons"


def _entity_ref(entity: CanonEntity) -> dict[str, Any]:
    return {
        "id": entity.id,
        "name": entity.get("name") or entity.get("title") or entity.id,
        "summary": (entity.get("summary") or "").strip(),
    }


def _template_context(lesson: CompiledLesson) -> dict[str, Any]:
    """`lesson.concept`/`lesson.learning_objective` are only accessed
    by the templates when `lesson.success` is True (checked by the
    caller before rendering) -- both are guaranteed non-None then, so
    templates never need to guard against a missing required
    dependency, only against optional, legitimately-empty lists
    (prerequisites/scenes/characters/activities/assessments)."""

    return {
        "lesson": {
            "id": lesson.id,
            "title": lesson.title,
            "summary": lesson.summary,
            "grade_band": lesson.grade_band,
            "estimated_duration_minutes": lesson.estimated_duration_minutes,
            "concept": _entity_ref(lesson.concept) if lesson.concept else None,
            "learning_objective": (
                _entity_ref(lesson.learning_objective)
                if lesson.learning_objective
                else None
            ),
            "prerequisite_concepts": [
                _entity_ref(c) for c in lesson.prerequisite_concepts
            ],
            "scenes": [_entity_ref(s) for s in lesson.scenes],
            "characters": [_entity_ref(c) for c in lesson.characters],
            "activities": [_entity_ref(a) for a in lesson.activities],
            "assessments": [_entity_ref(a) for a in lesson.assessments],
            "teacher_notes": lesson.teacher_notes,
            "worksheet_instructions": lesson.worksheet_instructions,
            "worksheet_items": list(lesson.worksheet_items),
            "practice_questions": [dict(pq) for pq in lesson.practice_questions],
            "challenge_problems": [dict(cp) for cp in lesson.challenge_problems],
            "discussion_prompts": list(lesson.discussion_prompts),
        }
    }


def _metadata_dict(lesson: CompiledLesson) -> dict[str, Any]:
    return {
        "id": lesson.id,
        "title": lesson.title,
        "grade_band": lesson.grade_band,
        "estimated_duration_minutes": lesson.estimated_duration_minutes,
        "concept": _entity_ref(lesson.concept) if lesson.concept else None,
        "learning_objective": (
            _entity_ref(lesson.learning_objective)
            if lesson.learning_objective
            else None
        ),
        "prerequisite_concepts": [
            _entity_ref(c) for c in lesson.prerequisite_concepts
        ],
        "scenes": [_entity_ref(s) for s in lesson.scenes],
        "characters": [_entity_ref(c) for c in lesson.characters],
        "activities": [_entity_ref(a) for a in lesson.activities],
        "assessments": [_entity_ref(a) for a in lesson.assessments],
        "has_teacher_notes": bool(lesson.teacher_notes),
        "worksheet_item_count": len(lesson.worksheet_items),
        "practice_question_count": len(lesson.practice_questions),
        "challenge_problem_count": len(lesson.challenge_problems),
        "discussion_prompt_count": len(lesson.discussion_prompts),
        "diagnostics": [
            {
                "severity": d.severity.value,
                "code": d.code,
                "message": d.message,
            }
            for d in lesson.diagnostics
        ],
    }


def _folder_name(entity: CanonEntity) -> str:
    slug = entity.get("slug")
    return f"{entity.id}-{slug}" if slug else entity.id


class CompileLessonsStage(CompilerStage):
    """Compile every Lesson entity into `lesson.md`, `teacher-guide.md`,
    and `metadata.yaml`, queued into `context.generated_assets`."""

    def __init__(self, template_root: Path) -> None:
        self._renderer = TemplateRenderer(TemplateEnvironment(template_root))
        self._registry = create_builtin_registry()

    @property
    def name(self) -> str:
        return "compile-lessons"

    def execute(self, context: CompilerContext) -> CompilerContext:
        if context.loaded_canon is None:
            raise RuntimeError(
                "CompileLessonsStage requires LoadCanonStage to run first."
            )

        if context.knowledge_model is None:
            raise RuntimeError(
                "CompileLessonsStage requires BuildKnowledgeModelStage to "
                "run first."
            )

        query = context.knowledge_model.query
        affected_ids = context.incremental_affected_entity_ids
        new_diagnostics: list[Diagnostic] = []

        # v0.42.0 -- "Stage Metrics".
        entities_considered = 0
        entities_rendered = 0
        entities_reused = 0
        entities_invalid = 0
        bytes_written = 0

        for entity in query.entities_of_type("Lesson"):
            entities_considered += 1
            compiled = resolve_lesson(entity, query)
            new_diagnostics.extend(compiled.diagnostics)

            if not compiled.success:
                # "No orphan lessons allowed" -- a Lesson missing a
                # required dependency (Concept or LearningObjective)
                # is not published. Its ERROR diagnostic(s) still
                # surface above, failing the build.
                entities_invalid += 1
                continue

            if affected_ids is not None and entity.id not in affected_ids:
                # v0.27.0: unaffected by this incremental compile --
                # diagnostics above were still fully recomputed, only
                # the render-and-write step is skipped.
                entities_reused += 1
                continue

            entities_rendered += 1

            folder_name = _folder_name(entity)
            destination_root = Path(LESSON_BUCKET) / "lesson" / folder_name

            template_context = _template_context(compiled)

            entity_destination_paths: list[str] = []

            for artifact_name in (
                "lesson_body",
                "teacher_guide",
                "worksheet",
                "practice_questions",
                "challenge_problems",
                "discussion_prompts",
            ):
                definition = self._registry.lookup(artifact_name)
                content = self._renderer.render(definition.template, template_context)
                bytes_written += len(content.encode("utf-8"))
                destination = destination_root / definition.default_destination

                context.generated_assets.append(
                    Artifact(
                        destination=destination,
                        content=content,
                        media_type=definition.media_type,
                    )
                )
                entity_destination_paths.append(str(destination))

            metadata_content = yaml.safe_dump(
                _metadata_dict(compiled), sort_keys=False
            )
            bytes_written += len(metadata_content.encode("utf-8"))
            metadata_destination = destination_root / "metadata.yaml"

            context.generated_assets.append(
                Artifact(
                    destination=metadata_destination,
                    content=metadata_content,
                    media_type="application/yaml",
                )
            )
            entity_destination_paths.append(str(metadata_destination))

            # v0.34.0 -- "Incremental Compilation Completion": see
            # GenerateMissingAssetsStage's identical addition and
            # `numeria_forge.compiler.incremental.finalize_incremental_state`.
            context.entity_destinations.setdefault(entity.id, []).extend(
                entity_destination_paths
            )

        context.diagnostics.extend(new_diagnostics)

        context.last_stage_metrics.update(
            {
                "entities_considered": entities_considered,
                "entities_rendered": entities_rendered,
                "entities_reused": entities_reused,
                "entities_invalid": entities_invalid,
                "bytes_written": bytes_written,
            }
        )

        return context
