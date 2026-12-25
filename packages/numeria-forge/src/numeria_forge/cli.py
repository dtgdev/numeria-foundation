from pathlib import Path

import typer
from rich.console import Console

from numeria_forge import __version__
from numeria_forge.commands.animation import animation_app
from numeria_forge.commands._shared import resolve_knowledge_root as _resolve_knowledge_root
from numeria_forge.commands.agents import agents_app
from numeria_forge.commands.artwork import artwork_app
from numeria_forge.commands.book import book_app
from numeria_forge.commands.auth import auth_app
from numeria_forge.commands.canon_access import canon_app
from numeria_forge.commands.curriculum import curriculum_app
from numeria_forge.commands.generation import generation_app
from numeria_forge.commands.galaxy import galaxy_app
from numeria_forge.commands.constellation import constellation_app
from numeria_forge.commands.graph import graph_app
from numeria_forge.commands.init import init_repository
from numeria_forge.commands.integrity import integrity_app
from numeria_forge.commands.learn import learn_app
from numeria_forge.commands.permission import permission_app
from numeria_forge.commands.production import production_app
from numeria_forge.commands.project import project_app
from numeria_forge.commands.reel import reel_app
from numeria_forge.commands.user import user_app
from numeria_forge.commands.voice import voice_app
from numeria_forge.commands.workspace import workspace_app

console = Console()

app = typer.Typer(
    name="forge",
    help="Forge mathematical worlds from canonical knowledge.",
    no_args_is_help=True,
    add_completion=False,
)


@app.command("version")
def version_command() -> None:
    """Display the installed Numeria Forge version."""

    console.print(f"Numeria Forge [bold]{__version__}[/bold]")


app.command("init")(init_repository)
app.add_typer(
    integrity_app,
    name="integrity",
    help="Validate Canon ID and relationship integrity (canon-write-integrity).",
)
app.add_typer(canon_app, name="canon", help="Inspect canonical write access setup.")
app.add_typer(auth_app, name="auth", help="Passkey set-up codes, passkeys and Studio sessions.")
app.add_typer(
    graph_app,
    name="graph",
    help="Build, validate, export, and query the knowledge graph (v0.17.0).",
)
app.add_typer(
    learn_app,
    name="learn",
    help="Query the Learning Graph: prerequisites and ordered learning paths (v0.18.0).",
)
app.add_typer(
    curriculum_app,
    name="curriculum",
    help="Plan a sequenced, paced curriculum for one grade band (v0.22.0).",
)
app.add_typer(
    galaxy_app,
    name="galaxy",
    help="Inspect and govern Galaxy Canon entities (Task 2 -- Galaxy Canon System).",
)
app.add_typer(
    constellation_app,
    name="constellation",
    help="Inspect and govern Constellation Canon entities (Task 3 -- Constellation Framework).",
)
app.add_typer(
    voice_app,
    name="voice",
    help="Generate, review, approve, and publish VoiceLine audio takes (v0.64.0).",
)
app.add_typer(
    artwork_app,
    name="artwork",
    help="Generate, review, approve, and publish Artwork image takes (v0.67.0).",
)
app.add_typer(
    book_app,
    name="book",
    help="Compile, inspect, and validate governed Books (v0.70.0).",
)
app.add_typer(
    reel_app,
    name="reel",
    help="Compile and inspect governed Reels -- timed Book playback (v0.75.0).",
)
app.add_typer(
    workspace_app,
    name="workspace",
    help="Create and list Workspaces -- Canon tenancy roots (v0.78.0).",
)
app.add_typer(
    project_app,
    name="project",
    help="Create and list Projects, scoped inside a Workspace (v0.78.0).",
)
app.add_typer(
    user_app,
    name="user",
    help="Create and list Users (v0.81.0 Permission Foundation).",
)
app.add_typer(
    permission_app,
    name="permission",
    help="Query the permission evaluator directly (v0.81.0 Permission Foundation).",
)
app.add_typer(
    animation_app,
    name="animation",
    help="Author, preview, and export governed Animation Directions for a Reel (v0.84.0).",
)
app.add_typer(
    production_app,
    name="production",
    help="Author a governed Production rooted at a Book, and check its Story/Artwork/Voice/Animation status (v0.85.0).",
)
app.add_typer(
    agents_app,
    name="agents",
    help="Developer diagnostic view over the Agent Foundation -- specialist Agents, Producer-narrated Production state, and one-step/run-loop execution (v7.2.0).",
)
app.add_typer(
    generation_app,
    name="generation",
    help="Inspect and configure Creative Generation providers -- artwork, voice, and future domains (v0.96.0).",
)


