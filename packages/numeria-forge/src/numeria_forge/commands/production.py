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
    cli_canon_write,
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

    # Gap G2: several Productions per Book stay allowed, but never silently.
    existing_productions = sorted(
        str((rel.get("target") or {}).get("id"))
        for rel in canon.relationships()
        if rel.type == "HAS_PRODUCTION" and (rel.get("source") or {}).get("id") == book_id
    )
    if existing_productions:
        console.print(
            f"[bold yellow]Warning:[/bold yellow] {book_id} already has "
            f"{len(existing_productions)} Production(s): {', '.join(existing_productions)}. "
            "Creating another one; it won't borrow or merge with them."
        )

    with cli_canon_write(knowledge_root, console):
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
        #: v0.92.0 -- "Parameterized Production Actions". `None` for
        #: every classic job; the validated `{name: entity_id}` target
        #: mapping for an `artwork.generate`/`voice.generate` job.
        "parameters": job.parameters,
    }


_JOB_STATE_COLOR = {
    "queued": "white",
    "claimed": "cyan",
    "running": "cyan",
    "succeeded": "green",
    "failed": "red",
    "blocked": "yellow",
    "superseded": "yellow",
    "cancelled": "white",
    "retry-scheduled": "yellow",
}


def _print_job(job, *, show_processing: bool = False) -> None:
    color = _JOB_STATE_COLOR.get(job.status.value, "white")
    console.print(f"[bold]{job.job_id}[/bold]  [bold {color}]{job.status.value}[/bold {color}]")
    console.print(f"  Production: {job.production_id}")
    console.print(f"  Action:     {job.action_id} -- {job.action_label}")
    console.print(f"  Reason:     {job.reason}")
    console.print(f"  Approved by {job.approval.approved_by} at {job.approval.approved_at}")
    if job.idempotency_key:
        console.print(f"  Idempotency key: {job.idempotency_key}")
    if job.parameters:
        target_summary = ", ".join(f"{k}={v}" for k, v in sorted(job.parameters.items()))
        console.print(f"  Parameters: {target_summary}")
    if show_processing:
        console.print(f"  Attempts:   {job.attempt_count}")
        if job.claimed_by:
            console.print(f"  Claimed by: {job.claimed_by} at {job.claimed_at} (lease expires {job.lease_expires_at})")


def _print_attempts(op_root, job_id: str) -> None:
    from numeria_forge.production import list_attempts

    attempts = list_attempts(op_root, job_id)
    if not attempts:
        return
    console.print("  Attempt history:")
    for attempt in attempts:
        color = {"running": "cyan", "succeeded": "green", "failed": "red"}.get(attempt.status.value, "white")
        result = attempt.result or {}
        outcome = result.get("outcome")
        message = result.get("message") if attempt.result else attempt.error_message
        # v0.89.0: a real handler's result (placeholder: false) carries
        # changed/created entity ids and artifact paths -- the
        # placeholder's result never populates these, so they're only
        # ever printed when a governed handler actually ran.
        artifact_paths = result.get("artifact_paths") or []
        changed_entity_ids = result.get("changed_entity_ids") or []
        created_entity_ids = result.get("created_entity_ids") or []
        suffix = f" ({outcome})" if outcome else ""
        console.print(
            f"    #{attempt.attempt_number} [bold {color}]{attempt.status.value}[/bold {color}]{suffix}"
            f"  {attempt.started_at} -> {attempt.finished_at or '...'}"
        )
        if message:
            console.print(f"        {message}")
        if created_entity_ids:
            console.print(f"        Created: {', '.join(created_entity_ids)}")
        if changed_entity_ids:
            console.print(f"        Changed: {', '.join(changed_entity_ids)}")
        if artifact_paths:
            for artifact_path in artifact_paths:
                console.print(f"        Artifact: {artifact_path}")


