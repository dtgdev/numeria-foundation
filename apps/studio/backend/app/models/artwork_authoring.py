"""Request/response models for `/api/artwork-authoring` (v0.65.0 --
"Canon Authoring Studio"; extended in v0.67.0 -- "Artwork Generation
Pipeline"). Mirrors `app/models/creator.py`'s existing Draft/Published
shape for creating a brand-new `Artwork` record, plus narrower
update/detail/action models for editing an existing record's
prompt/metadata, attaching an asset file, and the review/approve
workflow (`approval_status` + `portrait_slot`, the same two-field
split `ARTWORK_PIPELINE.md` established at v0.52.0).

v0.67.0 adds the ArtworkTake generate/review/approve/publish models,
mirroring `app/models/voice_authoring.py`'s own VoiceTake models
(`VoiceTakeSummary`, `GenerateAudioResponse`, `RejectTakeRequest`,
`TakeActionResponse`) field-for-field -- `image` in place of `audio`,
otherwise identical shape, since both packages solve the same
generate -> review -> approve -> publish problem for two media types.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator

ARTWORK_CATEGORIES = (
    "turnaround",
    "expression",
    "pose",
    "palette",
    "costume",
    "prop",
)


class CreateArtworkRequest(BaseModel):
    character_id: str = Field(min_length=1)
    category: str
    name: str | None = Field(default=None, max_length=150)
    source_prompt: str = Field(default="", max_length=3000)
    notes: str = Field(default="", max_length=2000)
    supersedes: str | None = None

    @field_validator("category")
    @classmethod
    def validate_category(cls, value: str) -> str:
        if value not in ARTWORK_CATEGORIES:
            raise ValueError(
                "category must be one of: "
                + ", ".join(ARTWORK_CATEGORIES)
            )

        return value


class UpdateArtworkRequest(BaseModel):
    category: str | None = None
    source_prompt: str | None = Field(default=None, max_length=3000)
    generation_metadata: dict[str, Any] | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("category")
    @classmethod
    def validate_category(cls, value: str | None) -> str | None:
        if value is None:
            return None

        if value not in ARTWORK_CATEGORIES:
            raise ValueError(
                "category must be one of: "
                + ", ".join(ARTWORK_CATEGORIES)
            )

        return value


class PublishedArtwork(BaseModel):
    id: str
    name: str
    path: str
    message: str


class ArtworkTakeSummary(BaseModel):
    id: str
    name: str
    approval_status: str
    published: bool
    image: dict[str, Any] = Field(default_factory=dict)
    validation: dict[str, Any] = Field(default_factory=dict)
    generation: dict[str, Any] = Field(default_factory=dict)
    #: v1.4.0 -- "Artwork Quality Gate Foundation". Whatever `quality:`
    #: block this take carries (status PASS/WARNING/FAIL + per-check
    #: detail) -- read straight from the take's own Canon data, empty
    #: `{}` when no Quality Profile existed to evaluate this take
    #: against (a take generated before this release, or in a
    #: Foundation with no Quality Profile authored yet). Never
    #: recomputed here -- see `evaluate_artwork_take_quality()` for
    #: the one action endpoint that actually re-evaluates.
    quality: dict[str, Any] = Field(default_factory=dict)
    notes: str = ""


class ArtworkDetail(BaseModel):
    id: str
    name: str
    character_id: str | None
    category: str
    approval_status: str
    portrait_slot: bool
    source_prompt: str = ""
    generation_metadata: dict[str, Any] = Field(default_factory=dict)
    supersedes: str | None = None
    image_path: str = ""
    notes: str = ""
    takes: list[ArtworkTakeSummary] = Field(default_factory=list)
    published_take_id: str | None = None


class GenerateArtworkResponse(BaseModel):
    take_id: str
    image_path: str
    width: int
    height: int
    validation_passed: bool
    validation_reasons: list[str] = Field(default_factory=list)


class RejectTakeRequest(BaseModel):
    reason: str = ""


class TakeActionResponse(BaseModel):
    id: str
    approval_status: str
    published: bool
    message: str


class RejectArtworkRequest(BaseModel):
    reason: str = ""


class EvaluateQualityRequest(BaseModel):
    #: An explicit ArtworkQualityProfile id to evaluate against.
    #: Omitted (`None`) auto-resolves the Foundation's one
    #: unambiguous default profile -- mirrors
    #: `evaluate_artwork_take()`'s own `quality_profile_id` parameter.
    quality_profile_id: str | None = None


class QualityReportResponse(BaseModel):
    """v1.4.0 -- "Artwork Quality Gate Foundation". The freshly
    computed `QualityReport`, as a plain dict (`status`, `checks[]`,
    `quality_profile_id`, `evaluated_at`, ...) -- passed through from
    `numeria_forge.quality.QualityReport.to_dict()` unmodified, the
    same "Studio visualizes Canon, never reinvents it" discipline this
    Foundation's own backend already follows everywhere else."""

    take_id: str
    report: dict[str, Any] = Field(default_factory=dict)


class PortraitSlotRequest(BaseModel):
    enabled: bool


class ArtworkActionResponse(BaseModel):
    id: str
    approval_status: str
    portrait_slot: bool
    message: str


class AttachAssetResponse(BaseModel):
    id: str
    image_path: str
    message: str


