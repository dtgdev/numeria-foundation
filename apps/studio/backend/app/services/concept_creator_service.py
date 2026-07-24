"""Concept creator (v0.30.0 -- "Studio Integration", Phase 2: Canon
Authoring). Follows the exact shape of `creator_service.py`'s
`CharacterCreatorService` -- next-id generation, ad hoc authoring-UX
checks, real-time Canon validation via `canon_validation.validate_draft`,
then a `publish()` that writes `entity.yaml` + `README.md`.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from app.core import repository_root
from app.models.creator import (
    ConceptDraft,
    ConceptValidationResult,
    PublishedConcept,
)
from app.services import graph_service
from app.services.canon_validation import validate_draft
from app.services.creator_service import load_yaml_mapping, slugify


CONCEPT_ID_PATTERN = re.compile(r"^NUM-CON-(\d{6})$")


class ConceptCreatorService:
    def _concepts_root(self) -> Path:
        return repository_root() / "knowledge" / "concepts"

    def _existing_concepts(self) -> list[dict[str, Any]]:
        concepts: list[dict[str, Any]] = []

        for path in self._concepts_root().rglob("entity.yaml"):
            data = load_yaml_mapping(path)

            if data.get("type") == "Concept":
                concepts.append(data)

        return concepts

    def next_concept_id(self) -> str:
        highest_number = 0

        for concept in self._existing_concepts():
            match = CONCEPT_ID_PATTERN.fullmatch(str(concept.get("id", "")))

            if match:
                highest_number = max(highest_number, int(match.group(1)))

        return f"NUM-CON-{highest_number + 1:06d}"

    def _entity_dict(
        self, concept_id: str, draft: ConceptDraft
    ) -> dict[str, Any]:
        entity: dict[str, Any] = {
            "id": concept_id,
            "name": draft.name,
            "type": "Concept",
            "status": "CANON",
            "version": "1.0.0",
            "summary": draft.summary,
            "formal_definition": draft.formal_definition,
            "kid_friendly_definition": draft.kid_friendly_definition,
            "real_world_examples": draft.real_world_examples,
            "related_concepts": draft.related_concepts,
        }

        return {
            key: value
            for key, value in entity.items()
            if value not in (None, [], "")
        }

    def validate(self, draft: ConceptDraft) -> ConceptValidationResult:
        errors: list[str] = []
        warnings: list[str] = []

        duplicate = next(
            (
                concept
                for concept in self._existing_concepts()
                if str(concept.get("name", "")).strip().casefold()
                == draft.name.strip().casefold()
            ),
            None,
        )

        if duplicate:
            errors.append(
                f"A concept named '{draft.name}' already exists with "
                f"ID {duplicate.get('id')}."
            )

        known_ids = {
            entity.id for entity in graph_service.get_entities()
        }

        unknown_related = [
            concept_id
            for concept_id in draft.related_concepts
            if concept_id not in known_ids
        ]

        if unknown_related:
            errors.append(
                "Unknown related concept ID(s): "
                f"{', '.join(unknown_related)}."
            )

        if not draft.real_world_examples:
            warnings.append(
                "No real-world examples were supplied."
            )

        proposed_id = self.next_concept_id()
        directory_name = f"{proposed_id}-{slugify(draft.name)}"
        proposed_path = (
            Path("knowledge") / "concepts" / directory_name / "entity.yaml"
        )

        diagnostics: list[dict[str, Any]] = []

        if not errors:
            diagnostics = validate_draft(
                entity_type="Concept",
                entity_id=proposed_id,
                data=self._entity_dict(proposed_id, draft),
                proposed_path=proposed_path,
            )

        has_error_diagnostic = any(
            diagnostic["severity"] == "error" for diagnostic in diagnostics
        )

        return ConceptValidationResult(
            valid=not errors and not has_error_diagnostic,
            errors=errors,
            warnings=warnings,
            proposed_id=proposed_id,
            proposed_path=str(proposed_path),
            diagnostics=diagnostics,
        )

    def publish(self, draft: ConceptDraft) -> PublishedConcept:
        validation = self.validate(draft)

        if not validation.valid:
            raise ValueError(
                " ".join(validation.errors)
                or "The draft failed real-time Canon validation."
            )

        concept_id = validation.proposed_id

        if concept_id is None:
            raise RuntimeError("Unable to generate concept ID.")

        directory = (
            self._concepts_root() / f"{concept_id}-{slugify(draft.name)}"
        )

        if directory.exists():
            raise FileExistsError(
                f"Concept directory already exists: {directory}"
            )

        directory.mkdir(parents=True, exist_ok=False)

        entity = self._entity_dict(concept_id, draft)
        entity_path = directory / "entity.yaml"
        readme_path = directory / "README.md"

        try:
            entity_path.write_text(
                yaml.safe_dump(
                    entity, sort_keys=False, allow_unicode=True, width=88
                ),
                encoding="utf-8",
            )

            readme_path.write_text(
                "\n".join(
                    [
                        f"# {draft.name}",
                        "",
                        f"**Concept ID:** {concept_id}",
                        "",
                        "## Summary",
                        "",
                        draft.summary,
                        "",
                        "## Kid-Friendly Definition",
                        "",
                        draft.kid_friendly_definition,
                        "",
                    ]
                ),
                encoding="utf-8",
            )
        except Exception:
            if entity_path.exists():
                entity_path.unlink()

            if readme_path.exists():
                readme_path.unlink()

            directory.rmdir()
            raise

        graph_service.refresh()

        relative_path = entity_path.relative_to(repository_root())

        return PublishedConcept(
            id=concept_id,
            name=draft.name,
            path=str(relative_path),
            message="Concept published to the Numeria canon.",
        )


concept_creator_service = ConceptCreatorService()
