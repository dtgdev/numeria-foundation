"""`forge agents` -- Agent Foundation (v7.2.0) developer diagnostic CLI.

A read-mostly surface over `numeria_forge.agents`: list the seven
registered specialists and their real capabilities
(`forge agents list`), show one Production's canonical
`ProductionState` through the Producer's own plain-language framing
(`forge agents status`), run exactly one arbitrated next step
(`forge agents run` -- the only command here that writes anything, and
only when a real `available_actions` entry exists to run), or run the
full "repeat until blocked" loop (`forge agents run-loop`). This is
explicitly the PRD's own "developer/test-mode diagnostic view, not
final consumer UI" (PRD §28) -- no attempt here to be a polished
creator-facing surface; `forge production status`/`forge production
plan` already exist for a human reading raw stage/plan data, and this
command group's only job is to prove the new Agent/Producer/
Orchestrator layer sees and acts on the exact same real Canon state,
through the exact same real execution paths, honestly narrated."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from numeria_forge.attribution import CLI_AS_USER, LOCAL_OS_USER, acting_identity, local_os_user
from numeria_forge.commands._shared import resolve_knowledge_root

console = Console()

agents_app = typer.Typer(
    help="Developer diagnostic view over the Agent Foundation -- list specialists, read Production state through the Producer, and run one or more arbitrated next steps (v7.2.0).",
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


def _build_registry():
    from numeria_forge.agents import AgentRegistry, Producer, register_default_agents

    registry = AgentRegistry()
    register_default_agents(registry)
    return registry, Producer(registry)


def _build_context(
    production_id: str,
    *,
    knowledge_root: Path,
    reels_root: Path,
    music_root: Path,
    acting_as: str,
):
    from numeria_forge.agents import ProductionContext
    from numeria_forge.knowledge import CanonicalKnowledgeModel

    repository_root = knowledge_root.parent
    model = CanonicalKnowledgeModel.build_from_root(knowledge_root)
    return ProductionContext.build(
        production_id,
        query=model.query,
        repository_root=repository_root,
        compiled_root=reels_root,
        music_root=music_root,
        knowledge_root=knowledge_root,
        acting_as=acting_as,
    )


def _print_state(state, producer) -> None:
    console.print(f"[bold]{state.production_id}[/bold]")
    console.print(
        f"  overall_status: [bold]{state.overall_status.value}[/bold]  "
        f"percent_complete: {state.percent_complete}%"
    )

    table = Table(show_header=True, header_style="bold")
    table.add_column("Step")
    table.add_column("State")
    table.add_column("Diagnostics")
    for step in state.steps:
        table.add_row(step.key, step.state, str(step.diagnostic_count))
    console.print(table)

    next_message = producer.frame_next_step(state)
    if next_message:
        console.print(f"\n[bold]Next:[/bold] {next_message}")
    else:
        console.print("\n[bold]Next:[/bold] nothing left this run.")

    blocker_message = producer.frame_blocker_state(state)
    if blocker_message:
        console.print(f"[bold red]{blocker_message}[/bold red]")


def _state_dict(state) -> dict:
    return state.to_dict()


@agents_app.command("list")
def list_command(as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON.")) -> None:
    """List the seven registered specialist Agents and each one's
    real, declared `capabilities` (the action ids it claims domain
    ownership of) -- the PRD's own "agent capability discovery" (§13)
    satisfied by reading `AgentRegistry.list_agents()` directly.
    Requires no Canon read at all."""

    registry, _ = _build_registry()
    agents = registry.list_agents()

    if as_json:
        console.print_json(
            data=[
                {
                    "id": a.id,
                    "name": a.name,
                    "domain": a.domain,
                    "capabilities": list(a.capabilities),
                }
                for a in agents
            ]
        )
        return

    table = Table(show_header=True, header_style="bold")
    table.add_column("Domain")
    table.add_column("Agent")
    table.add_column("Capabilities")
    for a in agents:
        table.add_row(a.domain, a.name, ", ".join(a.capabilities) or "(none -- see AGENT_FOUNDATION.md)")
    console.print(table)


@agents_app.command("status")
def status_command(
    production_id: str = typer.Argument(..., help="The Production id, e.g. NUM-PROD-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    reels_root: Path = typer.Option(None, "--reels-root", help="Base directory for Reel-relative animation paths. Defaults to <knowledge_root>/../build/reels."),
    music_root: Path = typer.Option(None, "--music-root", help="Base directory for relative music paths. Defaults to <knowledge_root>/../music."),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """The canonical `ProductionState` for `production_id`, read
    through `Producer.status()` -- the exact same `plan_production()`/
    `resolve_production()` read `forge production status`/`forge
    production plan` already perform, reshaped into the PRD's one
    `steps[]/overall_status/percent_complete/next_step/blockers[]`
    shape and narrated in the Producer's own plain language. Read-only
    -- generates and writes nothing."""

    knowledge_root = _knowledge_root(path)
    reels_root_resolved = reels_root if reels_root is not None else knowledge_root.parent / "build" / "reels"
    music_root_resolved = music_root if music_root is not None else knowledge_root.parent / "music"

    registry, producer = _build_registry()
    context = _build_context(
        production_id,
        knowledge_root=knowledge_root,
        reels_root=reels_root_resolved,
        music_root=music_root_resolved,
        acting_as=local_os_user(),  # A7: read-only, but never a made-up name
    )
    state = producer.status(context)

    if as_json:
        console.print_json(data=_state_dict(state))
        return
    _print_state(state, producer)


@agents_app.command("run")
def run_command(
    production_id: str = typer.Argument(..., help="The Production id, e.g. NUM-PROD-000001."),
    as_user: str = typer.Option(None, "--as-user", help="Acting identity, threaded through to the underlying job's approval / release's released_by. Defaults to the operating-system user, recorded as local-os-user (A7)."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    reels_root: Path = typer.Option(None, "--reels-root", help="See `forge agents status --reels-root`."),
    music_root: Path = typer.Option(None, "--music-root", help="See `forge agents status --music-root`."),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Run exactly one step: resolve the single arbitrated next
    action, dispatch it to its owning specialist Agent if executable,
    and print the freshly recomputed state afterward. If the next
    step is guidance-only (a human decision) or there is nothing left,
    no Agent is called and nothing is written -- this command only
    ever executes real, already-governed work
    (`production.jobs`/`production.worker`/`production.release`), the
    same as `forge production execute` one layer down."""

    knowledge_root = _knowledge_root(path)
    reels_root_resolved = reels_root if reels_root is not None else knowledge_root.parent / "build" / "reels"
    music_root_resolved = music_root if music_root is not None else knowledge_root.parent / "music"

    registry, producer = _build_registry()
    explicit = as_user
    if as_user is None:
        as_user = local_os_user()  # A7: the OS user, never a made-up name

    def build_context():
        return _build_context(
            production_id,
            knowledge_root=knowledge_root,
            reels_root=reels_root_resolved,
            music_root=music_root_resolved,
            acting_as=as_user,
        )

    with acting_identity(LOCAL_OS_USER if explicit is None else CLI_AS_USER):
        step = producer.execute_next(build_context(), rebuild_context=build_context)

    if as_json:
        console.print_json(
            data={
                "next_step_message": step.next_step_message,
                "result": step.run.result.to_dict() if step.run.result else None,
                "result_message": step.result_message,
                "state_after": _state_dict(step.state_after),
            }
        )
        return

    if step.next_step_message:
        console.print(f"[bold]Attempted:[/bold] {step.next_step_message}")
    if step.result_message:
        console.print(f"[bold]Result:[/bold] {step.result_message}")
    else:
        console.print("[bold]Result:[/bold] nothing executable -- see state below.")
    console.print()
    _print_state(step.state_after, producer)


