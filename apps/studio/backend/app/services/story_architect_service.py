"""AI Story Architect (v4.8.0 -- "AI Story Architect: From Idea to
Complete Story Blueprint").

Two responsibilities, kept in one module because they share the same
narrative-beat vocabulary and Canon-grounding conventions, but they
never share code paths that matter for safety:

- `generate_blueprint()` drafts a complete Book Blueprint (title,
  learning goal, audience, and a full scene-by-scene outline) from a
  short natural-language Story Vision brief. It never writes to disk.
  It mirrors `ai_assist_service.generate_draft()`'s shape exactly --
  same "AI is not the source of truth" grounding discipline, same
  known-ID allow-list filtering on every reference field the model
  returns. "AI is a collaborative architect, never the author" (the
  PRD's own words) is enforced structurally here: the tool schema has
  no field for manuscript prose, only structural/planning fields.

- `publish_blueprint()` turns an author-*approved* blueprint into real
  Canon: one Book, one LearningObjective, and N Scenes -- each Scene
  correctly ordered via a real `PART_OF_BOOK` Relationship entity
  (`relationship_properties: {chapter, scene_number, opening_scene}`),
  closing a real, pre-existing gap where Scenes made through the
  standalone Scene creator (`scene_creator_service.py`) only ever
  wrote their inline `book: {id}` field and never created the
  relationship `getBookScenes()` (`storyProfile.ts`) actually reads
  order from -- meaning those Scenes are invisible to Book Outline
  entirely. Every entity in the batch is validated together, against
  each other and the real Canon, by `_validate_batch()` before a
  single byte is written; if any one entity fails, nothing is
  written -- see that function's docstring for why a bespoke merge
  (rather than reusing `canon_validation.validate_draft()` once per
  entity) is necessary here.
"""

from __future__ import annotations

from collections.abc import Callable

import json
import os
import re
from pathlib import Path
from typing import Any

import yaml

from numeria_forge.diagnostics import Diagnostic
from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.entity import CanonEntity as ForgeCanonEntity
from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.domain.canon.validation import (
    ValidationContext,
    create_default_canon_validators,
)
from numeria_forge.infrastructure.foundation_loader import FoundationLoader

from app.core.canon_writes import studio_canon_write
from app.core import repository_root
from app.services import graph_service
from app.services.canon_validation import diagnostic_to_dict
from app.services.creator_service import (
    RelationshipCreatorService,
    load_yaml_mapping,
    slugify,
)
from app.services.scene_creator_service import SceneCreatorService


DEFAULT_MODEL = "claude-sonnet-4-5-20250929"

# The real, already-integrated narrative-beat vocabulary
# (`storyProfile.ts`'s `NARRATIVE_BEATS`, authored across all 18 real
# Scenes since v0.63.0). The Story Architect grounds every scene it
# proposes in these same 8 keys rather than inventing the PRD's
# literal 7-stage arc vocabulary (Beginning/Discovery/Challenge/
# Failure/Breakthrough/Understanding/Resolution) -- Task 5's arc
# visualization is a *display* concern the frontend maps these 8 real
# beats onto, so the value actually stored on the Scene stays
# consistent with every Book Outline / Story Timeline view that
# already reads `narrative_beat` (v0.63.0, v4.3.0, v4.7.2).
NARRATIVE_BEATS = [
    "origin",
    "call",
    "first_failure",
    "mentor",
    "discovery",
    "victory",
    "lesson",
    "next_adventure",
]

BOOK_ID_PATTERN = re.compile(r"^NUM-BOOK-(\d{6})$")
LEARNING_OBJECTIVE_ID_PATTERN = re.compile(r"^NUM-LO-(\d{6})$")

SYSTEM_PROMPT = """You are the AI Story Architect for Numeria, a \
living Canon that teaches children mathematics through story. A \
human author has given you a short Story Vision -- a spark of an \
idea -- and wants your help turning it into a complete Book \
Blueprint: a title, a learning goal, an audience, and a scene-by-\
scene outline. You are a collaborative architect, never the author \
-- you never write manuscript prose, only structure and purpose.

Follow these rules without exception:

1. You are not the source of truth -- the Canon is. Only reference an \
existing Hero or Concept ID if it appears in the lists below. Never \
invent an ID.
2. A human will review, edit, reorder, merge, split, and approve \
every part of your blueprint before any of it becomes real Canon. \
You are proposing a plan, not deciding one.
3. Every scene needs two distinct identities: a Narrative Purpose \
(what happens in the story, e.g. "Meet Vector") and an Educational \
Purpose (what math idea it introduces or reinforces, e.g. "Introduce \
direction."). Never merge these into one sentence.
4. Choose each scene's `narrative_beat` from the provided enum only \
-- it must trace a coherent arc across the whole scene list (an \
origin/setup beat first, discovery and challenge beats building \
tension, a lesson/resolution beat near the end).
5. Ground the mathematical progression in the chosen Concept: early \
scenes should introduce the idea concretely, later scenes should let \
the Hero (and the reader) apply or extend it.
6. Write in a warm, curious, kid-friendly tone appropriate for the \
given audience age range.
7. Always respond by calling the provided tool. Do not respond in \
plain text.
8. Use the "rationale" field to briefly explain your structural \
choices in 1-3 sentences.
9. For each scene, you may optionally propose up to 3 secondary \
Characters (beyond the Hero, who is already a participant in every \
scene) from the provided Character list, and optionally one Location \
from the provided Location list -- only when a specific one actually \
fits the scene. Never invent a Character or Location that isn't in \
the lists below; leave it out entirely if none fits.
10. The author's Story Vision may be anything from a one-line idea \
to a complete, already-written manuscript. If it is a full or \
partial story, do not reject it or return an empty scene list -- \
derive the blueprint FROM it: segment the story's actual events \
into 3-10 scenes in order, preserve its title, characters, and plot \
in your scene summaries, and infer the learning goal and audience \
from its content. Every rule above still applies.
"""