@app.command("validate")
def validate_command(
    path: "Path" = typer.Argument(
        None,
        help=(
            "Foundation root (containing numeria.yaml), a directory "
            "containing knowledge/, or a knowledge root itself. "
            "Defaults to the current directory."
        ),
    ),
    as_json: bool = typer.Option(
        False,
        "--json",
        help="Emit the validation report as JSON instead of text.",
    ),
) -> None:
    """Validate the Canon and report whether it is internally consistent."""

    from pathlib import Path as _Path

    from numeria_forge.domain.canon.validation import CanonValidationRunner
    from numeria_forge.domain.canon.validation.build_reports import (
        write_validation_reports,
    )

    target = path if path is not None else _Path.cwd()
    knowledge_root = _resolve_knowledge_root(target)

    report = CanonValidationRunner().run(knowledge_root)

    # v0.21.0: when `target` is a Foundation root (has numeria.yaml),
    # also write the report to build/reports/, matching `forge
    # compile`'s always-write-reports behavior -- so CI and Studio can
    # read validation results from disk, not just stdout. A bare
    # knowledge root with no Foundation context has no natural place
    # to put a `build/` directory, so this is skipped in that case
    # rather than inventing one.
    if (target.resolve() / "numeria.yaml").is_file():
        write_validation_reports(target.resolve() / "build", report)

    if as_json:
        console.print_json(report.to_json())
    else:
        console.print(report.format_human_readable())

    if not report.success:
        raise typer.Exit(code=1)


@app.command("compile")
def compile_command(
    path: "Path" = typer.Argument(
        None,
        help=(
            "Foundation root (containing numeria.yaml). Defaults to "
            "the current directory."
        ),
    ),
    as_json: bool = typer.Option(
        False,
        "--json",
        help="Emit the compilation report as JSON instead of text.",
    ),
    incremental: bool = typer.Option(
        False,
        "--incremental",
        help=(
            "Skip regenerating output for entities unaffected since "
            "the last incremental compile (v0.27.0). Diagnostics are "
            "always fully recomputed regardless. First run (or after "
            "a compiler version change) behaves like a full compile "
            "and saves a fresh baseline for the next run."
        ),
    ),
    parallel: bool = typer.Option(
        False,
        "--parallel",
        help=(
            "Read and parse every entity.yaml across a thread pool "
            "instead of one at a time (v0.37.0). Output is identical "
            "either way -- see docs/architecture/PARALLEL_COMPILATION.md."
        ),
    ),
    cache: bool = typer.Option(
        False,
        "--cache",
        help=(
            "Skip re-parsing any entity.yaml whose exact byte content "
            "was already parsed in a previous --cache compile "
            "(v0.38.0). Output is identical either way -- see "
            "docs/architecture/PARALLEL_COMPILATION.md."
        ),
    ),
    profile: bool = typer.Option(
        False,
        "--profile",
        help=(
            "Run the compile under cProfile and write a function-level "
            "timing report to build/reports/profile.txt (v0.41.0). "
            "Purely observational -- never changes what gets built. "
            "See docs/architecture/COMPILER_PROFILING.md."
        ),
    ),
) -> None:
    """Run the full pipeline: load canon, validate, generate, publish."""

    from pathlib import Path as _Path

    from numeria_forge.compiler import FoundationCompiler

    target = path if path is not None else _Path.cwd()

    result = FoundationCompiler().compile(
        target,
        incremental=incremental,
        parallel=parallel,
        cache=cache,
        profile=profile,
    )

    if as_json:
        console.print_json(result.report.to_json())
    else:
        console.print(result.report.format_human_readable())

    if profile and result.context.build_directory is not None:
        console.print(
            f"Profile written to "
            f"{result.context.build_directory / 'reports' / 'profile.txt'}"
        )

    if not result.success:
        raise typer.Exit(code=1)


