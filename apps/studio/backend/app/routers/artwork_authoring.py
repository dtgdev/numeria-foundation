from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from app.core.canon_writes import CANON_INTEGRITY_ERRORS
from app.dependencies import get_current_user_optional
from app.models.auth import UserSummary
from app.models.artwork_authoring import (
    ArtworkActionResponse,
    ArtworkDetail,
    AttachAssetResponse,
    CreateArtworkRequest,
    CreativeBriefResponse,
    EvaluateIdentityRequest,
    EvaluateQualityRequest,
    IdentityReportResponse,
    ManualIdentityOverrideRequest,
    ManualIdentityOverrideResponse,
    ManualQualityReviewRequest,
    ManualQualityReviewResponse,
    GenerateArtworkResponse,
    GenerateForSceneTargetRequest,
    GenerateForSceneTargetResponse,
    GenerateForTargetRequest,
    GenerateForTargetResponse,
    PortraitSlotRequest,
    PublishedArtwork,
    QualityReportResponse,
    RegenerateWithIdentityLockResponse,
    RejectArtworkRequest,
    RejectTakeRequest,
    SceneIllustrationBriefResponse,
    SceneIllustrationOption,
    TakeActionResponse,
    UpdateArtworkRequest,
    UploadTakeResponse,
)
from app.services.artwork_authoring_service import (
    ArtworkNotFoundError,
    CharacterNotFoundError,
    SceneArtworkNotFoundError,
    artwork_authoring_service,
)
from app.core.canon_guard import canon_write_guard


router = APIRouter(prefix="/api/artwork-authoring", tags=["artwork-authoring"])


# v1.6.1 -- "Artwork Generation Experience". The Target -> Resolved
# Canon -> Provider -> Generate flow the new Studio surface drives:
# `creative-brief` resolves and shows the same five governed inputs
# `generate-for-target` is about to use, before anything is generated;
# `generate-for-target` is the single "Generate Artwork" action --
# finds or creates the right Artwork slot automatically and calls
# straight into the same `artwork_pipeline.generate_take()` every
# other generation path in this Foundation already uses.


@router.get(
    "/creative-brief",
    response_model=CreativeBriefResponse,
)
def get_creative_brief(
    character_id: str, category: str, scene_plan_id: str | None = None
) -> CreativeBriefResponse:
    try:
        return artwork_authoring_service.get_creative_brief(
            character_id, category, scene_plan_id
        )
    except CharacterNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "/generate-for-target",
    dependencies=[canon_write_guard("media.generate")],
    response_model=GenerateForTargetResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_for_target(request: GenerateForTargetRequest) -> GenerateForTargetResponse:
    try:
        return artwork_authoring_service.generate_for_target(request)
    except CharacterNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except ValueError as exc:
        # v1.7.0 -- "Canon-Governed Character-Scene Selection". The
        # service attaches `.code` to this `ValueError` only for the
        # one new failure it can raise --
        # `artwork.character-not-in-scene` -- so every other
        # `generate_for_target()` failure (missing provider, quality
        # gate, etc.) still has no `.code` and falls through to the
        # original plain-string `detail`, unchanged. Only this one
        # failure gets the requirement spec's exact
        # `{"code": ..., "message": ...}` JSON contract, matching what
        # `forge artwork generate` and any direct API caller already
        # see from `ArtworkPipelineError` itself.
        code = getattr(exc, "code", None)
        detail = {"code": code, "message": str(exc)} if code else str(exc)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=detail
        ) from exc


# v1.6.6 -- "Scene Illustration Generation". The parallel production
# path this release adds alongside the Character Artwork flow above:
# targets a Book's own `SceneArtwork` slot instead of a per-Character
# Artwork slot, and calls `artwork_pipeline.generate_scene_take()`
# instead of `generate_take()`. Deliberately mirrors the three
# endpoints above field-for-field (list targets -> resolve brief ->
# generate) rather than introducing a new shape, so the Studio's own
# Generation Mode toggle can reuse as much of its existing Target ->
# Resolved Canon -> Provider -> Generate flow as possible.


@router.get(
    "/scene-illustration/targets",
    response_model=list[SceneIllustrationOption],
)
def list_scene_illustration_targets() -> list[SceneIllustrationOption]:
    return artwork_authoring_service.list_scene_illustration_targets()


