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

v0.81.0 ("Permission Foundation") adds a nested `forge workspace
member` group -- declare, change, and revoke `WorkspaceMembership`
entities, the identity `numeria_forge.permissions` resolves roles
from. See docs/architecture/PERMISSIONS.md.

    forge workspace member list    -- show a Workspace's members
    forge workspace member add     -- declare a new membership
    forge workspace member role    -- change an existing member's role
    forge workspace member remove  -- revoke a membership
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
from numeria_forge.permissions import PermissionDenied, resolve_user, require
from numeria_forge.permissions.roles import ROLES

console = Console()

workspace_app = typer.Typer(
    help="Create and list Workspaces (v0.78.0 Workspace Foundation).",
    no_args_is_help=True,
)

member_app = typer.Typer(
    help=(
        "Add, remove, and list a Workspace's members and their roles "
        "(v0.81.0 Permission Foundation)."
    ),
    no_args_is_help=True,
)
workspace_app.add_typer(member_app, name="member")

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


# ----------------------------------------------------------------------
# v0.81.0 -- "Permission Foundation"
# ----------------------------------------------------------------------


def _active_memberships(canon, workspace_id: str) -> list:
    return [
        membership
        for membership in canon.by_type("WorkspaceMembership")
        if membership.get("workspace") == workspace_id
        and membership.get("membership_status") == "active"
    ]


def _active_owner_count(canon, workspace_id: str) -> int:
    return sum(
        1 for membership in _active_memberships(canon, workspace_id)
        if membership.get("role") == "owner"
    )


def _membership_for(canon, workspace_id: str, user_id: str):
    for membership in _active_memberships(canon, workspace_id):
        if membership.get("user") == user_id:
            return membership
    return None


def _is_sole_active_owner(canon, workspace_id: str, user_id: str) -> bool:
    membership = _membership_for(canon, workspace_id, user_id)
    return (
        membership is not None
        and membership.get("role") == "owner"
        and _active_owner_count(canon, workspace_id) <= 1
    )


def _membership_yaml(
    *, entity_id: str, name: str, slug: str, user_id: str, workspace_id: str, role: str
) -> str:
    data: dict = {
        "id": entity_id,
        "name": name,
        "type": "WorkspaceMembership",
        "status": "CANON",
        "version": "1.0.0",
        "slug": slug,
        "user": user_id,
        "workspace": workspace_id,
        "role": role,
        "membership_status": "active",
    }

    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def _deny(error: PermissionDenied) -> None:
    console.print(f"[bold red]Denied:[/bold red] {error.message} ({error.code})")
    raise typer.Exit(code=1)


