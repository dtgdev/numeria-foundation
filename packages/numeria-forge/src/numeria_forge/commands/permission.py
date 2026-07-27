"""`forge permission` -- the v0.81.0 ("Permission Foundation") CLI
surface for asking the central authorization evaluator a question
directly, without attempting the underlying mutation. Useful for
scripting ("would this be allowed") and for a person checking their
own access before running something that writes.

    forge permission check --user ... --workspace ... --action ...
"""

from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.console import Console

from numeria_forge.commands._shared import resolve_knowledge_root
from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.permissions import CAPABILITIES, can, resolve_user, role_for

console = Console()

permission_app = typer.Typer(
    help="Query the permission evaluator directly (v0.81.0 Permission Foundation).",
    no_args_is_help=True,
)

PATH_HELP = (
    "Foundation root (containing numeria.yaml), a directory containing "
    "knowledge/, or a knowledge root itself. Defaults to the current "
    "directory."
)


@permission_app.command("check")
def check_command(
    user: str = typer.Option(..., "--user", help="User id or email."),
    workspace: str = typer.Option(..., "--workspace", help="Workspace id, e.g. NUM-WS-000001."),
    action: str = typer.Option(
        ...,
        "--action",
        help=(
            "A recognized capability, e.g. media.publish. Run without "
            "--action to see the full list."
        ),
    ),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Report whether `--user` may currently perform `--action` on
    `--workspace`, and why.

    Exit code 0 if allowed, 1 if denied -- scriptable
    (``forge permission check ... || echo "blocked"``), matching
    `forge validate`'s own exit-code convention. Never mutates
    anything; this is purely a read of the same evaluator every gated
    `forge` command calls internally.
    """

    target = path if path is not None else Path.cwd()
    knowledge_root = resolve_knowledge_root(target)
    canon = CanonLoader().load(knowledge_root)

    if action not in CAPABILITIES:
        console.print(
            f"[bold red]Error:[/bold red] '{action}' is not a recognized capability."
        )
        console.print(f"Recognized: {', '.join(sorted(CAPABILITIES))}")
        raise typer.Exit(code=1)

    resolved_user = resolve_user(canon, user)
    role = role_for(canon, resolved_user.id, workspace) if resolved_user else None
    allowed = can(canon, user, action, workspace_id=workspace)

    if as_json:
        console.print(
            json.dumps(
                {
                    "user": user,
                    "resolved_user_id": resolved_user.id if resolved_user else None,
                    "workspace": workspace,
                    "action": action,
                    "role": role,
                    "allowed": allowed,
                }
            )
        )
    elif allowed:
        console.print(
            f"[bold green]ALLOWED[/bold green] -- '{user}' (role: {role}) "
            f"may perform '{action}' on '{workspace}'."
        )
    else:
        reason = (
            f"role '{role}' does not include '{action}'"
            if role is not None
            else f"'{user}' is not an active member of '{workspace}'"
        )
        console.print(f"[bold red]DENIED[/bold red] -- {reason}.")

    raise typer.Exit(code=0 if allowed else 1)
