"""`forge artwork` -- the v0.67.0 ("Artwork Generation Pipeline") CLI
surface for the explicit, reviewable production step Artwork slot ->
build governed prompt -> generate image -> save candidate -> review ->
approve -> publish adds on top of v0.52.0's Artwork Pipeline
Foundation. Mirrors `forge voice` (`commands/voice.py`) command-for-
command -- both packages solve the same production problem for two
different media types.

    forge artwork generate    -- generate a new ArtworkTake for an Artwork slot
    forge artwork list        -- list every take for an Artwork slot
    forge artwork approve     -- approve a take (requires validation.passed)
    forge artwork reject      -- reject a take
    forge artwork regenerate  -- alias for `generate` (a fresh take/attempt)
    forge artwork publish     -- publish an approved take as the slot's live
                                  image (unpublishes any prior published take
                                  of the same slot)

Deliberately has no "generate everything" batch command and no
`--prompt` override flag -- prompts are always built from governed
Character Canon fields (`numeria_forge.artwork.prompt`), the same
explicit-and-reviewable discipline `forge voice` established for
audio, extended here with "and never free-typed" for the prompt
itself.
"""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

from numeria_forge.commands._shared import resolve_knowledge_root

console = Console()

artwork_app = typer.Typer(
    help="Generate, review, approve, and publish Artwork image takes.",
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


def _provider(knowledge_root: Path):
    # v0.96.0 ("Creative Generation Provider Framework") added the
    # registry this now resolves through; v0.97.0 ("OpenAI Artwork
    # Provider") is the first release where that resolution can
    # actually differ from the placeholder -- `forge generation
    # provider set artwork openai-artwork` (backed by an
    # `OPENAI_API_KEY` in the environment) is what changes this
    # command's behavior, not a CLI flag here. Still no `--provider`
    # flag on this command by design: `ArtworkProvider` stays
    # provider-agnostic, and *which* provider runs is a deployment
    # config choice (`numeria.yaml`), not a per-invocation one --
    # mirrors how `_artwork_generate_handler()` resolves its own
    # provider.
    from numeria_forge.generation.config import load_generation_config
    from numeria_forge.generation.defaults import default_registry
    from numeria_forge.generation.provider import DOMAIN_ARTWORK

    generation_config = load_generation_config(knowledge_root.parent)
    provider = default_registry().get_default(DOMAIN_ARTWORK, config=generation_config)
    return provider.legacy_artwork_provider


def _take_dict(take) -> dict:
    return {
        "id": take.id,
        "name": take.get("name"),
        "artwork": (take.get("artwork") or {}).get("id"),
        "approval_status": take.get("approval_status"),
        "published": take.get("published"),
        "image": take.get("image"),
        "validation": take.get("validation"),
        "generation": take.get("generation"),
    }


def _print_take(take) -> None:
    image = take.get("image") or {}
    validation = take.get("validation") or {}

    console.print(f"  [bold]{take.id}[/bold]  {take.get('name')}")
    console.print(
        f"    approval_status={take.get('approval_status')}  "
        f"published={take.get('published')}"
    )
    console.print(
        f"    image: {image.get('path')} "
        f"({image.get('format')}, {image.get('width')}x{image.get('height')}px)"
    )
    console.print(f"    validation passed: {validation.get('passed')}")


# --------------------------------------------------------------- generate


@artwork_app.command("generate")
def generate_command(
    artwork_id: str = typer.Argument(..., help="The Artwork id, e.g. NUM-ARTWORK-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit as JSON."),
) -> None:
    """Generate a brand-new ArtworkTake (candidate image) for an
    Artwork slot.

    Builds a governed prompt from the slot's Character Canon fields
    (never a free-typed override), always creates a new take rather
    than overwriting a prior one, so an Artwork slot's take history
    stays a real, inspectable audit trail. Synthesizes an image via
    the configured provider, validates dimensions/format/file
    integrity, and writes the take's `entity.yaml` + image file +
    `HAS_ARTWORK_TAKE` relationship to disk. The new take starts in
    `approval_status: draft` -- it must be reviewed and approved
    separately before it can be published.
    """

    from numeria_forge.artwork import pipeline

    knowledge_root = _knowledge_root(path)

    try:
        result = pipeline.generate_take(
            knowledge_root=knowledge_root,
            artwork_id=artwork_id,
            provider=_provider(knowledge_root),
        )
    except pipeline.ArtworkPipelineError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    if as_json:
        console.print_json(
            data={
                "take_id": result.take_id,
                "image_path": str(result.image_path),
                "width": result.width,
                "height": result.height,
                "validation_passed": result.validation.passed,
            }
        )
        return

    console.print(f"[bold green]Generated[/bold green] {result.take_id}")
    console.print(f"  image: {result.image_path}")
    console.print(f"  dimensions: {result.width}x{result.height}px")

    if result.validation.passed:
        console.print("  validation: [bold green]passed[/bold green]")
    else:
        console.print(
            f"  validation: [bold red]failed[/bold red] "
            f"({', '.join(result.validation.reasons)})"
        )


# `regenerate` is the same operation as `generate`, kept as a separate
# command name since the pipeline's stated workflow lists "reject or
# regenerate" as its own step -- calling `forge artwork generate`
# again for the same Artwork slot *is* a retry, this alias just makes
# that explicit at the CLI surface. Mirrors `forge voice regenerate`.
artwork_app.command("regenerate")(generate_command)


# ------------------------------------------------------------------ list


@artwork_app.command("list")
def list_command(
    artwork_id: str = typer.Argument(..., help="The Artwork id, e.g. NUM-ARTWORK-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit as JSON."),
) -> None:
    """List every ArtworkTake generated so far for an Artwork slot, in
    creation order, showing each take's approval/publish state."""

    from numeria_forge.artwork import pipeline

    knowledge_root = _knowledge_root(path)

    try:
        takes = pipeline.list_takes(knowledge_root=knowledge_root, artwork_id=artwork_id)
    except pipeline.ArtworkPipelineError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    if as_json:
        console.print_json(data=[_take_dict(take) for take in takes])
        return

    if not takes:
        console.print("(no takes generated yet)")
        return

    console.print(f"[bold]{len(takes)} take(s) for {artwork_id}[/bold]")
    console.print()

    for take in takes:
        _print_take(take)
        console.print()


# --------------------------------------------------------------- approve


@artwork_app.command("approve")
def approve_command(
    take_id: str = typer.Argument(..., help="The ArtworkTake id, e.g. NUM-ARTTAKE-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
) -> None:
    """Approve a take. Hard-gated on the take's own recorded
    `validation.passed` -- a take that failed dimension/format/
    integrity validation can never be approved regardless of how
    review goes."""

    from numeria_forge.artwork import pipeline

    knowledge_root = _knowledge_root(path)

    try:
        take = pipeline.approve_take(knowledge_root=knowledge_root, take_id=take_id)
    except pipeline.ArtworkPipelineError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    console.print(f"[bold green]Approved[/bold green] {take.id}")


# ---------------------------------------------------------------- reject


@artwork_app.command("reject")
def reject_command(
    take_id: str = typer.Argument(..., help="The ArtworkTake id, e.g. NUM-ARTTAKE-000001."),
    reason: str = typer.Option("", "--reason", help="Why this take was rejected."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
) -> None:
    """Reject a take. A rejected take can never be published; generate
    a new take (`forge artwork generate`/`regenerate`) to try again."""

    from numeria_forge.artwork import pipeline

    knowledge_root = _knowledge_root(path)

    try:
        take = pipeline.reject_take(knowledge_root=knowledge_root, take_id=take_id, reason=reason)
    except pipeline.ArtworkPipelineError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    console.print(f"[bold yellow]Rejected[/bold yellow] {take.id}")


# --------------------------------------------------------------- publish


@artwork_app.command("publish")
def publish_command(
    take_id: str = typer.Argument(..., help="The ArtworkTake id, e.g. NUM-ARTTAKE-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
) -> None:
    """Publish an approved take as its Artwork slot's live image.
    Requires `approval_status == approved` first. Automatically
    unpublishes any other take of the same Artwork slot, so at most
    one take is ever published at a time -- the same one-qualifying-
    record convention `forge voice publish` already established for
    VoiceTake."""

    from numeria_forge.artwork import pipeline

    knowledge_root = _knowledge_root(path)

    try:
        take = pipeline.publish_take(knowledge_root=knowledge_root, take_id=take_id)
    except pipeline.ArtworkPipelineError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    console.print(f"[bold green]Published[/bold green] {take.id}")
