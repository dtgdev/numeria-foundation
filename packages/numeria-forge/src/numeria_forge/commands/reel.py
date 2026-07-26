"""`forge reel` -- the v0.75.0 ("Reel Composition Pipeline") CLI
surface: compile a Reel's timed frames into `build/reels/<id>/`
(HTML + manifest.json), or inspect a Reel's resolved timeline without
writing anything. Mirrors `forge book`'s shape exactly -- thin CLI
wrapper over a package (`numeria_forge.reel`) that does the real
work, so nothing here has business logic of its own. No separate
`forge reel validate`: unlike Book Composition's five *opt-in
advisory* validators, a Reel has nothing beyond what `resolve_reel()`
(itself just `resolve_book()` plus one optional voice-take lookup)
already checks build-blocking, so `inspect` surfacing the same
diagnostics `compile` would enforce is the whole story.

    forge reel compile   -- resolve, time, render, and write one
                             Reel to build/reels/<id>/
    forge reel inspect   -- resolve_reel() + build_timeline() only, no
                             writes -- see every frame's real timing
                             before compiling
    forge reel export    -- v0.76.0: compile an already-written
                             manifest.json + assets/ into a publishable
                             MP4 (ReelExporter). Never touches Canon --
                             requires `forge reel compile` to have run
                             first, and reads only what it wrote.
"""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

from numeria_forge.commands._shared import resolve_knowledge_root

console = Console()

reel_app = typer.Typer(
    help="Compile and inspect governed Reels (timed Book playback).",
    no_args_is_help=True,
)

PATH_HELP = (
    "Foundation root (containing numeria.yaml), a directory containing "
    "knowledge/, or a knowledge root itself. Defaults to the current "
    "directory."
)


def _knowledge_root(path: Path | None) -> Path:
    target = path if path is not None else Path.cwd()
    return resolve_knowledge_root(target)


def _diagnostic_dict(diagnostic) -> dict:
    return {
        "severity": diagnostic.severity.value,
        "code": diagnostic.code,
        "message": diagnostic.message,
        "location": str(diagnostic.location) if diagnostic.location else None,
    }


def _print_diagnostics(diagnostics) -> None:
    from numeria_forge.diagnostics import Severity

    for diagnostic in diagnostics:
        color = "red" if diagnostic.severity == Severity.ERROR else "yellow"
        console.print(
            f"  [bold {color}]{diagnostic.severity.value}[/bold {color}] "
            f"{diagnostic.code}: {diagnostic.message}"
        )


# --------------------------------------------------------------- compile