@member_app.command("list")
def member_list_command(
    workspace: str = typer.Argument(..., help="Workspace id, e.g. NUM-WS-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """List every membership declared for a Workspace (active and
    revoked alike -- use `--json` to see `membership_status` per
    row)."""

    knowledge_root = _knowledge_root(path)
    canon = CanonLoader().load(knowledge_root)

    memberships = sorted(
        (
            membership
            for membership in canon.by_type("WorkspaceMembership")
            if membership.get("workspace") == workspace
        ),
        key=lambda entity: entity.id,
    )

    rows = []

    for membership in memberships:
        user = canon.entities.get(membership.get("user"))
        rows.append(
            {
                "id": membership.id,
                "user_id": membership.get("user"),
                "email": user.get("email") if user else None,
                "display_name": user.get("display_name") if user else None,
                "role": membership.get("role"),
                "membership_status": membership.get("membership_status"),
            }
        )

    if as_json:
        console.print(json.dumps(rows))
        return

    if not rows:
        console.print(
            f"No members declared for {workspace}. Add one with "
            "[bold]forge workspace member add[/bold]."
        )
        return

    table = Table(title=f"Members of {workspace}")
    table.add_column("User")
    table.add_column("Role")
    table.add_column("Status")

    for row in rows:
        table.add_row(
            f"{row['display_name'] or row['email'] or row['user_id']} ({row['user_id']})",
            str(row["role"]),
            str(row["membership_status"]),
        )

    console.print(table)


@member_app.command("add")
def member_add_command(
    workspace: str = typer.Argument(..., help="Workspace id, e.g. NUM-WS-000001."),
    user: str = typer.Argument(..., help="User id or email to add."),
    role: str = typer.Option(..., "--role", help=f"One of: {', '.join(ROLES)}."),
    as_user: str = typer.Option(
        None,
        "--as-user",
        help=(
            "The acting user's id or email. Required once the Workspace "
            "already has at least one active member; omit only to "
            "bootstrap a brand-new Workspace's first Owner."
        ),
    ),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Declare a `WorkspaceMembership` connecting `user` to `workspace`
    with `role`.

    Bootstrap rule: a Workspace with zero active memberships has no
    one who could authorize the first one, so `--as-user` is not
    required for it -- but that first membership must itself be
    `--role owner`, so the Workspace never ends up with members and no
    Owner. Every membership after the first requires `--as-user` to
    hold the `members.manage` capability (Owner or Administrator).
    """

    if role not in ROLES:
        console.print(
            f"[bold red]Error:[/bold red] '{role}' is not one of: {', '.join(ROLES)}"
        )
        raise typer.Exit(code=1)

    knowledge_root = _knowledge_root(path)
    canon = CanonLoader().load(knowledge_root)

    if workspace not in {entity.id for entity in canon.by_type("Workspace")}:
        console.print(
            f"[bold red]Error:[/bold red] no Workspace found with id '{workspace}'"
        )
        raise typer.Exit(code=1)

    target_user = resolve_user(canon, user)

    if target_user is None:
        console.print(f"[bold red]Error:[/bold red] no User found matching '{user}'")
        raise typer.Exit(code=1)

    existing_members = _active_memberships(canon, workspace)

    if existing_members:
        if not as_user:
            console.print(
                "[bold red]Error:[/bold red] --as-user is required -- this "
                "Workspace already has members."
            )
            raise typer.Exit(code=1)

        try:
            require(canon, as_user, "members.manage", workspace_id=workspace)
        except PermissionDenied as error:
            _deny(error)
    elif role != "owner":
        console.print(
            "[bold red]Error:[/bold red] this Workspace has no members yet -- "
            "its first member must be --role owner."
        )
        raise typer.Exit(code=1)

    if _membership_for(canon, workspace, target_user.id) is not None:
        console.print(
            f"[bold yellow]Already a member:[/bold yellow] '{user}' is already "
            f"an active member of '{workspace}'"
        )
        raise typer.Exit(code=1)

    entity_id = next_entity_id(knowledge_root, "WorkspaceMembership")
    slug = slugify(f"{target_user.get('slug') or target_user.id} {role} of {workspace}")
    name = f"{target_user.get('display_name') or target_user.id} -- {role} of {workspace}"

    body = _membership_yaml(
        entity_id=entity_id,
        name=name,
        slug=slug,
        user_id=target_user.id,
        workspace_id=workspace,
        role=role,
    )

    entity_path = write_entity(
        knowledge_root,
        collection="memberships",
        entity_id=entity_id,
        slug=slug,
        yaml_body=body,
    )

    if as_json:
        console.print(
            json.dumps({"id": entity_id, "user": target_user.id, "workspace": workspace, "role": role})
        )
    else:
        console.print(
            f"[bold green]Added[/bold green] {target_user.id} as {role} of "
            f"{workspace} -> {entity_path}"
        )


@member_app.command("role")
def member_role_command(
    workspace: str = typer.Argument(..., help="Workspace id, e.g. NUM-WS-000001."),
    user: str = typer.Argument(..., help="User id or email whose role changes."),
    new_role: str = typer.Argument(..., help=f"One of: {', '.join(ROLES)}."),
    as_user: str = typer.Option(..., "--as-user", help="The acting user's id or email."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Change an existing member's role in place (rewrites their
    `WorkspaceMembership` `entity.yaml`, same file/id -- a role change
    is not a new membership).

    Transferring ownership (`new_role == owner`, or demoting someone
    who currently holds it) requires `--as-user` to already hold
    `workspace.owner.change` -- only an Owner can do either, matching
    "only an Owner can transfer ownership." The final active Owner can
    never be demoted, regardless of who's asking -- that would leave
    the Workspace without one.
    """

    if new_role not in ROLES:
        console.print(
            f"[bold red]Error:[/bold red] '{new_role}' is not one of: {', '.join(ROLES)}"
        )
        raise typer.Exit(code=1)

    knowledge_root = _knowledge_root(path)
    canon = CanonLoader().load(knowledge_root)

    target_user = resolve_user(canon, user)

    if target_user is None:
        console.print(f"[bold red]Error:[/bold red] no User found matching '{user}'")
        raise typer.Exit(code=1)

    membership = _membership_for(canon, workspace, target_user.id)

    if membership is None:
        console.print(
            f"[bold red]Error:[/bold red] '{user}' is not an active member of "
            f"'{workspace}'"
        )
        raise typer.Exit(code=1)

    is_ownership_change = new_role == "owner" or membership.get("role") == "owner"
    action = "workspace.owner.change" if is_ownership_change else "members.manage"

    try:
        require(canon, as_user, action, workspace_id=workspace)
    except PermissionDenied as error:
        _deny(error)

    if membership.get("role") == "owner" and new_role != "owner":
        if _is_sole_active_owner(canon, workspace, target_user.id):
            console.print(
                "[bold red]Error:[/bold red] cannot demote the final active "
                f"Owner of '{workspace}' -- transfer ownership to someone "
                "else first."
            )
            raise typer.Exit(code=1)

    body = _membership_yaml(
        entity_id=membership.id,
        name=str(membership.get("name") or membership.id),
        slug=str(membership.get("slug") or slugify(membership.id)),
        user_id=target_user.id,
        workspace_id=workspace,
        role=new_role,
    )
    membership.source_path.write_text(body, encoding="utf-8")

    if as_json:
        console.print(
            json.dumps({"id": membership.id, "user": target_user.id, "workspace": workspace, "role": new_role})
        )
    else:
        console.print(
            f"[bold green]Updated[/bold green] {membership.id}: "
            f"{target_user.id} is now {new_role} of {workspace}"
        )


@member_app.command("remove")
def member_remove_command(
    workspace: str = typer.Argument(..., help="Workspace id, e.g. NUM-WS-000001."),
    user: str = typer.Argument(..., help="User id or email to remove."),
    as_user: str = typer.Option(..., "--as-user", help="The acting user's id or email."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Revoke a member's access (`membership_status: revoked`, not a
    file delete -- unlike `forge project reference remove`, a
    membership's history is worth keeping as an audit trail).

    The final active Owner can never be removed, regardless of who's
    asking, for the same reason `member role` blocks demoting them.
    """

    knowledge_root = _knowledge_root(path)
    canon = CanonLoader().load(knowledge_root)

    target_user = resolve_user(canon, user)

    if target_user is None:
        console.print(f"[bold red]Error:[/bold red] no User found matching '{user}'")
        raise typer.Exit(code=1)

    membership = _membership_for(canon, workspace, target_user.id)

    if membership is None:
        console.print(
            f"[bold red]Error:[/bold red] '{user}' is not an active member of "
            f"'{workspace}'"
        )
        raise typer.Exit(code=1)

    try:
        require(canon, as_user, "members.manage", workspace_id=workspace)
    except PermissionDenied as error:
        _deny(error)

    if _is_sole_active_owner(canon, workspace, target_user.id):
        console.print(
            "[bold red]Error:[/bold red] cannot remove the final active "
            f"Owner of '{workspace}' -- transfer ownership to someone else "
            "first."
        )
        raise typer.Exit(code=1)

    body = _membership_yaml(
        entity_id=membership.id,
        name=str(membership.get("name") or membership.id),
        slug=str(membership.get("slug") or slugify(membership.id)),
        user_id=target_user.id,
        workspace_id=workspace,
        role=str(membership.get("role")),
    )
    # Rewrite with membership_status: revoked rather than reusing
    # `_membership_yaml`'s always-active output.
    data = yaml.safe_load(body)
    data["membership_status"] = "revoked"
    membership.source_path.write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )

    if as_json:
        console.print(json.dumps({"id": membership.id, "user": target_user.id, "workspace": workspace, "removed": True}))
    else:
        console.print(
            f"[bold green]Removed[/bold green] {target_user.id} from {workspace}"
        )
