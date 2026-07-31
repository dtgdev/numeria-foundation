"""`resolve_animation()` -- Animation Studio Foundation's (v0.84.0) one
translation step: a governed `AnimationDirection` entity plus its Reel's
already-compiled `manifest.json`/`assets/` (written by `reel.pipeline.
compile_reel()`) become a `ResolvedAnimationManifest`, ready for
`reel.export.export_reel_mp4()`.

    Reel -> `forge reel compile` -> manifest.json + assets/
         -> AnimationDirection (Canon: camera_plan, transition_plan,
            caption, music, title_cards, export_defaults)
         -> resolve_animation()
         -> ResolvedAnimationManifest
         -> export_reel_mp4() / a future live-preview renderer

This is the one place an AnimationDirection's authored fields get
turned into an `ExportConfig` -- the exporter itself stays exactly what
v0.76.0/v0.77.0 already built, a mechanical consumer of `ExportConfig`
fields with no idea an "AnimationDirection" exists. Per the spec this
release implements: "Animation Studio never edits the Canon directly...
Export -> Resolve Reel -> Resolve Direction -> Render MP4. It never
builds FFmpeg commands itself" -- this module is "Resolve Direction."

Per-scene camera (`camera_plan`) and per-join transitions
(`transition_plan`) translate directly into `ExportConfig.frame_camera`/
`transition_overrides` (both keyed by concepts export.py already
understands mechanically). Music/title-cards stay *global* settings in
v1 (see docs/architecture/ANIMATION_STUDIO.md's "Is/Isn't" section for
why) -- they map onto `ExportConfig` fields that already existed before
this release.

Caption position (v1.22.0, "Caption Safe Zone") can be per-frame: an
authored `caption.position` of `"auto"` is resolved here, once, into a
real `ExportConfig.frame_caption_position` dict -- one entry per frame
whose own `ArtworkTake` has a `composition_bible_id` with a usable
`text_safe_area`, straight off the governed `CompositionBible`
Canon vocabulary (`composition/vocabulary.py`'s `text_safe_area`
field), never a guessed subject bounding box. This is the one place
that computation happens; both `reel.export.export_reel_mp4()` and the
Studio's `animation_studio_service.preview_direction()` consume the
same resolved dict, so Studio preview and real export can never
diverge on where a caption lands. See docs/architecture/
CAPTION_SAFE_ZONE.md.
"""

from __future__ import annotations

import json
from pathlib import Path

from numeria_forge.animation.models import AnimationResolutionError, ResolvedAnimationManifest
from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.knowledge.query import KnowledgeQuery
from numeria_forge.reel.export import (
    DEFAULT_CAPTION_FADE_S,
    DEFAULT_CAPTION_FONTSIZE,
    DEFAULT_CREDITS_S,
    DEFAULT_CRF,
    DEFAULT_FPS,
    DEFAULT_HEIGHT,
    DEFAULT_MUSIC_FADE_S,
    DEFAULT_MUSIC_VOLUME,
    DEFAULT_PRESET,
    DEFAULT_SAFE_TITLE_MARGIN,
    DEFAULT_TITLE_CARD_S,
    DEFAULT_TRANSITION_S,
    DEFAULT_TRANSITION_TYPE,
    DEFAULT_WIDTH,
    ExportConfig,
)


# v1.22.0 -- "Caption Safe Zone" Auto mode. Maps a CompositionBible's
# governed `text_safe_area` vocabulary value (`composition/
# vocabulary.py`'s `SINGLE_SELECT_VOCABULARY["text_safe_area"]`, 7
# real values) onto a concrete caption position. Only the values that
# say something meaningful about *vertical* caption placement get an
# entry -- "none" and left/right-only distinctions the vocabulary
# doesn't currently make don't override anything, so the frame falls
# back to "bottom-safe" (still the safe-zone treatment) rather than a
# fabricated guess.
_TEXT_SAFE_AREA_TO_CAPTION_POSITION: dict[str, str] = {
    "top_band": "top",
    "upper_left": "top",
    "upper_right": "top",
    "bottom_band": "bottom-safe",
    "lower_left": "bottom-safe",
    "lower_right": "bottom-safe",
}


