"""Read-only local Canon access setup checks (A0)."""

from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from numeria_forge.canon_access import inspect_canon_access
from numeria_forge.commands._shared import resolve_knowledge_root

console = Console()
canon_app = typer.Typer(help="Inspect local Canon write access setup.", no_args_is_help=True)
access_app = typer.Typer(help="Check governing workspace and owner setup.", no_args_is_help=True)
canon_app.add_typer(access_app, name="access")


@access_app.command("check")
def access_check(
    path: Path = typer.Option(
        Path.cwd(), "--path",
        help="Foundation root, directory containing knowledge/, or knowledge root.",
    ),
    as_json: bool = typer.Option(False, "--json", help="Print machine-readable output."),
) -> None:
    """Report access setup without writing any file."""
    report = inspect_canon_access(resolve_knowledge_root(path))
    if as_json:
        console.print(json.dumps(report.as_dict(), sort_keys=True))
    else:
        state = "READY" if report.ready else "NOT READY"
        console.print(f"Canon access: [bold {'green' if report.ready else 'red'}]{state}[/]")
        console.print(f"Foundation: {report.foundation_root}")
        console.print(f"Governing workspace: {report.configured_workspace or '(not configured)'}")
        console.print(f"Workspace exists: {'yes' if report.workspace_exists else 'no'}")
        table = Table(title="Active members and capabilities")
        table.add_column("User")
        table.add_column("Role")
        table.add_column("Capabilities")
        for member in report.capable_members:
            capabilities = member.get("capabilities", [])
            relevant = [
                capability for capability in capabilities
                if capability == "canon.write" or capability.startswith("media.") or capability == "members.manage"
            ]
            table.add_row(
                str(member.get("display_name") or member.get("user_id")),
                str(member.get("role")),
                ", ".join(relevant) or "—",
            )
        console.print(table)
        for issue in report.issues:
            console.print(f"[red]• {issue}[/red]")
        if report.ready:
            console.print("Canon writes are enabled for the configured local workspace.")
        else:
            console.print("Canon writes are refused until setup is complete.")
    if not report.ready:
        raise typer.Exit(code=1)


def _local_os_user() -> str:
    import getpass
    import re

    try:
        raw = getpass.getuser()
    except Exception:  # noqa: BLE001 - attribution must never block setup
        raw = "unknown"
    return re.sub(r"[^A-Za-z0-9_-]+", "-", raw).strip("-")[:40] or "unknown"


@access_app.command("bootstrap")
def access_bootstrap(
    workspace_name: str = typer.Option(..., "--workspace-name", help="Name of the first Workspace."),
    user_email: str = typer.Option(..., "--user-email", help="Email of the first owner."),
    display_name: str = typer.Option(..., "--display-name", help="Display name of the first owner."),
    path: Path = typer.Option(
        None, "--path",
        help="Foundation root, directory containing knowledge/, or knowledge root. Defaults to the current directory.",
    ),
    as_json: bool = typer.Option(False, "--json", help="Print machine-readable output."),
) -> None:
    """A12: set up a fresh install. Creates the first Workspace, User and
    active owner membership in one Canon write, only while the Canon has no
    memberships at all. Doesn't edit numeria.yaml: prints the
    `canon.governing_workspace` setting for the owner to add."""

    import secrets
    from datetime import datetime, timezone

    from numeria_forge.canon_access import (
        CanonAccessAlreadyBootstrapped,
        CanonAccessNotConfigured,
        require_fresh_bootstrap_allowed,
    )
    from numeria_forge.commands._workspace_shared import slugify, write_entity
    from numeria_forge.commands.user import _user_yaml
    from numeria_forge.commands.workspace import _workspace_yaml
    from numeria_forge.integrity import (
        CanonIdError,
        CanonLockTimeout,
        CanonWriteRejected,
        LedgerError,
        open_canon_write,
    )
    from numeria_forge.permissions.membership import _membership_yaml

    knowledge_root = resolve_knowledge_root(path if path is not None else Path.cwd())

    def _fail(code: str, message: str) -> None:
        console.print(f"[bold red]{code}:[/bold red] ", end="")
        console.print(message, markup=False, highlight=False)
        raise typer.Exit(code=1)

    for label, value in (("--workspace-name", workspace_name), ("--user-email", user_email), ("--display-name", display_name)):
        if not value.strip():
            _fail("invalid_argument", f"{label} must not be empty")

    # Fail fast before taking the lock; CanonWrite re-checks under the lock.
    try:
        require_fresh_bootstrap_allowed(knowledge_root)
    except (CanonAccessAlreadyBootstrapped, CanonAccessNotConfigured) as error:
        _fail(error.code, str(error))

    os_user = _local_os_user()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    # Unique per run: a rolled-back attempt keeps its ledger reservations
    # (IDs are never reused), so a retry needs a fresh label (D8 guard).
    event = f"canon-access-bootstrap.local-os-user.{os_user}.{stamp}.{secrets.token_hex(4)}"

    try:
        with open_canon_write(knowledge_root, setup_fresh_bootstrap=True, event=event) as write:
            workspace_id = write.allocate_for_type("Workspace")
            user_id = write.allocate_for_type("User")
            membership_id = write.allocate_for_type("WorkspaceMembership")

            workspace_slug = slugify(workspace_name)
            user_slug = slugify(display_name)
            membership_slug = slugify(f"{user_slug} owner of {workspace_id}")

            write_entity(
                knowledge_root, collection="workspaces", entity_id=workspace_id, slug=workspace_slug,
                yaml_body=_workspace_yaml(
                    entity_id=workspace_id, name=workspace_name, slug=workspace_slug,
                    owner_id=user_id, description="",
                ),
            )
            write_entity(
                knowledge_root, collection="users", entity_id=user_id, slug=user_slug,
                yaml_body=_user_yaml(
                    entity_id=user_id, name=display_name, slug=user_slug, email=user_email,
                    display_name=display_name, account_status="active",
                ),
            )
            write_entity(
                knowledge_root, collection="memberships", entity_id=membership_id, slug=membership_slug,
                yaml_body=_membership_yaml(
                    entity_id=membership_id, name=f"{display_name} -- owner of {workspace_id}",
                    slug=membership_slug, user_id=user_id, workspace_id=workspace_id, role="owner",
                ),
            )
    except (
        CanonAccessAlreadyBootstrapped, CanonAccessNotConfigured, CanonWriteRejected,
        LedgerError, CanonIdError, CanonLockTimeout,
    ) as error:
        _fail(getattr(error, "code", None) or "Error", str(error))
    except FileExistsError as error:
        _fail("Error", f"{error} already exists")

    setting = f"canon:\n  governing_workspace: {workspace_id}"
    if as_json:
        console.print_json(
            data={
                "workspace": workspace_id,
                "user": user_id,
                "membership": membership_id,
                "event": event,
                "attributed_to": {"identity": "local-os-user", "name": os_user},
                "numeria_yaml_setting": {"canon": {"governing_workspace": workspace_id}},
            }
        )
        return
    console.print(
        f"[bold green]Bootstrapped[/bold green] workspace {workspace_id}, "
        f"owner {user_id} ({user_email}), membership {membership_id}."
    )
    console.print(f"Recorded as local OS user '{os_user}' (local-os-user), ledger event {event}.")
    console.print("numeria.yaml was not changed. Add this setting to it:")
    console.print(setting, markup=False, highlight=False)
    console.print("Then run: forge canon access check")
