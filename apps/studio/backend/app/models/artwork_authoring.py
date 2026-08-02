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
    #: v3.7.0 -- "Hero Signature Portrait System". Not a scene, not
    #: concept art -- the character's one definitive, canonical visual
    #: identity: face, signature expression, canon wardrobe,
    #: mathematical artifact, signature symbol, canon palette,
    #: lighting, pose, and background atmosphere all in one frame.
    #: Governed exactly like every other category (`portrait_slot` +
    #: `approval_status: approved` is still what makes any category's
    #: record the live Hero Command Deck portrait -- see
    #: `resolvePortraitArtwork()` in `characterProfile.ts`); this
    #: category exists so the *prompt framing* and the *governance
    #: intent* are both explicit rather than reusing "turnaround" for
    #: a fundamentally different kind of image.
    "signature_portrait",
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
    #: v1.28.0 -- "Artwork Take Studio". A record's `name` was
    #: previously set once at creation (`CreateArtworkRequest.name`)
    #: and never editable again -- the Draft Workflow's "Rename"
    #: action needs a real field to write to, not a workaround.
    name: str | None = Field(default=None, max_length=150)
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
    #: v1.16.0 -- "Character Identity Consistency for Production".
    #: Whatever `identity_evaluation:` block this take carries
    #: (rollup `status` + per-Character `characters[]` detail,
    #: passed through from `ContinuityReport.to_dict()` unmodified)
    #: -- always its own field, never merged into `quality` above, so
    #: a Studio surface can show both independently. Empty `{}` when
    #: no CharacterContinuityProfile existed to evaluate this take
    #: against, or the take predates v1.16.0.
    identity_evaluation: dict[str, Any] = Field(default_factory=dict)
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


class UploadTakeResponse(BaseModel):
    """v1.28.0 -- "Artwork Take Studio", Upload Artwork. Mirrors
    `GenerateArtworkResponse` field-for-field (same take-creation
    contract, different image source) so the Studio's own "after
    Generate" and "after Upload" rendering can share one code path."""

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
    #: v1.6.6 -- "Scene Illustration Generation". Non-empty only when
    #: publishing this exact take triggered an automatic Book
    #: recompile -- i.e. this take fulfills a `SceneArtwork` slot that
    #: at least one Book's own page composes. Publishing a Character
    #: Artwork take never touches this field (always `[]`); publishing
    #: a scene-illustration take that isn't yet placed in any Book's
    #: page_ids also leaves it `[]` -- there is nothing to recompile.
    #: Lets the Studio surface "Book updated" directly on the same
    #: Publish action a producer already clicked, matching the
    #: workflow this release's own spec describes end to end: Publish
    #: -> Book immediately shows the new image.
    recompiled_book_ids: list[str] = Field(default_factory=list)

    #: v1.9.1 -- "Published Scene Artwork Propagation Fix". `"scene"`
    #: when this take fulfills a `SceneArtwork` slot, `"character"`
    #: for a Character `Artwork` slot, `None` if the take's own
    #: `artwork` pointer doesn't resolve to a real entity at all.
    parent_kind: str | None = None
    #: The real parent entity id (`SceneArtwork` or `Artwork`) this
    #: take's own `artwork: {id: ...}` pointer names -- `None` under
    #: the same conditions as `parent_kind` above.
    parent_id: str | None = None
    #: Every Book id that depends on this take's Scene, regardless of
    #: whether its recompile actually succeeded -- `[]` for a
    #: Character Artwork publish, or a Scene take not yet composed
    #: into any Book's page_ids. A superset of `recompiled_book_ids`.
    affected_books: list[str] = Field(default_factory=list)
    #: `True` only when `affected_books` is non-empty and every one of
    #: them recompiled successfully -- lets Studio show a definitive
    #: "Book updated" state rather than inferring it from list lengths.
    books_refreshed: bool = False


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


class ManualQualityReviewRequest(BaseModel):
    """v1.14.3 -- "Artwork Quality Evaluation Transparency". The
    governed fallback for exactly the situation the release exists
    for: the automated evaluator errored (or no Quality Profile could
    be resolved), and a producer needs to record that they reviewed
    the generated image by eye instead."""

    reason: str