class StoryArchitectUnavailableError(RuntimeError):
    """Mirrors `ai_assist_service.AiAssistUnavailableError` -- the
    router maps this to 503 (feature not configured) and any other
    RuntimeError to 502 (the call itself failed)."""


def _model_name() -> str:
    return os.environ.get("NUMERIA_AI_MODEL", DEFAULT_MODEL)


def _truncate(value: Any, limit: int) -> str:
    text = str(value or "").strip().replace("\n", " ")
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _entities_of_type(entity_type: str) -> list[Any]:
    return [e for e in graph_service.get_entities() if e.type == entity_type]


def _guarded_concepts_for_hero(hero_id: str) -> list[Any]:
    """Concepts linked to this Hero through the real Canon graph:
    `GUARDED_BY` (Concept -> Character) plus `REPRESENTED_BY`
    (Concept -> Character).

    v4.38.2 -- REPRESENTED_BY added after the Subtraction miswiring:
    Vector (NUM-CHR-000012) guards nothing via GUARDED_BY, so his
    blueprint session offered only the first 30 generic concepts --
    NUM-CON-000079 (Vector) never appeared in the model's context,
    and it picked NUM-CON-000012 (Subtraction, the hero's own
    number). Every hero's REPRESENTED_BY concept is now always
    offered with "strongly prefer", so the hero's actual mathematics
    can't fall out of the enum context again."""

    concept_ids = {
        r.source
        for r in graph_service.get_relationships()
        if r.type in ("GUARDED_BY", "REPRESENTED_BY")
        and r.target == hero_id
    }

    return [e for e in graph_service.get_entities() if e.id in concept_ids]


def _build_context(
    brief: str, hero_id: str | None
) -> tuple[str, list[str], dict[str, set[str]]]:
    characters = _entities_of_type("Character")
    concepts = _entities_of_type("Concept")

    sections: list[str] = []
    context_entities: list[str] = []

    if hero_id:
        hero = graph_service.get_entity(hero_id)
        guarded = _guarded_concepts_for_hero(hero_id)

        if hero is not None:
            sections.append(
                f"The author has already chosen the Hero: {hero.id} "
                f"({hero.name}) -- use this exact ID for `hero_id`."
            )
            context_entities.append(hero.id)
            # v4.39.0 -- governed Age Range flows in automatically:
            # the author never restates a hero's age, and the model
            # writes dialogue/behavior for the governed range.
            age_range = hero.data.get("age_range")
            if isinstance(age_range, str) and age_range.strip():
                sections.append(
                    f"The Hero's governed age range is "
                    f"'{age_range}'. Write dialogue complexity, "
                    "emotional maturity, and behavior appropriate "
                    "to this age. Do not restate or change it."
                )

        if guarded:
            lines = [
                f"- {c.id}: {c.name} — "
                f"{_truncate(c.data.get('summary', ''), 140)}"
                for c in guarded
            ]
            sections.append(
                "Concepts this Hero guards (strongly prefer one of "
                "these exact IDs for `primary_concept_id`):\n"
                + "\n".join(lines)
            )
            context_entities += [c.id for c in guarded]
    else:
        char_lines = [
            f"- {c.id}: {c.name} — {_truncate(c.data.get('role', ''), 100)}"
            for c in characters[:20]
        ]
        sections.append(
            "Available Heroes (use one of these exact IDs for "
            "`hero_id`):\n" + "\n".join(char_lines)
        )
        context_entities += [c.id for c in characters[:20]]

    concept_lines = [
        f"- {c.id}: {c.name} — "
        f"{_truncate(c.data.get('kid_friendly_definition', ''), 140)}"
        for c in concepts[:30]
    ]
    sections.append(
        "Available Concepts (use one of these exact IDs for "
        "`primary_concept_id`):\n" + "\n".join(concept_lines)
    )
    context_entities += [c.id for c in concepts[:30]]

    # v4.8.1 -- secondary per-scene Characters + Location, both
    # optional. Every real Character is a legitimate secondary cast
    # member (not just Heroes), so this list is deliberately broader
    # than the Hero-only list above.
    all_character_lines = [
        f"- {c.id}: {c.name} — {_truncate(c.data.get('role', ''), 100)}"
        for c in characters[:30]
    ]
    sections.append(
        "Available Characters for a scene's optional secondary cast "
        "(use exact IDs for each scene's `character_ids`):\n"
        + "\n".join(all_character_lines)
    )
    context_entities += [c.id for c in characters[:30]]

    locations = _entities_of_type("Location")
    location_lines = [
        f"- {loc.id}: {loc.name} — "
        f"{_truncate(loc.data.get('description', ''), 140)}"
        for loc in locations[:20]
    ]

    if location_lines:
        sections.append(
            "Available Locations (use one of these exact IDs for a "
            "scene's optional `location_id`):\n" + "\n".join(location_lines)
        )
        context_entities += [loc.id for loc in locations[:20]]

    known_ids = {
        "hero_id": {c.id for c in characters},
        "primary_concept_id": {c.id for c in concepts},
        "character_id": {c.id for c in characters},
        "location_id": {loc.id for loc in locations},
    }

    return "\n\n".join(sections), context_entities, known_ids


