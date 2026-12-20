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
    cli_canon_write,
    slugify,
    write_entity,
)
from numeria_forge.integrity import reserve_explicit_or_allocate
from numeria_forge.integrity import CanonAccessNotConfigured
from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.permissions import (
    MembershipError,
    add_member,
    change_role,
    remove_member,
)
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
    with cli_canon_write(knowledge_root, console) as write:
        entity_id = reserve_explicit_or_allocate(write, "Workspace", id_)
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
# v0.81.0 -- "Permission Foundation" / v0.82.0 -- "Permissions Studio"
# ----------------------------------------------------------------------
#
# Every mutation below delegates to `numeria_forge.permissions`
# (`add_member`/`change_role`/`remove_member`) rather than carrying
# the bootstrap rule, ownership-transfer gating, and final-owner
# protection inline -- v0.82.0 added a second caller (Studio's
# `/api/workspaces/{id}/members` endpoints) for this exact same
# mutation logic, and duplicating it there would have been the same
# "scattered rule" mistake the v0.81.0 evaluator itself was built to
# avoid, just moved up a layer. See `permissions/membership.py`'s own
# module docstring.


def _deny(error: MembershipError) -> None:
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

    knowledge_root = _knowledge_root(path)

    try:
        change = add_member(
            knowledge_root, workspace_id=workspace, user=user, role=role,
            actor=as_user, allow_first_owner_bootstrap=True,
        )
    except MembershipError as error:
        if error.code.startswith("permissions.denied."):
            _deny(error)  # type: ignore[arg-type]
        console.print(f"[bold red]Error:[/bold red] {error.message}")
        raise typer.Exit(code=1)
    except CanonAccessNotConfigured as error:
        console.print(f"[bold red]Error:[/bold red] canon_access_not_configured: {error}")
        raise typer.Exit(code=1) from error

    if as_json:
        console.print(
            json.dumps(
                {"id": change.membership_id, "user": change.user_id, "workspace": workspace, "role": role}
            )
        )
    else:
        console.print(
            f"[bold green]Added[/bold green] {change.user_id} as {role} of "
            f"{workspace} -> {change.path}"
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

    knowledge_root = _knowledge_root(path)

    try:
        change = change_role(
            knowledge_root, workspace_id=workspace, user=user, new_role=new_role, actor=as_user,
        )
    except MembershipError as error:
        if error.code.startswith("permissions.denied."):
            _deny(error)  # type: ignore[arg-type]
        console.print(f"[bold red]Error:[/bold red] {error.message}")
        raise typer.Exit(code=1)

    if as_json:
        console.print(
            json.dumps(
                {"id": change.membership_id, "user": change.user_id, "workspace": workspace, "role": new_role}
            )
        )
    else:
        console.print(
            f"[bold green]Updated[/bold green] {change.membership_id}: "
            f"{change.user_id} is now {new_role} of {workspace}"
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

    try:
        change = remove_member(
            knowledge_root, workspace_id=workspace, user=user, actor=as_user,
        )
    except MembershipError as error:
        if error.code.startswith("permissions.denied."):
            _deny(error)  # type: ignore[arg-type]
        console.print(f"[bold red]Error:[/bold red] {error.message}")
        raise typer.Exit(code=1)

    if as_json:
        console.print(
            json.dumps({"id": change.membership_id, "user": change.user_id, "workspace": workspace, "removed": True})
        )
    else:
        console.print(
            f"[bold green]Removed[/bold green] {change.user_id} from {workspace}"
        )