class ManualQualityReviewResponse(BaseModel):
    """The `manual_review:` sub-block just written onto this take's
    own `quality:` block -- passed through from
    `numeria_forge.quality.record_manual_quality_review()` unmodified."""

    take_id: str
    manual_review: dict[str, Any] = Field(default_factory=dict)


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
    #: v1.8.0 -- "Character Appearance Approval & Publishing
    #: Workflow" (Diagnostics section). Populated *only* on the
    #: Appearance row, and only when `resolved` is `False` *because* a
    #: Draft Appearance Bible exists for this Character but hasn't
    #: been approved yet -- lets the Studio show "Character Appearance
    #: is Draft. Approve the Appearance Bible before it can govern
    #: portrait generation." with a one-click "Open Appearance Bible"
    #: action, instead of the generic "Not authored yet" every other
    #: unresolved row shows.
    draft_id: str | None = None
    draft_name: str | None = None


class GenerationDiagnosticOption(BaseModel):
    """v1.6.3. One readiness finding for one `ArtworkProviderOption` --
    mirrors `app.models.generation_readiness.GenerationDiagnosticModel`
    field-for-field; kept as its own small model here (rather than
    imported) so `artwork_authoring.py`'s existing models stay free of
    a cross-module import purely for one nested list field."""

    code: str
    severity: str
    message: str
    provider_id: str


class ArtworkProviderOption(BaseModel):
    """One artwork-capable entry from the Generation Provider
    Registry (v0.96.0) -- id/version, enough for a picker, plus (v1.6.2
    -- "Artwork Generation Experience Polish") a producer-facing
    `display_name`.

    v1.6.3 -- "Real Provider Readiness" changes what `ready` means and
    where it comes from. Before this release, "listed" and "ready"
    were the same fact: a real provider like `OpenAIArtworkProvider`
    only ever registered itself when its credentials were already
    present, so every entry in this list was ready by construction.
    Now that a real provider registers itself unconditionally (so the
    Studio can show *why* it isn't ready, rather than it silently not
    appearing at all -- see `numeria_forge.generation.providers.
    openai_artwork`'s own updated docstring), `ready` is computed
    per-provider from `numeria_forge.generation.readiness.
    provider_readiness_report()`, the same function the new
    `/api/generation/providers/artwork` endpoint calls. A non-ready
    provider still appears in this list -- for diagnostics, per the
    spec's own "Provider Selector Behavior" section ("a non-ready
    option may remain visible for diagnostics, but it must not be
    selectable for generation") -- with `ready=False` and a non-empty
    `diagnostics`, so the Studio can render it disabled rather than
    omitting it and leaving a producer to wonder where it went.
    `provider_version` is `None` only for the one edge case where an
    explicit `numeria.yaml` preference names a provider id that isn't
    registered at all (see `provider_readiness_report()`'s own
    docstring on that synthesized entry). `is_default` marks whichever
    provider is the resolved default for this domain right now --
    `provider_readiness_report()`'s own precedence rules (explicit
    config wins even if unready; else the first ready real provider;
    else the first ready provider at all; else no default)."""

    provider_id: str
    provider_version: str | None = None
    display_name: str
    ready: bool
    provider_kind: str = "real"
    is_default: bool
    #: v1.6.3. Whether this provider actually consumes reference
    #: images (`ProviderCapabilities.supports_reference_images`) --
    #: `False` for an unregistered synthesized entry (there is no real
    #: capability to report). Lets the Studio warn "this provider
    #: won't use the Character's Reference Set" without guessing from
    #: `provider_id`.
    supports_reference_images: bool = False
    diagnostics: list[GenerationDiagnosticOption] = Field(default_factory=list)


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
    # v1.9.2 -- "Scene Illustration Generation UX Fix". Optional,
    # explicit wire-contract identification of which generation mode
    # this request belongs to (spec's own Req 8/9). Structurally
    # redundant with *which endpoint* the caller posted to -- this
    # module has kept Character Artwork and Scene Illustration as two
    # distinct, independently-typed request DTOs since v1.6.6, which
    # already makes cross-mode field confusion (e.g. a `category` on a
    # Scene Illustration request) impossible by construction, not just
    # validated away. This field exists anyway so a caller can say what
    # it means and have that checked, not inferred -- and so a
    # genuinely wrong value (this endpoint being hit with
    # "scene_illustration") fails with the spec's own stable
    # diagnostic (`artwork.generation.invalid-type-for-mode`) rather
    # than a generic schema error. `None` -- the default every
    # existing caller already sends -- means "not specified,
    # inferred from the endpoint," preserving full backward
    # compatibility.
    generation_mode: str | None = None
    #: v1.28.0 -- "Artwork Take Studio", AI Prompt Editor (Seed only).
    #: The one field of the PRD's "editable Prompt / Negative Prompt /
    #: Style / Provider / Seed" ask this release actually exposes --
    #: free-text prompt/negative-prompt/style editing would let a
    #: producer bypass the governed Style/Appearance/Composition
    #: Bible prompt this Foundation has enforced since v1.1.0-v1.3.0
    #: (see ARTWORK_TAKE_STUDIO.md's "Declined" section for the full
    #: reasoning); `seed` has no such governance conflict --
    #: `generate_take()` has accepted an explicit seed via
    #: `generation_params` since v0.68.0, just never through this
    #: endpoint's own request body. `None` (the default, and every
    #: existing caller) preserves the current auto-default-to-
    #: attempt-number behavior exactly.
    seed: int | None = None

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


