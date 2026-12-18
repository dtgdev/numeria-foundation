"""Backend for Animation Studio (v0.84.0 -- "Animation Studio
Foundation").

Mirrors `book_studio_service.py`'s own shape and reasoning: an
`AnimationDirection` entity's own authored fields are already fully
visible client-side through the entity graph, so this module adds
only what the client graph genuinely can't produce on its own --
authoring a new direction (id assignment + the formal
`HAS_ANIMATION_DIRECTION` edge, reusing the exact same `numeria_forge.
commands._workspace_shared` helpers `forge animation create` itself
calls -- one authoring implementation, two call sites, not two),
patching an existing direction's blocks, compiling a Reel if it hasn't
been yet, resolving a direction against its Reel's compiled manifest
(readiness + resolved plan, no render), and actually rendering an MP4
via the exact same `export_reel_mp4()` `forge reel export` and
`forge animation export` both already use.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from numeria_forge.integrity import open_canon_write
from numeria_forge.animation import AnimationResolutionError, resolve_animation
from numeria_forge.reel.export import _resolve_caption_position
from numeria_forge.commands._workspace_shared import (
    next_entity_id,
    next_relationship_id,
    slugify,
    write_entity,
)
from numeria_forge.continuity.model import (
    EVALUATION_ERROR,
    FAILED,
    NEEDS_REVIEW,
    PASSED,
    SKIPPED,
)
from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.knowledge import CanonicalKnowledgeModel
from numeria_forge.reel import ReelCompositionError
from numeria_forge.reel import compile_reel as _compile_reel
from numeria_forge.reel import resolve_reel
from numeria_forge.reel.export import ReelExportError, export_reel_mp4

from app.core.canon_writes import rewrite_record
from app.core import repository_root
from app.models.animation_studio import (
    AnimationCompileResult,
    AnimationDirectionCreateRequest,
    AnimationDirectionSummary,
    AnimationDirectionUpdateRequest,
    AnimationExportResult,
    AnimationPreviewResult,
    DirectionDiagnostic,
    PreviewFrame,
    ReelContinuityReportResponse,
    ScenePageContinuityStatus,
)

REELS_BUCKET = "reels"

# v1.17.3 -- this rollup was documented (see `get_reel_continuity_
# report()`'s own docstring, "rolls every page's status up into one
# Reel-wide status via `_CONTINUITY_STATUS_RANK`'s worst-first-wins
# precedence") but the dict it names was never actually defined --
# every real call crashed with `NameError: name
# '_CONTINUITY_STATUS_RANK' is not defined` the moment a Reel with any
# resolved pages was evaluated. Mirrors `continuity.model._ROLLUP_
# PRECEDENCE`'s own worst-first ordering at the next layer up (page ->
# Reel, rather than Character -> take) -- higher value is more severe;
# `SKIPPED` is the lowest/default rank so a Reel with only skipped
# pages stays `skipped`, never fabricated into a pass. Built from the
# same string constants `continuity.model` already owns, not
# re-hardcoded, so the two rollups can never silently drift apart on
# spelling.
_CONTINUITY_STATUS_RANK: dict[str, int] = {
    SKIPPED: 0,
    PASSED: 1,
    NEEDS_REVIEW: 2,
    FAILED: 3,
    EVALUATION_ERROR: 4,
}


class AnimationStudioReelNotFoundError(LookupError):
    """`reel_id` doesn't resolve to a `Reel` entity."""


class AnimationStudioDirectionNotFoundError(LookupError):
    """`direction_id` doesn't resolve to an `AnimationDirection` entity."""


class AnimationStudioNotCompiledError(RuntimeError):
    """The direction's Reel hasn't been compiled yet -- no
    `manifest.json` to resolve against."""


class AnimationStudioNotReadyError(RuntimeError):
    """Export was requested but readiness has an ERROR-severity
    diagnostic (e.g. a frame missing its artwork asset)."""

    def __init__(self, diagnostics: list[DirectionDiagnostic]) -> None:
        self.diagnostics = diagnostics
        super().__init__("readiness check failed")


class AnimationStudioArtifactNotFoundError(LookupError):
    pass


class AnimationStudioPathTraversalError(RuntimeError):
    pass


def _knowledge_root() -> Path:
    return repository_root() / "knowledge"


def _reels_root() -> Path:
    return repository_root() / "build" / REELS_BUCKET


def _music_root() -> Path:
    return repository_root() / "music"


