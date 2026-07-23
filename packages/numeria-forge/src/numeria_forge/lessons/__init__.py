"""The Lesson Compiler (v0.20.0): resolve a Lesson entity's dependency
graph into a canonical `CompiledLesson`, ready to publish.

    Canon
      |
      v
    Lesson entity (knowledge/lessons/*)
      |
      v
    resolve_lesson()  -- composes existing KnowledgeQuery calls
      |
      v
    CompiledLesson  -- concept, learning_objective, prerequisites,
                       scenes, characters, activities, assessments,
                       diagnostics
      |
      v
    CompileLessonsStage (numeria_forge.compiler.stages) -- publishes
      lesson.md / teacher-guide.md / metadata.yaml

See `docs/architecture/LESSON_COMPILER.md` for the full design and the
v0.20.0 gap analysis it's scoped from.
"""

from numeria_forge.lessons.model import CompiledLesson
from numeria_forge.lessons.resolver import resolve_lesson

__all__ = ["CompiledLesson", "resolve_lesson"]
