"""AI-assisted Canon drafting (v0.31.0 -- "Studio Integration", Phase
3: AI-Assisted Authoring).

Implements the "Creative Assistant" role from
`docs/architecture/AI_ARCHITECTURE.md` -- brainstorm ideas, draft
entities, suggest relationships -- for the four entity types Phase 2
("Canon Authoring") already built real creator flows for (Character,
Concept, Scene, Relationship). Deliberately narrow: this module only
*drafts* field values from a natural-language brief plus real Canon
context. It never writes to disk and never calls `validate_draft`/
`publish` itself -- the draft it returns is handed back to the
frontend, which drops it straight into the same creator dialog a
person would fill out by hand, so it still goes through Phase 2's
real-time Canon validation and an explicit human Validate/Publish
before anything reaches `knowledge/`. That's "AI assists. Humans
create. The Canon decides." (AI_ARCHITECTURE.md's own words) applied
literally: nothing here bypasses a single check Phase 2 already put
in place.

Two more principles from that doc shape the design directly:

- "AI is not the source of truth. The Knowledge Graph is." -- every
  reference-type field this module can draft (Concept.related_concepts,
  Scene.book/participants/concepts) is checked against the real Canon
  IDs assembled as context before being returned; anything the model
  invents that isn't a real ID is dropped, not trusted.
- "AI may recommend. Humans approve." -- any field the person has
  already filled in (passed as `partial`) is treated as locked and
  always wins over whatever the model drafts for that same field,
  regardless of what the model returns.
"""

from __future__ import annotations

import json
import os
from typing import Any

from app.services import graph_service


DEFAULT_MODEL = "claude-sonnet-4-5-20250929"

# Mirrors RelationshipCreatorDialog.tsx's fixed dropdown -- keeping
# the model's choice constrained to a real JSON schema `enum` means
# it can never hallucinate a relationship type that doesn't exist in
# Studio's own UI, on top of whatever `RelationshipValidator`/
# `CanonRulesValidator` would separately say about it at validate time.
RELATIONSHIP_TYPES = [
    "TEACHES",
    "EXPLAINS",
    "APPEARS_IN",
    "FRIEND_OF",
    "MENTORS",
    "USES",
    "OWNS",
    "DISCOVERS",
    "LIVES_IN",
    "PART_OF",
    "RELATED_TO",
]

SYSTEM_PROMPT = """You are the Creative Assistant for Numeria, a \
living Canon of Characters, Concepts, Scenes, and Relationships that \
teaches children mathematics through story. A human author is \
drafting a new Canon entity and wants your help.

Follow these rules without exception:

1. You are not the source of truth -- the Canon is. Only reference an \
existing entity ID if it appears in the "Relevant existing Canon \
entities" list below. Never invent an ID that isn't listed there.
2. A human will review and edit everything you draft, and it will be \
re-checked by the real Canon Validation Engine, before any of it is \
published. You are drafting, not deciding.
3. Write in a warm, curious, kid-friendly tone appropriate for a \
children's educational universe -- except any field explicitly asking \
for a formal/mathematical definition, which must stay precise and \
correct.
4. Keep every field within its stated length limit.
5. If a field marked "(already provided, keep unchanged)" appears \
below, still fill it in on the tool call exactly as given -- it will \
be kept regardless, but the tool call requires every required field.
6. Always respond by calling the provided tool. Do not respond in \
plain text.
7. Use the "rationale" field to briefly explain your choices in 1-3 \
sentences, including which existing Canon entities (if any) grounded \
your draft.
"""


class AiAssistUnavailableError(RuntimeError):
    """Raised when AI drafting can't run at all -- no API key, or the
    `anthropic` package isn't installed. Distinct from a failed *call*
    (network/API error), which is a plain RuntimeError -- the router
    maps this one to 503 (nothing is misconfigured about the request,
    the feature just isn't turned on) and the other to 502."""


def _model_name() -> str:
    return os.environ.get("NUMERIA_AI_MODEL", DEFAULT_MODEL)