def _direction_yaml(*, direction_id: str, name: str, reel_id: str) -> str:
    data: dict = {
        "id": direction_id,
        "name": name,
        "type": "AnimationDirection",
        "status": "CANON",
        "version": "1.0.0",
        "slug": slugify(name),
        "reel": {"id": reel_id},
        "camera_plan": [],
        "transition_plan": [],
        "caption": {},
        "music": {},
        "title_cards": {},
        "export_defaults": {},
    }
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def _relationship_yaml(*, rel_id: str, reel_id: str, reel_name: str, direction_id: str, direction_name: str) -> str:
    data: dict = {
        "id": rel_id,
        "type": "HAS_ANIMATION_DIRECTION",
        "status": "CANON",
        "version": "1.0.0",
        "source": {"id": reel_id, "type": "Reel", "name": reel_name},
        "target": {"id": direction_id, "type": "AnimationDirection", "name": direction_name},
    }
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def create_direction(reel_id: str, body: AnimationDirectionCreateRequest) -> AnimationDirectionSummary:
    knowledge_root = _knowledge_root()
    canon = CanonLoader().load(knowledge_root)

    reel = canon.entities.get(reel_id)
    if reel is None or reel.type != "Reel":
        raise AnimationStudioReelNotFoundError(f"no Reel found with id '{reel_id}'")

    reel_name = str(reel.get("name") or reel_id)
    direction_name = body.name or f"{reel_name} -- Direction"

    with open_canon_write(knowledge_root):
        direction_id = next_entity_id(knowledge_root, "AnimationDirection")
        direction_slug = slugify(direction_name)

        write_entity(
            knowledge_root,
            collection="animation-directions",
            entity_id=direction_id,
            slug=direction_slug,
            yaml_body=_direction_yaml(direction_id=direction_id, name=direction_name, reel_id=reel_id),
        )

        rel_id = next_relationship_id(knowledge_root)
        rel_slug = slugify(f"{reel.get('slug') or reel_id} has animation direction {direction_slug}")
        write_entity(
            knowledge_root,
            collection="relationships",
            entity_id=rel_id,
            slug=rel_slug,
            yaml_body=_relationship_yaml(
                rel_id=rel_id, reel_id=reel_id, reel_name=reel_name,
                direction_id=direction_id, direction_name=direction_name,
            ),
        )

    return AnimationDirectionSummary(id=direction_id, name=direction_name, reel_id=reel_id)


def _direction_entity_path(knowledge_root: Path, direction_id: str):
    canon = CanonLoader().load(knowledge_root)
    entity = canon.entities.get(direction_id)
    if entity is None or entity.type != "AnimationDirection":
        raise AnimationStudioDirectionNotFoundError(
            f"no AnimationDirection found with id '{direction_id}'"
        )
    return Path(entity.source_path)


def update_direction(direction_id: str, body: AnimationDirectionUpdateRequest) -> AnimationDirectionSummary:
    """Patch `direction_id`'s authored YAML fields -- each provided
    block in `body` (non-`None`) replaces that block wholesale; an
    omitted block is left exactly as it was. See `AnimationDirection
    UpdateRequest`'s own docstring for why this is a per-block
    replace, not a per-field merge."""

    knowledge_root = _knowledge_root()
    entity_path = _direction_entity_path(knowledge_root, direction_id)
    data = yaml.safe_load(entity_path.read_text(encoding="utf-8")) or {}

    if body.name is not None:
        data["name"] = body.name
        data["slug"] = slugify(body.name)
    if body.camera_plan is not None:
        data["camera_plan"] = [entry.model_dump(exclude_none=True) for entry in body.camera_plan]
    if body.transition_plan is not None:
        data["transition_plan"] = [entry.model_dump(exclude_none=True) for entry in body.transition_plan]
    if body.caption is not None:
        data["caption"] = body.caption.model_dump(exclude_none=True)
    if body.music is not None:
        data["music"] = body.music.model_dump(exclude_none=True)
    if body.title_cards is not None:
        data["title_cards"] = body.title_cards.model_dump(exclude_none=True)
    if body.export_defaults is not None:
        data["export_defaults"] = body.export_defaults.model_dump(exclude_none=True)

    rewrite_record(entity_path, yaml.safe_dump(data, sort_keys=False, allow_unicode=True), data.get("id"))

    reel_id = (data.get("reel") or {}).get("id", "")
    return AnimationDirectionSummary(id=direction_id, name=str(data.get("name") or direction_id), reel_id=reel_id)


def compile_reel_for_animation(reel_id: str) -> AnimationCompileResult:
    """Run the exact same `compile_reel()` entry point `forge reel
    compile` and `CompileReelsStage` use -- Animation Studio never
    builds its own copy of the Book->Reel resolution/timing logic, it
    only ever consumes what this already-governed pipeline writes."""

    model = CanonicalKnowledgeModel.build_from_root(_knowledge_root())

    try:
        result = _compile_reel(query=model.query, reel_id=reel_id, output_root=_reels_root())
    except ReelCompositionError as error:
        raise AnimationStudioReelNotFoundError(str(error)) from error

    reel_directory = _reels_root() / reel_id
    artifact_paths = [str(path.relative_to(reel_directory)) for path in result.written_paths]

    return AnimationCompileResult(
        reel_id=result.reel_id,
        success=result.success,
        frame_count=result.frame_count,
        diagnostics=[
            DirectionDiagnostic(severity=d.severity.value, code=d.code, message=d.message)
            for d in result.diagnostics
        ],
        artifact_paths=artifact_paths,
    )


