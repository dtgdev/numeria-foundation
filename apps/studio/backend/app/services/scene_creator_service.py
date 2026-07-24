"""Scene ("Story") creator (v0.30.0 -- "Studio Integration", Phase 2:
Canon Authoring). "Story" has no literal Canon entity type -- Scene is
the real narrative unit (see `docs/architecture/FORGE_COMPILER.md`),
matching what `StoryStudio.tsx` and `forge compile` already treat as
the working type for this UI's "Story Forge" branding.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from app.core import repository_root
from app.models.creator import (
    PublishedScene,
    SceneDraft,
    SceneValidationResult,
)
from app.services import graph_service
from app.services.canon_validation import validate_draft
from app.services.creator_service import load_yaml_mapping, slugify


SCENE_ID_PATTERN = re.compile(r"^NUM-SCN-(\d{6})$")


class SceneCreatorService:
    def _scenes_root(self) -> Path:
        return repository_root() / "knowledge" / "scenes"

    def _existing_scenes(self) -> list[dict[str, Any]]:
        scenes: list[dict[str, Any]] = []

        for path in self._scenes_root().rglob("entity.yaml"):
            data = load_yaml_mapping(path)

            if data.get("type") == "Scene":
                scenes.append(data)

        return scenes

    def next_scene_id(self) -> str:
        highest_number = 0

        for scene in self._existing_scenes():
            match = SCENE_ID_PATTERN.fullmatch(str(scene.get("id", "")))

            if match:
                highest_number = max(highest_number, int(match.group(1)))

        return f"NUM-SCN-{highest_number + 1:06d}"

    def _entity_dict(self, scene_id: str, draft: SceneDraft) -> dict[str, Any]:
        entity: dict[str, Any] = {
            "id": scene_id,
            "name": draft.name,
            "type": "Scene",
            "status": "CANON",
            "version": "1.0.0",
            "summary": draft.summary,
            # Matches the real Scene schema (see e.g.
            # knowledge/scenes/NUM-SCN-000001-.../entity.yaml): `book`
            # is an {id, type} reference (so real-time validation --
            # canon.law-3-id-only-references -- can actually check it),
            # `participants`/`concepts` are flat ID lists (the
            # established shape those two fields already use across
            # every real Scene; a pre-existing gap -- see
            # docs/architecture/CANON_AUTHORING.md -- means no
            # CanonValidator checks flat-list references for
            # existence, which is why validate() below also runs its
            # own ad hoc existence check on them).
            "book": (
                {"id": draft.book, "type": "Book"}
                if draft.book
                else None
            ),
            "participants": draft.participants,
            "concepts": draft.concepts,
        }

        return {
            key: value
            for key, value in entity.items()
            if value not in (None, [], "")
        }

    def validate(self, draft: SceneDraft) -> SceneValidationResult:
        errors: list[str] = []
        warnings: list[str] = []

        known_ids = {
            entity.id for entity in graph_service.get_entities()
        }

        if draft.book and draft.book not in known_ids:
            errors.append(f"Book '{draft.book}' does not exist.")

        unknown_participants = [
            entity_id
            for entity_id in draft.participants
            if entity_id not in known_ids
        ]

        if unknown_participants:
            errors.append(
                "Unknown participant ID(s): "
                f"{', '.join(unknown_participants)}."
            )

        unknown_concepts = [
            entity_id
            for entity_id in draft.concepts
            if entity_id not in known_ids
        ]

        if unknown_concepts:
            errors.append(
                "Unknown concept ID(s): "
                f"{', '.join(unknown_concepts)}."
            )

        if not draft.participants:
            warnings.append("No participants were supplied.")

        proposed_id = self.next_scene_id()
        directory_name = f"{proposed_id}-{slugify(draft.name)}"
        proposed_path = (
            Path("knowledge") / "scenes" / directory_name / "entity.yaml"
        )

        diagnostics: list[dict[str, Any]] = []

        if not errors:
            diagnostics = validate_draft(
                entity_type="Scene",
                entity_id=proposed_id,
                data=self._entity_dict(proposed_id, draft),
                proposed_path=proposed_path,
            )

        has_error_diagnostic = any(
            diagnostic["severity"] == "error" for diagnostic in diagnostics
        )

        return SceneValidationResult(
            valid=not errors and not has_error_diagnostic,
            errors=errors,
            warnings=warnings,
            proposed_id=proposed_id,
            proposed_path=str(proposed_path),
            diagnostics=diagnostics,
        )

    def publish(self, draft: SceneDraft) -> PublishedScene:
        validation = self.validate(draft)

        if not validation.valid:
            raise ValueError(
                " ".join(validation.errors)
                or "The draft failed real-time Canon validation."
            )

        scene_id = validation.proposed_id

        if scene_id is None:
            raise RuntimeError("Unable to generate scene ID.")

        directory = (
            self._scenes_root() / f"{scene_id}-{slugify(draft.name)}"
        )

        if directory.exists():
            raise FileExistsError(
                f"Scene directory already exists: {directory}"
            )

        directory.mkdir(parents=True, exist_ok=False)

        entity = self._entity_dict(scene_id, draft)
        entity_path = directory / "entity.yaml"

        try:
            entity_path.write_text(
                yaml.safe_dump(
                    entity, sort_keys=False, allow_unicode=True, width=88
                ),
                encoding="utf-8",
            )
        except Exception:
            if entity_path.exists():
                entity_path.unlink()

            directory.rmdir()
            raise

        graph_service.refresh()

        relative_path = entity_path.relative_to(repository_root())

        return PublishedScene(
            id=scene_id,
            name=draft.name,
            path=str(relative_path),
            message="Scene published to the Numeria canon.",
        )


scene_creator_service = SceneCreatorService()
