"""`forge production` -- the v0.85.0 ("Production Foundation") CLI
surface: author a governed `Production` rooted at an already-existing
Book, then ask it what state it's in. Mirrors `forge animation`'s
shape -- thin CLI wrapper, no business logic of its own beyond flag
parsing, YAML authoring, and printing what `numeria_forge.production`
already computed. The same "package does the work" convention every
prior `forge <noun>` command follows.

    forge production create  -- author a new Production rooted at a
                                 Book + the formal HAS_PRODUCTION edge
                                 (mirrors `forge animation create`'s
                                 entity+edge authoring pattern)
    forge production status  -- resolve_production(): the Story ->
                                 Artwork -> Voice -> Animation Timeline,
                                 each stage's state, and its underlying
                                 diagnostics. Generates nothing --
                                 "just visibility," per the release's
                                 own scope.
"""

from __future__ import annotations

from pathlib import Path

import typer
import yaml
from rich.console import Console

from numeria_forge.commands._shared import resolve_knowledge_root
from numeria_forge.commands._workspace_shared import (
    next_entity_id,
    next_relationship_id,
    slugify,
    write_entity,
)

console = Console()

production_app = typer.Typer(
    help="Author a governed Production rooted at a Book, and check its Story/Artwork/Voice/Animation status.",
    no_args_is_help=True,
)

PATH_HELP = (
    "Foundation root (containing numeria.yaml), a directory containing "
    "knowledge/, or a knowledge root itself. Defaults to the current "
    "directory."
)

_STATE_LABEL = {
    "not_started": "□ not started",
    "in_progress": "⚠ in progress",
    "ready": "✓ ready",
}

_STATE_COLOR = {
    "not_started": "white",
    "in_progress": "yellow",
    "ready": "green",
}


def _knowledge_root(path: Path | None) -> Path:
    target = path if path is not None else Path.cwd()
    return resolve_knowledge_root(target)


def _production_yaml(*, production_id: str, name: str, book_id: str) -> str:
    data: dict = {
        "id": production_id,
        "name": name,
        "type": "Production",
        "status": "CANON",
        "version": "1.0.0",
        "slug": slugify(name),
        "book": {"id": book_id},
    }
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def _relationship_yaml(
    *, rel_id: str, book_id: str, book_name: str, production_id: str, production_name: str
) -> str:
    data: dict = {
        "id": rel_id,
        "type": "HAS_PRODUCTION",
        "status": "CANON",
        "version": "1.0.0",
        "source": {"id": book_id, "type": "Book", "name": book_name},
        "target": {"id": production_id, "type": "Production", "name": production_name},
    }
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def _print_diagnostics(diagnostics) -> None:
    for diagnostic in diagnostics:
        color = {"error": "red", "warning": "yellow", "info": "cyan"}.get(
            diagnostic.severity.value, "white"
        )
        console.print(
            f"      [bold {color}]{diagnostic.severity.value}[/bold {color}] "
            f"{diagnostic.code}: {diagnostic.message}"
        )


# --------------------------------------------------------------- create