@router.get(
    "/scene-illustration/brief",
    response_model=SceneIllustrationBriefResponse,
)
def get_scene_illustration_brief(scene_artwork_id: str) -> SceneIllustrationBriefResponse:
    try:
        return artwork_authoring_service.get_scene_illustration_brief(scene_artwork_id)
    except SceneArtworkNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "/scene-illustration/generate",
    dependencies=[canon_write_guard("media.generate")],
    response_model=GenerateForSceneTargetResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_for_scene_target(
    request: GenerateForSceneTargetRequest,
) -> GenerateForSceneTargetResponse:
    try:
        return artwork_authoring_service.generate_for_scene_target(request)
    except SceneArtworkNotFoundError as exc:
        # v1.9.2 -- mirrors `generate_for_target()`'s own `{"code":
        # ..., "message": ...}` contract below: only ever present when
        # the service tagged this specific exception instance with
        # `.code` (currently just the "no such SceneArtwork" case),
        # every other 404 raise site elsewhere in this router keeps
        # its plain-string `detail`, unchanged.
        code = getattr(exc, "code", None)
        detail = {"code": code, "message": str(exc)} if code else str(exc)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=detail
        ) from exc
    except ValueError as exc:
        # v1.9.2 -- "Scene Illustration Generation UX Fix". Same
        # `.code`-carrying contract as `generate_for_target()`'s own
        # `except ValueError` above -- surfaces
        # `artwork.generation.invalid-type-for-mode` when present,
        # falls back to a plain string `detail` for every other
        # ValueError this call can raise (missing/not-ready provider,
        # etc.), unchanged from before this release.
        code = getattr(exc, "code", None)
        detail = {"code": code, "message": str(exc)} if code else str(exc)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=detail
        ) from exc


@router.post(
    "/artwork",
    dependencies=[canon_write_guard("canon.write")],
    response_model=PublishedArtwork,
    status_code=status.HTTP_201_CREATED,
)
def create_artwork(request: CreateArtworkRequest) -> PublishedArtwork:
    try:
        return artwork_authoring_service.create_artwork(request)
    except (CharacterNotFoundError, ArtworkNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except FileExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except CANON_INTEGRITY_ERRORS:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Artwork publication failed: {exc}",
        ) from exc


@router.get(
    "/artwork/{artwork_id}",
    response_model=ArtworkDetail,
)
def get_artwork(artwork_id: str) -> ArtworkDetail:
    try:
        return artwork_authoring_service.get_artwork_detail(artwork_id)
    except ArtworkNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.patch(
    "/artwork/{artwork_id}",
    dependencies=[canon_write_guard("canon.write")],
    response_model=ArtworkDetail,
)
def update_artwork(artwork_id: str, update: UpdateArtworkRequest) -> ArtworkDetail:
    try:
        return artwork_authoring_service.update_artwork(artwork_id, update)
    except ArtworkNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "/artwork/{artwork_id}/asset",
    dependencies=[canon_write_guard("canon.write")],
    response_model=AttachAssetResponse,
)
async def attach_asset(
    artwork_id: str, file: UploadFile = File(...)
) -> AttachAssetResponse:
    try:
        content = await file.read()
        return artwork_authoring_service.attach_asset(
            artwork_id, file.filename or "asset", content
        )
    except ArtworkNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc


@router.post(
    "/artwork/{artwork_id}/takes/upload",
    dependencies=[canon_write_guard("canon.write")],
    response_model=UploadTakeResponse,
)
async def upload_artwork_take(
    artwork_id: str,
    file: UploadFile = File(...),
    current_user: UserSummary | None = Depends(get_current_user_optional),
) -> UploadTakeResponse:
    """v1.28.0 -- "Artwork Take Studio", Upload Artwork. The take-level
    sibling of `attach_asset` above -- that endpoint writes a file
    straight to the Artwork record's `image_path`, live immediately,
    with no review step; this one creates a real Draft `ArtworkTake`
    that has to earn Approve and Publish like a generated take does,
    via `artwork_pipeline.create_upload_take()`."""

    try:
        content = await file.read()
        return artwork_authoring_service.upload_take(
            artwork_id,
            file.filename or "upload.png",
            content,
            current_user.id if current_user is not None else None,
        )
    except ArtworkNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc


@router.post(
    "/artwork/{artwork_id}/approve",
    dependencies=[canon_write_guard("canon.write")],
    response_model=ArtworkActionResponse,
)
def approve_artwork(artwork_id: str) -> ArtworkActionResponse:
    try:
        return artwork_authoring_service.approve_artwork(artwork_id)
    except ArtworkNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "/artwork/{artwork_id}/reject",
    dependencies=[canon_write_guard("canon.write")],
    response_model=ArtworkActionResponse,
)
def reject_artwork(
    artwork_id: str, request: RejectArtworkRequest
) -> ArtworkActionResponse:
    try:
        return artwork_authoring_service.reject_artwork(artwork_id, request.reason)
    except ArtworkNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "/artwork/{artwork_id}/portrait-slot",
    dependencies=[canon_write_guard("canon.write")],
    response_model=ArtworkActionResponse,
)
def set_portrait_slot(
    artwork_id: str, request: PortraitSlotRequest
) -> ArtworkActionResponse:
    try:
        return artwork_authoring_service.set_portrait_slot(
            artwork_id, request.enabled
        )
    except ArtworkNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


# v0.67.0 -- "Artwork Generation Pipeline". Mirrors
# `voice_authoring.py`'s own generate/approve/reject/publish endpoints
# -- `/artwork-takes/...` rather than voice's bare `/takes/...`, since
# this router is shared with the pre-existing Artwork-record endpoints
# above and the media-entity-type naming (`media_service.py`'s
# `"artwork-take"`) already uses the same prefix.