def _tool_schema() -> dict[str, Any]:
    return {
        "name": "draft_story_blueprint",
        "description": (
            "Draft a complete Book Blueprint: title, learning goal, "
            "audience, and a scene-by-scene outline."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "minLength": 2, "maxLength": 150},
                "summary": {
                    "type": "string",
                    "minLength": 10,
                    "maxLength": 2000,
                },
                "learning_goal": {
                    "type": "string",
                    "minLength": 10,
                    "maxLength": 400,
                },
                "target_age_min": {"type": "integer", "minimum": 3, "maximum": 18},
                "target_age_max": {"type": "integer", "minimum": 3, "maximum": 18},
                "hero_id": {"type": "string"},
                "primary_concept_id": {"type": "string"},
                "scenes": {
                    "type": "array",
                    "minItems": 3,
                    "maxItems": 10,
                    "items": {
                        "type": "object",
                        "properties": {
                            "title": {
                                "type": "string",
                                "minLength": 2,
                                "maxLength": 150,
                            },
                            "narrative_purpose": {
                                "type": "string",
                                "minLength": 2,
                                "maxLength": 200,
                            },
                            "educational_purpose": {
                                "type": "string",
                                "minLength": 2,
                                "maxLength": 200,
                            },
                            "narrative_beat": {
                                "type": "string",
                                "enum": NARRATIVE_BEATS,
                            },
                            "emotion": {"type": "string", "maxLength": 60},
                            "summary": {
                                "type": "string",
                                "minLength": 10,
                                "maxLength": 800,
                            },
                            "character_ids": {
                                "type": "array",
                                "items": {"type": "string"},
                                "maxItems": 3,
                            },
                            "location_id": {"type": "string"},
                        },
                        "required": [
                            "title",
                            "narrative_purpose",
                            "educational_purpose",
                            "narrative_beat",
                            "summary",
                        ],
                    },
                },
                "rationale": {"type": "string", "maxLength": 600},
            },
            "required": [
                "title",
                "summary",
                "learning_goal",
                "target_age_min",
                "target_age_max",
                "hero_id",
                "primary_concept_id",
                "scenes",
                "rationale",
            ],
        },
    }


# v4.13.0 -- "Blueprint Alignment". A distinct system prompt/tool
# schema from Blueprint generation above: this call never invents new
# Canon references (no Hero/Concept/Character/Location IDs involved
# at all) -- it only judges whether *existing* scenes still serve a
# story vision that may have changed, and proposes revisions an
# author reviews one at a time. Kept in this module (not
# `ai_assist_service.py`) because it shares the same narrative/
# educational-purpose vocabulary and needs the full
# `StoryArchitectSceneDraft`-shaped scene fields that module's fixed,
# generic `draft_scene` tool schema doesn't carry.
ALIGNMENT_SYSTEM_PROMPT = """You are the AI Story Architect for Numeria, reviewing an existing scene-by-scene Book Blueprint after the author changed the story's vision (its Summary, Learning Goal, audience, Hero, or Concept). Your job is to judge how well each EXISTING scene still serves the CURRENT vision -- never to silently rewrite anything.

Follow these rules without exception:

1. Classify every scene given to you, using its index, into exactly one status:
   - "aligned": the scene still serves the current vision well as-is.
   - "needs_refinement": the scene's purpose or summary should change to better serve the current vision.
   - "strongly_supported": the scene turns out to support the current vision unusually well -- call this out explicitly.
2. When status is "needs_refinement" or "strongly_supported" and you have a concrete improvement to propose, fill in `revised_narrative_purpose`, `revised_educational_purpose`, and/or `revised_summary` with your proposed replacement text. Leave any field you are not proposing to change as an empty string. Never fill these in for an "aligned" scene.
3. A human will review every proposal individually before anything is applied -- you are recommending, not deciding.
4. Follow the alignment mode instruction given to you exactly:
   - "preserve" mode: keep the author's existing plot, characters, and events. Only propose refinements for clarity, pacing, educational grounding, or age-appropriate language -- never change what happens in the story.
   - "adapt" mode: propose revisions so each scene's purpose and summary become consistent with the updated vision below, even if that means changing plot specifics -- but keep the same overall scene structure.
   - A custom instruction, when given, overrides the mode's default philosophy -- follow it precisely.
5. Write in a warm, curious, kid-friendly tone appropriate for the given audience age range.
6. Always respond by calling the provided tool. Do not respond in plain text.
7. Use `overall_note` for a 1-2 sentence summary of what changed about the vision and how that shaped your review.
"""