def get_reel_continuity_report(reel_id: str) -> ReelContinuityReportResponse:
    """v1.16.0 -- "Character Identity Consistency for Production".
    Reel-wide Character Identity Continuity: resolves the Reel via the
    exact same `resolve_reel()` `forge reel compile`/`compile_reel_for_
    animation()` above already use (never a second, competing Book->
    Scene walk), reads each resolved page's own published
    `ArtworkTake.identity_evaluation` block (already written by the
    artwork pipeline's own automatic post-generation evaluation, or by
    `evaluate_take_identity()` -- never recomputed here), and rolls
    every page's status up into one Reel-wide status via
    `_CONTINUITY_STATUS_RANK`'s worst-status-wins precedence."""

    model = CanonicalKnowledgeModel.build_from_root(_knowledge_root())

    try:
        resolved = resolve_reel(reel_id, model.query)
    except ReelCompositionError as error:
        raise AnimationStudioReelNotFoundError(str(error)) from error

    pages: list[ScenePageContinuityStatus] = []
    for resolved_page in resolved.pages:
        page = resolved_page.page
        scene = page.scene
        take = page.artwork_take

        identity_evaluation = (take.get("identity_evaluation") or {}) if take is not None else {}
        page_status = str(identity_evaluation.get("status") or "skipped")

        pages.append(
            ScenePageContinuityStatus(
                page_id=page.book_page.id,
                scene_id=scene.id if scene is not None else None,
                scene_name=(scene.get("name") or scene.id) if scene is not None else None,
                take_id=take.id if take is not None else None,
                status=page_status,
                identity_evaluation=identity_evaluation,
            )
        )

    overall_status = "skipped"
    for page_status_entry in pages:
        if _CONTINUITY_STATUS_RANK.get(page_status_entry.status, 0) > _CONTINUITY_STATUS_RANK.get(
            overall_status, 0
        ):
            overall_status = page_status_entry.status

    return ReelContinuityReportResponse(reel_id=reel_id, status=overall_status, pages=pages)


def _resolve(direction_id: str):
    model = CanonicalKnowledgeModel.build_from_root(_knowledge_root())
    try:
        return model, resolve_animation(
            direction_id,
            query=model.query,
            compiled_root=_reels_root(),
            music_root=_music_root(),
        )
    except AnimationResolutionError as error:
        message = str(error)
        if "has not been compiled" in message:
            raise AnimationStudioNotCompiledError(message) from error
        raise AnimationStudioDirectionNotFoundError(message) from error


def preview_direction(direction_id: str) -> AnimationPreviewResult:
    """Resolve `direction_id` against its Reel's compiled manifest --
    readiness diagnostics plus the exact per-frame camera plan and
    global settings an export would use -- without rendering any
    video. "No export required" to see what a direction will
    produce."""

    _, resolved = _resolve(direction_id)
    cfg = resolved.export_config

    frames = resolved.manifest.get("frames") or []
    preview_frames = [
        PreviewFrame(
            frame_number=frame["frame_number"],
            title=str(frame.get("title") or ""),
            camera_mode=cfg.frame_camera.get(
                frame["frame_number"], "zoom_in" if cfg.ken_burns else "static"
            ),
            # v1.19.0 -- straight off this same manifest frame dict
            # (`reel.manifest.build_manifest()`'s own `duration_ms`/
            # `duration_source`/`caption_text` keys), never recomputed.
            duration_ms=int(frame.get("duration_ms") or 0),
            duration_source=str(frame.get("duration_source") or "default"),
            caption_text=str(frame.get("caption_text") or ""),
            # v1.21.0 -- straight off this same manifest frame dict,
            # same as the three fields above.
            voice_take_id=frame.get("voice_take_id") or None,
            # v1.22.0 -- the exact same per-frame resolution
            # `export_reel_mp4()` itself uses (`_resolve_caption_
            # position()` -- real per-frame override if
            # `animation.resolver`'s Auto mode set one, else the
            # direction's own resolved global position), so Studio
            # preview and a real export can never disagree.
            caption_position=_resolve_caption_position(cfg, frame["frame_number"]),
        )
        for frame in frames
    ]

    return AnimationPreviewResult(
        reel_id=resolved.reel_id,
        animation_direction_id=resolved.animation_direction_id,
        ready=resolved.ready,
        readiness=[
            DirectionDiagnostic(severity=d.severity.value, code=d.code, message=d.message)
            for d in resolved.readiness
        ],
        frames=preview_frames,
        intro_title=cfg.intro_title,
        outro_title=cfg.outro_title,
        credits_lines=list(cfg.credits_lines),
        music_path=str(cfg.music_path) if cfg.music_path else None,
        transition_type=cfg.transition_type,
        transition_s=cfg.transition_s,
    )