@router.post(
    "/artwork/{artwork_id}/generate",
    dependencies=[canon_write_guard("media.generate")],
    response_model=GenerateArtworkResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_artwork(artwork_id: str) -> GenerateArtworkResponse:
    try:
        return artwork_authoring_service.generate_artwork(artwork_id)
    except ArtworkNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@router.post(
    "/artwork-takes/{take_id}/approve",
    dependencies=[canon_write_guard("media.approve")],
    response_model=TakeActionResponse,
)
def approve_artwork_take(take_id: str) -> TakeActionResponse:
    try:
        return artwork_authoring_service.approve_take(take_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@router.post(
    "/artwork-takes/{take_id}/reject",
    dependencies=[canon_write_guard("media.approve")],
    response_model=TakeActionResponse,
)
def reject_artwork_take(
    take_id: str, request: RejectTakeRequest
) -> TakeActionResponse:
    try:
        return artwork_authoring_service.reject_take(take_id, request.reason)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@router.post(
    "/artwork-takes/{take_id}/publish",
    dependencies=[canon_write_guard("media.publish")],
    response_model=TakeActionResponse,
)
def publish_artwork_take(take_id: str) -> TakeActionResponse:
    try:
        return artwork_authoring_service.publish_take(take_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@router.post(
    "/artwork-takes/{take_id}/evaluate-quality",
    dependencies=[canon_write_guard("media.approve")],
    response_model=QualityReportResponse,
)
def evaluate_artwork_take_quality(
    take_id: str, request: EvaluateQualityRequest = EvaluateQualityRequest()
) -> QualityReportResponse:
    """v1.4.0 -- "Artwork Quality Gate Foundation". Re-run the quality
    gate for one take on demand -- the Studio's own "re-evaluate"
    action (e.g. after a Quality Profile changes, or for a take
    generated before any Quality Profile existed)."""

    try:
        return artwork_authoring_service.evaluate_take_quality(
            take_id, request.quality_profile_id
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@router.post(
    "/artwork-takes/{take_id}/quality-manual-review",
    dependencies=[canon_write_guard("media.approve")],
    response_model=ManualQualityReviewResponse,
)
def record_take_manual_quality_review(
    take_id: str,
    request: ManualQualityReviewRequest,
    current_user: UserSummary | None = Depends(get_current_user_optional),
) -> ManualQualityReviewResponse:
    """v1.14.3 -- "Artwork Quality Evaluation Transparency". Records a
    governed manual review -- the spec's own fallback for when the
    automated evaluator errored or no Quality Profile could be
    resolved: a producer reviews the generated image by eye and
    records that decision, without it ever being confused for a
    passing automated evaluation."""

    try:
        return artwork_authoring_service.record_manual_quality_review(
            take_id,
            request.reason,
            current_user.id if current_user is not None else None,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


# v1.16.0 -- "Character Identity Consistency for Production". Field-
# for-field the identity-evaluation sibling of the quality endpoints
# just above -- a separate, parallel evaluation system, never merged
# into `quality:`.


@router.post(
    "/artwork-takes/{take_id}/evaluate-identity",
    dependencies=[canon_write_guard("media.approve")],
    response_model=IdentityReportResponse,
)
def evaluate_artwork_take_identity(
    take_id: str, request: EvaluateIdentityRequest = EvaluateIdentityRequest()
) -> IdentityReportResponse:
    """v1.16.0 -- "Character Identity Consistency for Production".
    Re-run Character Identity Continuity evaluation for one take on
    demand -- the Studio's own "re-evaluate" action, mirroring
    `evaluate_artwork_take_quality()` above for the sibling evaluation
    system."""

    try:
        return artwork_authoring_service.evaluate_take_identity(
            take_id, request.continuity_profile_id
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@router.post(
    "/artwork-takes/{take_id}/identity-manual-override",
    dependencies=[canon_write_guard("media.approve")],
    response_model=ManualIdentityOverrideResponse,
)
def record_take_manual_identity_override(
    take_id: str,
    request: ManualIdentityOverrideRequest,
    current_user: UserSummary | None = Depends(get_current_user_optional),
) -> ManualIdentityOverrideResponse:
    """v1.16.0's own governed manual-override fallback: a producer
    submits an override with a reason for one Character's identity
    continuity result within a take. Never rewrites that Character's
    own automated status/score/drift -- only adds an `override:`
    sub-block alongside them."""

    try:
        return artwork_authoring_service.record_manual_identity_override(
            take_id,
            request.character_id,
            request.reason,
            current_user.id if current_user is not None else None,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@router.post(
    "/artwork-takes/{take_id}/regenerate-with-identity-lock",
    dependencies=[canon_write_guard("media.generate")],
    response_model=RegenerateWithIdentityLockResponse,
)
def regenerate_artwork_take_with_identity_lock(
    take_id: str,
) -> RegenerateWithIdentityLockResponse:
    """v1.16.0's own "Regenerate with Identity Lock" action -- a
    distinct action from the plain Generate/Regenerate buttons: a new
    ArtworkTake for the same slot `take_id` belongs to, reusing its
    own creative brief but re-resolving each participating
    Character's *current* governing identity reference, linked back
    to `take_id` as regeneration provenance. The prior take is never
    modified or deleted -- it stays in history."""

    try:
        return artwork_authoring_service.regenerate_with_identity_lock(take_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