@production_app.command("execute")
def execute_command(
    production_id: str = typer.Argument(..., help="The Production id, e.g. NUM-PROD-000001."),
    action_id: str = typer.Argument(..., help="An action id from `forge production plan`'s available_actions, or a parameterized action id (e.g. artwork.generate)."),
    as_user: str = typer.Option(
        "cli-user", "--as-user", help="The acting user's id or email, recorded as this job's approval."
    ),
    idempotency_key: str = typer.Option(
        None, "--idempotency-key", help="Supply to make a retried request return the same job instead of creating a duplicate."
    ),
    note: str = typer.Option(None, "--note", help="Optional free-text note recorded on the approval."),
    param: list[str] = typer.Option(
        None, "--param",
        help=(
            "A 'name=value' parameter for a parameterized action_id "
            "(e.g. --param artwork_id=NUM-ARTWORK-000001). Repeatable. "
            "Only accepted for a registered parameterized action -- see "
            "`numeria_forge.production.parameters`."
        ),
    ),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    reels_root: Path = typer.Option(None, "--reels-root", help="See `forge production status --reels-root`."),
    music_root: Path = typer.Option(None, "--music-root", help="See `forge production status --music-root`."),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Create a `ProductionJob` for `action_id` against `production_id`
    (v0.87.0, "Production Job Foundation") -- only if `action_id` is
    registered *and* currently in `plan_production()`'s own
    `available_actions`. Approval is recorded as part of this call;
    nothing is executed -- no worker runs yet in this release.

    v0.92.0: if `action_id` names a parameterized action instead
    (`artwork.generate`, `voice.generate`), pass its target via one or
    more `--param name=value` flags (e.g.
    `--param artwork_id=NUM-ARTWORK-000001`) -- this bypasses the
    `available_actions` gate entirely and is instead validated at the
    entity level (exists, belongs to this Production's Book, is
    eligible); see `numeria_forge.production.parameters`."""

    from numeria_forge.knowledge import CanonicalKnowledgeModel
    from numeria_forge.production import create_job
    from numeria_forge.production.errors import ProductionJobError

    knowledge_root = _knowledge_root(path)
    default_reels_root = knowledge_root.parent / "build" / "reels"
    default_music_root = knowledge_root.parent / "music"
    reels_root_resolved = reels_root if reels_root is not None else default_reels_root
    music_root_resolved = music_root if music_root is not None else default_music_root
    op_root = _operational_root(knowledge_root)

    parameters: dict[str, str] | None = None
    if param:
        parameters = {}
        for raw in param:
            if "=" not in raw:
                console.print(
                    f"[bold red]Error:[/bold red] --param '{raw}' is not in 'name=value' form"
                )
                raise typer.Exit(code=1)
            key, _, value = raw.partition("=")
            parameters[key] = value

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
            parameters=parameters,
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
        _print_job(job, show_processing=True)
        _print_attempts(op_root, job.job_id)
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
        data = _job_dict(job)
        from numeria_forge.production import list_attempts

        data["attempts"] = [
            {
                "attempt_number": attempt.attempt_number,
                "status": attempt.status.value,
                "started_at": attempt.started_at,
                "finished_at": attempt.finished_at,
                "error_code": attempt.error_code,
                "error_message": attempt.error_message,
                "result": attempt.result,
            }
            for attempt in list_attempts(op_root, job.job_id)
        ]
        console.print_json(data=data)
    else:
        _print_job(job, show_processing=True)
        _print_attempts(op_root, job.job_id)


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


# --------------------------------------------------------------- worker

worker_app = typer.Typer(
    help=(
        "Standalone worker process (v0.88.0, \"Job Processing\"): claim queued "
        "ProductionJobs, revalidate them against a freshly re-resolved and "
        "re-planned Production, and run a normalized placeholder execution. "
        "No real animation/artwork/voice/publishing handlers exist yet -- "
        "that's the following release."
    ),
    no_args_is_help=True,
)
production_app.add_typer(worker_app, name="worker")


@worker_app.command("run")
def worker_run_command(
    production_id: str = typer.Option(
        None, "--production-id", help="Scope this worker to one Production's own queue. Defaults to draining every Production's queue."
    ),
    worker_id: str = typer.Option(None, "--worker-id", help="Identifier recorded on every claim this worker wins. Defaults to a generated id."),
    lease_seconds: float = typer.Option(300.0, "--lease-seconds", help="How long a claim is held before recover_abandoned_claims() treats it as abandoned."),
    poll_interval: float = typer.Option(2.0, "--poll-interval", help="Seconds to sleep between polls when the queue is empty. Never sleeps right after processing a job."),
    once: bool = typer.Option(False, "--once", help="Process at most one job, then exit -- equivalent to --max-iterations 1."),
    max_iterations: int = typer.Option(None, "--max-iterations", help="Bound the loop to N poll attempts, then exit. Unset runs until killed. Ignored if --once is set."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    reels_root: Path = typer.Option(None, "--reels-root", help="See `forge production status --reels-root`."),
    music_root: Path = typer.Option(None, "--music-root", help="See `forge production status --music-root`."),
    as_json: bool = typer.Option(False, "--json", help="Emit each processed job as one JSON object per line, instead of the human-readable form."),
) -> None:
    """Run the worker loop: recover any abandoned claims, atomically claim
    the oldest queued job (`os.O_CREAT | os.O_EXCL`, so two workers can
    never win the same job), then re-resolve and re-plan the Production
    fresh before ever letting the job run -- the single rule this whole
    release is built around. A job whose action has since become blocked
    or fallen out of the plan entirely is marked BLOCKED or SUPERSEDED
    instead of running. Prints one line per job actually processed;
    silent while polling an empty queue."""

    import uuid as _uuid

    from numeria_forge.knowledge import CanonicalKnowledgeModel
    from numeria_forge.production import run_worker_loop

    knowledge_root = _knowledge_root(path)
    default_reels_root = knowledge_root.parent / "build" / "reels"
    default_music_root = knowledge_root.parent / "music"
    reels_root_resolved = reels_root if reels_root is not None else default_reels_root
    music_root_resolved = music_root if music_root is not None else default_music_root
    op_root = _operational_root(knowledge_root)
    resolved_worker_id = worker_id or f"worker-{_uuid.uuid4().hex[:8]}"
    resolved_max_iterations = 1 if once else max_iterations

    def _query_factory():
        # Rebuilt fresh on every call -- never cached across jobs or
        # across a claim/run boundary. This is what lets
        # revalidate_and_run() genuinely re-read the Canon as it
        # stands right now rather than as it stood at claim time.
        return CanonicalKnowledgeModel.build_from_root(knowledge_root).query

    def _on_result(job) -> None:
        if job is None:
            return
        if as_json:
            console.print_json(data=_job_dict(job))
        else:
            _print_job(job, show_processing=True)
            console.print()

    processed = run_worker_loop(
        op_root,
        worker_id=resolved_worker_id,
        query_factory=_query_factory,
        compiled_root=reels_root_resolved,
        music_root=music_root_resolved,
        lease_seconds=lease_seconds,
        poll_interval_seconds=poll_interval,
        max_iterations=resolved_max_iterations,
        production_id=production_id,
        on_result=_on_result,
        # v0.92.0: `knowledge_root` was resolved above (from --path)
        # but never actually threaded into `run_worker_loop()` --
        # harmless while every handler read only through `query`/
        # `compiled_root`, but `artwork.generate`/`voice.generate`'s
        # own handlers need the real Canon root (distinct from
        # `reels_root_resolved`, the *compiled reels* directory) to
        # call `generate_take()`. Passing it through here is what
        # makes those two handlers reachable from a real worker run.
        knowledge_root=knowledge_root,
    )

    if not as_json:
        console.print(f"[bold]Processed {processed} job(s).[/bold]")


@worker_app.command("recover")
def worker_recover_command(
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the recovered jobs as JSON."),
) -> None:
    """Scan every CLAIMED job and return any whose lease has expired back
    to QUEUED, clearing its stale claim marker. Every `worker run` poll
    already does this automatically before attempting a new claim; this
    command exists to run recovery on demand -- e.g. after a worker
    process is known to have crashed, without waiting for another
    worker's next poll."""

    from numeria_forge.production import recover_abandoned_claims

    knowledge_root = _knowledge_root(path)
    op_root = _operational_root(knowledge_root)
    recovered = recover_abandoned_claims(op_root)

    if as_json:
        console.print_json(data=[_job_dict(job) for job in recovered])
        return

    if not recovered:
        console.print("No abandoned claims found.")
        return

    console.print(f"[bold yellow]Recovered {len(recovered)} abandoned claim(s):[/bold yellow]")
    for job in recovered:
        console.print(f"  {job.job_id} -- back to queued")


# --------------------------------------------------------------- asset

asset_app = typer.Typer(
    help=(
        "Governed Production Assets (v0.94.0): list and inspect the "
        "concrete, on-disk outputs (reel exports, animation readiness "
        "reports, artwork/voice take outputs) a Production's governed "
        "handlers have produced -- each backed by a real ProductionAsset "
        "Canon record, not just a job result."
    ),
    no_args_is_help=True,
)
production_app.add_typer(asset_app, name="asset")


def _asset_dict(entity) -> dict:
    return {
        "id": entity.id,
        "name": entity.get("name"),
        "asset_kind": entity.get("asset_kind"),
        "media_type": entity.get("media_type"),
        "path": entity.get("path"),
        "sha256": entity.get("sha256"),
        "size_bytes": entity.get("size_bytes"),
        "duration_seconds": entity.get("duration_seconds"),
        "production_id": (entity.get("production") or {}).get("id"),
        "derived_from": entity.get("derived_from"),
        "source_action": entity.get("source_action"),
        "source_job_id": entity.get("source_job_id"),
        "created_at": entity.get("created_at"),
        "created_by": entity.get("created_by"),
        "state": entity.get("state"),
    }


def _print_asset(entity) -> None:
    state = entity.get("state") or {}
    current = state.get("current")
    color = "green" if current else "white"
    label = "current" if current else state.get("lifecycle", "unknown")
    console.print(f"[bold]{entity.id}[/bold]  [bold {color}]{label}[/bold {color}]  {entity.get('name')}")
    console.print(f"  Kind:   {entity.get('asset_kind')}  ({entity.get('media_type')})")
    console.print(f"  Path:   {entity.get('path')}")
    size_bytes = entity.get("size_bytes")
    size_display = f"{size_bytes / 1_000_000:.2f} MB" if isinstance(size_bytes, int) else "?"
    console.print(f"  Size:   {size_display}  sha256:{(entity.get('sha256') or '')[:12]}...")
    if entity.get("duration_seconds") is not None:
        console.print(f"  Duration: {entity.get('duration_seconds'):.1f}s")
    derived_from = entity.get("derived_from") or {}
    if derived_from.get("id"):
        console.print(f"  Derived from: {derived_from.get('type')} '{derived_from.get('id')}'")
    console.print(f"  Source: {entity.get('source_action')} (job {entity.get('source_job_id')})")
    console.print(f"  Created: {entity.get('created_at')} by {entity.get('created_by')}")


@asset_app.command("list")
def asset_list_command(
    production_id: str = typer.Argument(..., help="The Production id, e.g. NUM-PROD-000001."),
    asset_kind: str = typer.Option(None, "--asset-kind", help="Filter to one asset_kind, e.g. reel-export."),
    current_only: bool = typer.Option(False, "--current-only", help="Only show assets with state.current: true."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """List every `ProductionAsset` recorded for `production_id`, oldest
    first. Read-only."""

    from numeria_forge.production.assets import list_assets

    knowledge_root = _knowledge_root(path)
    assets = list_assets(
        knowledge_root,
        production_id=production_id,
        asset_kind=asset_kind,
        current_only=current_only,
    )

    if as_json:
        console.print_json(data=[_asset_dict(entity) for entity in assets])
        return

    if not assets:
        console.print(f"No ProductionAssets recorded for '{production_id}'.")
        return

    for entity in assets:
        _print_asset(entity)
        console.print()


@asset_app.command("inspect")
def asset_inspect_command(
    asset_id: str = typer.Argument(..., help="The ProductionAsset id, e.g. NUM-PRODASSET-000001."),
    verify: bool = typer.Option(False, "--verify", help="Re-hash the file on disk and confirm it matches the recorded sha256."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Show one ProductionAsset's full provenance. Read-only."""

    from numeria_forge.production.assets import get_asset, verify_asset

    knowledge_root = _knowledge_root(path)
    entity = get_asset(knowledge_root, asset_id)

    if entity is None:
        console.print(f"[bold red]Error:[/bold red] no ProductionAsset found with id '{asset_id}'")
        raise typer.Exit(code=1)

    verified = verify_asset(knowledge_root, asset_id) if verify else None

    if as_json:
        data = _asset_dict(entity)
        if verify:
            data["verified"] = verified
        console.print_json(data=data)
        return

    _print_asset(entity)
    if verify:
        color = "green" if verified else "red"
        status = "matches file on disk" if verified else "MISMATCH or file missing"
        console.print(f"  Verify: [bold {color}]{status}[/bold {color}]")


# ---------------------------------------------------- asset lifecycle (v0.95.0)


@asset_app.command("verify")
def asset_verify_command(
    asset_id: str = typer.Argument(..., help="The ProductionAsset id, e.g. NUM-PRODASSET-000001."),
    verified_by: str = typer.Option(None, "--verified-by", help="Who/what performed this verification."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Governed transition: generated -> verified. Re-hashes the file
    on disk; refuses if it no longer matches the recorded sha256, or
    if the asset is already superseded/archived."""

    from numeria_forge.production.assets import ProductionAssetError, mark_verified

    knowledge_root = _knowledge_root(path)
    try:
        entity = mark_verified(knowledge_root, asset_id, verified_by=verified_by)
    except ProductionAssetError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1)

    if as_json:
        console.print_json(data=_asset_dict(entity))
        return
    _print_asset(entity)


@asset_app.command("approve")
def asset_approve_command(
    asset_id: str = typer.Argument(..., help="The ProductionAsset id, e.g. NUM-PRODASSET-000001."),
    approved_by: str = typer.Option(..., "--approved-by", help="Who is approving this asset."),
    note: str = typer.Option(None, "--note", help="Optional approval note."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Governed transition: verified -> approved. Refuses an asset
    that hasn't been verified yet."""

    from numeria_forge.production.assets import ProductionAssetError, approve_asset

    knowledge_root = _knowledge_root(path)
    try:
        entity = approve_asset(knowledge_root, asset_id, approved_by=approved_by, note=note)
    except ProductionAssetError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1)

    if as_json:
        console.print_json(data=_asset_dict(entity))
        return
    _print_asset(entity)


@asset_app.command("archive")
def asset_archive_command(
    asset_id: str = typer.Argument(..., help="The ProductionAsset id, e.g. NUM-PRODASSET-000001."),
    archived_by: str = typer.Option(None, "--archived-by", help="Who/what is archiving this asset."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Governed transition: superseded -> archived, the lifecycle's
    own terminal state. Refuses a still-current asset."""

    from numeria_forge.production.assets import ProductionAssetError, archive_asset

    knowledge_root = _knowledge_root(path)
    try:
        entity = archive_asset(knowledge_root, asset_id, archived_by=archived_by)
    except ProductionAssetError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1)

    if as_json:
        console.print_json(data=_asset_dict(entity))
        return
    _print_asset(entity)


@asset_app.command("history")
def asset_history_command(
    production_id: str = typer.Argument(..., help="The Production id, e.g. NUM-PROD-000001."),
    asset_kind: str = typer.Option(..., "--asset-kind", help="The asset_kind to show history for, e.g. reel-export."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """The full, ordered revision chain for one (production, asset_kind)
    pair -- oldest first, each entry numbered. Read-only."""

    from numeria_forge.production.assets import asset_history

    knowledge_root = _knowledge_root(path)
    entries = asset_history(knowledge_root, production_id=production_id, asset_kind=asset_kind)

    if as_json:
        console.print_json(
            data=[
                {
                    "asset_id": entry.asset_id,
                    "revision": entry.revision,
                    "lifecycle": entry.lifecycle,
                    "current": entry.current,
                    "created_at": entry.created_at,
                    "verified_at": entry.verified_at,
                    "approved_at": entry.approved_at,
                    "superseded_at": entry.superseded_at,
                    "superseded_by": entry.superseded_by,
                    "archived_at": entry.archived_at,
                }
                for entry in entries
            ]
        )
        return

    if not entries:
        console.print(f"No ProductionAssets recorded for '{production_id}' of kind '{asset_kind}'.")
        return

    for entry in entries:
        color = "green" if entry.current else "white"
        label = "current" if entry.current else entry.lifecycle
        console.print(
            f"[bold]Revision {entry.revision}[/bold]  {entry.asset_id}  "
            f"[bold {color}]{label}[/bold {color}]"
        )
        console.print(f"  Created:   {entry.created_at}")
        if entry.verified_at:
            console.print(f"  Verified:  {entry.verified_at}")
        if entry.approved_at:
            console.print(f"  Approved:  {entry.approved_at}")
        if entry.superseded_at:
            console.print(f"  Superseded: {entry.superseded_at}  by {entry.superseded_by}")
        if entry.archived_at:
            console.print(f"  Archived:  {entry.archived_at}")
        console.print()


# --------------------------------------------------------------- progress


@production_app.command("progress")
def progress_command(
    book_id: str = typer.Argument(..., help="The Book id, e.g. NUM-BOOK-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Numeria Production Pipeline (v5.0.0): per-department (Story/
    Artwork/Voice) progress for every Scene belonging to `book_id`,
    resolved directly from `Scene.draft`/`SceneArtwork`/`Narration` --
    never through `resolve_book()`, so this works identically for a
    picture-book Book (`page_ids`) and a Story-Architect manuscript
    Book (Scene-native `draft`). Real counts and percentages only --
    no fabricated progress. Read-only."""

    from numeria_forge.knowledge import CanonicalKnowledgeModel
    from numeria_forge.production import resolve_book_department_progress

    knowledge_root = _knowledge_root(path)
    query = CanonicalKnowledgeModel.build_from_root(knowledge_root).query

    try:
        progress = resolve_book_department_progress(book_id, query=query)
    except ValueError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    if as_json:
        console.print_json(
            data={
                "book_id": progress.book_id,
                "departments": [
                    {
                        "name": d.name,
                        "ready_count": d.ready_count,
                        "total_count": d.total_count,
                        "percent": d.percent,
                        "started": d.started,
                    }
                    for d in progress.departments
                ],
                "scenes": [
                    {
                        "scene_id": s.scene_id,
                        "title": s.title,
                        "story": s.story.value,
                        "artwork": s.artwork.value,
                        "voice": s.voice.value,
                    }
                    for s in progress.scenes
                ],
            }
        )
        return

    console.print(f"[bold]Production Pipeline -- {book_id}[/bold]  ({len(progress.scenes)} Scenes)")
    console.print()
    for department in progress.departments:
        color = "green" if department.ready else ("yellow" if department.started else "white")
        console.print(
            f"  [bold {color}]{department.name.capitalize():<8}[/bold {color}]"
            f" {department.ready_count}/{department.total_count}"
            f"  ({department.percent}%)"
            + ("" if department.started else "  -- not started")
        )
    console.print()
    for scene in progress.scenes:
        console.print(
            f"  {scene.scene_id}  {scene.title}"
            f"  story={_STATE_LABEL[scene.story.value]}"
            f"  artwork={_STATE_LABEL[scene.artwork.value]}"
            f"  voice={_STATE_LABEL[scene.voice.value]}"
        )


# --------------------------------------------------------------- release


@production_app.command("release-readiness")
def release_readiness_command(
    production_id: str = typer.Argument(..., help="The Production id, e.g. NUM-PROD-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Numeria Production Pipeline (v5.0.0): evaluate the four
    governed release gates (Story always-required; Artwork/Voice
    required only if started for this Book; Canon-valid) for
    `production_id`, without writing anything. Read-only."""

    from numeria_forge.knowledge import CanonicalKnowledgeModel
    from numeria_forge.production import ReleaseError, evaluate_release_readiness

    knowledge_root = _knowledge_root(path)
    query = CanonicalKnowledgeModel.build_from_root(knowledge_root).query

    try:
        readiness = evaluate_release_readiness(production_id, query=query)
    except ReleaseError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    if as_json:
        console.print_json(
            data={
                "production_id": readiness.production_id,
                "book_id": readiness.book_id,
                "ready": readiness.ready,
                "gates": [
                    {
                        "name": g.name,
                        "required": g.required,
                        "passed": g.passed,
                        "reason": g.reason,
                    }
                    for g in readiness.gates
                ],
            }
        )
        return

    console.print(f"[bold]Release Readiness -- {production_id}[/bold]")
    for gate in readiness.gates:
        if not gate.required:
            color = "white"
        else:
            color = "green" if gate.passed else "red"
        console.print(f"  [bold {color}]{gate.name:<12}[/bold {color}]  {gate.reason}")
    console.print()
    overall_color = "green" if readiness.ready else "yellow"
    overall_label = "Ready to release" if readiness.ready else "Not ready"
    console.print(f"[bold {overall_color}]{overall_label}[/bold {overall_color}]")


@production_app.command("release")
def release_command(
    production_id: str = typer.Argument(..., help="The Production id, e.g. NUM-PROD-000001."),
    version: str = typer.Option(..., "--version", help="The version label for this release, e.g. 1.0."),
    released_by: str = typer.Option(..., "--by", help="Who is releasing this Book -- recorded verbatim on the release record."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Numeria Production Pipeline (v5.0.0): the Release Ceremony.
    Re-evaluates the four release gates fresh and, only if every
    required gate passes, writes a `release` record (plus an appended
    `release_history` entry) onto the Production's own `entity.yaml`.
    Refuses if any required gate hasn't passed, or if `version`
    repeats one already in this Production's own history."""

    from numeria_forge.knowledge import CanonicalKnowledgeModel
    from numeria_forge.canon_access import CanonAccessNotConfigured
    from numeria_forge.production import ReleaseError, release_book
    from numeria_forge.integrity import (
        CanonIdError,
        CanonLockTimeout,
        CanonWriteRejected,
        IncompleteWriteError,
        LedgerError,
    )

    knowledge_root = _knowledge_root(path)
    query = CanonicalKnowledgeModel.build_from_root(knowledge_root).query

    try:
        readiness = release_book(
            production_id, version, released_by=released_by, query=query
        )
    except CanonAccessNotConfigured as error:
        console.print(f"[bold red]canon_access_not_configured:[/bold red] {error}")
        raise typer.Exit(code=1) from error
    except ReleaseError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error
    except (CanonWriteRejected, CanonIdError, LedgerError, CanonLockTimeout, IncompleteWriteError) as error:
        # A4: the release is a CanonWrite; integrity refusals change nothing.
        console.print("[bold red]Error:[/bold red] ", end="")
        console.print(str(error), markup=False, highlight=False)
        raise typer.Exit(code=1) from error

    if as_json:
        console.print_json(
            data={
                "production_id": readiness.production_id,
                "book_id": readiness.book_id,
                "version": version,
                "released_by": released_by,
                "gates": [
                    {"name": g.name, "required": g.required, "passed": g.passed}
                    for g in readiness.gates
                ],
            }
        )
        return

    console.print(
        f"[bold green]Released[/bold green] {production_id} -- version {version} "
        f"(by {released_by})"
    )
