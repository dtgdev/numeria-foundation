"""`forge user` -- the v0.81.0 ("Permission Foundation") CLI surface
for creating and listing `User` entities, the identity `Workspace
Membership` and the whole `numeria_forge.permissions` evaluator are
built on. See docs/architecture/PERMISSIONS.md.

    forge user create   -- author a new User entity.yaml
    forge user list     -- list every User in the Canon

Deliberately no `forge user delete` -- deactivate instead
(`--account-status inactive` isn't exposed as its own subcommand
either, in this release; edit the `entity.yaml` directly, matching
how every other Canon entity's lifecycle is currently managed outside
Studio's dedicated authoring flows). Removing a User outright would
orphan any `WorkspaceMembership` still pointing at it -- exactly the
kind of dangling reference `CrossReferenceIntegrityValidator` exists
to catch, so it's caught rather than silently allowed either way.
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
from numeria_forge.domain.canon.loader import CanonLoader

console = Console()

user_app = typer.Typer(
    help="Create and list Users (v0.81.0 Permission Foundation).",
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


def _user_yaml(
    *, entity_id: str, name: str, slug: str, email: str, display_name: str, account_status: str
) -> str:
    data: dict = {
        "id": entity_id,
        "name": name,
        "type": "User",
        "status": "CANON",
        "version": "1.0.0",
        "slug": slug,
        "email": email,
        "display_name": display_name,
        "account_status": account_status,
    }

    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


@user_app.command("create")
def create_command(
    email: str = typer.Argument(..., help="The User's email, e.g. dtgdev@gmail.com."),
    display_name: str = typer.Option(
        ..., "--display-name", help="Human-readable name, e.g. 'Dawit Gebremichael'."
    ),
    slug: str = typer.Option(
        None, "--slug", help="URL-safe identifier. Defaults to a slugified display name."
    ),
    id_: str = typer.Option(
        None, "--id", help="Explicit NUM-USR-###### id. Defaults to the next unused id."
    ),
    account_status: str = typer.Option(
        "active",
        "--account-status",
        help="active | inactive | suspended.",
    ),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Author a new User `entity.yaml` under `knowledge/users/`.

    Fails (exit code 1) if a User with this email already exists --
    checked eagerly, the same "fail before writing" precedent every
    other `forge <noun> create` command in this codebase follows.
    """

    knowledge_root = _knowledge_root(path)
    canon = CanonLoader().load(knowledge_root)

    if any(user.get("email") == email for user in canon.by_type("User")):
        console.print(
            f"[bold red]Error:[/bold red] a User with email '{email}' already exists"
        )
        raise typer.Exit(code=1)

    with cli_canon_write(knowledge_root, console) as write:
        entity_id = reserve_explicit_or_allocate(write, "User", id_)
        resolved_slug = slug or slugify(display_name)

        body = _user_yaml(
            entity_id=entity_id,
            name=display_name,
            slug=resolved_slug,
            email=email,
            display_name=display_name,
            account_status=account_status,
        )

        try:
            entity_path = write_entity(
                knowledge_root,
                collection="users",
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
                {"id": entity_id, "email": email, "slug": resolved_slug, "path": str(entity_path)}
            )
        )
    else:
        console.print(
            f"[bold green]Created[/bold green] {entity_id} "
            f"({email}) -> {entity_path}"
        )
        console.print("Run [bold]forge validate[/bold] to confirm it's well-formed.")


@user_app.command("list")
def list_command(
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """List every User entity in the Canon."""

    knowledge_root = _knowledge_root(path)
    canon = CanonLoader().load(knowledge_root)
    users = sorted(canon.by_type("User"), key=lambda entity: entity.id)

    if as_json:
        console.print(
            json.dumps(
                [
                    {
                        "id": user.id,
                        "email": user.get("email"),
                        "display_name": user.get("display_name"),
                        "account_status": user.get("account_status"),
                    }
                    for user in users
                ]
            )
        )
        return

    if not users:
        console.print("No Users found. Create one with [bold]forge user create[/bold].")
        return

    table = Table()
    table.add_column("ID")
    table.add_column("Email")
    table.add_column("Display Name")
    table.add_column("Account Status")

    for user in users:
        table.add_row(
            user.id,
            str(user.get("email", "")),
            str(user.get("display_name", "")),
            str(user.get("account_status", "")),
        )

    console.print(table)
