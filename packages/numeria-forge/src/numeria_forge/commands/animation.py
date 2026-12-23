"""`forge animation` -- the v0.84.0 ("Animation Studio Foundation") CLI
surface: author a governed `AnimationDirection` for an already-compiled
Reel, preview what it resolves to without rendering, and export it to
MP4 via the exact same `reel.export.export_reel_mp4()` v0.76.0/v0.77.0
already built. Mirrors `forge reel`'s and `forge project reference`'s
shapes -- thin CLI wrapper, no business logic of its own beyond flag
parsing and YAML authoring, the same "package does the work" convention
every prior `forge <noun>` command follows.

    forge animation create   -- author a new AnimationDirection for a
                                 Reel + the formal HAS_ANIMATION_DIRECTION
                                 edge (mirrors `forge project reference add`'s
                                 entity+edge authoring pattern)
    forge animation edit     -- patch an existing AnimationDirection's
                                 camera_plan/transition_plan/caption/
                                 music/title_cards/export_defaults
    forge animation preview  -- resolve_animation() only, no MP4
                                 written -- "No export required" to see
                                 the readiness diagnostics and the
                                 resolved per-frame camera/transition
                                 plan
    forge animation export   -- Export -> Resolve Reel -> Resolve
                                 Direction -> Render MP4, via the
                                 existing exporter. Never builds an
                                 ffmpeg command itself.
"""

from __future__ import annotations

import json as json_module
from pathlib import Path

import typer
import yaml
from rich.console import Console

from numeria_forge.commands._shared import resolve_knowledge_root
from numeria_forge.commands._workspace_shared import (
    cli_canon_write,
    next_entity_id,
    next_relationship_id,
    slugify,
    write_entity,
)

console = Console()

animation_app = typer.Typer(
    help="Author, preview, and export governed Animation Directions for a Reel.",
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
    }


def _print_diagnostics(diagnostics) -> None:
    from numeria_forge.diagnostics import Severity

    for diagnostic in diagnostics:
        color = {"ERROR": "red", "WARNING": "yellow", "INFO": "cyan"}.get(
            diagnostic.severity.value, "white"
        )
        console.print(
            f"  [bold {color}]{diagnostic.severity.value}[/bold {color}] "
            f"{diagnostic.code}: {diagnostic.message}"
        )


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


# --------------------------------------------------------------- create


