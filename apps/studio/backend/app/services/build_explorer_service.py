"""Backend for the "inspect generated books", "preview lessons", and
"explore generated knowledge graphs" bullets of Phase 4 ("Visual Build
Explorer", v0.32.0).

Deliberately read-only and additive: books/lessons are read from
whatever `GenerateMissingAssetsStage`/`CompileLessonsStage` already
wrote under `build/` the last time someone ran a real compile --
through Build Studio's "Run Compile" button (v0.29.0) or `forge
compile` directly. Nothing here re-implements rendering, and nothing
here triggers a compile. If `build/` doesn't exist yet (no compile has
run), every generated-content field is simply `None` -- the same
"has_compiled: false"-style honesty `CompilerService` already
established for reports/diagnostics, applied per-asset instead of
per-report.

Real on-disk layout this module reads against (see
`GenerateMissingAssetsStage`/`compile_lessons.py`'s own docstrings,
the authoritative source):

    build/stories/book/<id>-<slug>/readme.md
    build/stories/scene/<id>-<slug>/{readme.md, SCENE_PRODUCTION_CARD.md}
        (the latter -- v0.46.0 Story Experience Expansion)
    build/lessons/lesson/<id>-<slug>/{lesson.md, teacher-guide.md,
        metadata.yaml, worksheet.md, practice-questions.md,
        challenge-problems.md, discussion-prompts.md} (last four --
        v0.43.0 Lesson Content Generation)

`<slug>` is omitted (folder name is just `<id>`) for entities that
predate Canon Law #1's slug requirement -- see `_folder_name` below,
which mirrors `GenerateMissingAssetsStage._folder_name` exactly.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from numeria_forge.domain.canon.entity import CanonEntity as ForgeCanonEntity

from app.core import repository_root
from app.models.build_explorer import (
    BuildBookDetail,
    BuildBookSummary,
    BuildEntityRef,
    BuildLessonDetail,
    BuildLessonSummary,
    BuildSceneCardDetail,
    BuildSceneCardSummary,
    BuildSceneSummary,
    GeneratedAsset,
)
from app.services.compiler_service import compiler_service

#: Scene fields v0.46.0 ("Story Experience Expansion") hand-authors
#: directly into Canon YAML -- used both to populate
#: `BuildSceneCardDetail` and to compute its `missing_fields`
#: completeness indicator.
_SCENE_PRODUCTION_FIELDS: tuple[str, ...] = (
    "emotional_beat",
    "dialogue_objective",
    "visual_action",
    "animation_cues",
    "misconception_addressed",
    "transition_to_lesson",
    "video_adaptation",
)


def _read_asset(root: Path, name: str, relative_path: Path) -> GeneratedAsset:
    absolute = root / relative_path
    content: str | None = None

    if absolute.is_file():
        try:
            content = absolute.read_text(encoding="utf-8")
        except OSError:
            content = None

    return GeneratedAsset(name=name, path=str(relative_path), content=content)


def _folder_name(entity: ForgeCanonEntity) -> str:
    slug = entity.get("slug")
    return f"{entity.id}-{slug}" if slug else entity.id


def _reference_id(value: Any) -> str | None:
    """Canon reference fields show up either as `{"id": ..., "type":
    ...}` (Canon Law #3 shape) or, for some pre-Studio-era entities, a
    bare id string. Accepts either."""

    if isinstance(value, dict):
        return value.get("id")

    if isinstance(value, str):
        return value

    return None


def _book_id_of(scene: ForgeCanonEntity) -> str | None:
    return _reference_id(scene.get("book"))


def _concept_id_of(lesson: ForgeCanonEntity) -> str | None:
    return _reference_id(lesson.get("concept"))


def _entity_ref(entity: ForgeCanonEntity) -> BuildEntityRef:
    return BuildEntityRef(
        id=entity.id,
        name=str(entity.get("name") or entity.get("title") or entity.id),
        type=entity.type,
    )


class BuildExplorerService:
    # -- Books -----------------------------------------------------------

    def list_books(self) -> list[BuildBookSummary]:
        model = compiler_service.get_knowledge_model()
        entities = list(model.query.non_relationships())

        books = [e for e in entities if e.type == "Book"]
        scenes = [e for e in entities if e.type == "Scene"]

        summaries = []

        for book in sorted(books, key=lambda e: e.id):
            scene_count = sum(
                1 for scene in scenes if _book_id_of(scene) == book.id
            )

            summaries.append(
                BuildBookSummary(
                    id=book.id,
                    title=str(book.get("title") or book.get("name") or book.id),
                    series=book.get("series"),
                    summary=book.get("summary"),
                    scene_count=scene_count,
                )
            )

        return summaries

    def get_book(self, book_id: str) -> BuildBookDetail | None:
        model = compiler_service.get_knowledge_model()
        book = model.query.get(book_id)

        if book is None or book.type != "Book":
            return None

        root = repository_root()

        readme = _read_asset(
            root,
            "readme",
            Path("build") / "stories" / "book" / _folder_name(book) / "readme.md",
        )

        scenes = [
            e
            for e in model.query.non_relationships()
            if e.type == "Scene" and _book_id_of(e) == book.id
        ]

        scene_summaries = []

        for scene in sorted(scenes, key=lambda e: e.id):
            scene_readme = _read_asset(
                root,
                "readme",
                Path("build") / "stories" / "scene" / _folder_name(scene) / "readme.md",
            )

            scene_summaries.append(
                BuildSceneSummary(
                    id=scene.id,
                    name=str(scene.get("name") or scene.id),
                    summary=scene.get("summary"),
                    readme=scene_readme,
                )
            )

        return BuildBookDetail(
            id=book.id,
            title=str(book.get("title") or book.get("name") or book.id),
            series=book.get("series"),
            summary=book.get("summary"),
            scene_count=len(scene_summaries),
            readme=readme,
            scenes=scene_summaries,
        )

    # -- Scenes (v0.47.0 -- "Scene Explorer") -----------------------------

    def list_scenes(self) -> list[BuildSceneCardSummary]:
        model = compiler_service.get_knowledge_model()
        entities = list(model.query.non_relationships())

        scenes = [e for e in entities if e.type == "Scene"]
        books_by_id = {e.id: e for e in entities if e.type == "Book"}

        summaries = []

        for scene in sorted(scenes, key=lambda e: e.id):
            book_id = _book_id_of(scene)
            book = books_by_id.get(book_id) if book_id else None

            summaries.append(
                BuildSceneCardSummary(
                    id=scene.id,
                    name=str(scene.get("name") or scene.id),
                    book=_entity_ref(book) if book is not None else None,
                )
            )

        return summaries

    def get_scene(self, scene_id: str) -> BuildSceneCardDetail | None:
        model = compiler_service.get_knowledge_model()
        scene = model.query.get(scene_id)

        if scene is None or scene.type != "Scene":
            return None

        query = model.query
        root = repository_root()
        folder = Path("build") / "stories" / "scene" / _folder_name(scene)

        book_id = _book_id_of(scene)
        book = query.get(book_id) if book_id else None

        characters = query.related(scene.id, "FEATURES_CHARACTER")
        concepts = query.related(scene.id, "INTRODUCES_CONCEPT")
        locations = query.related(scene.id, "OCCURS_AT")
        lessons_using_scene = query.related(
            scene.id, "USES_SCENE", direction="incoming"
        )

        setting = locations[0] if locations else None
        lesson = lessons_using_scene[0] if lessons_using_scene else None

        missing_fields = [
            field
            for field in _SCENE_PRODUCTION_FIELDS
            if not scene.get(field)
        ]

        return BuildSceneCardDetail(
            id=scene.id,
            name=str(scene.get("name") or scene.id),
            book=_entity_ref(book) if book is not None else None,
            characters_present=[_entity_ref(c) for c in characters],
            concepts_taught=[_entity_ref(c) for c in concepts],
            setting=_entity_ref(setting) if setting is not None else None,
            lesson=_entity_ref(lesson) if lesson is not None else None,
            emotional_beat=scene.get("emotional_beat"),
            dialogue_objective=scene.get("dialogue_objective"),
            visual_action=scene.get("visual_action"),
            animation_cues=scene.get("animation_cues") or [],
            misconception_addressed=scene.get("misconception_addressed"),
            transition_to_lesson=scene.get("transition_to_lesson"),
            video_adaptation=scene.get("video_adaptation"),
            missing_fields=missing_fields,
            readme=_read_asset(root, "readme", folder / "readme.md"),
            scene_production_card=_read_asset(
                root,
                "scene-production-card",
                folder / "SCENE_PRODUCTION_CARD.md",
            ),
        )

    # -- Lessons ---------------------------------------------------------

    def list_lessons(self) -> list[BuildLessonSummary]:
        model = compiler_service.get_knowledge_model()
        lessons = [
            e for e in model.query.non_relationships() if e.type == "Lesson"
        ]

        return [
            BuildLessonSummary(
                id=lesson.id,
                name=str(lesson.get("name") or lesson.get("title") or lesson.id),
                grade_band=lesson.get("grade_band"),
                concept_id=_concept_id_of(lesson),
            )
            for lesson in sorted(lessons, key=lambda e: e.id)
        ]

    def get_lesson(self, lesson_id: str) -> BuildLessonDetail | None:
        model = compiler_service.get_knowledge_model()
        lesson = model.query.get(lesson_id)

        if lesson is None or lesson.type != "Lesson":
            return None

        root = repository_root()
        folder = Path("build") / "lessons" / "lesson" / _folder_name(lesson)

        return BuildLessonDetail(
            id=lesson.id,
            name=str(lesson.get("name") or lesson.get("title") or lesson.id),
            grade_band=lesson.get("grade_band"),
            concept_id=_concept_id_of(lesson),
            lesson=_read_asset(root, "lesson", folder / "lesson.md"),
            teacher_guide=_read_asset(
                root, "teacher-guide", folder / "teacher-guide.md"
            ),
            metadata=_read_asset(root, "metadata", folder / "metadata.yaml"),
            worksheet=_read_asset(root, "worksheet", folder / "worksheet.md"),
            practice_questions=_read_asset(
                root, "practice-questions", folder / "practice-questions.md"
            ),
            challenge_problems=_read_asset(
                root, "challenge-problems", folder / "challenge-problems.md"
            ),
            discussion_prompts=_read_asset(
                root, "discussion-prompts", folder / "discussion-prompts.md"
            ),
        )


build_explorer_service = BuildExplorerService()
