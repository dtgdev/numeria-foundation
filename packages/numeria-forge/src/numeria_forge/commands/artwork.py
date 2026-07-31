"""`forge artwork` -- the v0.67.0 ("Artwork Generation Pipeline") CLI
surface for the explicit, reviewable production step Artwork slot ->
build governed prompt -> generate image -> save candidate -> review ->
approve -> publish adds on top of v0.52.0's Artwork Pipeline
Foundation. Mirrors `forge voice` (`commands/voice.py`) command-for-
command -- both packages solve the same production problem for two
different media types.

    forge artwork generate    -- generate a new ArtworkTake for an Artwork slot
    forge artwork list        -- list every take for an Artwork slot
    forge artwork approve     -- approve a take (requires validation.passed)
    forge artwork reject      -- reject a take
    forge artwork regenerate  -- alias for `generate` (a fresh take/attempt)
    forge artwork publish     -- publish an approved take as the slot's live
                                  image (unpublishes any prior published take
                                  of the same slot)

Deliberately has no "generate everything" batch command and no
`--prompt` override flag -- prompts are always built from governed
Character Canon fields (`numeria_forge.artwork.prompt`), the same
explicit-and-reviewable discipline `forge voice` established for
audio, extended here with "and never free-typed" for the prompt
itself.
"""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

from numeria_forge.commands._shared import resolve_knowledge_root

console = Console()