def _alignment_tool_schema() -> dict[str, Any]:
    return {
        "name": "align_scene_blueprint",
        "description": (
            "Classify each existing scene against a (possibly "
            "changed) story vision and optionally propose a revision."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "scenes": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "index": {"type": "integer", "minimum": 0},
                            "status": {
                                "type": "string",
                                "enum": [
                                    "aligned",
                                    "needs_refinement",
                                    "strongly_supported",
                                ],
                            },
                            "reasoning": {
                                "type": "string",
                                "maxLength": 300,
                            },
                            "revised_narrative_purpose": {
                                "type": "string",
                                "maxLength": 200,
                            },
                            "revised_educational_purpose": {
                                "type": "string",
                                "maxLength": 200,
                            },
                            "revised_summary": {
                                "type": "string",
                                "maxLength": 800,
                            },
                        },
                        "required": ["index", "status", "reasoning"],
                    },
                },
                "overall_note": {"type": "string", "maxLength": 400},
            },
            "required": ["scenes", "overall_note"],
        },
    }


def _describe_vision(vision: Any, *, label: str) -> str:
    lines = [
        f"{label} vision:",
        f"- Title: {vision.title or '(none)'}",
        f"- Summary: {vision.summary or '(none)'}",
        f"- Learning goal: {vision.learning_goal or '(none)'}",
        f"- Audience: ages {vision.target_age_min}-{vision.target_age_max}",
        f"- Hero: {vision.hero_name or '(none)'}",
        f"- Concept: {vision.concept_name or '(none)'}",
    ]
    return "\n".join(lines)


def _build_alignment_user_message(request: Any) -> str:
    mode_instructions = {
        "preserve": (
            'Alignment mode: "preserve" -- keep the plot, characters, '
            "and events; only refine clarity, pacing, educational "
            "grounding, and age-appropriate language."
        ),
        "adapt": (
            'Alignment mode: "adapt" -- revise each scene so its '
            "purpose and summary become consistent with the current "
            "vision below, changing plot specifics where needed."
        ),
    }

    parts = [
        _describe_vision(request.previous_vision, label="Previous"),
        _describe_vision(request.current_vision, label="Current"),
        mode_instructions.get(request.alignment_mode, ""),
    ]

    custom = (request.custom_instruction or "").strip()

    if custom:
        parts.append(
            f'The author gave this specific direction, which overrides '
            f'the mode above: "{custom}"'
        )

    scene_lines = []

    for scene in request.scenes:
        scene_lines.append(
            f"Scene {scene.index}: \"{scene.title}\"\n"
            f"  Narrative purpose: {scene.narrative_purpose}\n"
            f"  Educational purpose: {scene.educational_purpose}\n"
            f"  Narrative beat: {scene.narrative_beat}\n"
            f"  Emotion: {scene.emotion or '(none)'}\n"
            f"  Summary: {scene.summary}"
        )

    parts.append("Existing scenes to review:\n\n" + "\n\n".join(scene_lines))

    return "\n\n".join(parts)