def _truncate(value: Any, limit: int) -> str:
    text = str(value or "").strip().replace("\n", " ")
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _is_present(value: Any) -> bool:
    if value is None:
        return False

    if isinstance(value, str):
        return bool(value.strip())

    if isinstance(value, (list, tuple, dict)):
        return len(value) > 0

    return True


def _entities_of_type(entity_type: str) -> list[Any]:
    return [
        entity
        for entity in graph_service.get_entities()
        if entity.type == entity_type
    ]


def _format_entities(
    entities: list[Any],
    *,
    detail_field: str,
    limit: int,
) -> list[str]:
    lines: list[str] = []

    for entity in entities[:limit]:
        detail = _truncate(entity.data.get(detail_field, ""), 140)
        suffix = f" — {detail}" if detail else ""
        lines.append(f"- {entity.id}: {entity.name}{suffix}")

    return lines


def _build_context(
    entity_type: str,
    partial: dict[str, Any],
) -> tuple[str, list[str], dict[str, set[str]]]:
    """Returns (prompt text describing real Canon entities relevant to
    this draft, the ids of entities actually shown, and -- per
    reference field -- the set of real ids the model is allowed to
    use there). The third element is what `generate_draft` uses to
    strip any hallucinated reference the model returns anyway."""

    sections: list[str] = []
    context_entities: list[str] = []
    known_ids: dict[str, set[str]] = {}

    if entity_type == "Character":
        characters = _entities_of_type("Character")
        concepts = _entities_of_type("Concept")

        char_lines = _format_entities(
            characters, detail_field="role", limit=15
        )
        concept_lines = _format_entities(
            concepts, detail_field="kid_friendly_definition", limit=10
        )

        if char_lines:
            sections.append(
                "Existing Characters (for tone/name/role context, "
                "avoid duplicating these):\n" + "\n".join(char_lines)
            )

        if concept_lines:
            sections.append(
                "Existing Concepts (for thematic grounding):\n"
                + "\n".join(concept_lines)
            )

        context_entities = [e.id for e in characters[:15]] + [
            e.id for e in concepts[:10]
        ]

    elif entity_type == "Concept":
        concepts = _entities_of_type("Concept")
        concept_lines = _format_entities(
            concepts, detail_field="summary", limit=25
        )

        if concept_lines:
            sections.append(
                "Existing Concepts (use these exact IDs for "
                "related_concepts, never invent an ID):\n"
                + "\n".join(concept_lines)
            )

        context_entities = [e.id for e in concepts[:25]]
        known_ids["related_concepts"] = {e.id for e in concepts}

    elif entity_type == "Scene":
        books = _entities_of_type("Book")
        characters = _entities_of_type("Character")
        concepts = _entities_of_type("Concept")

        book_lines = _format_entities(books, detail_field="summary", limit=10)
        char_lines = _format_entities(characters, detail_field="role", limit=15)
        concept_lines = _format_entities(
            concepts, detail_field="summary", limit=15
        )

        if book_lines:
            sections.append(
                "Existing Books (use one of these exact IDs for "
                "'book', or omit it):\n" + "\n".join(book_lines)
            )

        if char_lines:
            sections.append(
                "Existing Characters (use these exact IDs for "
                "'participants'):\n" + "\n".join(char_lines)
            )

        if concept_lines:
            sections.append(
                "Existing Concepts (use these exact IDs for "
                "'concepts'):\n" + "\n".join(concept_lines)
            )

        context_entities = (
            [e.id for e in books[:10]]
            + [e.id for e in characters[:15]]
            + [e.id for e in concepts[:15]]
        )
        known_ids["book"] = {e.id for e in books}
        known_ids["participants"] = {e.id for e in characters}
        known_ids["concepts"] = {e.id for e in concepts}

    elif entity_type == "Relationship":
        source_id = partial.get("source")
        target_id = partial.get("target")

        for label, entity_id in (("Source", source_id), ("Target", target_id)):
            if not entity_id:
                continue

            entity = graph_service.get_entity(str(entity_id))

            if entity is None:
                continue

            detail = _truncate(
                entity.data.get("summary")
                or entity.data.get("description")
                or "",
                200,
            )
            sections.append(
                f"{label} entity {entity.id} ({entity.type}): "
                f"{entity.name} — {detail}"
            )
            context_entities.append(entity.id)

        sections.append(
            "Allowed relationship types: " + ", ".join(RELATIONSHIP_TYPES)
        )

    return "\n\n".join(sections), context_entities, known_ids