# --------------------------------------------------------------------
# v1.6.6 -- "Scene Illustration Generation". A second, parallel
# production path alongside everything above: generating artwork for
# a *Scene* (what a Book's own page composes), not a Character. The
# governed pipeline this calls (`artwork.pipeline.generate_scene_take()`)
# has existed since v0.70.0 ("Book Composition Pipeline") -- what was
# missing was a Studio surface for it. Deliberately does not touch or
# replace anything above: Character Artwork generation is unchanged,
# this is a second "Generation Mode" a producer picks between, per
# the spec's own "two distinct concepts" framing (Character Artwork
# vs Scene Artwork serve different production purposes and should stay
# modeled separately).


class SceneParticipant(BaseModel):
    """One Character listed in a Scene's own `participants` field --
    read-only display. As of v1.17.0 -- "Visual Reference-Driven Scene
    Generation" -- this Character's active `CharacterReferenceSet`
    genuinely does feed generation (see `build_scene_prompt()`'s new
    `character_references` parameter), so the `reference_*` fields
    below are no longer purely decorative -- they show a producer
    exactly which published artwork this Character's face/appearance
    will be visually anchored to before they click Generate. Still
    never a generation *input* in the sense of "pick a Character" --
    the Scene's own `participants` list still drives resolution
    automatically, no picker required."""

    id: str
    name: str
    #: v1.17.0. The active `CharacterReferenceSet` id this participant
    #: resolved to, or `None` if this Character has no active
    #: reference set authored yet -- `generate_scene_take()` will
    #: simply omit this Character's visual anchor from the prompt in
    #: that case, the same silent-if-absent behavior every other
    #: optional Bible resolution already has.
    reference_set_id: str | None = None
    #: v1.17.0. One representative published `ArtworkTake` id from
    #: that reference set (the first resolved reference asset, in
    #: `CharacterReferenceSet.references[]` order) -- enough for the
    #: Studio to render one thumbnail via `/api/media/artwork-take/
    #: {id}` without a separate lookup. Not necessarily the Character's
    #: `front_portrait` specifically -- whatever role sorts first.
    reference_take_id: str | None = None
    #: v1.17.0. The role label of `reference_take_id` above (e.g.
    #: `"front_portrait"`) -- shown alongside the thumbnail so a
    #: producer knows which reference angle they're looking at.
    reference_role: str | None = None


class ScenePageContext(BaseModel):
    """Where a Scene sits inside its Book, if it has been composed
    into one yet -- resolved purely for display (the mockup's own
    "Layout: Full Bleed / Page: 1" fields), never sent back on
    generate. Every field is `None` when the Scene has no `BookPage`
    referencing it yet -- a Scene is frequently authored well before
    its placement in a Book is."""

    book_id: str | None = None
    book_title: str | None = None
    page_number: int | None = None
    layout_name: str | None = None


class SceneIllustrationOption(BaseModel):
    """One selectable entry for the Scene Illustration Generation Mode's
    own Scene picker -- every CANON Scene that already has a resolvable
    `SceneArtwork` slot (the illustration requirement `generate_scene_take()`
    fulfills). A Scene with no `SceneArtwork` slot yet simply doesn't
    appear here -- this release does not add Scene->SceneArtwork slot
    creation, only generation against slots that already exist."""

    scene_id: str
    scene_name: str
    scene_artwork_id: str
    participants: list[SceneParticipant] = Field(default_factory=list)
    page_context: ScenePageContext


