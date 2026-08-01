"""`forge galaxy` -- CLI convenience over `numeria_forge.galaxy` (Task
2 -- "Galaxy Canon System"). Mirrors `forge curriculum`'s shape: a
thin, read-mostly entry point over machinery that already exists
(`resolve_galaxy`, `list_galaxy_summaries`, `compute_exploration_state`,
`numeria_forge.galaxy.workflow`) -- never a second implementation.

    forge galaxy list                  -- every Galaxy, its status,
                                           and its live exploration
                                           state
    forge galaxy inspect <slug-or-id>  -- one Galaxy's full governed
                                           fields plus resolved data
    forge galaxy approve <galaxy-id>   -- DRAFT -> APPROVED
    forge galaxy publish <galaxy-id>   -- APPROVED -> PUBLISHED
    forge galaxy revise <galaxy-id>    -- PUBLISHED -> new DRAFT
                                           revision
"""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from numeria_forge.commands._shared import resolve_knowledge_root

console = Console()

galaxy_app = typer.Typer(
    help="Inspect and govern Galaxy Canon entities.",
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


@galaxy_app.command("list")
def list_galaxies(
    path: Path | None = typer.Option(None, "--path", help=PATH_HELP),
) -> None:
    """Every Galaxy Canon record, its status, and its live-computed
    exploration state (active/emerging/unexplored)."""

    from numeria_forge.domain.canon.loader import CanonLoader
    from numeria_forge.galaxy import list_galaxy_summaries

    knowledge_root = _knowledge_root(path)
    canon = CanonLoader().load(knowledge_root)
    summaries = list_galaxy_summaries(canon=canon)

    table = Table(title="Galaxies")
    table.add_column("Slug")
    table.add_column("ID")
    table.add_column("Name")
    table.add_column("Status")
    table.add_column("Exploration State")

    for summary in summaries:
        table.add_row(
            summary.slug,
            summary.galaxy_id,
            summary.display_name,
            summary.status,
            summary.exploration_state,
        )

    console.print(table)


@galaxy_app.command("inspect")
def inspect_galaxy(
    identifier: str = typer.Argument(..., help="Galaxy slug or Canon id."),
    path: Path | None = typer.Option(None, "--path", help=PATH_HELP),
) -> None:
    """One Galaxy's full governed fields, plus its live exploration
    state -- works for any status, not just PUBLISHED."""

    from numeria_forge.domain.canon.loader import CanonLoader
    from numeria_forge.galaxy import compute_exploration_state

    knowledge_root = _knowledge_root(path)
    canon = CanonLoader().load(knowledge_root)

    entity = None
    for candidate in canon.by_type("Galaxy"):
        if candidate.id == identifier or candidate.data.get("slug") == identifier:
            entity = candidate
            break

    if entity is None:
        console.print(f"[red]No Galaxy found with slug or id '{identifier}'.[/red]")
        raise typer.Exit(code=1)

    data = entity.data
    slug = str(data.get("slug") or "")
    visual = data.get("visual_identity") or {}
    anchor = data.get("camera_anchor") or {}

    console.print(f"[bold]{data.get('display_name') or entity.id}[/bold] ({entity.id})")
    console.print(f"  slug: {slug}")
    console.print(f"  status: {data.get('status')}")
    console.print(
        f"  exploration_state: "
        f"{compute_exploration_state(slug, canon=canon) if slug else 'unexplored'}"
    )
    console.print(f"  branch: {data.get('branch')}")
    console.print(f"  description: {data.get('description')}")
    console.print(
        f"  visual_identity: primary={visual.get('primary_color')} "
        f"secondary={visual.get('secondary_color')}"
    )
    console.print(f"  camera_anchor: x={anchor.get('x')} y={anchor.get('y')}")
    console.print(f"  default_zoom: {data.get('default_zoom')}")
    console.print(f"  constellations: {data.get('constellations') or []}")
    console.print(f"  future_expansion: {data.get('future_expansion') or []}")
    if data.get("previous_revision_id"):
        console.print(f"  previous_revision_id: {data.get('previous_revision_id')}")


@galaxy_app.command("approve")
def approve_galaxy(
    galaxy_id: str = typer.Argument(..., help="Galaxy Canon id (NUM-GLX-...)."),
    path: Path | None = typer.Option(None, "--path", help=PATH_HELP),
) -> None:
    """DRAFT -> APPROVED, gated on `validate_for_approval()`."""

    from numeria_forge.galaxy.workflow import GalaxyWorkflowError, approve_galaxy

    knowledge_root = _knowledge_root(path)
    try:
        entity = approve_galaxy(knowledge_root=knowledge_root, galaxy_id=galaxy_id)
    except GalaxyWorkflowError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    console.print(f"[green]Approved[/green] {entity.id} -> status={entity.data.get('status')}")


@galaxy_app.command("publish")
def publish_galaxy(
    galaxy_id: str = typer.Argument(..., help="Galaxy Canon id (NUM-GLX-...)."),
    path: Path | None = typer.Option(None, "--path", help=PATH_HELP),
) -> None:
    """APPROVED -> PUBLISHED."""

    from numeria_forge.galaxy.workflow import GalaxyWorkflowError, publish_galaxy

    knowledge_root = _knowledge_root(path)
    try:
        entity = publish_galaxy(knowledge_root=knowledge_root, galaxy_id=galaxy_id)
    except GalaxyWorkflowError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    console.print(f"[green]Published[/green] {entity.id} -> status={entity.data.get('status')}")


@galaxy_app.command("revise")
def revise_galaxy(
    galaxy_id: str = typer.Argument(..., help="Galaxy Canon id (NUM-GLX-...)."),
    path: Path | None = typer.Option(None, "--path", help=PATH_HELP),
) -> None:
    """PUBLISHED -> a brand-new DRAFT revision, seeded from the
    original, with `previous_revision_id` pointing back."""

    from numeria_forge.galaxy.workflow import GalaxyWorkflowError, create_revision

    knowledge_root = _knowledge_root(path)
    try:
        entity = create_revision(knowledge_root=knowledge_root, galaxy_id=galaxy_id)
    except GalaxyWorkflowError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    console.print(f"[green]Created revision[/green] {entity.id} (from {galaxy_id})")
