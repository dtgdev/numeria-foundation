"""``forge auth``: passkey enrolment and session control (B1).

The local CLI is local trust (D18): whoever can run it can already edit
the checkout. So this is where a person's *first* passkey is started
(plan decision P3), and where any passkey or session can be removed,
for example after a lost device.

Nothing here writes Canon. Everything lives in ``var/auth/``
(:mod:`numeria_forge.auth_store`).
"""

from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from numeria_forge.auth_store import ENROLMENT_SECONDS, AuthStore, AuthStoreError
from numeria_forge.commands._shared import resolve_knowledge_root

console = Console()
auth_app = typer.Typer(help="Passkey set-up codes, passkeys and sessions (stored in var/auth/).", no_args_is_help=True)
passkeys_app = typer.Typer(help="List or remove registered passkeys.", no_args_is_help=True)
sessions_app = typer.Typer(help="List or end Studio sessions.", no_args_is_help=True)
auth_app.add_typer(passkeys_app, name="passkeys")
auth_app.add_typer(sessions_app, name="sessions")

_PATH_HELP = "Foundation root, directory containing knowledge/, or knowledge root."


def _store(path: Path) -> AuthStore:
    return AuthStore(resolve_knowledge_root(path).parent)


def _active_user(path: Path, user_id: str) -> dict:
    from numeria_forge.canon_access import _access_entities

    for entity in _access_entities(resolve_knowledge_root(path)):
        if entity.get("type") == "User" and entity.get("id") == user_id:
            if entity.get("account_status") != "active":
                console.print(f"[bold red]Error:[/bold red] User {user_id} is not active.")
                raise typer.Exit(code=1)
            return entity
    console.print(f"[bold red]Error:[/bold red] No User {user_id} in this Canon.")
    raise typer.Exit(code=1)


def _when(value: float | None) -> str:
    if not value:
        return "-"
    return _dt.datetime.fromtimestamp(value).strftime("%Y-%m-%d %H:%M")


@auth_app.command("enrol")
def enrol(
    user: str = typer.Option(..., "--user", help="The User ID, for example NUM-USR-000001."),
    path: Path = typer.Option(Path.cwd(), "--path", help=_PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Print machine-readable output."),
) -> None:
    """Print a one-time code that lets USER register a passkey in the Studio."""

    entity = _active_user(path, user)
    code = _store(path).create_enrolment(user)
    minutes = ENROLMENT_SECONDS // 60
    if as_json:
        typer.echo(json.dumps({"user_id": user, "code": code, "valid_minutes": minutes}))
        return
    name = entity.get("display_name") or entity.get("name") or user
    console.print(f"Passkey set-up code for {name} ({user}):")
    console.print(f"\n    [bold]{code}[/bold]\n", highlight=False)
    console.print(
        f"Valid once, for {minutes} minutes. In the Studio, choose “Set up a passkey” and enter it. "
        "Don't share it: anyone with it can register a passkey for this user."
    )


@passkeys_app.command("list")
def passkeys_list(
    user: str | None = typer.Option(None, "--user", help="Only this User's passkeys."),
    path: Path = typer.Option(Path.cwd(), "--path", help=_PATH_HELP),
    include_removed: bool = typer.Option(False, "--include-removed", help="Also show removed passkeys."),
    as_json: bool = typer.Option(False, "--json", help="Print machine-readable output."),
) -> None:
    """List registered passkeys (no key material is shown)."""

    credentials = _store(path).list_credentials(user, include_revoked=include_removed)
    if as_json:
        typer.echo(json.dumps([
            {
                "credential_id": c.credential_id, "user_id": c.user_id, "label": c.label,
                "created_at": c.created_at, "last_used_at": c.last_used_at, "removed_at": c.revoked_at,
                "counter_warning": c.counter_warning_at is not None,
            }
            for c in credentials
        ]))
        return
    table = Table(title="Passkeys")
    for column in ("ID", "User", "Label", "Created", "Last used", "State"):
        table.add_column(column)
    for c in credentials:
        state = "removed" if c.revoked_at else ("counter warning" if c.counter_warning_at else "active")
        table.add_row(c.credential_id[:16], c.user_id, c.label, _when(c.created_at), _when(c.last_used_at), state)
    console.print(table)


@passkeys_app.command("revoke")
def passkeys_revoke(
    credential: str = typer.Argument(..., help="The passkey ID, or the start of it, from `forge auth passkeys list`."),
    path: Path = typer.Option(Path.cwd(), "--path", help=_PATH_HELP),
) -> None:
    """Remove a passkey. Every session it started ends too."""

    store = _store(path)
    matches = [c for c in store.list_credentials() if c.credential_id.startswith(credential)]
    if len(matches) != 1:
        console.print(
            f"[bold red]Error:[/bold red] {'No' if not matches else 'More than one'} passkey matches {credential!r}."
        )
        raise typer.Exit(code=1)
    removed = store.revoke_credential(matches[0].credential_id)
    console.print(f"Removed passkey “{removed.label}” of {removed.user_id}; its sessions have ended.")


@sessions_app.command("list")
def sessions_list(
    user: str | None = typer.Option(None, "--user", help="Only this User's sessions."),
    path: Path = typer.Option(Path.cwd(), "--path", help=_PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Print machine-readable output."),
) -> None:
    """List live sessions."""

    sessions = _store(path).list_sessions(user)
    if as_json:
        typer.echo(json.dumps([
            {
                "session_id": s.session_id, "user_id": s.user_id, "method": s.method,
                "created_at": s.created_at, "last_seen_at": s.last_seen_at,
            }
            for s in sessions
        ]))
        return
    table = Table(title="Live sessions")
    for column in ("ID", "User", "Signed in with", "Started", "Last seen"):
        table.add_column(column)
    for s in sessions:
        table.add_row(s.session_id[:12], s.user_id, s.method, _when(s.created_at), _when(s.last_seen_at))
    console.print(table)


@sessions_app.command("revoke")
def sessions_revoke(
    session: str | None = typer.Argument(None, help="A session ID, or the start of it."),
    user: str | None = typer.Option(None, "--user", help="End every session of this User."),
    everyone: bool = typer.Option(False, "--all", help="End every session of every user."),
    path: Path = typer.Option(Path.cwd(), "--path", help=_PATH_HELP),
) -> None:
    """End one session, all of a user's, or all of them."""

    store = _store(path)
    chosen = sum(bool(x) for x in (session, user, everyone))
    if chosen != 1:
        console.print("[bold red]Error:[/bold red] Give exactly one of SESSION, --user or --all.")
        raise typer.Exit(code=1)
    if session:
        matches = [s for s in store.list_sessions() if s.session_id.startswith(session)]
        if len(matches) != 1:
            console.print(
                f"[bold red]Error:[/bold red] {'No' if not matches else 'More than one'} live session matches {session!r}."
            )
            raise typer.Exit(code=1)
        try:
            store.revoke_session(matches[0].session_id)
        except AuthStoreError as error:
            console.print(f"[bold red]Error:[/bold red] {error}")
            raise typer.Exit(code=1) from error
        console.print(f"Ended session {matches[0].session_id[:12]} of {matches[0].user_id}.")
        return
    count = store.revoke_sessions(user_id=user)
    console.print(f"Ended {count} session{'s' if count != 1 else ''}.")
