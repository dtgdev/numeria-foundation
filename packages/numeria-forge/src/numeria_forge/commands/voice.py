"""`forge voice` -- the v0.64.0 ("Voice Generation Pipeline") CLI
surface for the explicit, reviewable production step VoiceLine ->
generate audio -> save candidate -> review -> approve -> publish adds
on top of v0.61.0's Voice Canon foundation.

    forge voice generate    -- synthesize a new VoiceTake for a VoiceLine
    forge voice list        -- list every take for a VoiceLine
    forge voice approve     -- approve a take (requires validation.passed)
    forge voice reject      -- reject a take
    forge voice regenerate  -- alias for `generate` (a fresh take/attempt)
    forge voice publish     -- publish an approved take as the VoiceLine's
                                live audio (unpublishes any prior published
                                take of the same line)

Deliberately has no "generate everything" batch command -- the user's
own instruction for this release was "Keep generation explicit and
reviewable. Do not generate every line automatically," so every
command here always names one specific VoiceLine or VoiceTake id.
"""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

from numeria_forge.commands._shared import resolve_knowledge_root

console = Console()

voice_app = typer.Typer(
    help="Generate, review, approve, and publish VoiceLine audio takes.",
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


# v0.74.0 ("Production TTS Provider") adds the first real cloud
# adapter alongside the offline/test one. `VoiceProvider` (the ABC
# every take's `generation.provider_id` is recorded against) was
# always provider-agnostic specifically so a second adapter could be
# added here later without changing any of the commands below -- and
# it wasn't: only this registry and the `--provider`/`--param` flags
# on `generate`/`regenerate` are new.
PROVIDER_IDS = ("local-tone-synthesizer", "openai-tts")


def _provider(provider_id: str):
    if provider_id == "local-tone-synthesizer":
        from numeria_forge.voice.providers import LocalToneSynthesizerProvider

        return LocalToneSynthesizerProvider()

    if provider_id == "openai-tts":
        from numeria_forge.voice.providers import OpenAITTSProvider

        # Reads OPENAI_API_KEY from the environment itself -- this
        # CLI never asks for, sees, or passes along the key.
        return OpenAITTSProvider()

    raise typer.BadParameter(
        f"Unknown provider {provider_id!r}. Choose one of: "
        f"{', '.join(PROVIDER_IDS)}."
    )


def _parse_voice_params(pairs: list[str]) -> dict:
    """Parse repeatable `--param key=value` options into the generic
    `voice_params` dict `pipeline.generate_take()`/
    `generate_narration_take()` already accept and record verbatim --
    keeps this CLI provider-agnostic (it never hardcodes an
    OpenAI-specific flag like `--voice`), matching the same design
    intent as the `_provider()` registry above."""

    voice_params: dict = {}

    for pair in pairs:
        if "=" not in pair:
            raise typer.BadParameter(
                f"--param must be key=value, got {pair!r}."
            )

        key, _, value = pair.partition("=")
        key = key.strip()

        if not key:
            raise typer.BadParameter(f"--param must be key=value, got {pair!r}.")

        voice_params[key] = value.strip()

    return voice_params


def _take_dict(take) -> dict:
    return {
        "id": take.id,
        "name": take.get("name"),
        "voice_line": (take.get("voice_line") or {}).get("id"),
        "approval_status": take.get("approval_status"),
        "published": take.get("published"),
        "audio": take.get("audio"),
        "validation": take.get("validation"),
        "generation": take.get("generation"),
    }


def _print_take(take) -> None:
    audio = take.get("audio") or {}
    validation = take.get("validation") or {}

    console.print(f"  [bold]{take.id}[/bold]  {take.get('name')}")
    console.print(
        f"    approval_status={take.get('approval_status')}  "
        f"published={take.get('published')}"
    )
    console.print(
        f"    audio: {audio.get('path')} "
        f"({audio.get('format')}, {audio.get('sample_rate_hz')}Hz, "
        f"{audio.get('duration_seconds')}s)"
    )
    console.print(f"    validation passed: {validation.get('passed')}")


# --------------------------------------------------------------- generate


@voice_app.command("generate")
def generate_command(
    voice_line_id: str = typer.Argument(..., help="The VoiceLine id, e.g. NUM-VOICE-000001."),
    provider: str = typer.Option(
        "local-tone-synthesizer",
        "--provider",
        help=f"Which VoiceProvider to synthesize with. One of: {', '.join(PROVIDER_IDS)}.",
    ),
    param: list[str] = typer.Option(
        None,
        "--param",
        help=(
            "A provider-specific voice_params entry as key=value "
            "(repeatable), e.g. --param voice=coral --param model=gpt-4o-mini-tts. "
            "Passed through verbatim to the provider; unused by any provider "
            "that doesn't recognize a given key."
        ),
    ),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit as JSON."),
) -> None:
    """Generate a brand-new VoiceTake (candidate audio) for a VoiceLine.

    Always creates a new take rather than overwriting a prior one, so
    a VoiceLine's take history stays a real, inspectable audit trail.
    Synthesizes audio via the configured provider, validates duration
    and format, and writes the take's `entity.yaml` + audio file +
    `HAS_VOICE_TAKE` relationship to disk. The new take starts in
    `approval_status: draft` -- it must be reviewed and approved
    separately before it can be published.
    """

    from numeria_forge.voice import pipeline
    from numeria_forge.voice.providers import OpenAITTSProviderError

    knowledge_root = _knowledge_root(path)
    voice_params = _parse_voice_params(param or [])

    try:
        result = pipeline.generate_take(
            knowledge_root=knowledge_root,
            voice_line_id=voice_line_id,
            provider=_provider(provider),
            voice_params=voice_params,
        )
    except (pipeline.VoicePipelineError, OpenAITTSProviderError) as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    if as_json:
        console.print_json(
            data={
                "take_id": result.take_id,
                "audio_path": str(result.audio_path),
                "duration_seconds": result.duration_seconds,
                "validation_passed": result.validation.passed,
            }
        )
        return

    console.print(f"[bold green]Generated[/bold green] {result.take_id}")
    console.print(f"  audio: {result.audio_path}")
    console.print(f"  duration: {result.duration_seconds}s")

    if result.validation.passed:
        console.print("  validation: [bold green]passed[/bold green]")
    else:
        console.print(
            f"  validation: [bold red]failed[/bold red] "
            f"({', '.join(result.validation.reasons)})"
        )


# `regenerate` is the same operation as `generate`, kept as a separate
# command name since the pipeline's stated workflow lists "retry /
# regenerate" as its own step -- calling `forge voice generate` again
# for the same VoiceLine *is* a retry, this alias just makes that
# explicit at the CLI surface.
voice_app.command("regenerate")(generate_command)


# --------------------------------------------------------- generate-narration


@voice_app.command("generate-narration")
def generate_narration_command(
    voice_line_id: str = typer.Argument(
        ...,
        help=(
            "A narration VoiceLine id, e.g. NUM-VOICE-000020 -- one "
            "whose own `narration:` pointer supplies the script "
            "(its `script`/`fallback_text` fields are deliberately "
            "empty; use `generate` instead for an ordinary "
            "signature-line VoiceLine)."
        ),
    ),
    provider: str = typer.Option(
        "local-tone-synthesizer",
        "--provider",
        help=f"Which VoiceProvider to synthesize with. One of: {', '.join(PROVIDER_IDS)}.",
    ),
    param: list[str] = typer.Option(
        None,
        "--param",
        help=(
            "A provider-specific voice_params entry as key=value "
            "(repeatable), e.g. --param voice=coral --param model=gpt-4o-mini-tts."
        ),
    ),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit as JSON."),
) -> None:
    """Generate a brand-new VoiceTake for a *narration* VoiceLine (see
    docs/architecture/NARRATED_REEL.md, v0.73.0) -- the read-along
    sibling of `generate`. The pipeline function this calls,
    `generate_narration_take()`, existed since v0.73.0 but had no CLI
    command until now: it reads the linked Narration's own `text`
    field at generation time (the VoiceLine's `script`/`fallback_text`
    are deliberately left empty) rather than duplicating the prose.
    Everything else -- new take each call, draft -> approve -> publish,
    duration/format validation -- is identical to `generate`.
    """

    from numeria_forge.voice import pipeline
    from numeria_forge.voice.providers import OpenAITTSProviderError

    knowledge_root = _knowledge_root(path)
    voice_params = _parse_voice_params(param or [])

    try:
        result = pipeline.generate_narration_take(
            knowledge_root=knowledge_root,
            voice_line_id=voice_line_id,
            provider=_provider(provider),
            voice_params=voice_params,
        )
    except (pipeline.VoicePipelineError, OpenAITTSProviderError) as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    if as_json:
        console.print_json(
            data={
                "take_id": result.take_id,
                "audio_path": str(result.audio_path),
                "duration_seconds": result.duration_seconds,
                "validation_passed": result.validation.passed,
            }
        )
        return

    console.print(f"[bold green]Generated[/bold green] {result.take_id}")
    console.print(f"  audio: {result.audio_path}")
    console.print(f"  duration: {result.duration_seconds}s")

    if result.validation.passed:
        console.print("  validation: [bold green]passed[/bold green]")
    else:
        console.print(
            f"  validation: [bold red]failed[/bold red] "
            f"({', '.join(result.validation.reasons)})"
        )


# `regenerate-narration` mirrors `regenerate` for the same reason:
# calling `generate-narration` again for the same VoiceLine *is* the
# retry.
voice_app.command("regenerate-narration")(generate_narration_command)


# ------------------------------------------------------------------ list


@voice_app.command("list")
def list_command(
    voice_line_id: str = typer.Argument(..., help="The VoiceLine id, e.g. NUM-VOICE-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit as JSON."),
) -> None:
    """List every VoiceTake generated so far for a VoiceLine, in
    creation order, showing each take's approval/publish state."""

    from numeria_forge.voice import pipeline

    knowledge_root = _knowledge_root(path)

    try:
        takes = pipeline.list_takes(knowledge_root=knowledge_root, voice_line_id=voice_line_id)
    except pipeline.VoicePipelineError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    if as_json:
        console.print_json(data=[_take_dict(take) for take in takes])
        return

    if not takes:
        console.print("(no takes generated yet)")
        return

    console.print(f"[bold]{len(takes)} take(s) for {voice_line_id}[/bold]")
    console.print()

    for take in takes:
        _print_take(take)
        console.print()


# --------------------------------------------------------------- approve


@voice_app.command("approve")
def approve_command(
    take_id: str = typer.Argument(..., help="The VoiceTake id, e.g. NUM-TAKE-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
) -> None:
    """Approve a take. Hard-gated on the take's own recorded
    `validation.passed` -- a take that failed duration/format
    validation can never be approved regardless of how review goes."""

    from numeria_forge.voice import pipeline

    knowledge_root = _knowledge_root(path)

    try:
        take = pipeline.approve_take(knowledge_root=knowledge_root, take_id=take_id)
    except pipeline.VoicePipelineError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    console.print(f"[bold green]Approved[/bold green] {take.id}")


# ---------------------------------------------------------------- reject


@voice_app.command("reject")
def reject_command(
    take_id: str = typer.Argument(..., help="The VoiceTake id, e.g. NUM-TAKE-000001."),
    reason: str = typer.Option("", "--reason", help="Why this take was rejected."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
) -> None:
    """Reject a take. A rejected take can never be published; generate
    a new take (`forge voice generate`/`regenerate`) to try again."""

    from numeria_forge.voice import pipeline

    knowledge_root = _knowledge_root(path)

    try:
        take = pipeline.reject_take(knowledge_root=knowledge_root, take_id=take_id, reason=reason)
    except pipeline.VoicePipelineError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    console.print(f"[bold yellow]Rejected[/bold yellow] {take.id}")


# --------------------------------------------------------------- publish


@voice_app.command("publish")
def publish_command(
    take_id: str = typer.Argument(..., help="The VoiceTake id, e.g. NUM-TAKE-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
) -> None:
    """Publish an approved take as its VoiceLine's live audio. Requires
    `approval_status == approved` first. Automatically unpublishes any
    other take of the same VoiceLine, so at most one take is ever
    published at a time -- the same one-qualifying-record convention
    Artwork's `portrait_slot` and VoiceLine's own `line_slot` already
    established."""

    from numeria_forge.voice import pipeline

    knowledge_root = _knowledge_root(path)

    try:
        take = pipeline.publish_take(knowledge_root=knowledge_root, take_id=take_id)
    except pipeline.VoicePipelineError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    console.print(f"[bold green]Published[/bold green] {take.id}")
