"""Models for the AI Story Architect (v4.8.0 -- "AI Story Architect").

Two distinct operations live behind these models:

- Drafting (`StoryBlueprintDraftRequest` -> `StoryBlueprintDraftResponse`):
  the same "AI may recommend, humans approve" shape every other
  AI-assist flow in this codebase already uses (see
  `app.services.ai_assist_service`) -- nothing is written to disk,
  every field stays editable, and every reference the model returns
  is checked against real Canon IDs before it ever reaches the
  frontend.
- Publishing (`StoryBlueprintPublishRequest` -> `StoryBlueprintPublishResult`):
  an author-approved blueprint becomes real Canon -- one Book, one
  LearningObjective, N Scenes, and N `PART_OF_BOOK` Relationships (so
  the Scenes are correctly ordered from the moment they're created,
  closing a pre-existing gap where Scenes made through the standalone
  Scene creator never got a `PART_OF_BOOK` edge at all -- see
  `docs/architecture/CONTEXTUAL_STORY_COPILOT.md`'s v4.8.0 section).
  Every entity in the batch is still validated against the real Canon
  Validation Engine before anything is written -- see
  `story_architect_service.py`'s `_validate_batch()`.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.models.creator import CanonDiagnostic


class StoryArchitectSceneDraft(BaseModel):
    """One scene proposed by the AI Story Architect, before the
    author has edited anything (Task 4 -- "Intelligent Scene
    Extraction")."""

    title: str
    narrative_purpose: str
    educational_purpose: str
    narrative_beat: str
    emotion: str | None = None
    summary: str
    # v4.8.1 -- secondary Characters (beyond the Hero, who is always a
    # participant) and an optional Location, both real Canon
    # references the AI may propose and the author may edit -- mirrors
    # the real Scene schema's own `participants`/`location` fields
    # (see `knowledge/scenes/*/entity.yaml`).
    characters: list[str] = Field(default_factory=list)
    location_id: str | None = None
    location_name: str | None = None
    # v4.11.0 -- "Architect as Primary Workspace". The real manuscript
    # prose for this scene, written by the author in the Write stage --
    # always empty on a freshly-generated scene, since the AI Story
    # Architect's own tool schema (`_tool_schema()` below) deliberately
    # has no field for it: "AI is a collaborative architect, never the
    # author" (see this module's own docstring). Distinct from
    # `summary`, which stays a short structural synopsis used by the
    # Blueprint stage and Story Preview/Filmstrip -- `draft` is the
    # long-form reading text, never AI-authored, never truncated to
    # `summary`'s length.
    draft: str = ""


class StoryBlueprintDraftRequest(BaseModel):
    """The author's opening Story Vision prompt (Task 2), plus an
    optional Hero pick if the author already knows who the story is
    about."""

    brief: str = Field(min_length=3, max_length=8000)
    hero_id: str | None = None

    @field_validator("brief")
    @classmethod
    def normalize_brief(cls, value: str) -> str:
        normalized = value.strip()

        if not normalized:
            raise ValueError("Value cannot be blank.")

        return normalized

    @field_validator("hero_id")
    @classmethod
    def normalize_hero_id(cls, value: str | None) -> str | None:
        if value is None:
            return None

        normalized = value.strip()
        return normalized or None


class StoryBlueprintDraftResponse(BaseModel):
    """The AI's proposed Book Blueprint (Task 3), fully editable by
    the author before anything is published."""

    title: str
    summary: str
    learning_goal: str
    target_age_min: int
    target_age_max: int
    hero_id: str
    hero_name: str
    primary_concept_id: str
    primary_concept_name: str
    scenes: list[StoryArchitectSceneDraft]
    rationale: str
    context_entities: list[str] = Field(default_factory=list)


class StoryBlueprintSceneInput(BaseModel):
    """One scene as the author has finalized it, right before
    "Approve Blueprint & Create Story" (Task 11)."""

    title: str = Field(min_length=2, max_length=150)
    narrative_purpose: str = Field(min_length=2, max_length=200)
    educational_purpose: str = Field(min_length=2, max_length=200)
    narrative_beat: str = Field(min_length=2, max_length=40)
    emotion: str | None = Field(default=None, max_length=60)
    summary: str = Field(min_length=10, max_length=2000)
    # v4.11.0 -- the Write stage's manuscript field. 20,000 chars
    # matches `LivingStoryCanvas`'s own `SCENE_SUMMARY_MAX_LENGTH`
    # precedent for "this field holds real prose," not `summary`'s
    # 2000-char synopsis cap. Empty is valid -- an author may publish
    # a Blueprint before writing every scene's prose; nothing about
    # publishing today required manuscript text and this doesn't
    # change that.
    draft: str = Field(default="", max_length=20000)
    participants: list[str] = Field(default_factory=list)
    concepts: list[str] = Field(default_factory=list)
    # v4.8.1 -- optional real Location reference (`{id}`, matching
    # the real Scene schema's own `location.id` field -- no `type`
    # key, since no existing real Scene carries one for this field).
    location_id: str | None = Field(default=None, max_length=100)

    @field_validator(
        "title", "narrative_purpose", "educational_purpose", "narrative_beat", "summary"
    )
    @classmethod
    def normalize_required_text(cls, value: str) -> str:
        normalized = value.strip()

        if not normalized:
            raise ValueError("Value cannot be blank.")

        return normalized

    @field_validator("emotion")
    @classmethod
    def normalize_emotion(cls, value: str | None) -> str | None:
        if value is None:
            return None

        normalized = value.strip()
        return normalized or None

    @field_validator("location_id")
    @classmethod
    def normalize_location_id(cls, value: str | None) -> str | None:
        if value is None:
            return None

        normalized = value.strip()
        return normalized or None


class StoryBlueprintPublishRequest(BaseModel):
    """The author-approved blueprint (Task 11 -- "Automatic Canon
    Integration"). Publishing this creates real Canon: one Book, one
    LearningObjective, and every Scene below (each correctly ordered
    via a real `PART_OF_BOOK` relationship) -- all validated together
    before anything is written, and nothing is written if any one
    entity fails validation."""

    title: str = Field(min_length=2, max_length=150)
    summary: str = Field(min_length=10, max_length=2000)
    learning_goal: str = Field(min_length=10, max_length=2000)
    grade_band: str = Field(min_length=2, max_length=40)
    target_age_min: int = Field(ge=3, le=18)
    target_age_max: int = Field(ge=3, le=18)
    hero_id: str = Field(min_length=3, max_length=100)
    primary_concept_id: str = Field(min_length=3, max_length=100)
    scenes: list[StoryBlueprintSceneInput] = Field(min_length=1, max_length=24)

    @field_validator("title", "summary", "learning_goal", "grade_band")
    @classmethod
    def normalize_required_text(cls, value: str) -> str:
        normalized = value.strip()

        if not normalized:
            raise ValueError("Value cannot be blank.")

        return normalized

    @field_validator("hero_id", "primary_concept_id")
    @classmethod
    def normalize_required_id(cls, value: str) -> str:
        normalized = value.strip()

        if not normalized:
            raise ValueError("Value cannot be blank.")

        return normalized


class StoryBlueprintPublishResult(BaseModel):
    book_id: str
    book_path: str
    learning_objective_id: str
    learning_objective_path: str
    scene_ids: list[str]
    relationship_ids: list[str]
    message: str


class StoryBlueprintValidationResult(BaseModel):
    """Returned by the dry-run `/validate` endpoint so the frontend
    can show real diagnostics on the Story Blueprint Health checklist
    (Task 10) before the author commits to publishing."""

    valid: bool
    errors: list[str] = Field(default_factory=list)
    diagnostics: list[CanonDiagnostic] = Field(default_factory=list)


class StoryAlignmentVision(BaseModel):
    """A snapshot of the book-level "story vision" fields at a point
    in time -- either what the scenes were last aligned to, or what
    they are now. Used only for comparison/grounding; never written
    to disk (v4.13.0 -- "Blueprint Alignment")."""

    title: str = ""
    summary: str = ""
    learning_goal: str = ""
    target_age_min: int = 0
    target_age_max: int = 0
    hero_name: str = ""
    concept_name: str = ""


class StoryAlignmentSceneInput(BaseModel):
    """One current scene, trimmed to the fields relevant for judging
    alignment against a (possibly changed) story vision -- no
    characters/location/manuscript draft, to keep the prompt focused
    on narrative and educational purpose rather than production
    detail."""

    index: int = Field(ge=0)
    title: str = ""
    narrative_purpose: str = ""
    educational_purpose: str = ""
    narrative_beat: str = ""
    emotion: str | None = None
    summary: str = ""


class StoryAlignmentRequest(BaseModel):
    """v4.13.0 -- "Blueprint Alignment". Asks the AI to compare the
    author's *current* story vision against the vision the scenes
    were last aligned to, and classify each existing scene rather
    than silently rewriting anything -- see
    `docs/architecture/STORY_ARCHITECT.md`'s v4.13.0 section for the
    full design rationale."""

    previous_vision: StoryAlignmentVision
    current_vision: StoryAlignmentVision
    alignment_mode: str = Field(pattern="^(preserve|adapt)$")
    custom_instruction: str | None = Field(default=None, max_length=1000)
    scenes: list[StoryAlignmentSceneInput] = Field(min_length=1, max_length=24)


class StoryAlignmentSceneResult(BaseModel):
    """The AI's classification of one existing scene against the
    current vision, plus an optional proposed revision -- never
    applied automatically. `revised_*` fields are empty strings when
    the model judged the scene already `aligned`."""

    index: int
    status: str = Field(pattern="^(aligned|needs_refinement|strongly_supported)$")
    reasoning: str = ""
    revised_narrative_purpose: str = ""
    revised_educational_purpose: str = ""
    revised_summary: str = ""


class StoryAlignmentResponse(BaseModel):
    scenes: list[StoryAlignmentSceneResult] = Field(default_factory=list)
    overall_note: str = ""