@animation_app.command("create")
def create_command(
    reel_id: str = typer.Argument(..., help="The Reel to direct, e.g. NUM-REEL-000001."),
    name: str = typer.Option(None, "--name", help="Display name; defaults to '<Reel name> -- Direction'."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Author a brand-new `AnimationDirection` for `reel_id` -- an
    empty direction (no camera/transition overrides, no title cards,
    no music) plus the formal `HAS_ANIMATION_DIRECTION` edge. A Reel
    may have several directions (different cuts/editions); this never
    checks for an existing one the way `forge project reference add`
    checks for a duplicate edge, since more than one is an intended
    use case here."""

    from numeria_forge.domain.canon.loader import CanonLoader

    knowledge_root = _knowledge_root(path)
    canon = CanonLoader().load(knowledge_root)

    reel = canon.entities.get(reel_id)
    if reel is None or reel.type != "Reel":
        console.print(f"[bold red]Error:[/bold red] no Reel found with id '{reel_id}'")
        raise typer.Exit(code=1)

    reel_name = str(reel.get("name") or reel_id)
    direction_name = name or f"{reel_name} -- Direction"

    with cli_canon_write(knowledge_root, console):
        direction_id = next_entity_id(knowledge_root, "AnimationDirection")
        direction_slug = slugify(direction_name)

        entity_path = write_entity(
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

    if as_json:
        console.print_json(data={"id": direction_id, "reel": reel_id, "path": str(entity_path)})
    else:
        console.print(f"[bold green]Created[/bold green] {direction_id} -- {direction_name} -> {entity_path}")
        console.print(f"Run [bold]forge animation preview {direction_id}[/bold] to see it resolve.")


# --------------------------------------------------------------- edit


@animation_app.command("edit")
def edit_command(
    direction_id: str = typer.Argument(..., help="The AnimationDirection id, e.g. NUM-ANIMDIR-000001."),
    camera: list[str] = typer.Option(
        None, "--camera",
        help="FRAME:MODE[:ZOOM] -- e.g. --camera 2:pan_left or --camera 3:zoom_out:0.2. Repeatable; "
             "upserts one camera_plan entry per frame.",
    ),
    transition_after: list[str] = typer.Option(
        None, "--transition-after",
        help="FRAME:TYPE[:DURATION] -- e.g. --transition-after 1:dissolve:1.0. Repeatable; "
             "upserts one transition_plan entry per frame join.",
    ),
    caption_position: str = typer.Option(None, "--caption-position", help="bottom | top | middle | hidden."),
    caption_fade: float = typer.Option(None, "--caption-fade", help="Caption fade-in/out duration in seconds."),
    intro_title: str = typer.Option(None, "--intro-title"),
    outro_title: str = typer.Option(None, "--outro-title"),
    credits: list[str] = typer.Option(None, "--credits", help="One end-credits line; repeatable."),
    music: str = typer.Option(
        None, "--music",
        help="Music track path (absolute, or relative to the project's music/ convention directory).",
    ),
    music_volume: float = typer.Option(None, "--music-volume"),
    transition_type: str = typer.Option(None, "--transition-type", help="Global default transition type."),
    transition: float = typer.Option(None, "--transition", help="Global default transition duration in seconds."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Patch an existing `AnimationDirection`'s authored fields in
    place. Each flag upserts one field/entry rather than replacing the
    whole document -- running `edit` twice with different `--camera`
    frames accumulates both, matching how the Studio's Inspector
    edits one control at a time."""

    knowledge_root = _knowledge_root(path)
    from numeria_forge.canon_access import CanonAccessNotConfigured
    from numeria_forge.integrity import (
        CanonIdError,
        CanonLockTimeout,
        CanonWriteRejected,
        IncompleteWriteError,
        LedgerError,
        open_canon_write,
        resolve_record_path,
    )

    # A5: the edit is one CanonWrite -- under the lock the record is
    # resolved (an ambiguous ID is refused), re-read, patched and
    # validated, and crash recovery covers it.
    try:
        with open_canon_write(knowledge_root) as canon_write:
            entity_path = resolve_record_path(knowledge_root, direction_id)
            current = entity_path.read_bytes()
            data = yaml.safe_load(current.decode("utf-8")) or {}

            if data.get("type") != "AnimationDirection":
                console.print(f"[bold red]Error:[/bold red] '{direction_id}' is not an AnimationDirection")
                raise typer.Exit(code=1)

            camera_plan = data.setdefault("camera_plan", [])
            for spec in camera or []:
                parts = spec.split(":")
                frame_number = int(parts[0])
                mode = parts[1]
                entry = {"frame": frame_number, "mode": mode}
                if len(parts) > 2:
                    entry["zoom"] = float(parts[2])
                camera_plan[:] = [e for e in camera_plan if e.get("frame") != frame_number] + [entry]

            transition_plan = data.setdefault("transition_plan", [])
            for spec in transition_after or []:
                parts = spec.split(":")
                after_frame = int(parts[0])
                ttype = parts[1]
                entry = {"after_frame": after_frame, "type": ttype}
                if len(parts) > 2:
                    entry["duration_s"] = float(parts[2])
                transition_plan[:] = [e for e in transition_plan if e.get("after_frame") != after_frame] + [entry]

            caption = data.setdefault("caption", {})
            if caption_position is not None:
                caption["position"] = caption_position
            if caption_fade is not None:
                caption["fade_s"] = caption_fade

            title_cards = data.setdefault("title_cards", {})
            if intro_title is not None:
                title_cards["intro_title"] = intro_title
            if outro_title is not None:
                title_cards["outro_title"] = outro_title
            if credits:
                title_cards["credits_lines"] = list(credits)

            music_block = data.setdefault("music", {})
            if music is not None:
                music_block["path"] = music
            if music_volume is not None:
                music_block["volume"] = music_volume

            export_defaults = data.setdefault("export_defaults", {})
            if transition_type is not None:
                export_defaults["transition_type"] = transition_type
            if transition is not None:
                export_defaults["transition_s"] = transition

            canon_write.update_file(
                entity_path,
                yaml.safe_dump(data, sort_keys=False, allow_unicode=True),
                expected=current,
            )
    except CanonAccessNotConfigured as error:
        console.print(f"[bold red]canon_access_not_configured:[/bold red] {error}")
        raise typer.Exit(code=1) from error
    except (CanonWriteRejected, CanonIdError, LedgerError, CanonLockTimeout, IncompleteWriteError) as error:
        console.print("[bold red]Error:[/bold red] ", end="")
        console.print(str(error), markup=False, highlight=False)
        raise typer.Exit(code=1) from error

    if as_json:
        console.print_json(data={"id": direction_id, "path": str(entity_path)})
    else:
        console.print(f"[bold green]Updated[/bold green] {direction_id} -> {entity_path}")


# --------------------------------------------------------------- preview


@animation_app.command("preview")
def preview_command(
    direction_id: str = typer.Argument(..., help="The AnimationDirection id."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    reels_root: Path = typer.Option(
        None, "--reels-root",
        help="Root containing <reel_id>/manifest.json. Defaults to <knowledge_root>/../build/reels.",
    ),
    music_root: Path = typer.Option(
        None, "--music-root", help="Base directory for relative music paths. Defaults to <knowledge_root>/../music.",
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Resolve `direction_id` against its Reel's compiled manifest --
    the readiness diagnostics and the exact per-frame camera/transition
    plan an export would use -- without rendering any video. "No
    export required" to see what a direction will produce."""

    from numeria_forge.animation import AnimationResolutionError, resolve_animation
    from numeria_forge.knowledge import CanonicalKnowledgeModel

    knowledge_root = _knowledge_root(path)
    default_reels_root = knowledge_root.parent / "build" / "reels"
    default_music_root = knowledge_root.parent / "music"

    model = CanonicalKnowledgeModel.build_from_root(knowledge_root)

    try:
        resolved = resolve_animation(
            direction_id,
            query=model.query,
            compiled_root=reels_root if reels_root is not None else default_reels_root,
            music_root=music_root if music_root is not None else default_music_root,
        )
    except AnimationResolutionError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    cfg = resolved.export_config

    if as_json:
        console.print_json(
            data={
                "reel_id": resolved.reel_id,
                "animation_direction_id": resolved.animation_direction_id,
                "ready": resolved.ready,
                "readiness": [_diagnostic_dict(d) for d in resolved.readiness],
                "frame_camera": cfg.frame_camera,
                "transition_overrides": {str(k): v for k, v in cfg.transition_overrides.items()},
                "intro_title": cfg.intro_title,
                "outro_title": cfg.outro_title,
                "credits_lines": list(cfg.credits_lines),
                "music_path": str(cfg.music_path) if cfg.music_path else None,
            }
        )
        return

    console.print(f"[bold]{resolved.animation_direction_id}[/bold] directs {resolved.reel_id}")
    console.print()
    console.print("[bold]Readiness[/bold]")
    _print_diagnostics(resolved.readiness)
    console.print()

    frames = resolved.manifest.get("frames") or []
    console.print(f"[bold]{len(frames)} frame(s)[/bold]")
    for frame in frames:
        n = frame["frame_number"]
        camera = cfg.frame_camera.get(n, "zoom_in" if cfg.ken_burns else "static (global default)")
        console.print(f"  frame {n}: {frame.get('title', '')} -- camera: {camera}")

    if cfg.intro_title or cfg.outro_title or cfg.credits_lines:
        console.print()
        console.print("[bold]Title cards[/bold]")
        if cfg.intro_title:
            console.print(f"  intro: {cfg.intro_title!r}")
        if cfg.outro_title:
            console.print(f"  outro: {cfg.outro_title!r}")
        if cfg.credits_lines:
            console.print(f"  credits: {len(cfg.credits_lines)} line(s)")


# --------------------------------------------------------------- export


@animation_app.command("export")
def export_command(
    direction_id: str = typer.Argument(..., help="The AnimationDirection id."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    reels_root: Path = typer.Option(
        None, "--reels-root",
        help="Root containing <reel_id>/manifest.json. Defaults to <knowledge_root>/../build/reels.",
    ),
    music_root: Path = typer.Option(
        None, "--music-root", help="Base directory for relative music paths. Defaults to <knowledge_root>/../music.",
    ),
    output: Path = typer.Option(
        None, "--output",
        help="MP4 destination. Defaults to <reels-root>/<reel_id>/animations/<direction_id>.mp4.",
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Export -> Resolve Reel -> Resolve Direction -> Render MP4.

    Resolves `direction_id` (`animation.resolve_animation()`) into a
    `ResolvedAnimationManifest`, then hands its `export_config`
    straight to the exact same `reel.export.export_reel_mp4()`
    `forge reel export` already uses -- this command never builds an
    ffmpeg command itself. Requires `forge reel compile <reel_id>` to
    have already run."""

    from numeria_forge.animation import AnimationResolutionError, resolve_animation
    from numeria_forge.knowledge import CanonicalKnowledgeModel
    from numeria_forge.reel.export import ReelExportError, export_reel_mp4

    knowledge_root = _knowledge_root(path)
    default_reels_root = knowledge_root.parent / "build" / "reels"
    default_music_root = knowledge_root.parent / "music"
    reels_root_resolved = reels_root if reels_root is not None else default_reels_root

    model = CanonicalKnowledgeModel.build_from_root(knowledge_root)

    try:
        resolved = resolve_animation(
            direction_id,
            query=model.query,
            compiled_root=reels_root_resolved,
            music_root=music_root if music_root is not None else default_music_root,
        )
    except AnimationResolutionError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    if not resolved.ready:
        console.print("[bold red]Error:[/bold red] readiness check failed:")
        _print_diagnostics([d for d in resolved.readiness if d.severity.value == "ERROR"])
        raise typer.Exit(code=1)

    output_path = (
        output if output is not None
        else reels_root_resolved / resolved.reel_id / "animations" / f"{direction_id}.mp4"
    )

    try:
        result = export_reel_mp4(
            resolved.manifest,
            assets_root=resolved.assets_root,
            output_path=output_path,
            config=resolved.export_config,
        )
    except ReelExportError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    if as_json:
        console.print_json(
            data={
                "reel_id": result.reel_id,
                "animation_direction_id": direction_id,
                "output_path": str(result.output_path),
                "frame_count": result.frame_count,
                "duration_seconds": result.duration_seconds,
                "file_size_bytes": result.file_size_bytes,
                "diagnostics": [_diagnostic_dict(d) for d in result.diagnostics],
            }
        )
        return

    console.print(
        f"[bold green]Exported[/bold green] {direction_id} -- "
        f"{result.frame_count} frame(s), {result.duration_seconds:.1f}s, "
        f"{result.file_size_bytes / 1_000_000:.1f} MB -> {result.output_path}"
    )
    if result.diagnostics:
        console.print()
        console.print(f"[bold]{len(result.diagnostics)} diagnostic(s)[/bold]")
        _print_diagnostics(result.diagnostics)
