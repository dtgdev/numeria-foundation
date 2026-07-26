"""`forge workspace` -- the v0.78.0 ("Workspace Foundation") CLI
surface for creating and listing Workspace entities, the top of the
new `Workspace -> Project -> Canon` tenancy hierarchy this release
introduces (replacing today's flat `Studio -> Canon`). See
docs/architecture/WORKSPACE_FOUNDATION.md for the full design -- this
module is a thin CLI wrapper with no business logic of its own beyond
id assignment and YAML authoring (`commands/_workspace_shared.py`),
mirroring every other `commands/*.py` module's shape in this package.

Not to be confused with the pre-existing, unrelated
`numeria_forge.build_workspace`/`domain.build_workspaces` (a monorepo
directory of `manifest.yaml` packages for the Multi-Package Publishing
system, renamed from the bare `Workspace` in this same v0.78.0 release
specifically to free up this name -- see this module's own domain
type at `numeria_forge.domain.canon`, prefix `NUM-WS`).

    forge workspace create  -- author a new Workspace entity.yaml
    forge workspace list    -- list every Workspace in the Canon
"""

from __future__ import annotations

import json
from pathlib import Path

import typer
import yaml
from rich.console import Console
from rich.table import Table

from numeria_forge.commands._shared import resolve_knowledge_root
from numeria_forge.commands._workspace_shared import (
    next_entity_id,
    slugify,
    write_entity,
)
from numeria_forge.domain.canon.loader import CanonLoader

console = Console()

workspace_app = typer.Typer(
    help="Create and list Workspaces (v0.78.0 Workspace Foundation).",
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


def _workspace_yaml(
    *, entity_id: str, name: str, slug: str, owner_id: str, description: str
) -> str:
    data: dict = {
        "id": entity_id,
        "name": name,
        "type": "Workspace",
        "status": "CANON",
        "version": "1.0.0",
        "slug": slug,
        "owner_id": owner_id,
    }

    if description:
        data["description"] = description

    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


@workspace_app.command("create")
def create_command(
    name: str = typer.Argument(..., help="Display name, e.g. 'Numeria'."),
    owner_id: str = typer.Option(
        ...,
        "--owner-id",
        help=(
            "Who owns this Workspace. v0.78.0 assumes a single implicit "
            "owner and records this as plain text (e.g. an email) -- "
            "there is no User/Account Canon type yet; real multi-user "
            "ownership enforcement is deferred to the planned v0.81 "
            "'Permissions' release (renumbered from v0.80 by v0.79.0's "
            "roadmap reorder -- see docs/architecture/WORKSPACE_FOUNDATION.md)."
        ),
    ),
    slug: str = typer.Option(
        None,
        "--slug",
        help="URL-safe identifier. Defaults to a slugified NAME.",
    ),
    id_: str = typer.Option(
        None,
        "--id",
        help="Explicit NUM-WS-###### id. Defaults to the next unused id.",
    ),
    description: str = typer.Option(
        "", "--description", help="Optional free-text description."
    ),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Author a new Workspace `entity.yaml` under `knowledge/workspaces/`."""

    knowledge_root = _knowledge_root(path)
    entity_id = id_ or next_entity_id(knowledge_root, "Workspace")
    resolved_slug = slug or slugify(name)

    body = _workspace_yaml(
        entity_id=entity_id,
        name=name,
        slug=resolved_slug,
        owner_id=owner_id,
        description=description,
    )

    try:
        entity_path = write_entity(
            knowledge_root,
            collection="workspaces",
            entity_id=entity_id,
            slug=resolved_slug,
            yaml_body=body,
        )
    except FileExistsError as exc:
        console.print(f"[bold red]Error:[/bold red] {exc} already exists")
        raise typer.Exit(code=1)

    if as_json:
        console.print(
            json.dumps(
                {"id": entity_id, "slug": resolved_slug, "path": str(entity_path)}
            )
        )
    else:
        console.print(
            f"[bold green]Created[/bold green] {entity_id} "
            f"({resolved_slug}) -> {entity_path}"
        )
        console.print("Run [bold]forge validate[/bold] to confirm it's well-formed.")


@workspace_app.command("list")
def list_command(
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """List every Workspace entity in the Canon."""

    knowledge_root = _knowledge_root(path)
    canon = CanonLoader().load(knowledge_root)
    workspaces = sorted(canon.by_type("Workspace"), key=lambda entity: entity.id)

    if as_json:
        console.print(
            json.dumps(
                [
                    {
                        "id": workspace.id,
                        "name": workspace.get("name"),
                        "slug": workspace.get("slug"),
                        "owner_id": workspace.get("owner_id"),
                    }
                    for workspace in workspaces
                ]
            )
        )
        return

    if not workspaces:
        console.print(
            "No Workspaces found. Create one with [bold]forge workspace create[/bold]."
        )
        return

    table = Table()
    table.add_column("ID")
    table.add_column("Name")
    table.add_column("Slug")
    table.add_column("Owner")

    for workspace in workspaces:
        table.add_row(
            workspace.id,
            str(workspace.get("name", "")),
            str(workspace.get("slug", "")),
            str(workspace.get("owner_id", "")),
        )

    console.print(table)
