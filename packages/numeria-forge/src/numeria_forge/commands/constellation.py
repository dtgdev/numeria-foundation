"""`forge constellation` -- CLI convenience over
`numeria_forge.constellation` (Task 3 -- "Constellation Framework").
Mirrors `forge galaxy`'s shape exactly.

    forge constellation list [--galaxy <slug>]  -- every Constellation,
                                                    optionally filtered
                                                    to one galaxy
    forge constellation inspect <slug-or-id>    -- one Constellation's
                                                    full governed fields
    forge constellation approve <id>            -- DRAFT -> APPROVED
    forge constellation publish <id>            -- APPROVED -> PUBLISHED
    forge constellation revise <id>             -- PUBLISHED -> new
                                                    DRAFT revision
"""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from numeria_forge.commands._shared import resolve_knowledge_root

console = Console()

constellation_app = typer.Typer(
    help="Inspect and govern Constellation Canon entities.",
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


@constellation_app.command("list")
def list_constellations(
    galaxy: str | None = typer.Option(
        None, "--galaxy", help="Filter to one Galaxy's slug (e.g. 'calculus')."
    ),
    path: Path | None = typer.Option(None, "--path", help=PATH_HELP),
) -> None:
    """Every Constellation Canon record, its status, and its parent
    galaxy -- optionally filtered to one galaxy."""

    from numeria_forge.constellation import list_constellation_summaries
    from numeria_forge.domain.canon.loader import CanonLoader

    knowledge_root = _knowledge_root(path)
    canon = CanonLoader().load(knowledge_root)
    summaries = list_constellation_summaries(canon=canon, galaxy=galaxy)

    table = Table(title="Constellations" if galaxy is None else f"Constellations -- {galaxy}")
    table.add_column("Slug")
    table.add_column("ID")
    table.add_column("Name")
    table.add_column("Galaxy")
    table.add_column("Status")

    for summary in summaries:
        table.add_row(
            summary.slug,
            summary.constellation_id,
            summary.display_name,
            summary.galaxy,
            summary.status,
        )

    console.print(table)


@constellation_app.command("inspect")
def inspect_constellation(
    identifier: str = typer.Argument(..., help="Constellation slug or Canon id."),
    path: Path | None = typer.Option(None, "--path", help=PATH_HELP),
) -> None:
    """One Constellation's full governed fields -- works for any
    status, not just PUBLISHED."""

    from numeria_forge.domain.canon.loader import CanonLoader

    knowledge_root = _knowledge_root(path)
    canon = CanonLoader().load(knowledge_root)

    entity = None
    for candidate in canon.by_type("Constellation"):
        if candidate.id == identifier or candidate.data.get("slug") == identifier:
            entity = candidate
            break

    if entity is None:
        console.print(f"[red]No Constellation found with slug or id '{identifier}'.[/red]")
        raise typer.Exit(code=1)

    data = entity.data
    slug = str(data.get("slug") or "")
    anchor = data.get("camera_anchor") or {}

    console.print(f"[bold]{data.get('display_name') or entity.id}[/bold] ({entity.id})")
    console.print(f"  slug: {slug}")
    console.print(f"  galaxy: {data.get('galaxy')}")
    console.print(f"  status: {data.get('status')}")
    console.print(f"  description: {data.get('description')}")
    console.print(f"  camera_anchor: x={anchor.get('x')} y={anchor.get('y')}")
    console.print(f"  themes: {data.get('themes') or []}")
    if data.get("previous_revision_id"):
        console.print(f"  previous_revision_id: {data.get('previous_revision_id')}")


@constellation_app.command("approve")
def approve_constellation(
    constellation_id: str = typer.Argument(..., help="Constellation Canon id (NUM-CST-...)."),
    path: Path | None = typer.Option(None, "--path", help=PATH_HELP),
) -> None:
    """DRAFT -> APPROVED, gated on `validate_for_approval()`."""

    from numeria_forge.constellation.workflow import (
        ConstellationWorkflowError,
        approve_constellation as _approve,
    )

    knowledge_root = _knowledge_root(path)
    try:
        entity = _approve(knowledge_root=knowledge_root, constellation_id=constellation_id)
    except ConstellationWorkflowError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    console.print(f"[green]Approved[/green] {entity.id} -> status={entity.data.get('status')}")


@constellation_app.command("publish")
def publish_constellation(
    constellation_id: str = typer.Argument(..., help="Constellation Canon id (NUM-CST-...)."),
    path: Path | None = typer.Option(None, "--path", help=PATH_HELP),
) -> None:
    """APPROVED -> PUBLISHED."""

    from numeria_forge.constellation.workflow import (
        ConstellationWorkflowError,
        publish_constellation as _publish,
    )

    knowledge_root = _knowledge_root(path)
    try:
        entity = _publish(knowledge_root=knowledge_root, constellation_id=constellation_id)
    except ConstellationWorkflowError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    console.print(f"[green]Published[/green] {entity.id} -> status={entity.data.get('status')}")


@constellation_app.command("revise")
def revise_constellation(
    constellation_id: str = typer.Argument(..., help="Constellation Canon id (NUM-CST-...)."),
    path: Path | None = typer.Option(None, "--path", help=PATH_HELP),
) -> None:
    """PUBLISHED -> a brand-new DRAFT revision, seeded from the
    original, with `previous_revision_id` pointing back."""

    from numeria_forge.constellation.workflow import (
        ConstellationWorkflowError,
        create_revision,
    )

    knowledge_root = _knowledge_root(path)
    try:
        entity = create_revision(knowledge_root=knowledge_root, constellation_id=constellation_id)
    except ConstellationWorkflowError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    console.print(f"[green]Created revision[/green] {entity.id} (from {constellation_id})")