@production_app.command("create")
def create_command(
    book_id: str = typer.Argument(..., help="The Book this Production is producing, e.g. NUM-BOOK-000001."),
    name: str = typer.Option(None, "--name", help="Display name; defaults to the Book's own title."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Author a brand-new `Production` rooted at `book_id` -- it
    references the Book, nothing more, plus the formal
    `HAS_PRODUCTION` edge. A second Production against the same Book
    (a re-edit, a different episode cut) is never rejected -- the same
    permissive "several derived things over one source" convention
    `forge animation create` already established for
    `HAS_ANIMATION_DIRECTION`."""

    from numeria_forge.domain.canon.loader import CanonLoader

    knowledge_root = _knowledge_root(path)
    canon = CanonLoader().load(knowledge_root)

    book = canon.entities.get(book_id)
    if book is None or book.type != "Book":
        console.print(f"[bold red]Error:[/bold red] no Book found with id '{book_id}'")
        raise typer.Exit(code=1)

    book_name = str(book.get("title") or book.get("name") or book_id)
    production_name = name or book_name

    production_id = next_entity_id(knowledge_root, "Production")
    production_slug = slugify(production_name)

    entity_path = write_entity(
        knowledge_root,
        collection="productions",
        entity_id=production_id,
        slug=production_slug,
        yaml_body=_production_yaml(production_id=production_id, name=production_name, book_id=book_id),
    )

    rel_id = next_relationship_id(knowledge_root)
    rel_slug = slugify(f"{book.get('slug') or book_id} has production {production_slug}")
    write_entity(
        knowledge_root,
        collection="relationships",
        entity_id=rel_id,
        slug=rel_slug,
        yaml_body=_relationship_yaml(
            rel_id=rel_id, book_id=book_id, book_name=book_name,
            production_id=production_id, production_name=production_name,
        ),
    )

    if as_json:
        console.print_json(data={"id": production_id, "book": book_id, "path": str(entity_path)})
    else:
        console.print(f"[bold green]Created[/bold green] {production_id} -- {production_name} -> {entity_path}")
        console.print(f"Run [bold]forge production status {production_id}[/bold] to see its Timeline.")


# --------------------------------------------------------------- status


@production_app.command("status")
def status_command(
    production_id: str = typer.Argument(..., help="The Production id, e.g. NUM-PROD-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    reels_root: Path = typer.Option(
        None, "--reels-root",
        help="Root containing <reel_id>/manifest.json, for the Animation stage. Defaults to <knowledge_root>/../build/reels.",
    ),
    music_root: Path = typer.Option(
        None, "--music-root", help="Base directory for relative music paths. Defaults to <knowledge_root>/../music.",
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Resolve `production_id`'s Story -> Artwork -> Voice -> Animation
    Timeline and print each stage's state plus its underlying
    diagnostics. Read-only -- generates nothing, compiles nothing."""

    from numeria_forge.diagnostics import Severity
    from numeria_forge.knowledge import CanonicalKnowledgeModel
    from numeria_forge.production import ProductionResolutionError, resolve_production

    knowledge_root = _knowledge_root(path)
    default_reels_root = knowledge_root.parent / "build" / "reels"
    default_music_root = knowledge_root.parent / "music"
    reels_root_resolved = reels_root if reels_root is not None else default_reels_root
    music_root_resolved = music_root if music_root is not None else default_music_root

    model = CanonicalKnowledgeModel.build_from_root(knowledge_root)

    try:
        resolved = resolve_production(
            production_id,
            query=model.query,
            compiled_root=reels_root_resolved,
            music_root=music_root_resolved,
        )
    except ProductionResolutionError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    if as_json:
        console.print_json(
            data={
                "production_id": resolved.production_id,
                "book_id": resolved.book_id,
                "name": resolved.name,
                "overall_ready": resolved.overall_ready,
                "overall_percent": resolved.overall_percent,
                "stages": [
                    {
                        "name": stage.name,
                        "state": stage.state.value,
                        "diagnostics": [
                            {"severity": d.severity.value, "code": d.code, "message": d.message}
                            for d in stage.diagnostics
                        ],
                    }
                    for stage in resolved.stages
                ],
                "graph_diagnostics": [
                    {"severity": d.severity.value, "code": d.code, "message": d.message}
                    for d in resolved.graph_diagnostics
                ],
            }
        )
        return

    console.print(f"[bold]{resolved.name}[/bold]  ({resolved.production_id})")
    if resolved.graph_diagnostics:
        _print_diagnostics(resolved.graph_diagnostics)
    console.print()

    for index, stage in enumerate(resolved.stages):
        color = _STATE_COLOR[stage.state.value]
        label = _STATE_LABEL[stage.state.value]
        console.print(f"  [bold {color}]{label}[/bold {color}]  {stage.name.capitalize()}")
        if stage.diagnostics:
            _print_diagnostics(stage.diagnostics)
        if index < len(resolved.stages) - 1:
            console.print("      ↓")

    console.print()
    overall_color = "green" if resolved.overall_ready else "yellow"
    overall_label = "Ready" if resolved.overall_ready else "Not Ready"
    console.print(
        f"[bold]Overall:[/bold] {resolved.overall_percent}% -- "
        f"[bold {overall_color}]{overall_label}[/bold {overall_color}]"
    )


# --------------------------------------------------------------- plan


@production_app.command("plan")
def plan_command(
    production_id: str = typer.Argument(..., help="The Production id, e.g. NUM-PROD-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    reels_root: Path = typer.Option(
        None, "--reels-root",
        help="Root containing <reel_id>/manifest.json, for the Animation stage. Defaults to <knowledge_root>/../build/reels.",
    ),
    music_root: Path = typer.Option(
        None, "--music-root", help="Base directory for relative music paths. Defaults to <knowledge_root>/../music.",
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Calculate `production_id`'s valid next actions -- deterministically,
    from `STAGE_ORDER` and each stage's readiness (v0.86.0, "Producer
    Planning Foundation"). Recommends the single highest-priority next
    action, lists what's already available, and lists what's blocked
    and why. No AI, no execution -- read-only, same as `status`."""

    from numeria_forge.knowledge import CanonicalKnowledgeModel
    from numeria_forge.production import ProductionResolutionError, plan_production

    knowledge_root = _knowledge_root(path)
    default_reels_root = knowledge_root.parent / "build" / "reels"
    default_music_root = knowledge_root.parent / "music"
    reels_root_resolved = reels_root if reels_root is not None else default_reels_root
    music_root_resolved = music_root if music_root is not None else default_music_root

    model = CanonicalKnowledgeModel.build_from_root(knowledge_root)

    try:
        plan = plan_production(
            production_id,
            query=model.query,
            compiled_root=reels_root_resolved,
            music_root=music_root_resolved,
        )
    except ProductionResolutionError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    def _action_dict(action) -> dict:
        return {"id": action.action_id, "label": action.label, "reason": action.reason}

    if as_json:
        console.print_json(
            data={
                "production_id": plan.production_id,
                "current_stage": plan.current_stage,
                "completion_percent": plan.completion_percent,
                "recommended_actions": [_action_dict(a) for a in plan.recommended_actions],
                "available_actions": [_action_dict(a) for a in plan.available_actions],
                "blocked_actions": [_action_dict(a) for a in plan.blocked_actions],
                "diagnostics": [
                    {"severity": d.severity.value, "code": d.code, "message": d.message}
                    for d in plan.diagnostics
                ],
            }
        )
        return

    console.print(
        f"[bold]{plan.production_id}[/bold]  ({plan.current_stage}, {plan.completion_percent}%)"
    )
    console.print()

    if plan.recommended_actions:
        console.print("[bold cyan]Recommended next action:[/bold cyan]")
        for action in plan.recommended_actions:
            console.print(f"  [bold]{action.label}[/bold]")
            console.print(f"    Reason: {action.reason}")
    else:
        console.print("[bold green]Nothing outstanding -- fully ready.[/bold green]")
    console.print()

    if plan.available_actions:
        console.print("[bold green]Available actions:[/bold green]")
        for action in plan.available_actions:
            console.print(f"  {action.label}")
        console.print()

    if plan.blocked_actions:
        console.print("[bold yellow]Blocked actions:[/bold yellow]")
        for action in plan.blocked_actions:
            console.print(f"  {action.label} -- {action.reason}")


# --------------------------------------------------------------- execute / jobs / job / cancel


def _operational_root(knowledge_root: Path) -> Path:
    from numeria_forge.production import operational_root as _op_root

    return _op_root(knowledge_root.parent)


def _job_dict(job) -> dict:
    return {
        "job_id": job.job_id,
        "production_id": job.production_id,
        "action_id": job.action_id,
        "action_label": job.action_label,
        "status": job.status.value,
        "idempotency_key": job.idempotency_key,
        "approved_by": job.approval.approved_by,
        "approved_at": job.approval.approved_at,
        "note": job.approval.note,
        "reason": job.reason,
        "created_at": job.created_at,
        "updated_at": job.updated_at,
    }


def _print_job(job) -> None:
    color = _STATE_COLOR.get(job.status.value, "white")
    console.print(f"[bold]{job.job_id}[/bold]  [bold {color}]{job.status.value}[/bold {color}]")
    console.print(f"  Production: {job.production_id}")
    console.print(f"  Action:     {job.action_id} -- {job.action_label}")
    console.print(f"  Reason:     {job.reason}")
    console.print(f"  Approved by {job.approval.approved_by} at {job.approval.approved_at}")
    if job.idempotency_key:
        console.print(f"  Idempotency key: {job.idempotency_key}")


@production_app.command("execute")
def execute_command(
    production_id: str = typer.Argument(..., help="The Production id, e.g. NUM-PROD-000001."),
    action_id: str = typer.Argument(..., help="An action id from `forge production plan`'s available_actions."),
    as_user: str = typer.Option(
        "cli-user", "--as-user", help="The acting user's id or email, recorded as this job's approval."
    ),
    idempotency_key: str = typer.Option(
        None, "--idempotency-key", help="Supply to make a retried request return the same job instead of creating a duplicate."
    ),
    note: str = typer.Option(None, "--note", help="Optional free-text note recorded on the approval."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    reels_root: Path = typer.Option(None, "--reels-root", help="See `forge production status --reels-root`."),
    music_root: Path = typer.Option(None, "--music-root", help="See `forge production status --music-root`."),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Create a `ProductionJob` for `action_id` against `production_id`
    (v0.87.0, "Production Job Foundation") -- only if `action_id` is
    registered *and* currently in `plan_production()`'s own
    `available_actions`. Approval is recorded as part of this call;
    nothing is executed -- no worker runs yet in this release."""

    from numeria_forge.knowledge import CanonicalKnowledgeModel
    from numeria_forge.production import create_job
    from numeria_forge.production.errors import ProductionJobError

    knowledge_root = _knowledge_root(path)
    default_reels_root = knowledge_root.parent / "build" / "reels"
    default_music_root = knowledge_root.parent / "music"
    reels_root_resolved = reels_root if reels_root is not None else default_reels_root
    music_root_resolved = music_root if music_root is not None else default_music_root
    op_root = _operational_root(knowledge_root)

    model = CanonicalKnowledgeModel.build_from_root(knowledge_root)

    try:
        job = create_job(
            production_id,
            action_id,
            query=model.query,
            compiled_root=reels_root_resolved,
            music_root=music_root_resolved,
            operational_root=op_root,
            approved_by=as_user,
            idempotency_key=idempotency_key,
            note=note,
        )
    except ProductionJobError as error:
        if as_json:
            console.print_json(data={"error": {"code": error.code.value, "message": error.message}})
        else:
            console.print(f"[bold red]Error ({error.code.value}):[/bold red] {error.message}")
        raise typer.Exit(code=1) from error

    if as_json:
        console.print_json(data=_job_dict(job))
    else:
        _print_job(job)


@production_app.command("jobs")
def jobs_command(
    production_id: str = typer.Argument(..., help="The Production id, e.g. NUM-PROD-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """List every `ProductionJob` recorded for `production_id`, oldest
    first. Read-only."""

    from numeria_forge.production import list_jobs

    knowledge_root = _knowledge_root(path)
    op_root = _operational_root(knowledge_root)
    jobs = list_jobs(op_root, production_id=production_id)

    if as_json:
        console.print_json(data=[_job_dict(job) for job in jobs])
        return

    if not jobs:
        console.print(f"No jobs recorded for '{production_id}'.")
        return

    for job in jobs:
        _print_job(job)
        console.print()


@production_app.command("job")
def job_command(
    job_id: str = typer.Argument(..., help="The job id, e.g. job-4defbeb03672."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Show one job's detail. Read-only."""

    from numeria_forge.production import get_job

    knowledge_root = _knowledge_root(path)
    op_root = _operational_root(knowledge_root)
    job = get_job(op_root, job_id)

    if job is None:
        console.print(f"[bold red]Error:[/bold red] no job found with id '{job_id}'")
        raise typer.Exit(code=1)

    if as_json:
        console.print_json(data=_job_dict(job))
    else:
        _print_job(job)


@production_app.command("cancel")
def cancel_command(
    job_id: str = typer.Argument(..., help="The job id to cancel."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Cancel a job that hasn't reached a terminal state yet."""

    from numeria_forge.production import cancel_job
    from numeria_forge.production.errors import ProductionJobError

    knowledge_root = _knowledge_root(path)
    op_root = _operational_root(knowledge_root)

    try:
        job = cancel_job(op_root, job_id)
    except ProductionJobError as error:
        if as_json:
            console.print_json(data={"error": {"code": error.code.value, "message": error.message}})
        else:
            console.print(f"[bold red]Error ({error.code.value}):[/bold red] {error.message}")
        raise typer.Exit(code=1) from error

    if as_json:
        console.print_json(data=_job_dict(job))
    else:
        _print_job(job)
