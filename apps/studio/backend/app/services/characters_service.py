"""Backend for `/api/characters` (v1.7.0 -- "Canon-Governed
Character-Scene Selection"). One endpoint:
`GET /api/characters/{character_id}/scenes` -- every Scene a Character
canonically appears in, resolved from the Canon graph via
`KnowledgeQuery.scenes_for_character()`
(`numeria_forge.knowledge.query`), which walks the existing
`FEATURES_CHARACTER` relationship (Scene -> Character) rather than
inferring participation from a Scene's name, summary, prompt, or any
generated content.

This is deliberately the *same* method
`app.services.scene_planning_service.list_scene_plans()`'s new
`character_id` filter calls (the mechanism the Artwork Studio's Scene
picker actually uses) and `artwork.pipeline.generate_take()`'s own
backend enforcement calls (see
`_ensure_character_appears_in_scene()`). All three consumers --
this general-purpose query endpoint, the Studio's ScenePlan picker,
and generation-time enforcement -- share one source of truth, so they
can never disagree about which Scenes belong to which Character.
"""

from __future__ import annotations

from pathlib import Path

from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.knowledge.model import CanonicalKnowledgeModel
from numeria_forge.semantics.ontology import OntologyError, RelationshipOntology

from app.core import repository_root
from app.models.characters import CharacterSceneOption, CharacterScenesResponse


class CharacterNotFoundError(LookupError):
    """No `Character` exists with the requested id."""


def _knowledge_root() -> Path:
    return repository_root() / "knowledge"


def _pointer_id(value: object) -> str:
    return str(value.get("id") or "").strip() if isinstance(value, dict) else ""


class CharactersService:
    def get_scenes_for_character(self, character_id: str) -> CharacterScenesResponse:
        knowledge_root = _knowledge_root()
        canon = CanonLoader().load(knowledge_root)

        character = canon.entities.get(character_id)
        if character is None or character.type != "Character":
            raise CharacterNotFoundError(
                f"No Character found with id '{character_id}'."
            )

        # Mirrors `artwork.pipeline._ensure_character_appears_in_scene()`'s
        # own fail-open ontology loading: an empty ontology still lets
        # `scenes_for_character()` answer correctly, since it walks
        # `graph`, not `ontology`.
        try:
            ontology = RelationshipOntology.load_from_knowledge_root(knowledge_root)
        except OntologyError:
            ontology = RelationshipOntology(
                path=knowledge_root / "ontology" / "relationship-types.yaml",
                version="",
                status="",
                types={},
            )

        model = CanonicalKnowledgeModel.build(canon, ontology)
        scenes = model.query.scenes_for_character(character_id)

        # `scenes_for_character()` already returns scenes in canonical
        # story order (Book `book_number`, then Scene numeric suffix
        # within that Book). `sequence` here is each Scene's 1-based
        # position *within its own Book/story* -- not a flat index
        # across every returned Scene -- so a Character appearing only
        # in Book 4 still gets `sequence: 1, 2, 3, ...` for its own
        # Book's scenes, matching what a producer reading "sequence"
        # in one Book's context would expect.
        book_titles: dict[str, str] = {}
        book_sequence_counters: dict[str, int] = {}
        options: list[CharacterSceneOption] = []

        for scene in scenes:
            book_id = _pointer_id(scene.get("book"))

            if book_id and book_id not in book_titles:
                book = canon.entities.get(book_id)
                book_titles[book_id] = (
                    str(book.get("title") or book_id) if book is not None else book_id
                )

            book_sequence_counters[book_id] = book_sequence_counters.get(book_id, 0) + 1

            options.append(
                CharacterSceneOption(
                    id=scene.id,
                    name=str(scene.get("name") or scene.id),
                    sequence=book_sequence_counters[book_id],
                    story_id=book_id,
                    story_name=book_titles.get(book_id, ""),
                )
            )

        return CharacterScenesResponse(character_id=character_id, scenes=options)


characters_service = CharactersService()