@reel_app.command("compile")
def compile_command(
    reel_id: str = typer.Argument(..., help="The Reel id, e.g. NUM-REEL-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    output: Path = typer.Option(
        None,
        "--output",
        help="Output root for build/reels/. Defaults to <knowledge_root>/../build/reels.",
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Resolve REEL_ID's underlying Book, compute real per-frame
    timing from published voice takes, and write `reel.html` and
    `manifest.json` (plus copied artwork/voice assets) to
    `build/reels/REEL_ID/`. Fails (exit code 1) if the underlying Book
    has any ERROR-severity diagnostic -- matches `CompileReelsStage`'s
    own compiler-time behavior exactly, since both call the same
    `compile_reel()`."""

    from numeria_forge.knowledge import CanonicalKnowledgeModel
    from numeria_forge.reel import ReelCompositionError, compile_reel

    knowledge_root = _knowledge_root(path)
    output_root = output if output is not None else knowledge_root.parent / "build" / "reels"

    model = CanonicalKnowledgeModel.build_from_root(knowledge_root)

    try:
        result = compile_reel(
            query=model.query, reel_id=reel_id, output_root=output_root
        )
    except ReelCompositionError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    if as_json:
        console.print_json(
            data={
                "reel_id": result.reel_id,
                "success": result.success,
                "frame_count": result.frame_count,
                "diagnostics": [_diagnostic_dict(d) for d in result.diagnostics],
                "written_paths": [str(p) for p in result.written_paths],
            }
        )
        if not result.success:
            raise typer.Exit(code=1)
        return

    if result.success:
        console.print(
            f"[bold green]Compiled[/bold green] {result.reel_id} -- "
            f"{result.frame_count} frame(s), {len(result.written_paths)} file(s) written"
        )
    else:
        console.print(f"[bold red]Failed to compile[/bold red] {result.reel_id}")

    if result.diagnostics:
        console.print()
        console.print(f"[bold]{len(result.diagnostics)} diagnostic(s)[/bold]")
        _print_diagnostics(result.diagnostics)

    if not result.success:
        raise typer.Exit(code=1)


# --------------------------------------------------------------- inspect


@reel_app.command("inspect")
def inspect_command(
    reel_id: str = typer.Argument(..., help="The Reel id, e.g. NUM-REEL-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Resolve REEL_ID and compute its real timeline, but write
    nothing to disk -- see every frame's timing/voice/artwork
    resolution and every diagnostic before compiling."""

    from numeria_forge.knowledge import CanonicalKnowledgeModel
    from numeria_forge.reel import ReelCompositionError, build_timeline, resolve_reel

    knowledge_root = _knowledge_root(path)
    model = CanonicalKnowledgeModel.build_from_root(knowledge_root)

    try:
        resolved = resolve_reel(reel_id, model.query)
    except ReelCompositionError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    timeline = build_timeline(resolved)

    if as_json:
        console.print_json(
            data={
                "reel_id": timeline.reel_id,
                "book_id": timeline.book_id,
                "title": timeline.title,
                "total_duration_ms": timeline.total_duration_ms,
                "frames": [
                    {
                        "frame_number": frame.frame_number,
                        "start_ms": frame.start_ms,
                        "duration_ms": frame.duration_ms,
                        "duration_source": frame.duration_source,
                        "scene_id": frame.scene_id,
                        "title": frame.title,
                        "artwork_take_id": frame.artwork_take_id,
                        "voice_take_id": frame.voice_take_id,
                    }
                    for frame in timeline.frames
                ],
                "diagnostics": [_diagnostic_dict(d) for d in timeline.diagnostics],
            }
        )
        return

    console.print(f"[bold]{timeline.reel_id}[/bold] -- {timeline.title}")
    console.print(f"  book: {timeline.book_id}")
    console.print(f"  {len(timeline.frames)} frame(s), total {timeline.total_duration_ms / 1000:.1f}s")
    console.print()

    for frame in timeline.frames:
        voice = f"voiced ({frame.voice_take_id})" if frame.voice_take_id else "fallback timing"
        console.print(
            f"  frame {frame.frame_number}: {frame.title} -- "
            f"{frame.start_ms / 1000:.1f}s to {(frame.start_ms + frame.duration_ms) / 1000:.1f}s "
            f"({voice})"
        )

    if timeline.diagnostics:
        console.print()
        console.print(f"[bold]{len(timeline.diagnostics)} diagnostic(s)[/bold]")
        _print_diagnostics(timeline.diagnostics)


# --------------------------------------------------------------- export


@reel_app.command("export")
def export_command(
    reel_id: str = typer.Argument(..., help="The Reel id, e.g. NUM-REEL-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    reels_root: Path = typer.Option(
        None,
        "--reels-root",
        help=(
            "Root containing <reel_id>/manifest.json -- the same "
            "directory `forge reel compile --output` wrote to. "
            "Defaults to <knowledge_root>/../build/reels."
        ),
    ),
    output: Path = typer.Option(
        None,
        "--output",
        help="MP4 destination. Defaults to <reels-root>/<reel_id>/<reel_id>.mp4.",
    ),
    width: int = typer.Option(None, "--width", help="Output width in pixels."),
    height: int = typer.Option(None, "--height", help="Output height in pixels."),
    fps: int = typer.Option(None, "--fps", help="Output frame rate."),
    crf: int = typer.Option(None, "--crf", help="libx264 constant rate factor (lower = higher quality)."),
    transition: float = typer.Option(
        None, "--transition", help="Crossfade duration in seconds between adjacent frames."
    ),
    transition_type: str = typer.Option(
        None,
        "--transition-type",
        help=(
            "ffmpeg xfade transition name (v0.77.0): fade, dissolve, wipeleft, "
            "wiperight, circleopen, circleclose, slideleft, slideright, and "
            "many more -- see `ffmpeg -h filter=xfade` for the full list."
        ),
    ),
    ken_burns: bool = typer.Option(
        False,
        "--ken-burns",
        help="Slow pan-and-zoom on still artwork instead of a static letterboxed frame (v0.77.0).",
    ),
    caption_fade: float = typer.Option(
        None,
        "--caption-fade",
        help="Caption fade-in/fade-out duration in seconds; 0 or omitted keeps captions always-on (v0.77.0).",
    ),
    safe_title_margin: float = typer.Option(
        None,
        "--safe-title-margin",
        help=(
            "Fraction of the shorter output dimension kept clear of caption/title "
            "text on every edge, e.g. 0.08 for an 8%% safe-title margin (v0.77.0)."
        ),
    ),
    intro_title: str = typer.Option(
        None, "--intro-title", help="Text for an intro title card before the first frame (v0.77.0)."
    ),
    outro_title: str = typer.Option(
        None, "--outro-title", help="Text for an outro title card after the last frame (v0.77.0)."
    ),
    credits: list[str] = typer.Option(
        None,
        "--credits",
        help="One end-credits line; repeat for multiple lines, e.g. --credits 'Story: ...' --credits 'Voice: ...' (v0.77.0).",
    ),
    music: Path = typer.Option(
        None, "--music", help="Path to a background music track to mix under the narration (v0.77.0)."
    ),
    music_volume: float = typer.Option(
        None, "--music-volume", help="Relative background music volume, e.g. 0.2 (v0.77.0)."
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Compile an already-written Reel manifest (`manifest.json` +
    `assets/`, produced by `forge reel compile`) into a publishable
    MP4 -- still-image frames, narration audio, burned-in captions,
    and crossfade transitions, encoded deterministically via ffmpeg.

    This is the ReelExporter step of the chain:

        Canon -> CompileReelsStage -> canonical Reel manifest -> ReelExporter -> MP4

    It never resolves the Book graph: it reads only the manifest and
    asset files `forge reel compile` already wrote to disk. Run that
    command first if `manifest.json` does not exist yet.

    v0.77.0 ("Reel Polish") adds optional, deterministic presentation
    flags on top of the same manifest -- Ken Burns pan/zoom, fading
    captions, configurable transition types, intro/outro title cards,
    end credits, a background music bed, and safe-title text wrapping.
    None of these require re-running `forge reel compile`: they are
    rendering options applied during export, not new Canon content.
    """

    import json as json_module

    from numeria_forge.reel.export import ExportConfig, ReelExportError, export_reel_mp4

    knowledge_root = _knowledge_root(path)
    default_reels_root = knowledge_root.parent / "build" / "reels"
    reel_dir = (reels_root if reels_root is not None else default_reels_root) / reel_id
    manifest_path = reel_dir / "manifest.json"

    if not manifest_path.is_file():
        console.print(
            f"[bold red]Error:[/bold red] no manifest found at {manifest_path} -- "
            f"run `forge reel compile {reel_id}` first"
        )
        raise typer.Exit(code=1)

    manifest = json_module.loads(manifest_path.read_text())

    config_overrides = {}
    if width is not None:
        config_overrides["width"] = width
    if height is not None:
        config_overrides["height"] = height
    if fps is not None:
        config_overrides["fps"] = fps
    if crf is not None:
        config_overrides["crf"] = crf
    if transition is not None:
        config_overrides["transition_s"] = transition
    if transition_type is not None:
        config_overrides["transition_type"] = transition_type
    if ken_burns:
        config_overrides["ken_burns"] = True
    if caption_fade is not None:
        config_overrides["caption_fade_s"] = caption_fade
    if safe_title_margin is not None:
        config_overrides["safe_title_margin"] = safe_title_margin
    if intro_title is not None:
        config_overrides["intro_title"] = intro_title
    if outro_title is not None:
        config_overrides["outro_title"] = outro_title
    if credits:
        config_overrides["credits_lines"] = tuple(credits)
    if music is not None:
        config_overrides["music_path"] = music
    if music_volume is not None:
        config_overrides["music_volume"] = music_volume
    config = ExportConfig(**config_overrides)

    output_path = output if output is not None else reel_dir / f"{reel_id}.mp4"

    try:
        result = export_reel_mp4(
            manifest, assets_root=reel_dir, output_path=output_path, config=config
        )
    except ReelExportError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    if as_json:
        console.print_json(
            data={
                "reel_id": result.reel_id,
                "output_path": str(result.output_path),
                "frame_count": result.frame_count,
                "duration_seconds": result.duration_seconds,
                "file_size_bytes": result.file_size_bytes,
                "diagnostics": [_diagnostic_dict(d) for d in result.diagnostics],
            }
        )
        return

    console.print(
        f"[bold green]Exported[/bold green] {result.reel_id} -- "
        f"{result.frame_count} frame(s), {result.duration_seconds:.1f}s, "
        f"{result.file_size_bytes / 1_000_000:.1f} MB -> {result.output_path}"
    )

    if result.diagnostics:
        console.print()
        console.print(f"[bold]{len(result.diagnostics)} diagnostic(s)[/bold]")
        _print_diagnostics(result.diagnostics)
