"""`forge generation` -- the v0.96.0 ("Creative Generation Provider
Framework") CLI surface for inspecting/configuring the
`GenerationProviderRegistry`, read-only except `provider set`.

    forge generation providers               -- list every registered provider
    forge generation provider show <domain>   -- the resolved default provider for one domain
    forge generation provider set <domain> <provider_id>
                                               -- set numeria.yaml's preferred provider for a domain
    forge generation provider capabilities [<provider_id>]
                                               -- capability matrix (all providers, or one)

The spec's own illustrative CLI shows a bare `forge generation
provider artwork` (domain as a positional directly under `provider`).
Typer can't cleanly mix a bare positional-argument default with named
subcommands (`set`/`capabilities`) on the same sub-app, so this
module uses an explicit `show` verb instead -- the same
explicit-subcommand-per-action shape `forge production asset list/
inspect/verify/approve/archive/history` already established, rather
than the spec's shorthand pseudocode read literally.
"""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from numeria_forge.commands._shared import resolve_knowledge_root

console = Console()

generation_app = typer.Typer(
    help="Inspect and configure Creative Generation providers.",
    no_args_is_help=True,
)

provider_app = typer.Typer(
    help="Inspect or set the provider used for one generation domain.",
    no_args_is_help=True,
)
generation_app.add_typer(provider_app, name="provider")

PATH_HELP = "A foundation root, a parent of knowledge/, or a knowledge root directly."


def _repo_root(path: Path) -> Path:
    """`load_generation_config()`/`set_preferred_provider()` both key
    off the repository root (the parent of `knowledge/`, where
    `numeria.yaml` itself lives) -- derived from `resolve_knowledge_root()`'s
    own resolved knowledge root, the same `knowledge_root.parent`
    convention `production/assets.py`'s `_repo_relative_path()`
    already established."""

    return resolve_knowledge_root(path).parent


def _capabilities_dict(capabilities) -> dict:
    return {
        "artwork": capabilities.artwork,
        "voice": capabilities.voice,
        "animation": capabilities.animation,
        "video": capabilities.video,
        "music": capabilities.music,
        "book_rendering": capabilities.book_rendering,
        "supports_seed": capabilities.supports_seed,
        "supports_negative_prompt": capabilities.supports_negative_prompt,
        "supports_transparency": capabilities.supports_transparency,
        "max_resolution": list(capabilities.max_resolution) if capabilities.max_resolution else None,
        "max_duration_seconds": capabilities.max_duration_seconds,
    }


def _domains_supported(capabilities) -> str:
    from numeria_forge.generation.provider import KNOWN_DOMAINS

    supported = [domain for domain in KNOWN_DOMAINS if capabilities.supports_domain(domain)]
    return ", ".join(supported) if supported else "(none)"


@generation_app.command("providers")
def providers_command(
    path: Path = typer.Option(Path("."), "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """List every provider registered in the default
    `GenerationProviderRegistry` -- id, version, and which domains it
    supports."""

    from numeria_forge.generation.defaults import default_registry

    providers = default_registry().list_providers()

    if as_json:
        console.print_json(
            data=[
                {
                    "provider_id": provider.provider_id,
                    "provider_version": provider.provider_version,
                    "capabilities": _capabilities_dict(provider.capabilities),
                }
                for provider in providers
            ]
        )
        return

    table = Table(title="Registered Generation Providers")
    table.add_column("Provider ID")
    table.add_column("Version")
    table.add_column("Domains")

    for provider in providers:
        table.add_row(
            provider.provider_id,
            provider.provider_version,
            _domains_supported(provider.capabilities),
        )

    console.print(table)


@provider_app.command("show")
def provider_show_command(
    domain: str = typer.Argument(..., help="A generation domain, e.g. artwork, voice."),
    path: Path = typer.Option(Path("."), "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Show the provider that `default_registry().get_default(domain)`
    would actually resolve to right now -- `numeria.yaml`'s configured
    preference if one exists and is valid, otherwise the
    first-registered provider supporting `domain`."""

    from numeria_forge.generation.config import load_generation_config
    from numeria_forge.generation.defaults import default_registry
    from numeria_forge.generation.errors import ProviderNotFoundError

    repo_root = _repo_root(path)
    config = load_generation_config(repo_root)

    try:
        provider = default_registry().get_default(domain, config=config)
    except ProviderNotFoundError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1)

    if as_json:
        console.print_json(
            data={
                "domain": domain,
                "provider_id": provider.provider_id,
                "provider_version": provider.provider_version,
                "configured": config.preferred_provider(domain) is not None,
            }
        )
        return

    configured_note = (
        f"(configured in numeria.yaml)"
        if config.preferred_provider(domain) is not None
        else "(default: first registered)"
    )
    console.print(
        f"[bold]{domain}[/bold] -> [bold green]{provider.provider_id}[/bold green] "
        f"v{provider.provider_version} {configured_note}"
    )


@provider_app.command("set")
def provider_set_command(
    domain: str = typer.Argument(..., help="A generation domain, e.g. artwork, voice."),
    provider_id: str = typer.Argument(..., help="A registered provider id, e.g. placeholder-artwork."),
    path: Path = typer.Option(Path("."), "--path", help=PATH_HELP),
) -> None:
    """Set `numeria.yaml`'s preferred provider for `domain` to
    `provider_id`. Refuses if `provider_id` isn't registered or
    doesn't support `domain` -- a config change that would immediately
    break `get_default()` for this domain is refused up front rather
    than written and discovered broken later."""

    from numeria_forge.generation.config import set_preferred_provider
    from numeria_forge.generation.defaults import default_registry
    from numeria_forge.generation.errors import ProviderNotFoundError

    repo_root = _repo_root(path)

    try:
        provider = default_registry().get(provider_id)
    except ProviderNotFoundError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1)

    if not provider.capabilities.supports_domain(domain):
        console.print(
            f"[bold red]Error:[/bold red] provider '{provider_id}' does not "
            f"support domain '{domain}' (supports: {_domains_supported(provider.capabilities)})"
        )
        raise typer.Exit(code=1)

    set_preferred_provider(repo_root, domain=domain, provider_id=provider_id)
    console.print(
        f"[bold green]Set[/bold green] numeria.yaml: generation.{domain}.provider = '{provider_id}'"
    )


@provider_app.command("capabilities")
def provider_capabilities_command(
    provider_id: str = typer.Argument(None, help="A registered provider id -- omit to show every provider."),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Show one provider's (or every registered provider's)
    `ProviderCapabilities` -- what `forge generation provider set`
    should be checked against before configuring it for a domain."""

    from numeria_forge.generation.defaults import default_registry
    from numeria_forge.generation.errors import ProviderNotFoundError

    registry = default_registry()

    if provider_id is not None:
        try:
            provider = registry.get(provider_id)
        except ProviderNotFoundError as error:
            console.print(f"[bold red]Error:[/bold red] {error}")
            raise typer.Exit(code=1)
        providers = (provider,)
    else:
        providers = registry.list_providers()

    if as_json:
        console.print_json(
            data={
                provider.provider_id: _capabilities_dict(provider.capabilities)
                for provider in providers
            }
        )
        return

    for provider in providers:
        console.print(f"[bold]{provider.provider_id}[/bold] v{provider.provider_version}")
        for key, value in _capabilities_dict(provider.capabilities).items():
            console.print(f"  {key}: {value}")
        console.print()