def _err(code: str, message: str) -> Diagnostic:
    return Diagnostic(severity=Severity.ERROR, code=code, message=message)


def _warn(code: str, message: str) -> Diagnostic:
    return Diagnostic(severity=Severity.WARNING, code=code, message=message)


def _info(code: str, message: str) -> Diagnostic:
    return Diagnostic(severity=Severity.INFO, code=code, message=message)


def _join_index_after_frame(after_frame: int, *, has_intro: bool) -> int:
    """Translate an authored "the join right after story frame N"
    (`transition_plan[i].after_frame`) into the 1-based join index
    `export._stitch_clips()` iterates over internally, where clip 0 is
    the intro title card if one is configured, clips
    [offset .. offset+N-1] are the real frames in order, and any
    outro/credits cards follow. Deliberately scoped to frame-to-frame
    joins only, matching v1's "per-scene transitions" framing -- the
    intro->frame-1, frame-N->outro, and outro->credits joins always
    use the direction's global `export_defaults.transition_type`/
    `transition_s` instead, never a per-scene override."""

    offset = 1 if has_intro else 0
    return after_frame + offset


def resolve_animation(
    animation_direction_id: str,
    *,
    query: KnowledgeQuery,
    compiled_root: Path,
    music_root: Path | None = None,
) -> ResolvedAnimationManifest:
    """Resolve `animation_direction_id` against its Reel's already-
    compiled output under `compiled_root/<reel_id>/`. Raises
    `AnimationResolutionError` for anything that prevents even
    attempting resolution (unknown direction, broken `reel` pointer,
    an uncompiled Reel); returns a `ResolvedAnimationManifest` with a
    populated `readiness` tuple otherwise -- readiness problems
    (missing music, no credits, a frame missing its artwork asset)
    are diagnostics on the result, not exceptions, the same
    "resolution succeeds, diagnostics describe what's wrong"
    convention `resolve_reel()` already established.

    This function never compiles a Reel itself and never re-resolves
    the Book graph -- it only reads the Canon `AnimationDirection`
    entity (for its own authored fields) and the Reel's already-
    written `manifest.json`/`assets/` on disk, mirroring
    `export_reel_mp4()`'s own hard "manifest-in" constraint one layer
    up.
    """

    direction = query.get(animation_direction_id)
    if direction is None or direction.type != "AnimationDirection":
        raise AnimationResolutionError(
            f"no AnimationDirection found with id '{animation_direction_id}'"
        )

    reel_pointer = direction.get("reel") or {}
    reel_id = reel_pointer.get("id") if isinstance(reel_pointer, dict) else None
    if not reel_id:
        raise AnimationResolutionError(
            f"AnimationDirection '{animation_direction_id}' has no 'reel' pointer"
        )

    reel = query.get(reel_id)
    if reel is None or reel.type != "Reel":
        raise AnimationResolutionError(
            f"AnimationDirection '{animation_direction_id}' points at reel "
            f"'{reel_id}', which does not resolve to a Reel entity"
        )

    readiness: list[Diagnostic] = []

    owning_reels = query.related(direction.id, "HAS_ANIMATION_DIRECTION", direction="incoming")
    if not any(owner.id == reel_id for owner in owning_reels):
        readiness.append(
            _err(
                "animation.reel-direction-mismatch",
                f"AnimationDirection '{animation_direction_id}' points at Reel "
                f"'{reel_id}' via its 'reel' field, but has no "
                "HAS_ANIMATION_DIRECTION edge from that reel",
            )
        )

    # `assets_root` is the reel's own compiled directory, NOT a
    # nested `.../assets/` subdirectory -- `manifest.json`'s own
    # `artwork_asset`/`voice_asset` fields already embed the
    # `assets/artwork/...`/`assets/voice/...` prefix (see
    # `reel.manifest.artwork_asset_path`/`voice_asset_path`), so
    # `export_reel_mp4()` joins them directly against this root, the
    # same `assets_root=reel_dir` shape `forge reel export`'s own CLI
    # command already uses.
    reel_directory = compiled_root / reel_id
    manifest_path = reel_directory / "manifest.json"
    assets_root = reel_directory
    if not manifest_path.is_file():
        raise AnimationResolutionError(
            f"reel '{reel_id}' has not been compiled -- run "
            f"`forge reel compile {reel_id}` before resolving an "
            "AnimationDirection against it"
        )

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    frames = manifest.get("frames") or []

    # -- readiness diagnostics: "Exactly like compile diagnostics" --
    if not frames:
        readiness.append(_err("animation.no-frames", f"Reel '{reel_id}' has no frames to animate"))
    else:
        readiness.append(_info("animation.story-ready", "Story: ready"))

        missing_artwork = [
            f["frame_number"] for f in frames if not (assets_root / f["artwork_asset"]).is_file()
        ]
        if missing_artwork:
            readiness.append(
                _err(
                    "animation.missing-artwork",
                    f"{len(missing_artwork)} frame(s) missing an artwork asset "
                    f"on disk: frame(s) {missing_artwork}",
                )
            )
        else:
            readiness.append(_info("animation.artwork-ready", "Artwork: ready"))

        voiced_frames = [f for f in frames if f.get("voice_asset")]
        if not voiced_frames:
            readiness.append(
                _warn(
                    "animation.missing-voice",
                    "Voice: no narrated frames -- every frame will play "
                    "silent, fallback-paced",
                )
            )
        else:
            missing_voice = [
                f["frame_number"] for f in voiced_frames if not (assets_root / f["voice_asset"]).is_file()
            ]
            if missing_voice:
                readiness.append(
                    _err(
                        "animation.missing-voice-asset",
                        f"{len(missing_voice)} frame(s) reference a voice asset "
                        f"missing on disk: frame(s) {missing_voice}",
                    )
                )
            else:
                readiness.append(_info("animation.voice-ready", "Voice: ready"))

    # -- translate authored fields into an ExportConfig --
    camera_plan = direction.get("camera_plan") or []
    frame_camera: dict[int, str] = {}
    frame_camera_zoom: dict[int, float] = {}
    for entry in camera_plan:
        frame_number = entry.get("frame")
        mode = entry.get("mode")
        if frame_number is None or not mode:
            continue
        frame_camera[int(frame_number)] = str(mode)
        if entry.get("zoom") is not None:
            frame_camera_zoom[int(frame_number)] = float(entry["zoom"])

    export_defaults = direction.get("export_defaults") or {}
    title_cards = direction.get("title_cards") or {}
    caption = direction.get("caption") or {}
    music = direction.get("music") or {}

    intro_title = title_cards.get("intro_title") or None
    has_intro = bool(intro_title)

    transition_plan = direction.get("transition_plan") or []
    transition_overrides: dict[int, tuple[str, float]] = {}
    global_transition_type = str(export_defaults.get("transition_type", DEFAULT_TRANSITION_TYPE))
    global_transition_s = float(export_defaults.get("transition_s", DEFAULT_TRANSITION_S))
    for entry in transition_plan:
        after_frame = entry.get("after_frame")
        transition_type = entry.get("type")
        if after_frame is None or not transition_type:
            continue
        join_index = _join_index_after_frame(int(after_frame), has_intro=has_intro)
        duration_s = float(entry.get("duration_s", global_transition_s))
        transition_overrides[join_index] = (str(transition_type), duration_s)

    music_path_raw = music.get("path") or None
    music_path: Path | None = None
    if music_path_raw:
        candidate = Path(music_path_raw)
        if not candidate.is_absolute() and music_root is not None:
            candidate = music_root / candidate
        if candidate.is_file():
            music_path = candidate
            readiness.append(_info("animation.music-ready", "Music: ready"))
        else:
            readiness.append(
                _warn(
                    "animation.missing-music",
                    f"Music: configured track not found on disk "
                    f"({music_path_raw}) -- exporting without background music",
                )
            )
    else:
        readiness.append(_warn("animation.missing-music", "Music: none configured"))

    credits_lines = tuple(title_cards.get("credits_lines") or ())
    if credits_lines:
        readiness.append(_info("animation.credits-ready", "Credits: ready"))
    else:
        readiness.append(_warn("animation.missing-credits", "Credits: none configured"))

    # v1.22.0 -- "Caption Safe Zone" Auto mode. Only computed when the
    # authored caption position really is "auto" -- for every other
    # value (including the new "bottom-safe" default) this dict stays
    # empty, so `_resolve_caption_position()` in export.py falls
    # straight through to the global `caption_position` unchanged,
    # exactly as before this feature existed.
    frame_caption_position: dict[int, str] = {}
    resolved_caption_position = str(caption.get("position", "bottom-safe"))
    if resolved_caption_position == "auto":
        for frame in frames:
            frame_number = frame.get("frame_number")
            composition_bible_id = frame.get("composition_bible_id")
            if frame_number is None or not composition_bible_id:
                continue
            bible_entity = query.get(str(composition_bible_id))
            if bible_entity is None or bible_entity.type != "CompositionBible":
                continue
            text_safe_area = bible_entity.get("text_safe_area")
            mapped = _TEXT_SAFE_AREA_TO_CAPTION_POSITION.get(str(text_safe_area or ""))
            if mapped:
                frame_caption_position[int(frame_number)] = mapped

    export_config = ExportConfig(
        width=int(export_defaults.get("width", DEFAULT_WIDTH)),
        height=int(export_defaults.get("height", DEFAULT_HEIGHT)),
        fps=int(export_defaults.get("fps", DEFAULT_FPS)),
        crf=int(export_defaults.get("crf", DEFAULT_CRF)),
        preset=str(export_defaults.get("preset", DEFAULT_PRESET)),
        transition_s=global_transition_s,
        transition_type=global_transition_type,
        caption_fontsize=int(caption.get("fontsize", DEFAULT_CAPTION_FONTSIZE)),
        caption_fade_s=float(caption.get("fade_s", DEFAULT_CAPTION_FADE_S)),
        caption_position=resolved_caption_position,
        safe_title_margin=float(caption.get("safe_margin", DEFAULT_SAFE_TITLE_MARGIN)),
        frame_camera=frame_camera,
        frame_camera_zoom=frame_camera_zoom,
        frame_caption_position=frame_caption_position,
        transition_overrides=transition_overrides,
        intro_title=intro_title,
        intro_duration_s=float(title_cards.get("intro_duration_s", DEFAULT_TITLE_CARD_S)),
        outro_title=title_cards.get("outro_title") or None,
        outro_duration_s=float(title_cards.get("outro_duration_s", DEFAULT_TITLE_CARD_S)),
        credits_lines=credits_lines,
        credits_duration_s=float(title_cards.get("credits_duration_s", DEFAULT_CREDITS_S)),
        music_path=music_path,
        music_volume=float(music.get("volume", DEFAULT_MUSIC_VOLUME)),
        music_fade_s=float(music.get("fade_in_s", DEFAULT_MUSIC_FADE_S)),
    )

    return ResolvedAnimationManifest(
        reel_id=reel_id,
        animation_direction_id=animation_direction_id,
        manifest=manifest,
        assets_root=assets_root,
        export_config=export_config,
        readiness=tuple(readiness),
    )