def export_direction(direction_id: str) -> AnimationExportResult:
    """Export -> Recompile Reel -> Resolve Direction -> Render MP4.
    The same `export_reel_mp4()` the CLI's `forge animation export`
    calls -- this service never builds an ffmpeg command itself.

    v1.18.4 -- always recompiles the Reel immediately before
    resolving/rendering. `_resolve()` -> `resolve_animation()` only
    ever *reads* whatever `manifest.json`/`assets/` a Reel's *last*
    "Compile Reel" click left on disk; `reel.pipeline.compile_reel()`
    COPIES each frame's currently-published Artwork/Voice bytes into
    `assets/` at compile time, so that snapshot silently goes stale
    the moment a producer publishes new Artwork afterward without
    remembering to recompile. Exporting against a stale snapshot
    rendered a video whose frames didn't match what the Studio's own
    live-resolved Storyboard/Frame Preview panels were already
    showing -- "export MP4 does not show the updated images." A
    recompile is a byte-copy plus a JSON write, not a video encode --
    unconditionally paying that small, deterministic cost here
    guarantees every export reflects current Canon, matching the
    "Export -> Resolve Reel -> ..." step the module's own docstring
    already promises (a resolve that only reads whatever happens to
    be on disk was never actually resolving the Reel fresh)."""

    model = CanonicalKnowledgeModel.build_from_root(_knowledge_root())
    direction = model.query.get(direction_id)
    if direction is None or direction.type != "AnimationDirection":
        raise AnimationStudioDirectionNotFoundError(
            f"no AnimationDirection found with id '{direction_id}'"
        )
    reel_pointer = direction.get("reel") or {}
    reel_id = reel_pointer.get("id") if isinstance(reel_pointer, dict) else None
    if not reel_id:
        raise AnimationStudioDirectionNotFoundError(
            f"AnimationDirection '{direction_id}' has no 'reel' pointer"
        )

    try:
        _compile_reel(query=model.query, reel_id=reel_id, output_root=_reels_root())
    except ReelCompositionError as error:
        raise AnimationStudioReelNotFoundError(str(error)) from error

    _, resolved = _resolve(direction_id)

    if not resolved.ready:
        raise AnimationStudioNotReadyError(
            [
                DirectionDiagnostic(severity=d.severity.value, code=d.code, message=d.message)
                for d in resolved.readiness
                if d.severity.value == "ERROR"
            ]
        )

    output_path = _reels_root() / resolved.reel_id / "animations" / f"{direction_id}.mp4"

    try:
        result = export_reel_mp4(
            resolved.manifest,
            assets_root=resolved.assets_root,
            output_path=output_path,
            config=resolved.export_config,
        )
    except ReelExportError as error:
        raise RuntimeError(str(error)) from error

    return AnimationExportResult(
        reel_id=result.reel_id,
        animation_direction_id=direction_id,
        output_path=str(output_path.relative_to(_reels_root() / resolved.reel_id)),
        frame_count=result.frame_count,
        duration_seconds=result.duration_seconds,
        file_size_bytes=result.file_size_bytes,
        diagnostics=[
            DirectionDiagnostic(severity=d.severity.value, code=d.code, message=d.message)
            for d in result.diagnostics
        ],
    )


_MEDIA_TYPES: dict[str, str] = {
    ".mp4": "video/mp4",
    ".json": "application/json",
}


def resolve_artifact(reel_id: str, artifact_path: str) -> tuple[Path, str]:
    """Serve one rendered artifact under this reel's own
    `build/reels/<reel_id>/` directory -- the exact same defensive
    path-traversal-guarded shape `book_studio_service.resolve_artifact`
    already established, applied to Animation Studio's own output
    (`animations/<direction_id>.mp4`)."""

    reel_directory = (_reels_root() / reel_id).resolve()
    requested = (reel_directory / artifact_path).resolve()

    try:
        requested.relative_to(reel_directory)
    except ValueError as error:
        raise AnimationStudioPathTraversalError(
            f"'{artifact_path}' resolves outside reel '{reel_id}''s own build directory."
        ) from error

    if not requested.is_file():
        raise AnimationStudioArtifactNotFoundError(
            f"No artifact '{artifact_path}' found for reel '{reel_id}'."
        )

    media_type = _MEDIA_TYPES.get(requested.suffix.lower(), "application/octet-stream")
    return requested, media_type
