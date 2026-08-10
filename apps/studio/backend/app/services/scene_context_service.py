"""Scene Context & Assisted Story Direction (v4.35.0).

The Story Director's Help Me engine. The *finding* is deterministic
(frontend `sceneContext.ts` names a missing governed field); this
service turns a finding into a reviewable proposal and, only after
explicit human acceptance, into a validated Canon write.

Trust boundaries, in order:

1. Findings are deterministic -- never AI.
2. Proposals for prose fields (learning objective, mathematical
   focus, misconception) are AI-drafted, grounded in the Scene's
   *real* context (draft prose, book, concepts, participants,
   location, existing learning block) -- never from the warning
   string alone. Proposals for reference fields (location) are
   derived deterministically from sibling scenes; the model never
   picks Canon IDs here.
3. Nothing is written until the human accepts, and an accepted value
   must pass this module's deterministic field validation (non-empty
   bounded text; atmosphere moods within the shared STORY_MOODS
   vocabulary; location must be a real Location id) before the YAML
   is touched. Validation failures return diagnostics and write
   nothing.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

from app.core import repository_root
from app.models.scene_context import (
    SceneAssistResponse,
    SceneContextApplyResponse,
)
from app.services.ai_assist_service import AiAssistUnavailableError

# Mirror of the governed story-mood vocabulary
# (numeria_forge ... validation/discovery.py STORY_MOODS + Scene
# atmosphere usage). A frontend/backed mirror of real governed
# vocabulary, same convention as GALAXY_LABELS before promotion.
STORY_MOODS = (
    "Adventure",
    "Mystery",
    "Wonder",
    "Discovery",
    "Friendship",
    "Humor",
    "Courage",
    "Curiosity",
)

MAX_TEXT_LENGTH = 600
# The manuscript field is prose, not a metadata sentence -- sized for
# a full picture-book chapter with headroom (matches AiDraftRequest's
# v4.8.3 reasoning).
MAX_DRAFT_LENGTH = 20000

TEXT_FIELDS = {
    "learning.learning_objective": (
        "learning objective",
        "One sentence, readable by a teacher: what a reader should be "
        "able to do after this scene (e.g. 'Students will identify "
        "how a quantity changes between two observations.').",
    ),
    "learning.mathematical_focus": (
        "mathematical focus",
        "A short phrase naming the single mathematical idea this "
        "scene teaches (e.g. 'Noticing change', 'Direction and "
        "magnitude').",
    ),
    "learning.misconception": (
        "misconception",
        "One sentence naming the common misconception about this "
        "scene's mathematical idea that the story addresses.",
    ),
}


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _pointer_id(value: Any) -> str | None:
    if isinstance(value, dict):
        candidate = value.get("id")
        if isinstance(candidate, str) and candidate:
            return candidate
    return None


class SceneContextService:
    def _knowledge_root(self) -> Path:
        return repository_root() / "knowledge"

    def _scene_path(self, scene_id: str) -> Path:
        for path in (self._knowledge_root() / "scenes").glob(
            "*/entity.yaml"
        ):
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("id") == scene_id:
                return path
        raise FileNotFoundError(f"Scene '{scene_id}' not found.")

    def _load_entity(self, root: Path, entity_id: str) -> dict | None:
        prefix_dirs = {
            "NUM-CHR": "characters",
            "NUM-CON": "concepts",
            "NUM-LOC": "locations",
            "NUM-BOOK": "books",
        }
        directory = prefix_dirs.get(entity_id[:7].rstrip("-"))
        if directory is None:
            for key, value in prefix_dirs.items():
                if entity_id.startswith(key):
                    directory = value
        if directory is None:
            return None
        for path in (root / directory).glob("*/entity.yaml"):
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("id") == entity_id:
                return data
        return None

    def _sibling_scenes(self, book_id: str) -> list[dict]:
        scenes = []
        for path in (self._knowledge_root() / "scenes").glob(
            "*/entity.yaml"
        ):
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            if (
                isinstance(data, dict)
                and data.get("type") == "Scene"
                and _pointer_id(data.get("book")) == book_id
            ):
                scenes.append(data)
        return sorted(scenes, key=lambda scene: str(scene.get("id")))

    # ------------------------------------------------------ context
    def _gather_context(
        self, scene: dict
    ) -> tuple[list[str], list[str]]:
        """Real Canon grounding for a proposal: (prompt lines shown to
        the model, human-readable 'Based on' provenance labels)."""
        root = self._knowledge_root()
        lines: list[str] = []
        based_on: list[str] = []

        lines.append(f"Scene title: {scene.get('name')}")
        based_on.append(f"Scene: {scene.get('name')}")

        summary = _text(scene.get("summary"))
        if summary:
            lines.append(f"Scene summary: {summary}")
            based_on.append("Scene summary")

        draft = _text(scene.get("draft"))
        if draft:
            lines.append(f"Scene prose (excerpt):\n{draft[:2000]}")
            based_on.append("Scene prose")

        book_id = _pointer_id(scene.get("book"))
        if book_id:
            book = self._load_entity(root, book_id)
            if book:
                # Book entities carry `title` (name is derived at
                # load time by CanonLoader) -- read both.
                book_name = book.get("title") or book.get("name")
                lines.append(f"Book: {book_name}")
                based_on.append(f"Book: {book_name}")
                hook = _text(book.get("story_hook"))
                if hook:
                    lines.append(f"Book story hook: {hook}")
                    based_on.append("Book story hook")
                synopsis = _text(book.get("summary"))
                if synopsis:
                    lines.append(f"Book synopsis: {synopsis}")

        # v4.38.0 -- the approved blueprint's own beats ground the
        # chapter prose; drafting must serve the structure, never
        # replan it.
        for key, label in (
            ("narrative_beat", "Narrative beat"),
            ("emotional_beat", "Emotional beat"),
            ("dialogue_objective", "Dialogue objective"),
        ):
            value = _text(scene.get(key))
            if value:
                lines.append(f"{label}: {value}")
                based_on.append(label)

        for concept_id in scene.get("concepts") or []:
            concept = self._load_entity(root, str(concept_id))
            if concept:
                definition = _text(
                    concept.get("kid_friendly_definition")
                ) or _text(concept.get("definition"))
                lines.append(
                    f"Primary concept: {concept.get('name')}"
                    + (f" -- {definition}" if definition else "")
                )
                based_on.append(
                    f"Primary concept: {concept.get('name')}"
                )

        participants = [
            self._load_entity(root, str(pid))
            for pid in scene.get("participants") or []
        ]
        names = [p["name"] for p in participants if p]
        if names:
            lines.append("Characters in scene: " + ", ".join(names))
            based_on.append("Characters: " + ", ".join(names))

        location_id = _pointer_id(scene.get("location"))
        if location_id:
            location = self._load_entity(root, location_id)
            if location:
                meaning = _text(location.get("educational_meaning"))
                lines.append(
                    f"Setting: {location.get('name')}"
                    + (f" -- {meaning}" if meaning else "")
                )
                based_on.append(f"Setting: {location.get('name')}")

        learning = scene.get("learning")
        if isinstance(learning, dict):
            for key in (
                "mathematical_focus",
                "learning_objective",
                "misconception",
                "discovery_moment",
                "key_takeaway",
            ):
                value = _text(learning.get(key))
                if value:
                    lines.append(
                        f"Existing learning.{key}: {value}"
                    )
            based_on.append("Existing learning block")
        else:
            misconception = _text(
                scene.get("misconception_addressed")
            )
            if misconception:
                lines.append(
                    "Misconception addressed (production card): "
                    + misconception
                )
                based_on.append("Production card misconception")

        return lines, based_on

    # ------------------------------------------------------- assist
    def assist(self, scene_id: str, field: str) -> SceneAssistResponse:
        scene_path = self._scene_path(scene_id)
        scene = yaml.safe_load(scene_path.read_text(encoding="utf-8"))

        if field == "location":
            return self._assist_location(scene_id, scene)
        if field == "atmosphere":
            return self._assist_atmosphere(scene_id, scene)
        if field == "draft":
            return self._assist_draft(scene_id, scene)
        if field in TEXT_FIELDS:
            return self._assist_text(scene_id, scene, field)
        raise ValueError(f"Unknown assistable field '{field}'.")

    def _assist_draft(
        self, scene_id: str, scene: dict
    ) -> SceneAssistResponse:
        """Draft chapter prose from the scene's real Canon context --
        the creator never restates the story. The proposal serves the
        approved blueprint (title, beats, participants, learning
        block); it must not rename, reorder, or replan anything --
        those are explicit structural actions, not writing."""
        suggestion = self._ai_field(
            scene,
            field_label="chapter manuscript",
            instruction=(
                "Write this chapter's manuscript prose for a "
                "children's picture book: short paragraphs, warm and "
                "concrete, serving the scene's narrative and "
                "emotional beats and its learning block exactly as "
                "given. Do NOT rename the chapter, introduce new "
                "characters, or change the story structure. Respond "
                "with JSON {\"value\": \"...\"} -- the prose only, "
                f"under {MAX_DRAFT_LENGTH} characters."
            ),
            schema={
                "type": "object",
                "properties": {
                    "value": {
                        "type": "string",
                        "maxLength": MAX_DRAFT_LENGTH,
                    }
                },
                "required": ["value"],
            },
        )
        value = suggestion["value"]
        if isinstance(value, dict):
            value = _text(value.get("value"))
        _, based_on = self._gather_context(scene)
        return SceneAssistResponse(
            scene_id=scene_id,
            field="draft",
            suggestion=value,
            based_on=based_on,
            source="ai",
            model=suggestion["model"],
        )

    def _assist_location(
        self, scene_id: str, scene: dict
    ) -> SceneAssistResponse:
        """Deterministic, never AI: a Canon reference should come from
        the Canon graph. Propose the book's established setting (the
        location its other scenes use most, lowest id on ties)."""
        book_id = _pointer_id(scene.get("book"))
        counts: dict[str, int] = {}
        if book_id:
            for sibling in self._sibling_scenes(book_id):
                if sibling.get("id") == scene.get("id"):
                    continue
                location_id = _pointer_id(sibling.get("location"))
                if location_id:
                    counts[location_id] = counts.get(location_id, 0) + 1
        if not counts:
            raise ValueError(
                "No sibling scene has a governed location to derive "
                "a proposal from -- set the location directly."
            )
        best = sorted(
            counts.items(), key=lambda item: (-item[1], item[0])
        )[0][0]
        location = self._load_entity(self._knowledge_root(), best)
        name = location.get("name") if location else best
        return SceneAssistResponse(
            scene_id=scene_id,
            field="location",
            suggestion={"id": best},
            based_on=[
                f"The book's other scenes are set in {name} "
                f"({counts[best]} scene(s))"
            ],
            source="derived",
            model=None,
        )

    def _assist_atmosphere(
        self, scene_id: str, scene: dict
    ) -> SceneAssistResponse:
        suggestion = self._ai_field(
            scene,
            field_label="atmosphere",
            instruction=(
                "Propose the scene's atmosphere as JSON with keys "
                "time_of_day (one or two words), weather (one or two "
                "words) and mood (a list of 1-3 values chosen ONLY "
                f"from {list(STORY_MOODS)})."
            ),
            schema={
                "type": "object",
                "properties": {
                    "time_of_day": {"type": "string"},
                    "weather": {"type": "string"},
                    "mood": {
                        "type": "array",
                        "items": {
                            "type": "string",
                            "enum": list(STORY_MOODS),
                        },
                        "minItems": 1,
                        "maxItems": 3,
                    },
                },
                "required": ["time_of_day", "weather", "mood"],
            },
        )
        lines, based_on = self._gather_context(scene)
        del lines
        return SceneAssistResponse(
            scene_id=scene_id,
            field="atmosphere",
            suggestion=suggestion["value"],
            based_on=based_on,
            source="ai",
            model=suggestion["model"],
        )

    def _assist_text(
        self, scene_id: str, scene: dict, field: str
    ) -> SceneAssistResponse:
        label, guidance = TEXT_FIELDS[field]
        suggestion = self._ai_field(
            scene,
            field_label=label,
            instruction=(
                f"Propose the scene's {label}. {guidance} Respond "
                "with JSON: {\"value\": \"...\"} -- a single string "
                f"under {MAX_TEXT_LENGTH} characters."
            ),
            schema={
                "type": "object",
                "properties": {
                    "value": {
                        "type": "string",
                        "maxLength": MAX_TEXT_LENGTH,
                    }
                },
                "required": ["value"],
            },
        )
        value = suggestion["value"]
        if isinstance(value, dict):
            value = _text(value.get("value"))
        lines, based_on = self._gather_context(scene)
        del lines
        return SceneAssistResponse(
            scene_id=scene_id,
            field=field,  # type: ignore[arg-type]
            suggestion=value,
            based_on=based_on,
            source="ai",
            model=suggestion["model"],
        )

    def _ai_field(
        self,
        scene: dict,
        *,
        field_label: str,
        instruction: str,
        schema: dict,
    ) -> dict:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise AiAssistUnavailableError(
                "AI assistance is not configured: set "
                "ANTHROPIC_API_KEY in the backend environment."
            )
        try:
            import anthropic
        except ImportError as exc:
            raise AiAssistUnavailableError(
                "The 'anthropic' package is not installed."
            ) from exc

        model = os.environ.get(
            "NUMERIA_AI_MODEL", "claude-sonnet-4-5-20250929"
        )
        lines, _ = self._gather_context(scene)
        tool = {
            "name": "propose_scene_field",
            "description": (
                "Propose a value for one governed Scene field. A "
                "human will review, edit, and explicitly accept it "
                "before it becomes Canon."
            ),
            "input_schema": {
                "type": "object",
                "properties": {"value": schema},
                "required": ["value"],
            },
        }
        client = anthropic.Anthropic(
            api_key=os.environ["ANTHROPIC_API_KEY"]
        )
        response = client.messages.create(
            model=model,
            max_tokens=700,
            system=(
                "You are the Story Director's assistant for Numeria, "
                "a governed educational story Canon. You draft one "
                "field at a time from real Canon context. You are "
                "not the source of truth -- the Canon is; a human "
                "reviews and accepts everything. Write kid-friendly, "
                "educationally precise content."
            ),
            tools=[tool],
            tool_choice={"type": "tool", "name": "propose_scene_field"},
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Task: {instruction}\n\nReal Canon context "
                        "for this scene:\n" + "\n".join(lines)
                    ),
                }
            ],
        )
        tool_use = next(
            (
                block
                for block in response.content
                if block.type == "tool_use"
            ),
            None,
        )
        if tool_use is None:
            raise RuntimeError(
                f"The model returned no proposal for {field_label}."
            )
        return {
            "value": tool_use.input.get("value"),
            "model": model,
        }

    # -------------------------------------------------------- apply
    def _validate(
        self, field: str, value: Any
    ) -> list[str]:
        diagnostics: list[str] = []
        if field == "draft":
            text = _text(value)
            if not text:
                diagnostics.append(
                    "draft must be a non-empty string -- to clear a "
                    "chapter, revise the story structure explicitly."
                )
            elif len(text) > MAX_DRAFT_LENGTH:
                diagnostics.append(
                    f"draft must stay under {MAX_DRAFT_LENGTH} "
                    "characters."
                )
        elif field in TEXT_FIELDS:
            text = _text(value)
            if not text:
                diagnostics.append(
                    f"{field} must be a non-empty string."
                )
            elif len(text) > MAX_TEXT_LENGTH:
                diagnostics.append(
                    f"{field} must stay under {MAX_TEXT_LENGTH} "
                    "characters."
                )
        elif field == "atmosphere":
            if not isinstance(value, dict):
                diagnostics.append(
                    "atmosphere must be an object with time_of_day, "
                    "weather and mood."
                )
            else:
                if not _text(value.get("time_of_day")):
                    diagnostics.append(
                        "atmosphere.time_of_day is required."
                    )
                if not _text(value.get("weather")):
                    diagnostics.append("atmosphere.weather is required.")
                moods = value.get("mood")
                if not (isinstance(moods, list) and moods):
                    diagnostics.append(
                        "atmosphere.mood must be a non-empty list."
                    )
                else:
                    for mood in moods:
                        if mood not in STORY_MOODS:
                            diagnostics.append(
                                f"atmosphere.mood '{mood}' is not in "
                                "the governed story-mood vocabulary "
                                f"{list(STORY_MOODS)}."
                            )
        elif field == "location":
            location_id = _pointer_id(value) or (
                value if isinstance(value, str) else None
            )
            if not location_id:
                diagnostics.append(
                    "location must be {'id': 'NUM-LOC-......'}."
                )
            elif (
                self._load_entity(
                    self._knowledge_root(), location_id
                )
                is None
            ):
                diagnostics.append(
                    f"location '{location_id}' does not exist in "
                    "Canon -- refusing to write a dangling reference."
                )
        else:
            diagnostics.append(f"Unknown field '{field}'.")
        return diagnostics

    def apply(
        self, scene_id: str, field: str, value: Any
    ) -> SceneContextApplyResponse:
        diagnostics = self._validate(field, value)
        if diagnostics:
            return SceneContextApplyResponse(
                scene_id=scene_id,
                field=field,  # type: ignore[arg-type]
                applied=False,
                diagnostics=diagnostics,
            )

        scene_path = self._scene_path(scene_id)
        data = yaml.safe_load(scene_path.read_text(encoding="utf-8"))

        if field == "draft":
            data["draft"] = _text(value)
        elif field.startswith("learning."):
            key = field.split(".", 1)[1]
            learning = data.get("learning")
            if not isinstance(learning, dict):
                learning = {}
                data["learning"] = learning
            learning[key] = _text(value)
        elif field == "atmosphere":
            data["atmosphere"] = {
                "time_of_day": _text(value.get("time_of_day")),
                "weather": _text(value.get("weather")),
                "mood": [str(m) for m in value.get("mood")],
            }
        elif field == "location":
            location_id = _pointer_id(value) or str(value)
            data["location"] = {"id": location_id}

        # v8.0.0 -- "Creative Story Studio". Every real content write
        # this endpoint makes (draft/learning/atmosphere/location) now
        # bumps a monotonic `content_revision` counter on the Scene
        # itself. A Scene with no `content_revision` yet is implicitly
        # revision 1 (its originally-authored state, same "absent
        # means the baseline" convention `version: 1.0.0` already
        # established on every Canon entity) -- the first real edit
        # through this endpoint bumps it to 2, and so on. This is
        # deliberately a bare counter, not a stored history of past
        # content bodies: recovering *what* an old revision said is
        # out of scope for this release (see docs/architecture/
        # CREATIVE_STORY_STUDIO.md's Declined section) -- what this
        # unlocks is comparability: `numeria_forge.artwork.pipeline.
        # generate_scene_take()` now stamps the Scene's current
        # `content_revision` onto every new ArtworkTake it generates
        # (`generation.source_scene_revision`), and `numeria_forge.
        # production.scene_pipeline.resolve_scene_production()` flags
        # a Scene's artwork as stale the moment this counter moves
        # past what a published take was actually generated from.
        data["content_revision"] = int(data.get("content_revision") or 1) + 1

        scene_path.write_text(
            yaml.dump(
                data,
                sort_keys=False,
                allow_unicode=True,
                width=88,
            ),
            encoding="utf-8",
        )

        # v4.39.1: invalidate the cached Canon graph so the next
        # /api/graph/entities fetch reflects this write. Without this,
        # accepted Story Director suggestions and saved drafts looked
        # like they never happened (findings recomputed from the stale
        # cached scene) until a backend restart.
        from app.services import graph_service

        graph_service.refresh()

        return SceneContextApplyResponse(
            scene_id=scene_id,
            field=field,  # type: ignore[arg-type]
            applied=True,
            diagnostics=[],
        )


scene_context_service = SceneContextService()
