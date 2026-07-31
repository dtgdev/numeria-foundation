"""Request/response models for `/api/animation-studio` (v0.84.0 --
"Animation Studio Foundation").

Every `AnimationDirection` entity itself (id/name/camera_plan/
transition_plan/caption/music/title_cards/export_defaults) is already
fully visible client-side through the entity graph `useStudio()`
loads once for the whole app -- the same "no new read endpoint needed,
the graph already has it" shape `book_studio`'s own models module
docstring established at v0.71.0. This module adds only what the
client graph genuinely can't produce on its own: creating/editing a
direction's authored blocks, resolving one against its Reel's compiled
manifest (readiness + the resolved per-frame plan), and actually
rendering an MP4.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class DirectionDiagnostic(BaseModel):
    severity: str
    code: str
    message: str


class AnimationDirectionSummary(BaseModel):
    id: str
    name: str
    reel_id: str


# ------------------------------------------------------------- authoring


class CameraPlanEntry(BaseModel):
    frame: int
    mode: str
    zoom: float | None = None


class TransitionPlanEntry(BaseModel):
    after_frame: int
    type: str
    duration_s: float | None = None


class CaptionSettings(BaseModel):
    position: str | None = None
    fontsize: int | None = None
    fade_s: float | None = None
    safe_margin: float | None = None


class MusicSettings(BaseModel):
    path: str | None = None
    volume: float | None = None
    fade_in_s: float | None = None
    fade_out_s: float | None = None


class TitleCardSettings(BaseModel):
    intro_title: str | None = None
    intro_duration_s: float | None = None
    outro_title: str | None = None
    outro_duration_s: float | None = None
    credits_lines: list[str] | None = None
    credits_duration_s: float | None = None


class ExportDefaults(BaseModel):
    width: int | None = None
    height: int | None = None
    fps: int | None = None
    crf: int | None = None
    preset: str | None = None
    transition_type: str | None = None
    transition_s: float | None = None


class AnimationDirectionCreateRequest(BaseModel):
    name: str | None = None


class AnimationDirectionUpdateRequest(BaseModel):
    """Each provided block *replaces* that block entirely; an omitted
    (`None`) block is left untouched. Matches how a React Inspector
    naturally submits "the whole current state of the panel I just
    edited," rather than the CLI's per-flag upsert semantics."""

    name: str | None = None
    camera_plan: list[CameraPlanEntry] | None = None
    transition_plan: list[TransitionPlanEntry] | None = None
    caption: CaptionSettings | None = None
    music: MusicSettings | None = None
    title_cards: TitleCardSettings | None = None
    export_defaults: ExportDefaults | None = None


# ------------------------------------------------------------- compile/preview/export


class AnimationCompileResult(BaseModel):
    reel_id: str
    success: bool
    frame_count: int = 0
    diagnostics: list[DirectionDiagnostic] = Field(default_factory=list)
    artifact_paths: list[str] = Field(default_factory=list)


class PreviewFrame(BaseModel):
    frame_number: int
    title: str
    camera_mode: str
    # v1.19.0 -- "Timeline-Centric Redesign". These three fields
    # already existed on every compiled Reel's own `manifest.json`
    # (`reel.manifest.build_manifest()`'s `duration_ms`/
    # `duration_source`/`caption_text` -- see `TimelineFrame`) but were
    # never threaded through `preview_direction()` into this response,
    # so the Studio had no real per-frame timing to build an animatic
    # (sequenced-image) player against. `duration_source` is exactly
    # `TimelineFrame.duration_source`'s own value ("voice" when a
    # frame's length comes from its own narration take's real runtime,
    # "fallback" when no voice take -- a fixed default length -- see
    # `reel.timing`) -- surfaced as-is, never recomputed here.
    duration_ms: int = 0
    duration_source: str = "fallback"
    caption_text: str = ""
    # v1.21.0 -- "Narration Playback". Same story as the three fields
    # above: `voice_take_id` already exists on every compiled Reel's
    # manifest frame dict (`reel.manifest.build_manifest()` -- see
    # `voice_asset_path()`), straight off `TimelineFrame.voice_take_id`,
    # but was never surfaced here. This is the one piece of data the
    # Animatic Player needs to build a real `mediaUrl("voice-take", id)`
    # audio source per frame -- `None` when this frame has no voice
    # take (e.g. `duration_source == "fallback"`), never a guessed id.
    voice_take_id: str | None = None
    # v1.22.0 -- "Caption Safe Zone". The *effective*, already-resolved
    # caption position for this exact frame -- never the raw
    # `ExportConfig.caption_position` (which can literally be the
    # placeholder string `"auto"`) and never recomputed independently
    # of export. This is `numeria_forge.reel.export.
    # _resolve_caption_position()`'s own return value, the identical
    # helper `export_reel_mp4()` itself calls per frame -- so the
    # Animatic Player and a real MP4 export can never disagree on
    # where a caption lands for this frame.
    caption_position: str = "bottom-safe"


class AnimationPreviewResult(BaseModel):
    reel_id: str
    animation_direction_id: str
    ready: bool
    readiness: list[DirectionDiagnostic] = Field(default_factory=list)
    frames: list[PreviewFrame] = Field(default_factory=list)
    intro_title: str | None = None
    outro_title: str | None = None
    credits_lines: list[str] = Field(default_factory=list)
    music_path: str | None = None
    transition_type: str = "fade"
    transition_s: float = 0.5


class AnimationExportResult(BaseModel):
    reel_id: str
    animation_direction_id: str
    output_path: str
    frame_count: int
    duration_seconds: float
    file_size_bytes: int
    diagnostics: list[DirectionDiagnostic] = Field(default_factory=list)


class ScenePageContinuityStatus(BaseModel):
    """v1.16.0 -- "Character Identity Consistency for Production". One
    Reel page's own Character Identity Continuity standing -- the
    published `ArtworkTake` that page actually uses, and whatever
    `identity_evaluation:` block that take carries (empty `{}` if the
    take predates v1.16.0 or no CharacterContinuityProfile evaluated
    it). `status` mirrors the take's own rollup
    `ContinuityReport.status` (`"skipped"` when no take is published
    for this page at all -- not a failure, just nothing to report)."""

    page_id: str
    scene_id: str | None = None
    scene_name: str | None = None
    take_id: str | None = None
    status: str = "skipped"
    identity_evaluation: dict = Field(default_factory=dict)


class ReelContinuityReportResponse(BaseModel):
    """v1.16.0's own Reel-wide continuity report: one
    `ScenePageContinuityStatus` per resolved page, plus an overall
    rollup `status` -- the worst status among all pages, with
    `"failed"`/`"evaluation_error"` outranking `"needs_review"`
    outranking `"overridden"` outranking `"passed"` outranking
    `"skipped"` (an empty Reel, or a Reel where every page has nothing
    to evaluate, rolls up to `"skipped"`, never treated as a
    failure)."""

    reel_id: str
    status: str = "skipped"
    pages: list[ScenePageContinuityStatus] = Field(default_factory=list)