@app.command("doctor")
def doctor_command(
    path: "Path" = typer.Argument(
        None,
        help=(
            "Foundation root (containing numeria.yaml). Defaults to "
            "the current directory."
        ),
    ),
) -> None:
    """Diagnose whether this Foundation is set up correctly.

    Runs a fast checklist -- Python version, numeria.yaml, knowledge
    root, ontology file, and a Canon load + validate pass -- and
    prints a pass/fail summary. This is a health check, not a
    replacement for `forge validate`: on a failing Canon, run
    `forge validate` for the actual diagnostics.
    """

    import sys
    from dataclasses import dataclass
    from pathlib import Path as _Path

    from numeria_forge import __version__
    from numeria_forge.domain.canon import CanonLoader
    from numeria_forge.domain.canon.validation import CanonValidationRunner
    from numeria_forge.infrastructure.foundation_loader import FoundationLoader

    @dataclass
    class DoctorCheck:
        name: str
        status: str  # "ok" | "warning" | "error"
        message: str

    target = (path if path is not None else _Path.cwd()).resolve()
    checks: list[DoctorCheck] = []

    required_python = (3, 11)
    if sys.version_info[:2] >= required_python:
        checks.append(
            DoctorCheck(
                "Python version",
                "ok",
                f"{sys.version_info.major}.{sys.version_info.minor} "
                f"(requires >= {required_python[0]}.{required_python[1]})",
            )
        )
    else:
        checks.append(
            DoctorCheck(
                "Python version",
                "error",
                f"{sys.version_info.major}.{sys.version_info.minor} is below "
                f"the required {required_python[0]}.{required_python[1]}",
            )
        )

    checks.append(DoctorCheck("Forge version", "ok", __version__))

    knowledge_root = None

    manifest_path = target / "numeria.yaml"
    if manifest_path.is_file():
        try:
            manifest = FoundationLoader().load(target)
        except ValueError as exc:
            checks.append(DoctorCheck("numeria.yaml", "error", str(exc)))
        else:
            checks.append(
                DoctorCheck(
                    "numeria.yaml",
                    "ok",
                    f"foundation '{manifest.metadata.id}' "
                    f"({manifest.metadata.version})",
                )
            )
            knowledge_root = manifest.knowledge_root
    else:
        checks.append(
            DoctorCheck(
                "numeria.yaml",
                "warning",
                "not found -- run `forge init`, or pass a knowledge root "
                "directly to `forge validate`/`forge compile`",
            )
        )

    if knowledge_root is None:
        knowledge_root = _resolve_knowledge_root(target)

    if knowledge_root.is_dir():
        checks.append(
            DoctorCheck("Knowledge root", "ok", str(knowledge_root))
        )
    else:
        checks.append(
            DoctorCheck(
                "Knowledge root",
                "error",
                f"{knowledge_root} does not exist",
            )
        )

    ontology_path = knowledge_root / "ontology" / "relationship-types.yaml"
    if ontology_path.is_file():
        checks.append(DoctorCheck("Ontology file", "ok", str(ontology_path)))
    else:
        checks.append(
            DoctorCheck(
                "Ontology file",
                "error",
                f"{ontology_path} not found -- RelationshipValidator "
                "requires this file unconditionally, even for a Canon "
                "with no relationships yet",
            )
        )

    if knowledge_root.is_dir():
        canon = CanonLoader().load(knowledge_root)

        if canon.load_errors:
            checks.append(
                DoctorCheck(
                    "Canon loads",
                    "error",
                    f"{len(canon.load_errors)} file(s) failed to load -- "
                    "run `forge validate` for details",
                )
            )
        else:
            checks.append(
                DoctorCheck("Canon loads", "ok", f"{len(canon)} entities")
            )

        report = CanonValidationRunner().run(knowledge_root)

        if report.success:
            checks.append(
                DoctorCheck(
                    "Canon validates",
                    "ok",
                    f"{len(report.warnings)} warning(s)",
                )
            )
        else:
            checks.append(
                DoctorCheck(
                    "Canon validates",
                    "error",
                    f"{len(report.errors)} error(s), "
                    f"{len(report.warnings)} warning(s) -- run "
                    "`forge validate` for details",
                )
            )
    else:
        checks.append(
            DoctorCheck(
                "Canon loads",
                "warning",
                "skipped -- no knowledge root to load",
            )
        )

    console.print()
    console.print(f"[bold]forge doctor[/bold] -- {target}")
    console.print()

    icon_by_status = {"ok": "[green]OK[/green]", "warning": "[yellow]WARN[/yellow]", "error": "[red]FAIL[/red]"}

    for check in checks:
        console.print(f"  [{icon_by_status[check.status]}]  {check.name}: {check.message}")

    console.print()

    error_count = sum(1 for check in checks if check.status == "error")
    warning_count = sum(1 for check in checks if check.status == "warning")

    if error_count:
        console.print(f"[bold red]{error_count} check(s) failed.[/bold red]")
        raise typer.Exit(code=1)
    elif warning_count:
        console.print(f"[bold yellow]All required checks passed[/bold yellow] ({warning_count} warning(s)).")
    else:
        console.print("[bold green]All checks passed.[/bold green]")


def main() -> None:
    app()


if __name__ == "__main__":
    main()

new_app = typer.Typer(help="Generate new knowledge artifacts.")

app.add_typer(new_app, name="new")

@new_app.command("concept")
def new_concept(
    name: str,
):
    from pathlib import Path

    from rich import print

    from numeria_forge.application.services.concept_service import (
        ConceptService,
    )

    service = ConceptService()

    files = service.create(
        Path.cwd(),
        name=name,
        canonical_id=f"concept.{name.lower()}",
        domain="mathematics",
    )

    print("[green]Created:[/green]")

    for file in files:
        print(f" • {file}")
