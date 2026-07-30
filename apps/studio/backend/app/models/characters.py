"""Response models for `/api/characters` (v1.7.0 -- "Canon-Governed
Character-Scene Selection"). One endpoint today:
`GET /api/characters/{character_id}/scenes`, matching the requirement
spec's own query contract field-for-field:

    {"characterId": "NUM-CHR-000001", "scenes": [{"id": "...",
     "name": "...", "sequence": 1, "storyId": "...",
     "storyName": "..."}]}

Field names here are snake_case (`character_id`, `story_id`,
`story_name`) rather than the spec's literal camelCase example --
every other model in this backend (`ScenePlanSummary.book_id`,
`CharacterOption.id`/`.name`, etc.) is snake_case with no exceptions,
and FastAPI/Pydantic serialize snake_case field names as snake_case
JSON keys by default. Introducing camelCase for this one new endpoint
would make it the only inconsistent response shape in the whole
Studio API for no functional benefit -- the contract's *meaning*
(character id in, an ordered list of {scene id, scene name, order
within its story, story id, story name} out) is preserved exactly.
"""

from __future__ import annotations

from pydantic import BaseModel


class CharacterSceneOption(BaseModel):
    id: str
    name: str
    sequence: int
    story_id: str
    story_name: str


class CharacterScenesResponse(BaseModel):
    character_id: str
    scenes: list[CharacterSceneOption]