class SceneIllustrationBriefResponse(BaseModel):
    """The Scene Illustration counterpart to `CreativeBriefResponse` --
    same "show the Canon, not the prompt" principle, narrower field set:
    `build_scene_prompt()`/`generate_scene_take()` only ever resolve
    Style, Composition, and (post-generation) a Quality Profile for a
    scene take -- there is no Appearance, Reference Set, or ScenePlan
    concept for a scene-illustration target, so this response simply
    has no rows for them, rather than always-unresolved placeholders."""

    scene_id: str
    scene_name: str
    scene_artwork_id: str
    participants: list[SceneParticipant] = Field(default_factory=list)
    page_context: ScenePageContext
    style: ResolvedBibleStatus
    composition: ResolvedBibleStatus
    quality_profile: ResolvedBibleStatus
    providers: list[ArtworkProviderOption] = Field(default_factory=list)
    #: `None` iff this SceneArtwork slot has no takes yet.
    current_artwork: ArtworkPreview | None = None


class GenerateForSceneTargetRequest(BaseModel):
    """The Scene Illustration Generation Mode's one-click "Generate"
    call -- a SceneArtwork slot id (found via the Scene picker, never
    typed by a producer) and, optionally, which registered provider to
    use. No Character, no category, no prompt -- `build_scene_prompt()`
    needs none of them."""

    scene_artwork_id: str = Field(min_length=1)
    provider_id: str | None = None
    # v1.9.2 -- see the field-for-field twin on `GenerateForTargetRequest`
    # above. Expected value here is `"scene_illustration"`; anything
    # else present (and non-`None`) is a caller explicitly asserting
    # the wrong mode against this endpoint, rejected with
    # `artwork.generation.invalid-type-for-mode`.
    generation_mode: str | None = None


class GenerateForSceneTargetResponse(BaseModel):
    scene_artwork_id: str
    take_id: str
    image_path: str
    width: int
    height: int
    validation_passed: bool
    validation_reasons: list[str] = Field(default_factory=list)
    provider_id: str
    provider_version: str
    brief: SceneIllustrationBriefResponse

class EvaluateIdentityRequest(BaseModel):
    """v1.16.0 -- "Character Identity Consistency for Production". An
    explicit CharacterContinuityProfile id to evaluate against.
    Omitted (`None`) auto-resolves the Foundation's one unambiguous
    default profile -- mirrors `EvaluateQualityRequest`'s own shape
    exactly, for the sibling evaluation system."""

    continuity_profile_id: str | None = None


class IdentityReportResponse(BaseModel):
    """The freshly computed `ContinuityReport`, as a plain dict
    (`status`, `characters[]`, `continuity_profile_id`,
    `evaluated_at`, ...) -- passed through from
    `numeria_forge.continuity.ContinuityReport.to_dict()` unmodified,
    mirroring `QualityReportResponse`'s own "Studio visualizes Canon,
    never reinvents it" discipline."""

    take_id: str
    report: dict[str, Any] = Field(default_factory=dict)


class ManualIdentityOverrideRequest(BaseModel):
    """v1.16.0's own governed manual-override fallback: a producer
    submits an override with a reason for one Character's identity
    continuity result within a take. Never rewrites that Character's
    own automated `status`/`score`/`drift` -- only adds an
    `override:` sub-block alongside them, per the spec's own "the
    automated score must remain unchanged" rule."""

    character_id: str
    reason: str


class ManualIdentityOverrideResponse(BaseModel):
    """The `override:` sub-block just written onto this take's own
    `identity_evaluation.characters[]` entry for `character_id` --
    passed through from
    `numeria_forge.continuity.record_manual_identity_override()`
    unmodified."""

    take_id: str
    character_id: str
    override: dict[str, Any] = Field(default_factory=dict)


class RegenerateWithIdentityLockResponse(BaseModel):
    """v1.16.0's own "Regenerate with Identity Lock" action response
    -- field-for-field the same shape as `GenerateArtworkResponse`,
    plus `regenerated_from_take_id` linking the new take back to the
    failed/needs-review take it was regenerated from (the same
    provenance `generation.regenerated_from_take_id` records on the
    new take's own Canon record)."""

    take_id: str
    regenerated_from_take_id: str
    image_path: str
    width: int
    height: int
    validation_passed: bool
    validation_reasons: list[str] = Field(default_factory=list)
