"""`forge project` -- the v0.78.0 ("Workspace Foundation") CLI surface
for creating and listing Project entities, the layer between a
Workspace and Canon content (`Workspace -> Project -> Canon`). See
docs/architecture/WORKSPACE_FOUNDATION.md for the full design and the
"global vs. project-local Canon" resolution rule this release also
adds to `KnowledgeQuery.in_project()`.

v0.80.0 ("Project References") adds a nested `forge project
reference` group -- add/remove/list `PROJECT_REFERENCES` edges, the
formal declaration of what a Project *intentionally* uses, resolved
via `KnowledgeQuery.for_project()`. See
docs/architecture/PROJECT_REFERENCES.md.

    forge project create            -- author a new Project entity.yaml
    forge project list              -- list every Project in the Canon
    forge project reference add     -- declare a PROJECT_REFERENCES edge
    forge project reference remove  -- undeclare one
    forge project reference list    -- show a Project's references +
                                        resolved dependencies

v0.81.0 ("Permission Foundation") gates `create` and `reference add`/
`remove` behind `--as-user` -- but only once the owning Workspace has
at least one active member declared. A Workspace with zero members
hasn't opted into the permission system yet, so these commands stay
exactly as unrestricted as they were before this release for it --
see docs/architecture/PERMISSIONS.md's "nothing breaks until you
declare a member" section.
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
    cli_canon_write,
    next_relationship_id,
    slugify,
    write_entity,
)
from numeria_forge.integrity import reserve_explicit_or_allocate
from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.knowledge.model import CanonicalKnowledgeModel
from numeria_forge.permissions import PermissionDenied, require

console = Console()


def _guard(canon, *, as_user: str | None, workspace_id: str) -> None:
    """If `workspace_id` has any active members, `as_user` must be
    supplied and hold `project.manage`. If it has none, this is a
    no-op -- the Workspace hasn't opted into the permission system
    (see this module's own docstring)."""

    has_members = any(
        membership.get("workspace") == workspace_id
        and membership.get("membership_status") == "active"
        for membership in canon.by_type("WorkspaceMembership")
    )

    if not has_members:
        return

    if not as_user:
        console.print(
            "[bold red]Error:[/bold red] --as-user is required -- this "
            "Workspace already has members."
        )
        raise typer.Exit(code=1)

    try:
        require(canon, as_user, "project.manage", workspace_id=workspace_id)
    except PermissionDenied as error:
        console.print(f"[bold red]Denied:[/bold red] {error.message} ({error.code})")
        raise typer.Exit(code=1)

project_app = typer.Typer(
    help="Create and list Projects (v0.78.0 Workspace Foundation).",
    no_args_is_help=True,
)

reference_app = typer.Typer(
    help=(
        "Add, remove, and list a Project's PROJECT_REFERENCES edges "
        "(v0.80.0 Project References)."
    ),
    no_args_is_help=True,
)
project_app.add_typer(reference_app, name="reference")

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
    as_user: str = typer.Option(
        None,
        "--as-user",
        help=(
            "Acting user's id or email. Required once --workspace already "
            "has active members (v0.81.0)."
        ),
    ),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Author a new Project `entity.yaml` under `knowledge/projects/`.

    Fails (exit code 1) if `--workspace` doesn't resolve to a real
    Workspace in the Canon -- checked eagerly here for fast feedback,
    the same integrity `forge validate`'s
    `CrossReferenceIntegrityValidator` would enforce afterward anyway,
    just without the write-then-fail round trip. Also fails if
    `--workspace` has active members and either `--as-user` is missing
    or doesn't hold `project.manage` there (v0.81.0) -- see this
    module's own docstring.
    """

    knowledge_root = _knowledge_root(path)
    canon = CanonLoader().load(knowledge_root)

    if workspace not in {entity.id for entity in canon.by_type("Workspace")}:
        console.print(
            f"[bold red]Error:[/bold red] no Workspace found with id '{workspace}'"
        )
        raise typer.Exit(code=1)

    _guard(canon, as_user=as_user, workspace_id=workspace)

    with cli_canon_write(knowledge_root, console) as write:
        entity_id = reserve_explicit_or_allocate(write, "Project", id_)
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


# ----------------------------------------------------------------------
# v0.80.0 -- "Project References"
# ----------------------------------------------------------------------


def _relationship_yaml(
    *,
    rel_id: str,
    source_id: str,
    source_name: str,
    target_id: str,
    target_type: str,
    target_name: str,
    description: str,
) -> str:
    data: dict = {
        "id": rel_id,
        "type": "PROJECT_REFERENCES",
        "status": "CANON",
        "version": "1.0.0",
        "source": {
            "id": source_id,
            "type": "Project",
            "name": source_name,
        },
        "target": {
            "id": target_id,
            "type": target_type,
            "name": target_name,
        },
    }

    if description:
        data["description"] = description

    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def _display_name(entity) -> str:
    return str(entity.get("name") or entity.get("title") or entity.id)


@reference_app.command("add")
def reference_add_command(
    project: str = typer.Argument(..., help="Referencing Project's id, e.g. NUM-PROJ-000001."),
    entity: str = typer.Argument(..., help="The Canon entity id to reference."),
    description: str = typer.Option(
        "", "--description", help="Optional free-text description of why this is referenced."
    ),
    as_user: str = typer.Option(
        None,
        "--as-user",
        help=(
            "Acting user's id or email. Required once the Project's "
            "Workspace already has active members (v0.81.0)."
        ),
    ),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Declare a `PROJECT_REFERENCES` edge from `project` to `entity`.

    Fails fast (exit code 1, before writing anything) if: `project`
    doesn't resolve to a real Project; `entity` doesn't resolve to a
    real entity; `entity`'s type isn't a valid PROJECT_REFERENCES
    target (Workspace/Project themselves, or an unregistered type);
    this exact reference already exists; or (v0.81.0) the Project's
    Workspace has active members and `--as-user` is missing or lacks
    `project.manage` there. Each of these is a real
    `RelationshipValidator`/ontology/permission rule this command
    checks eagerly, the same "fail before writing, not after"
    precedent `project create` set for its own `--workspace` check.
    """

    knowledge_root = _knowledge_root(path)
    canon = CanonLoader().load(knowledge_root)

    project_entity = canon.entities.get(project)

    if project_entity is None or project_entity.type != "Project":
        console.print(
            f"[bold red]Error:[/bold red] no Project found with id '{project}'"
        )
        raise typer.Exit(code=1)

    project_workspace_id = (project_entity.get("workspace") or {}).get("id")

    if project_workspace_id:
        _guard(canon, as_user=as_user, workspace_id=project_workspace_id)

    target_entity = canon.entities.get(entity)

    if target_entity is None:
        console.print(
            f"[bold red]Error:[/bold red] no entity found with id '{entity}'"
        )
        raise typer.Exit(code=1)

    model = CanonicalKnowledgeModel.build_from_root(knowledge_root)
    ontology_rule = model.query.ontology.get("PROJECT_REFERENCES")

    if ontology_rule is not None and not ontology_rule.allows("Project", target_entity.type):
        console.print(
            f"[bold red]Error:[/bold red] '{target_entity.type}' is not a valid "
            "PROJECT_REFERENCES target"
        )
        raise typer.Exit(code=1)

    existing = model.query.related(project, "PROJECT_REFERENCES", direction="outgoing")

    if any(ref.id == entity for ref in existing):
        console.print(
            f"[bold yellow]Already referenced:[/bold yellow] {project} already "
            f"references {entity}"
        )
        raise typer.Exit(code=1)

    with cli_canon_write(knowledge_root, console):
        rel_id = next_relationship_id(knowledge_root)
        slug = slugify(f"{project_entity.get('slug') or project} references {slugify(str(target_entity.get('name') or entity))}")

        body = _relationship_yaml(
            rel_id=rel_id,
            source_id=project,
            source_name=_display_name(project_entity),
            target_id=entity,
            target_type=target_entity.type,
            target_name=_display_name(target_entity),
            description=description,
        )

        entity_path = write_entity(
            knowledge_root,
            collection="relationships",
            entity_id=rel_id,
            slug=slug,
            yaml_body=body,
        )

    if as_json:
        console.print_json(
            data={"id": rel_id, "project": project, "entity": entity, "path": str(entity_path)}
        )
    else:
        console.print(
            f"[bold green]Referenced[/bold green] {entity} "
            f"({target_entity.type}) from {project} -> {entity_path}"
        )
        console.print("Run [bold]forge validate[/bold] to confirm it's well-formed.")


@reference_app.command("remove")
def reference_remove_command(
    project: str = typer.Argument(..., help="Referencing Project's id."),
    entity: str = typer.Argument(..., help="The referenced Canon entity id to un-reference."),
    as_user: str = typer.Option(
        None,
        "--as-user",
        help=(
            "Acting user's id or email. Required once the Project's "
            "Workspace already has active members (v0.81.0)."
        ),
    ),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Delete the `PROJECT_REFERENCES` relationship entity from
    `project` to `entity`, if one exists.

    The first command in this codebase that deletes a Canon entity
    file rather than only ever creating/updating one -- reasonable
    here because undeclaring a reference is meant to be reversible
    and cheap (just `reference add` it back), unlike deleting real
    authored content. Fails (exit code 1) if no such reference exists
    rather than silently no-op-ing, or (v0.81.0) if the Project's
    Workspace has active members and `--as-user` is missing or lacks
    `project.manage` there.
    """

    knowledge_root = _knowledge_root(path)
    canon = CanonLoader().load(knowledge_root)

    project_entity = canon.entities.get(project)
    project_workspace_id = (
        (project_entity.get("workspace") or {}).get("id") if project_entity else None
    )

    if project_workspace_id:
        _guard(canon, as_user=as_user, workspace_id=project_workspace_id)

    match = None

    for rel in canon.relationships():
        if rel.type != "PROJECT_REFERENCES":
            continue

        source = rel.get("source") or {}
        target = rel.get("target") or {}

        if source.get("id") == project and target.get("id") == entity:
            match = rel
            break

    if match is None:
        console.print(
            f"[bold red]Error:[/bold red] no PROJECT_REFERENCES from '{project}' "
            f"to '{entity}' found"
        )
        raise typer.Exit(code=1)

    with cli_canon_write(knowledge_root, console) as write:
        write.remove_tree(match.source_path.parent)

    if as_json:
        console.print_json(
            data={"id": match.id, "project": project, "entity": entity, "removed": True}
        )
    else:
        console.print(
            f"[bold green]Removed[/bold green] reference {match.id} "
            f"({project} -> {entity})"
        )


@reference_app.command("list")
def reference_list_command(
    project: str = typer.Argument(..., help="Project id to show references for."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """List a Project's declared references, plus the resolved
    dependency/local counts from `KnowledgeQuery.for_project()` --
    the "12 referenced" / "N dependencies" / "M local" breakdown the
    v0.80.0 brief asks a project summary to show."""

    knowledge_root = _knowledge_root(path)
    model = CanonicalKnowledgeModel.build_from_root(knowledge_root)
    query = model.query

    project_entity = query.get(project)

    if project_entity is None or project_entity.type != "Project":
        console.print(
            f"[bold red]Error:[/bold red] no Project found with id '{project}'"
        )
        raise typer.Exit(code=1)

    composition = query.for_project(project)

    if as_json:
        console.print(
            json.dumps(
                {
                    "project": project,
                    "local_count": len(composition.local),
                    "referenced": [
                        {"id": e.id, "type": e.type, "name": _display_name(e)}
                        for e in composition.referenced
                    ],
                    "dependency_count": len(composition.dependencies),
                }
            )
        )
        return

    if not composition.referenced:
        console.print(
            f"No references declared for {project}. Add one with "
            "[bold]forge project reference add[/bold]."
        )
    else:
        table = Table(title=f"References for {project}")
        table.add_column("ID")
        table.add_column("Type")
        table.add_column("Name")

        for referenced in composition.referenced:
            table.add_row(referenced.id, referenced.type, _display_name(referenced))

        console.print(table)

    console.print(
        f"[bold]{len(composition.referenced)}[/bold] referenced, "
        f"[bold]{len(composition.dependencies)}[/bold] resolved dependencies, "
        f"[bold]{len(composition.local)}[/bold] local."
    )