class StoryArchitectService:
    def __init__(self) -> None:
        self._relationship_helper = RelationshipCreatorService()
        self._scene_helper = SceneCreatorService()

    # ------------------------------------------------------------------
    # Drafting
    # ------------------------------------------------------------------

    @staticmethod
    def is_configured() -> bool:
        return bool(os.environ.get("ANTHROPIC_API_KEY"))

    def generate_blueprint(
        self, *, brief: str, hero_id: str | None
    ) -> "StoryBlueprintDraftResponse":  # noqa: F821
        from app.models.story_architect import (
            StoryArchitectSceneDraft,
            StoryBlueprintDraftResponse,
        )

        if not self.is_configured():
            raise StoryArchitectUnavailableError(
                "AI drafting is not configured: set ANTHROPIC_API_KEY "
                "in the backend environment."
            )

        try:
            import anthropic
        except ImportError as exc:
            raise StoryArchitectUnavailableError(
                "The 'anthropic' package is not installed. Run `pip "
                "install -r requirements.txt` in the backend's "
                "virtual environment to enable AI-assisted drafting."
            ) from exc

        context_text, context_entities, known_ids = _build_context(
            brief, hero_id
        )
        tool = _tool_schema()

        user_message = f"Story Vision from the author: {brief}\n\n" + (
            "Relevant existing Canon entities for grounding:\n"
            + context_text
        )

        client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

        def _call_model(content: str) -> dict[str, Any]:
            try:
                # v4.18.3 -- 2200 max_tokens proved too small when the
                # author's Story Vision is long (e.g. a pasted full
                # manuscript): the model's blueprint got truncated
                # mid-tool-call, and a truncated tool_use input
                # typically comes back with the `scenes` array missing
                # entirely -- which read as "the model proposed 0
                # scenes" every single time for that vision. 6000
                # gives the full schema comfortable room.
                response = client.messages.create(
                    model=_model_name(),
                    max_tokens=6000,
                    system=SYSTEM_PROMPT,
                    tools=[tool],
                    tool_choice={"type": "tool", "name": tool["name"]},
                    messages=[{"role": "user", "content": content}],
                )
            except Exception as exc:
                raise RuntimeError(f"The AI request failed: {exc}") from exc

            # v4.18.3 -- a response cut off by the max_tokens limit
            # has a truncated (often scenes-less) tool input; without
            # this check that surfaced as the misleading "proposed too
            # few scenes (0)" error. Name the real cause instead.
            if getattr(response, "stop_reason", None) == "max_tokens":
                raise RuntimeError(
                    "The blueprint response was cut off before it "
                    "finished (output limit reached). Try a shorter "
                    "Story Vision, or Regenerate."
                )

            tool_use = next(
                (b for b in response.content if b.type == "tool_use"), None
            )

            if tool_use is None:
                raise RuntimeError(
                    "The model did not return a structured blueprint. "
                    "Try Regenerate."
                )

            return dict(tool_use.input)

        draft = _call_model(user_message)

        # v4.19.0 -- single automatic repair retry. If the model
        # ignored the schema's own scene minimum (Anthropic tool-use
        # doesn't strictly enforce `minItems` -- see v4.18.1), retry
        # once with an explicit corrective instruction before giving
        # up, so the author isn't left to manually resolve a pure
        # AI-formatting failure. Exactly one retry: unbounded loops
        # against a paid model on a malformed-output path would be
        # worse than an honest error.
        raw_scene_count = len(draft.get("scenes", []) or [])
        if raw_scene_count < 3:
            repair_message = user_message + (
                "\n\nIMPORTANT: A previous attempt returned "
                f"{raw_scene_count} scenes, which is invalid. You MUST "
                "return between 3 and 10 scene objects in the `scenes` "
                "array, each with title, narrative_purpose, "
                "educational_purpose, narrative_beat, and summary. If "
                "the Story Vision above is a complete story, segment "
                "its actual events, in order, into those scenes."
            )
            draft = _call_model(repair_message)

        rationale = str(draft.pop("rationale", "")).strip()

        proposed_hero_id = hero_id or str(draft.get("hero_id", ""))
        proposed_concept_id = str(draft.get("primary_concept_id", ""))

        if proposed_hero_id not in known_ids["hero_id"]:
            raise RuntimeError(
                "The AI proposed a Hero that isn't real Canon. Try "
                "rephrasing your Story Vision, or choose a Hero "
                "first."
            )

        if proposed_concept_id not in known_ids["primary_concept_id"]:
            raise RuntimeError(
                "The AI proposed a Concept that isn't real Canon. "
                "Try rephrasing your Story Vision to name a "
                "mathematical idea more directly."
            )

        hero = graph_service.get_entity(proposed_hero_id)
        concept = graph_service.get_entity(proposed_concept_id)

        known_character_ids = known_ids.get("character_id", set())
        known_location_ids = known_ids.get("location_id", set())

        scenes = []

        for s in draft.get("scenes", []):
            character_ids = [
                cid
                for cid in s.get("character_ids", []) or []
                if str(cid) in known_character_ids
                and str(cid) != proposed_hero_id
            ]

            raw_location_id = str(s.get("location_id", "") or "").strip()
            location_id = (
                raw_location_id if raw_location_id in known_location_ids else None
            )
            location = (
                graph_service.get_entity(location_id) if location_id else None
            )

            scenes.append(
                StoryArchitectSceneDraft(
                    title=str(s.get("title", "")).strip(),
                    narrative_purpose=str(s.get("narrative_purpose", "")).strip(),
                    educational_purpose=str(
                        s.get("educational_purpose", "")
                    ).strip(),
                    narrative_beat=str(s.get("narrative_beat", "origin")).strip(),
                    emotion=(str(s.get("emotion")).strip() if s.get("emotion") else None),
                    summary=str(s.get("summary", "")).strip(),
                    characters=[str(cid) for cid in character_ids],
                    location_id=location_id,
                    location_name=location.name if location is not None else None,
                )
            )

        # v4.18.1 -- "Empty Blueprint Guard". The tool schema above
        # declares `"scenes": {"minItems": 3, ...}`, but Anthropic's
        # tool-use JSON Schema validation does not strictly enforce
        # array-length keywords like `minItems` -- only `type` and
        # `required` are reliably enforced. That gap let a blueprint
        # with zero (or too few) scenes come back as if it were a
        # normal success: the Storyboard/Story Review Studio would
        # then render with no scenes and no clear way forward. Fail
        # loudly here instead, exactly like the existing Hero/Concept
        # validation just above, so the author sees an honest
        # generation error and can regenerate -- never a broken, empty
        # screen.
        if len(scenes) < 3:
            # Note: no "Story Blueprint generation failed:" prefix here --
            # the router's generic exception handler already adds that
            # prefix once when it converts this into an HTTPException
            # (see routers/story_architect.py). Including it here too
            # (an earlier v4.18.1 draft did) doubled the prefix in the
            # message the author actually sees.
            raise RuntimeError(
                f"The model proposed too few scenes ({len(scenes)}, need "
                "at least 3), even after an automatic retry. Try "
                "Regenerate, or rephrase your Story Vision."
            )

        age_min = int(draft.get("target_age_min", 6))
        age_max = int(draft.get("target_age_max", max(age_min, 9)))

        return StoryBlueprintDraftResponse(
            title=str(draft.get("title", "")).strip(),
            summary=str(draft.get("summary", "")).strip(),
            learning_goal=str(draft.get("learning_goal", "")).strip(),
            target_age_min=age_min,
            target_age_max=max(age_min, age_max),
            hero_id=proposed_hero_id,
            hero_name=hero.name if hero is not None else proposed_hero_id,
            primary_concept_id=proposed_concept_id,
            primary_concept_name=(
                concept.name if concept is not None else proposed_concept_id
            ),
            scenes=scenes,
            rationale=rationale or "No rationale was provided.",
            context_entities=context_entities,
        )

    # ------------------------------------------------------------------
    # Alignment -- v4.13.0 "Blueprint Alignment". Classifies existing
    # scenes against a changed vision; proposes revisions; never
    # writes anything itself.
    # ------------------------------------------------------------------

    def align_blueprint(
        self, request: "StoryAlignmentRequest"  # noqa: F821
    ) -> "StoryAlignmentResponse":  # noqa: F821
        from app.models.story_architect import (
            StoryAlignmentResponse,
            StoryAlignmentSceneResult,
        )

        if not self.is_configured():
            raise StoryArchitectUnavailableError(
                "AI drafting is not configured: set ANTHROPIC_API_KEY "
                "in the backend environment."
            )

        try:
            import anthropic
        except ImportError as exc:
            raise StoryArchitectUnavailableError(
                "The 'anthropic' package is not installed. Run `pip "
                "install -r requirements.txt` in the backend's "
                "virtual environment to enable AI-assisted drafting."
            ) from exc

        tool = _alignment_tool_schema()
        user_message = _build_alignment_user_message(request)

        client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

        try:
            response = client.messages.create(
                model=_model_name(),
                max_tokens=2200,
                system=ALIGNMENT_SYSTEM_PROMPT,
                tools=[tool],
                tool_choice={"type": "tool", "name": tool["name"]},
                messages=[{"role": "user", "content": user_message}],
            )
        except Exception as exc:
            raise RuntimeError(
                f"Blueprint Alignment review failed: {exc}"
            ) from exc

        tool_use = next(
            (b for b in response.content if b.type == "tool_use"), None
        )

        if tool_use is None:
            raise RuntimeError(
                "Blueprint Alignment review failed: the model did not "
                "return a structured review."
            )

        draft = dict(tool_use.input)
        valid_indices = {s.index for s in request.scenes}
        results: list[StoryAlignmentSceneResult] = []

        for item in draft.get("scenes", []):
            index = int(item.get("index", -1))

            # A scene index the model invented isn't real Canon (or
            # even real Blueprint) data -- drop it, don't trust it.
            if index not in valid_indices:
                continue

            status = str(item.get("status", "")).strip()

            if status not in ("aligned", "needs_refinement", "strongly_supported"):
                status = "needs_refinement"

            results.append(
                StoryAlignmentSceneResult(
                    index=index,
                    status=status,
                    reasoning=str(item.get("reasoning", "")).strip(),
                    revised_narrative_purpose=str(
                        item.get("revised_narrative_purpose", "") or ""
                    ).strip(),
                    revised_educational_purpose=str(
                        item.get("revised_educational_purpose", "") or ""
                    ).strip(),
                    revised_summary=str(
                        item.get("revised_summary", "") or ""
                    ).strip(),
                )
            )

        return StoryAlignmentResponse(
            scenes=results,
            overall_note=str(draft.get("overall_note", "")).strip(),
        )

    # ------------------------------------------------------------------
    # Publishing -- atomic batch: Book + LearningObjective + Scenes +
    # PART_OF_BOOK Relationships.
    # ------------------------------------------------------------------

    def _next_book_id(self) -> str:
        highest = 0

        for path in (repository_root() / "knowledge" / "books").rglob(
            "entity.yaml"
        ):
            data = load_yaml_mapping(path)
            match = BOOK_ID_PATTERN.fullmatch(str(data.get("id", "")))

            if match:
                highest = max(highest, int(match.group(1)))

        return f"NUM-BOOK-{highest + 1:06d}"

    def _next_learning_objective_id(self) -> str:
        highest = 0
        root = repository_root() / "knowledge" / "learning-objectives"

        if root.exists():
            for path in root.rglob("entity.yaml"):
                data = load_yaml_mapping(path)
                match = LEARNING_OBJECTIVE_ID_PATTERN.fullmatch(
                    str(data.get("id", ""))
                )

                if match:
                    highest = max(highest, int(match.group(1)))

        return f"NUM-LO-{highest + 1:06d}"

    def _plan_batch(
        self,
        request: "StoryBlueprintPublishRequest",  # noqa: F821
        allocate: "Callable[[str], str] | None" = None,
    ) -> list[tuple[str, str, dict[str, Any], Path]]:
        """Builds every entity this publish will create, as
        (entity_id, entity_type, data, proposed_path) tuples -- fully
        in-memory, nothing written yet. Order matters for the write
        phase (Book and LearningObjective before Scenes, Scenes
        before Relationships) but not for validation, which checks
        the whole batch at once.

        Validation previews IDs from the folders. Publishing passes
        ``allocate`` (the shared allocator, canon-write-integrity), so
        the real IDs come from the reservation ledger instead.
        """

        root = Path("knowledge")
        batch: list[tuple[str, str, dict[str, Any], Path]] = []

        book_id = allocate("Book") if allocate else self._next_book_id()
        book_slug = slugify(request.title)
        book_path = root / "books" / f"{book_id}-{book_slug}" / "entity.yaml"

        book_data = {
            "id": book_id,
            "title": request.title,
            "status": "CANON",
            "world": "Numeria",
            "summary": request.summary,
            "primary_characters": [request.hero_id],
            "educational_concepts": [],
            "target_age": {
                "min": request.target_age_min,
                "max": request.target_age_max,
            },
            "version": "1.0.0",
            "type": "Book",
        }

        concept = graph_service.get_entity(request.primary_concept_id)

        if concept is not None:
            book_data["educational_concepts"] = [concept.name.lower()]

        batch.append((book_id, "Book", book_data, book_path))

        lo_id = (
            allocate("LearningObjective") if allocate else self._next_learning_objective_id()
        )
        lo_slug = slugify(request.learning_goal[:60])
        lo_path = (
            root / "learning-objectives" / f"{lo_id}-{lo_slug}" / "entity.yaml"
        )

        hero = graph_service.get_entity(request.hero_id)

        lo_data = {
            "id": lo_id,
            "name": request.learning_goal[:100],
            "type": "LearningObjective",
            "status": "CANON",
            "version": "1.0.0",
            "summary": request.learning_goal,
            "objective": request.learning_goal,
            "grade_band": request.grade_band,
            "teaches": {
                "concept": {
                    "id": request.primary_concept_id,
                    "name": concept.name if concept is not None else "",
                }
            },
            "guardian": {
                "id": request.hero_id,
                "name": hero.name if hero is not None else "",
            },
            "introduced_in": {"work_id": book_id},
        }

        batch.append((lo_id, "LearningObjective", lo_data, lo_path))

        scene_id_number = int(
            re.fullmatch(r"NUM-SCN-(\d{6})", self._scene_helper.next_scene_id())
            .group(1)
        )
        relationship_id_number = int(
            re.fullmatch(
                r"NUM-REL-(\d{6})",
                self._relationship_helper.next_relationship_id(),
            ).group(1)
        )

        scene_ids: list[str] = []

        for index, scene in enumerate(request.scenes):
            scene_id = allocate("Scene") if allocate else f"NUM-SCN-{scene_id_number:06d}"
            scene_id_number += 1
            scene_ids.append(scene_id)

            scene_slug = slugify(scene.title)
            scene_path = (
                root / "scenes" / f"{scene_id}-{scene_slug}" / "entity.yaml"
            )

            participants = list(
                dict.fromkeys([request.hero_id, *scene.participants])
            )
            concepts = list(
                dict.fromkeys(
                    [request.primary_concept_id, *scene.concepts]
                )
            )

            scene_data = {
                "id": scene_id,
                "name": scene.title,
                "type": "Scene",
                "status": "CANON",
                "version": "1.0.0",
                "summary": scene.summary,
                "book": {"id": book_id, "type": "Book"},
                "participants": participants,
                "concepts": concepts,
                "narrative_beat": scene.narrative_beat,
            }

            if scene.emotion:
                scene_data["emotional_beat"] = scene.emotion

            # v4.8.1 -- matches the real Scene schema's own
            # `location: {id: ...}` shape (see e.g.
            # knowledge/scenes/NUM-SCN-000001-.../entity.yaml) -- no
            # `type` key, since no existing real Scene carries one for
            # this field.
            if scene.location_id:
                scene_data["location"] = {"id": scene.location_id}

            # v4.11.0 -- "Architect as Primary Workspace". The Write
            # stage's manuscript text, published verbatim onto the
            # real Scene entity as an extra optional field (Scene's
            # own Canon schema has no fixed allowlist -- `summary`/
            # `characters`/`location` were all added the same way in
            # earlier releases). Omitted entirely when empty rather
            # than writing an empty string, matching every other
            # optional field's convention above. This does NOT feed
            # the Book compiler's rendered prose -- that still comes
            # from a separately-authored `Narration` entity (see
            # `numeria_forge.books.composer`), which stays out of
            # scope for this release; see docs/architecture/
            # STORY_ARCHITECT.md's v4.11.0 "Declined" section.
            if scene.draft:
                scene_data["draft"] = scene.draft

            batch.append((scene_id, "Scene", scene_data, scene_path))

            rel_id = (
                allocate("Relationship") if allocate else f"NUM-REL-{relationship_id_number:06d}"
            )
            relationship_id_number += 1

            rel_slug = slugify(f"{scene_id}-part-of-book-{book_id}")
            rel_path = (
                root / "relationships" / f"{rel_id}-{rel_slug}" / "entity.yaml"
            )

            rel_data = {
                "id": rel_id,
                "type": "PART_OF_BOOK",
                "status": "CANON",
                "version": "1.0.0",
                "source": {"id": scene_id, "type": "Scene"},
                "target": {"id": book_id, "type": "Book"},
                "description": (
                    f"The scene \"{scene.title}\" is part of "
                    f"\"{request.title}\"."
                ),
                "relationship_properties": {
                    "chapter": index + 1,
                    "scene_number": index + 1,
                    "opening_scene": index == 0,
                },
            }

            batch.append((rel_id, "Relationship", rel_data, rel_path))

        return batch

    def _validate_batch(
        self, batch: list[tuple[str, str, dict[str, Any], Path]]
    ) -> list[dict[str, Any]]:
        """Runs the real Canon Validation Engine's default validator
        set against the whole batch at once -- not one entity at a
        time like `canon_validation.validate_draft()` -- because
        these entities reference *each other* (every Scene references
        the not-yet-written Book; every Relationship references a
        not-yet-written Scene and the not-yet-written Book).
        Validating one at a time the way the single-entity creator
        flows do would make every one of those references look
        broken. Instead every phantom entity in the batch is merged
        into one Canon snapshot together, so they can resolve each
        other, and only the pre-existing, real Canon backs everything
        else. Returns diagnostics whose location matches any of the
        batch's proposed paths."""

        root = repository_root()
        manifest = FoundationLoader().load(root)
        canon = CanonLoader().load(manifest.knowledge_root)

        merged_entities = dict(canon.entities)
        proposed_paths: set[Path] = set()

        for entity_id, entity_type, data, proposed_path in batch:
            source_path = root / proposed_path
            proposed_paths.add(source_path)
            merged_entities[entity_id] = ForgeCanonEntity(
                id=entity_id,
                # v4.21.1 -- must mirror the real CanonLoader, which sets
                # an entity's type from its OWN data["type"] field. For a
                # relationship entity that's the ontology relationship id
                # (e.g. "PART_OF_BOOK"), NOT the batch tuple's entity
                # *kind* label ("Relationship"). Using the kind label here
                # made every phantom relationship fail ontology validation
                # with "unknown relationship type 'Relationship'" -- once
                # per scene -- blocking Approve Blueprint & Create Story,
                # even though the YAML this batch actually writes to disk
                # was always correct.
                type=str(data.get("type") or entity_type),
                source_path=source_path,
                data=data,
            )

        merged_canon = Canon(
            root=canon.root,
            entities=merged_entities,
            load_errors=canon.load_errors,
        )

        context = ValidationContext(canon=merged_canon)

        all_diagnostics: list[Diagnostic] = [
            diagnostic
            for validator in create_default_canon_validators()
            for diagnostic in validator.validate(context).diagnostics
        ]

        batch_diagnostics = [
            d for d in all_diagnostics if d.location in proposed_paths
        ]

        return [diagnostic_to_dict(d, root) for d in batch_diagnostics]

    def validate(
        self, request: "StoryBlueprintPublishRequest"  # noqa: F821
    ) -> "StoryBlueprintValidationResult":  # noqa: F821
        from app.models.story_architect import StoryBlueprintValidationResult

        errors: list[str] = []
        known_ids = {e.id for e in graph_service.get_entities()}

        if request.hero_id not in known_ids:
            errors.append(f"Hero '{request.hero_id}' does not exist.")

        if request.primary_concept_id not in known_ids:
            errors.append(
                f"Concept '{request.primary_concept_id}' does not exist."
            )

        for scene in request.scenes:
            for participant in scene.participants:
                if participant not in known_ids:
                    errors.append(
                        f"Unknown participant ID in scene "
                        f"'{scene.title}': {participant}."
                    )

            for concept_id in scene.concepts:
                if concept_id not in known_ids:
                    errors.append(
                        f"Unknown concept ID in scene "
                        f"'{scene.title}': {concept_id}."
                    )

            if scene.location_id and scene.location_id not in known_ids:
                errors.append(
                    f"Unknown location ID in scene "
                    f"'{scene.title}': {scene.location_id}."
                )

        diagnostics: list[dict[str, Any]] = []

        if not errors:
            batch = self._plan_batch(request)
            diagnostics = self._validate_batch(batch)

        has_error_diagnostic = any(
            d["severity"] == "error" for d in diagnostics
        )

        return StoryBlueprintValidationResult(
            valid=not errors and not has_error_diagnostic,
            errors=errors,
            diagnostics=diagnostics,
        )

    def publish(
        self, request: "StoryBlueprintPublishRequest"  # noqa: F821
    ) -> "StoryBlueprintPublishResult":  # noqa: F821
        from app.models.story_architect import StoryBlueprintPublishResult

        validation = self.validate(request)

        if not validation.valid:
            raise ValueError(
                " ".join(validation.errors)
                or "The blueprint failed real-time Canon validation."
            )

        with studio_canon_write() as canon_write:
            batch = self._plan_batch(request, allocate=canon_write.allocate_for_type)
            for entity_id, entity_type, data, relative_path in batch:
                canon_write.create_file(
                    repository_root() / relative_path,
                    yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=88),
                )

        graph_service.refresh()

        book_id, _, _, book_path = batch[0]
        lo_id, _, _, lo_path = batch[1]
        scene_ids = [eid for eid, etype, _, _ in batch if etype == "Scene"]
        relationship_ids = [
            eid for eid, etype, _, _ in batch if etype == "Relationship"
        ]

        return StoryBlueprintPublishResult(
            book_id=book_id,
            book_path=str(book_path),
            learning_objective_id=lo_id,
            learning_objective_path=str(lo_path),
            scene_ids=scene_ids,
            relationship_ids=relationship_ids,
            message=(
                f"Story Blueprint approved -- {len(scene_ids)} scenes "
                "published to the Numeria canon, fully ordered."
            ),
        )


story_architect_service = StoryArchitectService()