def _tool_schema(entity_type: str) -> dict[str, Any]:
    rationale_property = {
        "type": "string",
        "maxLength": 600,
        "description": (
            "1-3 sentences explaining your choices and what Canon "
            "context (if any) grounded them."
        ),
    }

    if entity_type == "Character":
        return {
            "name": "draft_character",
            "description": "Draft field values for a new Numeria Canon Character.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "minLength": 2, "maxLength": 100},
                    "nickname": {"type": "string", "maxLength": 100},
                    "role": {"type": "string", "minLength": 2, "maxLength": 100},
                    "summary": {
                        "type": "string",
                        "minLength": 10,
                        "maxLength": 2000,
                    },
                    "personality": {
                        "type": "array",
                        "items": {"type": "string", "maxLength": 40},
                        "maxItems": 8,
                    },
                    "power": {"type": "string", "minLength": 5, "maxLength": 1000},
                    "educational_mission": {
                        "type": "string",
                        "minLength": 10,
                        "maxLength": 2000,
                    },
                    "color_theme": {"type": "string", "maxLength": 100},
                    "artwork_prompt": {"type": "string", "maxLength": 3000},
                    "rationale": rationale_property,
                },
                "required": [
                    "name",
                    "role",
                    "summary",
                    "power",
                    "educational_mission",
                    "rationale",
                ],
            },
        }

    if entity_type == "Concept":
        return {
            "name": "draft_concept",
            "description": "Draft field values for a new Numeria Canon Concept.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "minLength": 2, "maxLength": 100},
                    "summary": {
                        "type": "string",
                        "minLength": 10,
                        "maxLength": 2000,
                    },
                    "formal_definition": {
                        "type": "string",
                        "minLength": 10,
                        "maxLength": 2000,
                    },
                    "kid_friendly_definition": {
                        "type": "string",
                        "minLength": 10,
                        "maxLength": 2000,
                    },
                    "real_world_examples": {
                        "type": "array",
                        "items": {"type": "string", "maxLength": 100},
                        "maxItems": 6,
                    },
                    "related_concepts": {
                        "type": "array",
                        "items": {"type": "string"},
                        "maxItems": 6,
                        "description": (
                            "Only IDs from the provided existing-"
                            "Concepts list, or an empty array."
                        ),
                    },
                    "rationale": rationale_property,
                },
                "required": [
                    "name",
                    "summary",
                    "formal_definition",
                    "kid_friendly_definition",
                    "rationale",
                ],
            },
        }

    if entity_type == "Scene":
        return {
            "name": "draft_scene",
            "description": "Draft field values for a new Numeria Canon Scene.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "minLength": 2, "maxLength": 150},
                    "summary": {
                        "type": "string",
                        "minLength": 10,
                        "maxLength": 2000,
                    },
                    "book": {
                        "type": "string",
                        "maxLength": 100,
                        "description": (
                            "Only an ID from the provided existing-"
                            "Books list, or an empty string."
                        ),
                    },
                    "participants": {
                        "type": "array",
                        "items": {"type": "string"},
                        "maxItems": 8,
                        "description": (
                            "Only IDs from the provided existing-"
                            "Characters list."
                        ),
                    },
                    "concepts": {
                        "type": "array",
                        "items": {"type": "string"},
                        "maxItems": 6,
                        "description": (
                            "Only IDs from the provided existing-"
                            "Concepts list."
                        ),
                    },
                    "rationale": rationale_property,
                },
                "required": ["name", "summary", "rationale"],
            },
        }

    # Relationship
    return {
        "name": "draft_relationship",
        "description": (
            "Draft the type and summary for a new Numeria Canon "
            "Relationship between two already-chosen entities."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "type": {"type": "string", "enum": RELATIONSHIP_TYPES},
                "summary": {"type": "string", "maxLength": 2000},
                "rationale": rationale_property,
            },
            "required": ["type", "summary", "rationale"],
        },
    }


