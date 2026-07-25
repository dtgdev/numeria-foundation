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
    BuildAssetDetail,
    BuildAssetSummary,
    BuildBookDetail,
    BuildBookSummary,
    BuildEntityRef,
    BuildLessonDetail,
    BuildLessonSummary,
    BuildPageDetail,
    BuildPageSummary,
    BuildProductionSceneDetail,
    BuildProductionSceneSummary,
    BuildSceneCardDetail,
    BuildSceneCardSummary,
    BuildSceneSummary,
    BuildSequenceSummary,
    BuildShotDetail,
    BuildShotSummary,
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


#: The dialogue-heavy/action-heavy/concept-demonstration/transition/
#: emotional-anchor classification v0.49.0 ("Production Planning
#: Expansion") used to decide each Scene's Shot/Page/Sequence density
#: -- see `docs/architecture/PRODUCTION_PLANNING_EXPANSION.md`. This
#: mirrors the generator's own `SCENE_CATEGORY` mapping; it isn't
#: stored on the Scene entity itself, so it's reproduced here as the
#: real classification the content was generated from, not invented
#: metadata. Scene 1 (v0.48.0's proof of concept) is dialogue-heavy.
_SCENE_CATEGORY: dict[str, str] = {
    "NUM-SCN-000001": "dialogue-heavy",
    "NUM-SCN-000002": "emotional-anchor",
    "NUM-SCN-000003": "concept-demonstration",
    "NUM-SCN-000004": "concept-demonstration",
    "NUM-SCN-000005": "concept-demonstration",
    "NUM-SCN-000006": "concept-demonstration",
    "NUM-SCN-000007": "dialogue-heavy",
    "NUM-SCN-000008": "action-heavy",
    "NUM-SCN-000009": "emotional-anchor",
    "NUM-SCN-000010": "transition",
    "NUM-SCN-000011": "concept-demonstration",
    "NUM-SCN-000012": "action-heavy",
    "NUM-SCN-000013": "action-heavy",
    "NUM-SCN-000014": "emotional-anchor",
    "NUM-SCN-000015": "dialogue-heavy",
    "NUM-SCN-000016": "concept-demonstration",
    "NUM-SCN-000017": "action-heavy",
    "NUM-SCN-000018": "emotional-anchor",
}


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


    # -- Production Planning (v0.50.0 -- "Production Planning Studio") --
    #
    # Read-only, additive, same as everything above: reads whatever
    # v0.48.0/v0.49.0 authored into the Canon graph plus whatever the
    # last real compile wrote under build/production/. Implements the
    # exact user journey from PRODUCTION_PLANNING_EXPANSION.md's
    # design recommendation: Scene overview -> open storyboard ->
    # inspect shot -> jump to focus character/asset -> switch to page
    # spread -> review compiled artifact. Sequences get no list/detail
    # route of their own -- per that doc, a Sequence is the Shot
    # timeline's header metadata, not a separate browsing surface, so
    # it's only ever embedded inside `BuildProductionSceneDetail`.

    def list_production_scenes(self) -> list[BuildProductionSceneSummary]:
        model = compiler_service.get_knowledge_model()
        query = model.query
        entities = list(query.non_relationships())

        scenes = [e for e in entities if e.type == "Scene"]
        books_by_id = {e.id: e for e in entities if e.type == "Book"}

        summaries = []

        for scene in sorted(scenes, key=lambda e: e.id):
            book_id = _book_id_of(scene)
            book = books_by_id.get(book_id) if book_id else None

            shots = query.related(scene.id, "HAS_SHOT")
            pages = query.related(scene.id, "HAS_PAGE")
            sequences = query.related(scene.id, "HAS_SEQUENCE")

            asset_ids: set[str] = set()
            for shot in shots:
                asset_ids.update(a.id for a in query.related(shot.id, "USES_ASSET"))
            for page in pages:
                asset_ids.update(a.id for a in query.related(page.id, "USES_ASSET"))

            summaries.append(
                BuildProductionSceneSummary(
                    id=scene.id,
                    name=str(scene.get("name") or scene.id),
                    book=_entity_ref(book) if book is not None else None,
                    category=_SCENE_CATEGORY.get(scene.id),
                    shot_count=len(shots),
                    page_count=len(pages),
                    has_sequence=len(sequences) > 0,
                    asset_count=len(asset_ids),
                )
            )

        return summaries

    def get_production_scene(
        self, scene_id: str
    ) -> BuildProductionSceneDetail | None:
        model = compiler_service.get_knowledge_model()
        query = model.query
        scene = query.get(scene_id)

        if scene is None or scene.type != "Scene":
            return None

        book_id = _book_id_of(scene)
        book = query.get(book_id) if book_id else None

        shot_entities = sorted(
            query.related(scene.id, "HAS_SHOT"),
            key=lambda s: s.get("shot_number") or 0,
        )
        page_entities = sorted(
            query.related(scene.id, "HAS_PAGE"),
            key=lambda p: p.get("page_number") or 0,
        )
        sequence_entities = query.related(scene.id, "HAS_SEQUENCE")
        sequence_entity = sequence_entities[0] if sequence_entities else None

        shots = [self._shot_summary(shot, query) for shot in shot_entities]
        pages = [self._page_summary(page) for page in page_entities]

        sequence = None
        if sequence_entity is not None:
            sequence = BuildSequenceSummary(
                id=sequence_entity.id,
                name=str(sequence_entity.get("name") or sequence_entity.id),
                pacing=sequence_entity.get("pacing"),
                transitions=sequence_entity.get("transitions"),
                emotional_arc=sequence_entity.get("emotional_arc"),
            )

        asset_ids: set[str] = set()
        for shot in shot_entities:
            asset_ids.update(a.id for a in query.related(shot.id, "USES_ASSET"))
        for page in page_entities:
            asset_ids.update(a.id for a in query.related(page.id, "USES_ASSET"))

        return BuildProductionSceneDetail(
            id=scene.id,
            name=str(scene.get("name") or scene.id),
            book=_entity_ref(book) if book is not None else None,
            category=_SCENE_CATEGORY.get(scene.id),
            shot_count=len(shots),
            page_count=len(pages),
            has_sequence=sequence is not None,
            asset_count=len(asset_ids),
            sequence=sequence,
            shots=shots,
            pages=pages,
        )

    def _shot_summary(self, shot: ForgeCanonEntity, query: Any) -> BuildShotSummary:
        focus_characters = query.related(shot.id, "FOCUSES_ON")
        focus_character = focus_characters[0] if focus_characters else None
        dialogue = (shot.get("dialogue_reference") or "").strip()

        return BuildShotSummary(
            id=shot.id,
            name=str(shot.get("name") or shot.id),
            shot_number=shot.get("shot_number"),
            camera_framing=shot.get("camera_framing"),
            duration_seconds=shot.get("duration_seconds"),
            transition=shot.get("transition"),
            focus_character=(
                _entity_ref(focus_character) if focus_character is not None else None
            ),
            has_dialogue=bool(dialogue) and not dialogue.lower().startswith("none"),
        )

    def _page_summary(self, page: ForgeCanonEntity) -> BuildPageSummary:
        return BuildPageSummary(
            id=page.id,
            name=str(page.get("name") or page.id),
            page_number=page.get("page_number"),
            layout=page.get("layout"),
            panel_count=page.get("panel_count"),
        )

    def get_shot(self, shot_id: str) -> BuildShotDetail | None:
        model = compiler_service.get_knowledge_model()
        query = model.query
        shot = query.get(shot_id)

        if shot is None or shot.type != "Shot":
            return None

        root = repository_root()
        folder = Path("build") / "production" / "shot" / _folder_name(shot)

        scenes = query.related(shot.id, "HAS_SHOT", direction="incoming")
        scene = scenes[0] if scenes else None

        sequences = query.related(shot.id, "PART_OF_SEQUENCE")
        sequence = sequences[0] if sequences else None

        summary = self._shot_summary(shot, query)
        assets_used = query.related(shot.id, "USES_ASSET")

        return BuildShotDetail(
            **summary.model_dump(),
            scene=_entity_ref(scene) if scene is not None else None,
            sequence=_entity_ref(sequence) if sequence is not None else None,
            motion=shot.get("motion"),
            dialogue_reference=shot.get("dialogue_reference"),
            assets_used=[_entity_ref(a) for a in assets_used],
            readme=_read_asset(root, "readme", folder / "README.md"),
            production_element=_read_asset(
                root, "production-element", folder / "PRODUCTION_ELEMENT.md"
            ),
        )

    def get_page(self, page_id: str) -> BuildPageDetail | None:
        model = compiler_service.get_knowledge_model()
        query = model.query
        page = query.get(page_id)

        if page is None or page.type != "Page":
            return None

        root = repository_root()
        folder = Path("build") / "production" / "page" / _folder_name(page)

        scenes = query.related(page.id, "HAS_PAGE", direction="incoming")
        scene = scenes[0] if scenes else None

        summary = self._page_summary(page)

        return BuildPageDetail(
            **summary.model_dump(),
            scene=_entity_ref(scene) if scene is not None else None,
            illustration_prompt=page.get("illustration_prompt"),
            reading_flow=page.get("reading_flow"),
            page_turn=page.get("page_turn"),
            readme=_read_asset(root, "readme", folder / "README.md"),
            production_element=_read_asset(
                root, "production-element", folder / "PRODUCTION_ELEMENT.md"
            ),
        )

    def list_assets(self) -> list[BuildAssetSummary]:
        model = compiler_service.get_knowledge_model()
        query = model.query
        assets = [e for e in query.non_relationships() if e.type == "Asset"]

        summaries = []

        for asset in sorted(assets, key=lambda e: e.id):
            used_by = query.related(asset.id, "USES_ASSET", direction="incoming")

            summaries.append(
                BuildAssetSummary(
                    id=asset.id,
                    name=str(asset.get("name") or asset.id),
                    asset_type=asset.get("asset_type"),
                    reusable=bool(asset.get("reusable")),
                    used_by_count=len(used_by),
                )
            )

        return summaries

    def get_asset(self, asset_id: str) -> BuildAssetDetail | None:
        model = compiler_service.get_knowledge_model()
        query = model.query
        asset = query.get(asset_id)

        if asset is None or asset.type != "Asset":
            return None

        root = repository_root()
        folder = Path("build") / "production" / "asset" / _folder_name(asset)

        used_by = query.related(asset.id, "USES_ASSET", direction="incoming")

        return BuildAssetDetail(
            id=asset.id,
            name=str(asset.get("name") or asset.id),
            asset_type=asset.get("asset_type"),
            reusable=bool(asset.get("reusable")),
            used_by_count=len(used_by),
            description=asset.get("description"),
            sound_cue=asset.get("sound_cue"),
            used_by=[_entity_ref(u) for u in used_by],
            readme=_read_asset(root, "readme", folder / "README.md"),
            production_element=_read_asset(
                root, "production-element", folder / "PRODUCTION_ELEMENT.md"
            ),
        )


build_explorer_service = BuildExplorerService()