# --------------------------------------------------------------------
# v1.6.1 -- "Artwork Generation Experience". Every field/model
# resolver already built (Style, Appearance, Composition, Reference
# Set, Quality Profile, Generation Provider Registry) exists and works
# -- what was missing was a Studio surface that resolves and *shows*
# all five before generation, instead of asking a producer to already
# know an Artwork slot's id and trust that whatever's governed behind
# it applies. `CreativeBriefResponse` is exactly that resolved
# checklist -- id/name/version for whichever of the five Bibles
# actually resolves for this Character (never a raw prompt), the same
# "show the Canon, not the prompt" principle the release's own vision
# statement asks for.


class ResolvedBibleStatus(BaseModel):
    """One row of the Resolved Canon checklist -- whether this
    governed input actually resolves for the requested Character
    (and, for Composition, generation context), and if so, which
    record and version. `resolved=False` is not an error: a
    Foundation that hasn't authored a Style Bible yet, or a Character
    with no Appearance Bible authored, generates exactly as it always
    has -- this is informational, not blocking, mirroring every
    `_resolve_optional_*` helper's own "quiet if absent" contract in
    `numeria_forge.artwork.pipeline`."""

    resolved: bool
    id: str | None = None
    name: str | None = None
    version: str | None = None


class ArtworkProviderOption(BaseModel):
    """One artwork-capable entry from the Generation Provider
    Registry (v0.96.0) -- id/version, enough for a picker, plus (v1.6.2
    -- "Artwork Generation Experience Polish") a producer-facing
    `display_name` and `ready` flag so the Studio never shows a raw
    `provider_id` like `"openai-artwork"` as the only label. `ready` is
    always `True` for every option in this list: a provider only
    appears here at all if it's actually registered in the process-
    wide registry, and (for a real network-backed adapter like
    `OpenAIArtworkProvider`) registration itself already fails closed
    at construction time when required credentials are missing (see
    `generation/defaults.py`) -- so "listed" and "ready" are the same
    fact here, not two separately-tracked ones. `is_default` marks
    whichever provider `get_default(DOMAIN_ARTWORK, ...)` would
    resolve to if the caller doesn't pick one explicitly (v1.6.2: this
    now prefers a real, non-placeholder provider over the offline
    stand-in whenever one is registered and `numeria.yaml` doesn't
    explicitly configure otherwise -- see
    `GenerationProviderRegistry.get_default()`)."""

    provider_id: str
    provider_version: str
    display_name: str
    ready: bool = True
    is_default: bool


class ArtworkPreview(BaseModel):
    """v1.6.2 -- "Artwork Generation Experience Polish". A small,
    read-only preview of whatever Artwork already exists for a Target
    (Character, Artwork Type) pair -- the currently published take if
    one has been published, otherwise the most recent take of any
    status, otherwise `None` entirely (no Artwork slot for this Target
    yet). Purely informational: this is never used to resolve or
    generate anything -- `generate_for_target()`'s own find-or-create
    logic is unaffected by whether this preview exists. Lets the
    Studio show a face instead of only a name before a producer
    clicks Generate."""

    artwork_id: str
    take_id: str
    published: bool
    approval_status: str


class CreativeBriefResponse(BaseModel):
    """The "Resolved Creative Brief" -- everything a producer needs to
    see *before* generating, and again after, to understand what
    governed this take. Deliberately has no `prompt` field of its own;
    the actual generated prompt text only ever appears inside a
    take's own `generation.prompt`, one layer down, behind whatever
    "Advanced" disclosure the Studio chooses to put it -- never
    surfaced here as something to edit."""

    character_id: str
    character_name: str
    category: str
    scene_plan: ResolvedBibleStatus
    style: ResolvedBibleStatus
    appearance: ResolvedBibleStatus
    composition: ResolvedBibleStatus
    reference_set: ResolvedBibleStatus
    quality_profile: ResolvedBibleStatus
    providers: list[ArtworkProviderOption] = Field(default_factory=list)
    #: v1.6.2. `None` iff no Artwork slot exists yet for this exact
    #: (character_id, category) Target.
    current_artwork: ArtworkPreview | None = None


class GenerateForTargetRequest(BaseModel):
    """The one-click "Generate Artwork" call: a Target (Character +
    Artwork Type, optionally a ScenePlan) and, optionally, which
    registered provider to use. No prompt field -- there is nothing
    for a producer to write; `build_portrait_prompt()` constructs the
    governed prompt entirely from whichever of the five Bibles below
    actually resolve."""

    character_id: str = Field(min_length=1)
    category: str
    scene_plan_id: str | None = None
    provider_id: str | None = None

    @field_validator("category")
    @classmethod
    def validate_category(cls, value: str) -> str:
        if value not in ARTWORK_CATEGORIES:
            raise ValueError(
                "category must be one of: " + ", ".join(ARTWORK_CATEGORIES)
            )

        return value


class GenerateForTargetResponse(BaseModel):
    """`GenerateArtworkResponse` plus the identity of the Artwork slot
    this take now belongs to (found-or-created automatically -- the
    caller never supplies or even sees an Artwork id up front) and the
    resolved brief that governed this specific generation, so the
    Studio can render the "after generation" card without a second
    round trip."""

    artwork_id: str
    take_id: str
    image_path: str
    width: int
    height: int
    validation_passed: bool
    validation_reasons: list[str] = Field(default_factory=list)
    provider_id: str
    provider_version: str
    brief: CreativeBriefResponse
