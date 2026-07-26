"""`forge project` -- the v0.78.0 ("Workspace Foundation") CLI surface
for creating and listing Project entities, the layer between a
Workspace and Canon content (`Workspace -> Project -> Canon`). See
docs/architecture/WORKSPACE_FOUNDATION.md for the full design and the
"global vs. project-local Canon" resolution rule this release also
adds to `KnowledgeQuery.in_project()`.

    forge project create  -- author a new Project entity.yaml
    forge project list    -- list every Project in the Canon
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

project_app = typer.Typer(
    help="Create and list Projects (v0.78.0 Workspace Foundation).",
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


def _project_yaml(
    *, entity_id: str, name: str, slug: str, workspace_id: str, description: str
) -> str:
    data: dict = {
        "id": entity_id,
        "name": name,
        "type": "Project",
        "status": "CANON",
        "version": "1.0.0",
        "slug": slug,
        "workspace": {"id": workspace_id},
    }

    if description:
        data["description"] = description

    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


@project_app.command("create")
def create_command(
    name: str = typer.Argument(..., help="Display name, e.g. 'Numeria Core'."),
    workspace: str = typer.Option(
        ...,
        "--workspace",
        help="The owning Workspace's id, e.g. NUM-WS-000001.",
    ),
    slug: str = typer.Option(
        None,
        "--slug",
        help="URL-safe identifier. Defaults to a slugified NAME.",
    ),
    id_: str = typer.Option(
        None,
        "--id",
        help="Explicit NUM-PROJ-###### id. Defaults to the next unused id.",
    ),
    description: str = typer.Option(
        "", "--description", help="Optional free-text description."
    ),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Author a new Project `entity.yaml` under `knowledge/projects/`.

    Fails (exit code 1) if `--workspace` doesn't resolve to a real
    Workspace in the Canon -- checked eagerly here for fast feedback,
    the same integrity `forge validate`'s
    `CrossReferenceIntegrityValidator` would enforce afterward anyway,
    just without the write-then-fail round trip.
    """

    knowledge_root = _knowledge_root(path)
    canon = CanonLoader().load(knowledge_root)

    if workspace not in {entity.id for entity in canon.by_type("Workspace")}:
        console.print(
            f"[bold red]Error:[/bold red] no Workspace found with id '{workspace}'"
        )
        raise typer.Exit(code=1)

    entity_id = id_ or next_entity_id(knowledge_root, "Project")
    resolved_slug = slug or slugify(name)

    body = _project_yaml(
        entity_id=entity_id,
        name=name,
        slug=resolved_slug,
        workspace_id=workspace,
        description=description,
    )

    try:
        entity_path = write_entity(
            knowledge_root,
            collection="projects",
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


@project_app.command("list")
def list_command(
    workspace: str = typer.Option(
        None,
        "--workspace",
        help="Only list Projects belonging to this Workspace id.",
    ),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """List every Project entity in the Canon, optionally scoped to
    one Workspace."""

    knowledge_root = _knowledge_root(path)
    canon = CanonLoader().load(knowledge_root)
    projects = sorted(canon.by_type("Project"), key=lambda entity: entity.id)

    if workspace is not None:
        projects = [
            project
            for project in projects
            if isinstance(project.get("workspace"), dict)
            and project.get("workspace", {}).get("id") == workspace
        ]

    if as_json:
        console.print(
            json.dumps(
                [
                    {
                        "id": project.id,
                        "name": project.get("name"),
                        "slug": project.get("slug"),
                        "workspace": (project.get("workspace") or {}).get("id"),
                    }
                    for project in projects
                ]
            )
        )
        return

    if not projects:
        console.print(
            "No Projects found. Create one with [bold]forge project create[/bold]."
        )
        return

    table = Table()
    table.add_column("ID")
    table.add_column("Name")
    table.add_column("Slug")
    table.add_column("Workspace")

    for project in projects:
        table.add_row(
            project.id,
            str(project.get("name", "")),
            str(project.get("slug", "")),
            str((project.get("workspace") or {}).get("id", "")),
        )

    console.print(table)