@agents_app.command("run-loop")
def run_loop_command(
    production_id: str = typer.Argument(..., help="The Production id, e.g. NUM-PROD-000001."),
    as_user: str = typer.Option(None, "--as-user", help="See `forge agents run --as-user`."),
    max_steps: int = typer.Option(25, "--max-steps", help="Safety cap on how many steps to run automatically."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    reels_root: Path = typer.Option(None, "--reels-root", help="See `forge agents status --reels-root`."),
    music_root: Path = typer.Option(None, "--music-root", help="See `forge agents status --music-root`."),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """`Producer.run_until_blocked()` -- repeat one-step execution
    until nothing executable is left, a step needs a human decision or
    fails, `READY_TO_PUBLISH` is reached, or `max_steps` is hit. Prints
    each step's own narration in order, then the final state."""

    knowledge_root = _knowledge_root(path)
    reels_root_resolved = reels_root if reels_root is not None else knowledge_root.parent / "build" / "reels"
    music_root_resolved = music_root if music_root is not None else knowledge_root.parent / "music"

    registry, producer = _build_registry()
    explicit = as_user
    if as_user is None:
        as_user = local_os_user()  # A7: the OS user, never a made-up name

    def build_context():
        return _build_context(
            production_id,
            knowledge_root=knowledge_root,
            reels_root=reels_root_resolved,
            music_root=music_root_resolved,
            acting_as=as_user,
        )

    with acting_identity(LOCAL_OS_USER if explicit is None else CLI_AS_USER):
        steps = producer.run_until_blocked(
            build_context(), rebuild_context=build_context, max_steps=max_steps
        )

    if as_json:
        console.print_json(
            data=[
                {
                    "next_step_message": s.next_step_message,
                    "result": s.run.result.to_dict() if s.run.result else None,
                    "result_message": s.result_message,
                    "state_after": _state_dict(s.state_after),
                }
                for s in steps
            ]
        )
        return

    if not steps:
        console.print("Nothing ran.")
        return

    for i, step in enumerate(steps, start=1):
        console.print(f"[bold]Step {i}:[/bold] {step.next_step_message or '(nothing executable)'}")
        if step.result_message:
            console.print(f"  -> {step.result_message}")
    console.print()
    _print_state(steps[-1].state_after, producer)