artwork_app = typer.Typer(
    help="Generate, review, approve, and publish Artwork image takes.",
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


def _provider(knowledge_root: Path):
    # v0.96.0 ("Creative Generation Provider Framework") added the
    # registry this now resolves through; v0.97.0 ("OpenAI Artwork
    # Provider") is the first release where that resolution can
    # actually differ from the placeholder -- `forge generation
    # provider set artwork openai-artwork` (backed by an
    # `OPENAI_API_KEY` in the environment) is what changes this
    # command's behavior, not a CLI flag here. Still no `--provider`
    # flag on this command by design: `ArtworkProvider` stays
    # provider-agnostic, and *which* provider runs is a deployment
    # config choice (`numeria.yaml`), not a per-invocation one --
    # mirrors how `_artwork_generate_handler()` resolves its own
    # provider.
    from numeria_forge.generation.config import load_generation_config
    from numeria_forge.generation.defaults import default_registry
    from numeria_forge.generation.provider import DOMAIN_ARTWORK

    generation_config = load_generation_config(knowledge_root.parent)
    provider = default_registry().get_default(DOMAIN_ARTWORK, config=generation_config)
    return provider.legacy_artwork_provider


def _take_dict(take) -> dict:
    return {
        "id": take.id,
        "name": take.get("name"),
        "artwork": (take.get("artwork") or {}).get("id"),
        "approval_status": take.get("approval_status"),
        "published": take.get("published"),
        "image": take.get("image"),
        "validation": take.get("validation"),
        "generation": take.get("generation"),
    }


def _print_take(take) -> None:
    image = take.get("image") or {}
    validation = take.get("validation") or {}

    console.print(f"  [bold]{take.id}[/bold]  {take.get('name')}")
    console.print(
        f"    approval_status={take.get('approval_status')}  "
        f"published={take.get('published')}"
    )
    console.print(
        f"    image: {image.get('path')} "
        f"({image.get('format')}, {image.get('width')}x{image.get('height')}px)"
    )
    console.print(f"    validation passed: {validation.get('passed')}")


# --------------------------------------------------------------- generate


@artwork_app.command("generate")
def generate_command(
    artwork_id: str = typer.Argument(..., help="The Artwork id, e.g. NUM-ARTWORK-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit as JSON."),
) -> None:
    """Generate a brand-new ArtworkTake (candidate image) for an
    Artwork slot.

    Builds a governed prompt from the slot's Character Canon fields
    (never a free-typed override), always creates a new take rather
    than overwriting a prior one, so an Artwork slot's take history
    stays a real, inspectable audit trail. Synthesizes an image via
    the configured provider, validates dimensions/format/file
    integrity, and writes the take's `entity.yaml` + image file +
    `HAS_ARTWORK_TAKE` relationship to disk. The new take starts in
    `approval_status: draft` -- it must be reviewed and approved
    separately before it can be published.
    """

    from numeria_forge.artwork import pipeline

    knowledge_root = _knowledge_root(path)

    try:
        result = pipeline.generate_take(
            knowledge_root=knowledge_root,
            artwork_id=artwork_id,
            provider=_provider(knowledge_root),
        )
    except pipeline.ArtworkPipelineError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    if as_json:
        console.print_json(
            data={
                "take_id": result.take_id,
                "image_path": str(result.image_path),
                "width": result.width,
                "height": result.height,
                "validation_passed": result.validation.passed,
            }
        )
        return

    console.print(f"[bold green]Generated[/bold green] {result.take_id}")
    console.print(f"  image: {result.image_path}")
    console.print(f"  dimensions: {result.width}x{result.height}px")

    if result.validation.passed:
        console.print("  validation: [bold green]passed[/bold green]")
    else:
        console.print(
            f"  validation: [bold red]failed[/bold red] "
            f"({', '.join(result.validation.reasons)})"
        )


# `regenerate` is the same operation as `generate`, kept as a separate
# command name since the pipeline's stated workflow lists "reject or
# regenerate" as its own step -- calling `forge artwork generate`
# again for the same Artwork slot *is* a retry, this alias just makes
# that explicit at the CLI surface. Mirrors `forge voice regenerate`.
artwork_app.command("regenerate")(generate_command)


# ------------------------------------------------------------------ list


@artwork_app.command("list")
def list_command(
    artwork_id: str = typer.Argument(..., help="The Artwork id, e.g. NUM-ARTWORK-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit as JSON."),
) -> None:
    """List every ArtworkTake generated so far for an Artwork slot, in
    creation order, showing each take's approval/publish state."""

    from numeria_forge.artwork import pipeline

    knowledge_root = _knowledge_root(path)

    try:
        takes = pipeline.list_takes(knowledge_root=knowledge_root, artwork_id=artwork_id)
    except pipeline.ArtworkPipelineError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    if as_json:
        console.print_json(data=[_take_dict(take) for take in takes])
        return

    if not takes:
        console.print("(no takes generated yet)")
        return

    console.print(f"[bold]{len(takes)} take(s) for {artwork_id}[/bold]")
    console.print()

    for take in takes:
        _print_take(take)
        console.print()


# --------------------------------------------------------------- approve


@artwork_app.command("approve")
def approve_command(
    take_id: str = typer.Argument(..., help="The ArtworkTake id, e.g. NUM-ARTTAKE-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
) -> None:
    """Approve a take. Hard-gated on the take's own recorded
    `validation.passed` -- a take that failed dimension/format/
    integrity validation can never be approved regardless of how
    review goes."""

    from numeria_forge.artwork import pipeline

    knowledge_root = _knowledge_root(path)

    try:
        take = pipeline.approve_take(knowledge_root=knowledge_root, take_id=take_id)
    except pipeline.ArtworkPipelineError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    console.print(f"[bold green]Approved[/bold green] {take.id}")


# ---------------------------------------------------------------- reject


@artwork_app.command("reject")
def reject_command(
    take_id: str = typer.Argument(..., help="The ArtworkTake id, e.g. NUM-ARTTAKE-000001."),
    reason: str = typer.Option("", "--reason", help="Why this take was rejected."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
) -> None:
    """Reject a take. A rejected take can never be published; generate
    a new take (`forge artwork generate`/`regenerate`) to try again."""

    from numeria_forge.artwork import pipeline

    knowledge_root = _knowledge_root(path)

    try:
        take = pipeline.reject_take(knowledge_root=knowledge_root, take_id=take_id, reason=reason)
    except pipeline.ArtworkPipelineError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    console.print(f"[bold yellow]Rejected[/bold yellow] {take.id}")


# --------------------------------------------------------------- publish


@artwork_app.command("publish")
def publish_command(
    take_id: str = typer.Argument(..., help="The ArtworkTake id, e.g. NUM-ARTTAKE-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
) -> None:
    """Publish an approved take as its Artwork slot's live image.
    Requires `approval_status == approved` first. Automatically
    unpublishes any other take of the same Artwork slot, so at most
    one take is ever published at a time -- the same one-qualifying-
    record convention `forge voice publish` already established for
    VoiceTake."""

    from numeria_forge.artwork import pipeline

    knowledge_root = _knowledge_root(path)

    try:
        take = pipeline.publish_take(knowledge_root=knowledge_root, take_id=take_id)
    except pipeline.ArtworkPipelineError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    console.print(f"[bold green]Published[/bold green] {take.id}")


# ---------------------------------------------------------------- quality
#
# v1.4.0 -- "Artwork Quality Gate Foundation". A nested `forge artwork
# quality` group, mirroring `forge production worker`/`forge production
# asset`'s own sub-`Typer` convention:
#
#     forge artwork quality evaluate <take_id>   -- re-run the quality
#         gate for one take, writing a fresh `quality:` block. Exits
#         non-zero when the resulting report's status is FAIL, so CI
#         pipelines can gate on it directly.
#     forge artwork quality report <take_id>     -- print whatever
#         `quality:` block a take already carries (no re-evaluation).
#     forge artwork quality profiles              -- list every
#         ArtworkQualityProfile in this Foundation, flagging the
#         active default.

quality_app = typer.Typer(
    help=(
        "Evaluate generated ArtworkTakes against a governed "
        "ArtworkQualityProfile: dimensions, allowed formats, "
        "checksums, and Style/Appearance/Composition Bible "
        "provenance (v1.4.0, \"Artwork Quality Gate Foundation\")."
    ),
    no_args_is_help=True,
)
artwork_app.add_typer(quality_app, name="quality")


def _quality_report_dict(report) -> dict:
    return report.to_dict()


def _print_quality_report(report_dict: dict) -> None:
    status = report_dict["status"]
    tone = {"PASS": "green", "WARNING": "yellow", "FAIL": "red"}.get(status, "white")
    console.print(
        f"  [bold]{report_dict['take_id']}[/bold]  "
        f"quality: [bold {tone}]{status}[/bold {tone}]  "
        f"(profile {report_dict['quality_profile_id']}, "
        f"evaluated {report_dict['evaluated_at']})"
    )
    for check in report_dict["checks"]:
        mark = "[green]OK[/green]" if check["passed"] else (
            "[red]FAIL[/red]" if check["blocking"] else "[yellow]WARN[/yellow]"
        )
        console.print(f"    [{mark}] {check['label']} -- {check['message']}")


@quality_app.command("evaluate")
def quality_evaluate_command(
    take_id: str = typer.Argument(..., help="The ArtworkTake id, e.g. NUM-ARTTAKE-000001."),
    profile: str = typer.Option(
        None,
        "--profile",
        help=(
            "An explicit ArtworkQualityProfile id to evaluate against. "
            "Defaults to the Foundation's one unambiguous default profile."
        ),
    ),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit as JSON."),
) -> None:
    """Re-evaluate one ArtworkTake against a Quality Profile, writing
    a fresh `quality:` block. Exits non-zero when the resulting
    report's `status` is `FAIL` -- CI pipelines can fail a build on
    this exit code directly, without parsing output."""

    from numeria_forge.quality import ArtworkQualityEvaluationError, evaluate_artwork_take

    knowledge_root = _knowledge_root(path)

    try:
        report = evaluate_artwork_take(
            knowledge_root=knowledge_root, take_id=take_id, quality_profile_id=profile
        )
    except ArtworkQualityEvaluationError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    report_dict = _quality_report_dict(report)

    if as_json:
        console.print_json(data=report_dict)
    else:
        _print_quality_report(report_dict)

    if report.status == "FAIL":
        raise typer.Exit(code=1)


@quality_app.command("report")
def quality_report_command(
    take_id: str = typer.Argument(..., help="The ArtworkTake id, e.g. NUM-ARTTAKE-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit as JSON."),
) -> None:
    """Print whatever `quality:` block a take already carries --
    never re-evaluates. Use `forge artwork quality evaluate` first if
    a take has no `quality:` block yet (generated before any Quality
    Profile existed) or you want a fresh evaluation."""

    from numeria_forge.domain.canon.loader import CanonLoader

    knowledge_root = _knowledge_root(path)
    canon = CanonLoader().load(knowledge_root)
    take = canon.entities.get(take_id)

    if take is None or take.type != "ArtworkTake":
        console.print(f"[bold red]Error:[/bold red] no ArtworkTake found with id '{take_id}'")
        raise typer.Exit(code=1)

    report_dict = take.get("quality")

    if not report_dict:
        console.print(
            f"(no quality report recorded for {take_id} -- run "
            "`forge artwork quality evaluate` to produce one)"
        )
        return

    if as_json:
        console.print_json(data=report_dict)
    else:
        _print_quality_report(report_dict)


@quality_app.command("profiles")
def quality_profiles_command(
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit as JSON."),
) -> None:
    """List every ArtworkQualityProfile in this Foundation, flagging
    the Foundation's one unambiguous active default (if any)."""

    from numeria_forge.domain.canon.loader import CanonLoader
    from numeria_forge.quality import default_artwork_quality_profile_id

    knowledge_root = _knowledge_root(path)
    canon = CanonLoader().load(knowledge_root)
    default_id = default_artwork_quality_profile_id(canon)

    profiles = sorted(canon.by_type("ArtworkQualityProfile"), key=lambda entity: entity.id)

    rows = [
        {
            "id": entity.id,
            "name": entity.get("name"),
            "status": entity.get("status"),
            "is_default": entity.id == default_id,
        }
        for entity in profiles
    ]

    if as_json:
        console.print_json(data=rows)
        return

    if not rows:
        console.print("(no ArtworkQualityProfile entities found)")
        return

    console.print(f"[bold]{len(rows)} quality profile(s)[/bold]")
    console.print()
    for row in rows:
        default_marker = " [bold green](default)[/bold green]" if row["is_default"] else ""
        console.print(f"  [bold]{row['id']}[/bold]  {row['name']} ({row['status']}){default_marker}")


# --------------------------------------------------------------- identity
#
# v1.16.0 -- "Character Identity Consistency for Production". A nested
# `forge artwork identity` group, mirroring `forge artwork quality`'s
# own sub-`Typer` convention exactly -- the two evaluation systems are
# deliberately parallel, never merged:
#
#     forge artwork identity evaluate <take_id>    -- re-run Character
#         Identity Continuity evaluation for one take, writing a fresh
#         `identity_evaluation:` block. Exits non-zero when the
#         resulting report's rollup `status` is `failed` or
#         `evaluation_error`, so CI pipelines can gate on it directly
#         (mirrors `forge artwork quality evaluate`'s own FAIL exit
#         convention).
#     forge artwork identity report <take_id>      -- print whatever
#         `identity_evaluation:` block a take already carries (no
#         re-evaluation).
#     forge artwork identity override <take_id> <character_id>
#         --reviewed-by --reason                    -- record a
#         governed manual override for one Character's result within
#         a take (`continuity.take.record_manual_identity_override()`)
#         -- never rewrites the automated score, only adds an
#         `override:` sub-block, per the spec's own "the automated
#         score must remain unchanged" rule.
#     forge artwork identity regenerate <take_id>   -- the "Regenerate
#         with Identity Lock" action: a *new* take, generated from the
#         same creative brief and the Character's own current
#         governing identity reference, linked back to the failed
#         take as regeneration provenance
#         (`artwork.pipeline.regenerate_with_identity_lock()`). Not an
#         alias for `forge artwork regenerate` -- that command reruns
#         generation with whatever the slot's next natural resolution
#         happens to be; this one explicitly steers back toward the
#         governing identity reference.

identity_app = typer.Typer(
    help=(
        "Evaluate generated ArtworkTakes for Character Identity "
        "Continuity against a governed CharacterContinuityProfile: "
        "structural drift across the existing Character Identity Lock "
        "Rule's own locked-trait vocabulary (v1.16.0, \"Character "
        "Identity Consistency for Production\")."
    ),
    no_args_is_help=True,
)
artwork_app.add_typer(identity_app, name="identity")


def _print_identity_report(report_dict: dict) -> None:
    status = report_dict["status"]
    tone = {
        "passed": "green",
        "needs_review": "yellow",
        "failed": "red",
        "evaluation_error": "red",
        "skipped": "white",
        "overridden": "cyan",
    }.get(status, "white")
    console.print(
        f"  [bold]{report_dict['take_id']}[/bold]  "
        f"identity: [bold {tone}]{status}[/bold {tone}]  "
        f"(profile {report_dict.get('continuity_profile_id')}, "
        f"evaluated {report_dict.get('evaluated_at')})"
    )
    for character in report_dict.get("characters") or []:
        character_status = character.get("effective_status", character.get("status"))
        character_tone = {
            "passed": "green",
            "needs_review": "yellow",
            "failed": "red",
            "evaluation_error": "red",
            "skipped": "white",
            "overridden": "cyan",
        }.get(character_status, "white")
        score = character.get("score")
        console.print(
            f"    [{character_tone}]{character_status}[/{character_tone}] "
            f"{character.get('character_name')} "
            f"(score={score if score is not None else 'n/a'})"
        )
        for drift in character.get("drift") or []:
            console.print(f"      drift: {drift.get('message')}")
        if character.get("reason"):
            console.print(f"      {character['reason']}")


@identity_app.command("evaluate")
def identity_evaluate_command(
    take_id: str = typer.Argument(..., help="The ArtworkTake id, e.g. NUM-ARTTAKE-000001."),
    profile: str = typer.Option(
        None,
        "--profile",
        help=(
            "An explicit CharacterContinuityProfile id to evaluate "
            "against. Defaults to the Foundation's one unambiguous "
            "default profile."
        ),
    ),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit as JSON."),
) -> None:
    """Re-evaluate one ArtworkTake's Character Identity Continuity,
    writing a fresh `identity_evaluation:` block. Exits non-zero when
    the resulting report's rollup `status` is `failed` or
    `evaluation_error` -- CI pipelines can fail a build on this exit
    code directly, without parsing output. A rollup of `skipped`
    (no Continuity Profile, or no Characters with a resolvable
    identity reference) exits zero -- per the spec, this must not be
    reported as a failed identity score."""

    from numeria_forge.continuity import ArtworkIdentityEvaluationError, evaluate_take_identity

    knowledge_root = _knowledge_root(path)

    try:
        report = evaluate_take_identity(
            knowledge_root=knowledge_root,
            take_id=take_id,
            continuity_profile_id=profile,
        )
    except ArtworkIdentityEvaluationError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    report_dict = report.to_dict()

    if as_json:
        console.print_json(data=report_dict)
    else:
        _print_identity_report(report_dict)

    if report.status in ("failed", "evaluation_error"):
        raise typer.Exit(code=1)


@identity_app.command("report")
def identity_report_command(
    take_id: str = typer.Argument(..., help="The ArtworkTake id, e.g. NUM-ARTTAKE-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit as JSON."),
) -> None:
    """Print whatever `identity_evaluation:` block a take already
    carries -- never re-evaluates. Use `forge artwork identity
    evaluate` first if a take has no `identity_evaluation:` block yet
    (generated before any Continuity Profile existed, or before
    v1.16.0) or you want a fresh evaluation."""

    from numeria_forge.domain.canon.loader import CanonLoader

    knowledge_root = _knowledge_root(path)
    canon = CanonLoader().load(knowledge_root)
    take = canon.entities.get(take_id)

    if take is None or take.type != "ArtworkTake":
        console.print(f"[bold red]Error:[/bold red] no ArtworkTake found with id '{take_id}'")
        raise typer.Exit(code=1)

    report_dict = take.get("identity_evaluation")

    if not report_dict:
        console.print(
            f"(no identity evaluation recorded for {take_id} -- run "
            "`forge artwork identity evaluate` to produce one)"
        )
        return

    if as_json:
        console.print_json(data=report_dict)
    else:
        _print_identity_report(report_dict)


@identity_app.command("override")
def identity_override_command(
    take_id: str = typer.Argument(..., help="The ArtworkTake id, e.g. NUM-ARTTAKE-000001."),
    character_id: str = typer.Argument(..., help="The Character id this override applies to."),
    reviewed_by: str = typer.Option(..., "--reviewed-by", help="Who is recording this override."),
    reason: str = typer.Option(..., "--reason", help="Why this Character's automated result is being overridden."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit as JSON."),
) -> None:
    """Record a governed manual override for one Character's identity
    continuity result within a take -- never rewrites the automated
    `status`/`score`/`drift`, only adds an `override:` sub-block
    alongside it. That Character's `effective_status` becomes
    `overridden` immediately; its own automated `status` is untouched
    and remains visible."""

    from numeria_forge.continuity import ArtworkIdentityEvaluationError, record_manual_identity_override

    knowledge_root = _knowledge_root(path)

    try:
        override = record_manual_identity_override(
            knowledge_root=knowledge_root,
            take_id=take_id,
            character_id=character_id,
            reviewed_by=reviewed_by,
            reason=reason,
        )
    except ArtworkIdentityEvaluationError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    if as_json:
        console.print_json(data=override)
        return

    console.print(
        f"[bold cyan]Override recorded[/bold cyan] for {character_id} on {take_id} "
        f"by {reviewed_by}: {reason}"
    )


@identity_app.command("regenerate")
def identity_regenerate_command(
    take_id: str = typer.Argument(
        ..., help="The failed/needs-review ArtworkTake id to regenerate from, e.g. NUM-ARTTAKE-000001."
    ),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit as JSON."),
) -> None:
    """"Regenerate with Identity Lock" -- a distinct action from
    `forge artwork regenerate`. Creates a brand-new ArtworkTake for
    the same Artwork/SceneArtwork slot the given take belongs to,
    reusing its own creative brief but re-resolving each participating
    Character's *current* governing identity reference (rather than
    whatever Appearance the failed take happened to be generated
    from), and links the new take back to `take_id` as regeneration
    provenance (`generation.regenerated_from_take_id`). The prior take
    is never modified or deleted -- it stays in history."""

    from numeria_forge.artwork import pipeline

    knowledge_root = _knowledge_root(path)

    try:
        result = pipeline.regenerate_with_identity_lock(
            knowledge_root=knowledge_root,
            failed_take_id=take_id,
            provider=_provider(knowledge_root),
        )
    except pipeline.ArtworkPipelineError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    if as_json:
        console.print_json(
            data={
                "take_id": result.take_id,
                "regenerated_from_take_id": take_id,
                "image_path": str(result.image_path),
                "width": result.width,
                "height": result.height,
                "validation_passed": result.validation.passed,
            }
        )
        return

    console.print(f"[bold green]Regenerated with Identity Lock[/bold green] {result.take_id}")
    console.print(f"  regenerated_from: {take_id}")
    console.print(f"  image: {result.image_path}")
    console.print(f"  dimensions: {result.width}x{result.height}px")
