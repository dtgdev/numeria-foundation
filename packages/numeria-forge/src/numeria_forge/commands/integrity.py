"""`forge integrity` -- the repository-wide Canon integrity validator.

    forge integrity validate               # working tree
    forge integrity validate --staged      # the Git index (pre-commit hook)
    forge integrity validate --rev <sha>   # one commit (CI)
    forge integrity recover                # finish or roll back interrupted writes

Exits 1 if there is any new blocking finding (not matched exactly by
canon-integrity/baseline.tsv), 0 otherwise.
"""

from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.console import Console

from numeria_forge.integrity.baseline import BaselineEntry, render_baseline
from numeria_forge.integrity.snapshot import (
    GitIndexSnapshot,
    GitRevisionSnapshot,
    Snapshot,
    WorkingTreeSnapshot,
)
from numeria_forge.integrity.validator import BLOCKING, ValidationReport, validate

console = Console(soft_wrap=True)

integrity_app = typer.Typer(no_args_is_help=True, add_completion=False)


def _snapshot(repository: Path, staged: bool, revision: str | None) -> Snapshot:
    if staged and revision:
        raise typer.BadParameter("Use --staged or --rev, not both.")
    if staged:
        return GitIndexSnapshot(repository)
    if revision:
        return GitRevisionSnapshot(repository, revision)
    return WorkingTreeSnapshot(repository)


def _print_report(report: ValidationReport) -> None:
    console.print(f"Canon integrity: {report.source}")
    console.print(f"  {report.record_count} records, {report.relationship_count} relationships")
    new = report.new_blocking
    known = report.known
    info = [f for f in report.findings if f.severity != BLOCKING]
    for title, group in (("New blocking findings", new), ("Known (baselined) findings", known), ("Information", info)):
        if not group:
            continue
        console.print(f"\n[bold]{title} ({len(group)})[/bold]")
        for finding in group:
            label = f"{finding.code} {finding.canon_id}".strip()
            console.print(f"  - {label}: {finding.message}", markup=False, highlight=False)
            for path in finding.paths:
                console.print(f"      {path}", markup=False, highlight=False)
    verdict = "PASS" if report.passed else "FAIL"
    console.print(f"\n{verdict}: {len(new)} new blocking, {len(known)} known, {len(info)} informational.")


@integrity_app.command("validate")
def validate_command(
    repository: Path = typer.Option(Path("."), "--repo", help="Repository root (contains knowledge/)."),
    staged: bool = typer.Option(False, "--staged", help="Validate the Git index (staged snapshot)."),
    revision: str | None = typer.Option(None, "--rev", help="Validate one commit's tree."),
    as_json: bool = typer.Option(False, "--json", help="Print the report as JSON."),
) -> None:
    """Validate Canon IDs, relationships, the ledger and the baseline."""

    snapshot = _snapshot(repository.resolve(), staged, revision)
    # A6: on the working tree, also report media files no record owns.
    report = validate(snapshot, check_media=isinstance(snapshot, WorkingTreeSnapshot))
    if as_json:
        typer.echo(
            json.dumps(
                {
                    "source": report.source,
                    "passed": report.passed,
                    "records": report.record_count,
                    "relationships": report.relationship_count,
                    "findings": [f.to_dict() for f in report.findings],
                },
                indent=2,
            )
        )
    else:
        _print_report(report)
    raise typer.Exit(code=0 if report.passed else 1)


@integrity_app.command("recover")
def recover_command(
    repository: Path = typer.Option(Path("."), "--repo", help="Repository root (contains knowledge/)."),
) -> None:
    """Finish or roll back interrupted Canon writes (D9 write-ahead journal)."""

    from numeria_forge.integrity.journal import IncompleteWriteError, recover_incomplete_writes

    try:
        actions = recover_incomplete_writes(repository.resolve() / "knowledge")
    except IncompleteWriteError as error:
        console.print(f"[red]Can't recover automatically:[/red] {error}")
        raise typer.Exit(code=1) from error
    if not actions:
        console.print("No interrupted Canon writes.")
    for action in actions:
        console.print(f"  {action}")


@integrity_app.command("propose-baseline")
def propose_baseline_command(
    repository: Path = typer.Option(Path("."), "--repo", help="Repository root (contains knowledge/)."),
    staged: bool = typer.Option(False, "--staged"),
    revision: str | None = typer.Option(None, "--rev"),
) -> None:
    """Print baseline lines for the current blocking findings, for owner review.

    Writes nothing. Copy only verified findings into
    canon-integrity/baseline.tsv, in a reviewed change.
    """

    report = validate(_snapshot(repository.resolve(), staged, revision))
    entries = [
        BaselineEntry(f.code, f.canon_id, f.paths, f.fingerprint)
        for f in report.findings
        if f.severity == BLOCKING and not f.code.startswith(("ledger.", "baseline."))
    ]
    typer.echo(
        render_baseline(
            entries,
            [
                "# Proposed baseline entries (NOT approved). Review each finding before use.",
                f"# Source: {report.source}",
            ],
        ),
        nl=False,
    )