def _filter_known_references(
    draft: dict[str, Any],
    known_ids: dict[str, set[str]],
) -> dict[str, Any]:
    filtered = dict(draft)

    for field, allowed in known_ids.items():
        if field not in filtered:
            continue

        value = filtered[field]

        if isinstance(value, list):
            filtered[field] = [v for v in value if v in allowed]
        elif isinstance(value, str) and value and value not in allowed:
            filtered[field] = ""

    return filtered


class AiAssistService:
    @staticmethod
    def is_configured() -> bool:
        return bool(os.environ.get("ANTHROPIC_API_KEY"))

    def get_status(self) -> "AiStatusResponse":  # noqa: F821
        from app.models.ai import AiStatusResponse

        if self.is_configured():
            return AiStatusResponse(
                configured=True,
                model=_model_name(),
                detail="AI drafting is configured.",
            )

        return AiStatusResponse(
            configured=False,
            model=None,
            detail=(
                "Set ANTHROPIC_API_KEY in the backend environment to "
                "enable AI-assisted drafting."
            ),
        )

    def generate_draft(
        self,
        *,
        entity_type: str,
        brief: str,
        partial: dict[str, Any],
    ) -> "AiDraftResponse":  # noqa: F821
        from app.models.ai import AiDraftResponse

        if not self.is_configured():
            raise AiAssistUnavailableError(
                "AI drafting is not configured: set ANTHROPIC_API_KEY "
                "in the backend environment."
            )

        try:
            import anthropic
        except ImportError as exc:
            raise AiAssistUnavailableError(
                "The 'anthropic' package is not installed. Run `pip "
                "install -r requirements.txt` in the backend's "
                "virtual environment to enable AI-assisted drafting."
            ) from exc

        context_text, context_entities, known_ids = _build_context(
            entity_type, partial
        )
        tool = _tool_schema(entity_type)

        already_provided = {
            key: value
            for key, value in partial.items()
            if _is_present(value)
        }

        user_message_parts = [f"Brief from the author: {brief.strip()}"]

        if already_provided:
            user_message_parts.append(
                "Already-provided fields (keep unchanged):\n"
                + json.dumps(already_provided, indent=2)
            )

        if context_text:
            user_message_parts.append(
                "Relevant existing Canon entities for grounding:\n"
                + context_text
            )

        client = anthropic.Anthropic(
            api_key=os.environ["ANTHROPIC_API_KEY"]
        )

        try:
            response = client.messages.create(
                model=_model_name(),
                max_tokens=1500,
                system=SYSTEM_PROMPT,
                tools=[tool],
                tool_choice={"type": "tool", "name": tool["name"]},
                messages=[
                    {
                        "role": "user",
                        "content": "\n\n".join(user_message_parts),
                    }
                ],
            )
        except Exception as exc:
            raise RuntimeError(
                f"AI draft generation failed: {exc}"
            ) from exc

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
                "AI draft generation failed: the model did not "
                "return a structured draft."
            )

        draft = dict(tool_use.input)
        rationale = str(draft.pop("rationale", "")).strip()

        draft = _filter_known_references(draft, known_ids)

        # Fields the human already filled in always win, regardless
        # of what the model returned for them -- "AI may recommend.
        # Humans approve." (AI_ARCHITECTURE.md).
        for key, value in already_provided.items():
            draft[key] = value

        return AiDraftResponse(
            draft=draft,
            rationale=rationale or "No rationale was provided.",
            context_entities=context_entities,
        )


ai_assist_service = AiAssistService()
