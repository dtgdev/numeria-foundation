"""Loads the `generation:` block from `numeria.yaml` (the root
Foundation manifest `infrastructure.foundation_loader.FoundationLoader`
already reads `knowledge_root`/`package_workspaces` from) -- config
decides which registered provider is the *default* for each domain,
per spec's own example:

```yaml
generation:
  artwork:
    provider: placeholder-artwork
  voice:
    provider: placeholder-voice
```

Deliberately reuses `numeria.yaml` rather than inventing a second
root config file: it's already this Foundation's one canonical
"settings that aren't Canon knowledge" location (schema_version,
knowledge_root, package_workspaces), and a provider preference is
exactly that kind of setting -- an execution/operational choice, not
something the Canon itself should ever encode (see this package's own
`__init__.py` docstring). Provider ids in the sample config above are
`"placeholder-artwork"`/`"placeholder-voice"`, not the spec's own
illustrative bare `"placeholder"` -- `GenerationProviderRegistry`
keys providers by a single globally-unique `provider_id` (a provider
can advertise more than one domain), so per-domain config values must
resolve to one specific registered provider, not a name shared across
two different provider instances.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

MANIFEST_FILENAME = "numeria.yaml"
CONFIG_KEY = "generation"


@dataclass(frozen=True)
class GenerationConfig:
    """`preferred_provider_by_domain` maps a domain name (`"artwork"`,
    `"voice"`, ...) to the `provider_id` `numeria.yaml` names for it.
    A domain absent from this mapping has no configured preference --
    `GenerationProviderRegistry.get_default()` falls back to
    "whichever registered provider supports this domain, registered
    first" in that case."""

    preferred_provider_by_domain: dict[str, str] = field(default_factory=dict)

    def preferred_provider(self, domain: str) -> str | None:
        return self.preferred_provider_by_domain.get(domain)


def load_generation_config(repo_root: Path) -> GenerationConfig:
    """Read `<repo_root>/numeria.yaml`'s `generation:` block. Returns
    an empty `GenerationConfig` -- never raises -- if `numeria.yaml`
    doesn't exist or has no `generation:` block at all, so a
    Foundation that hasn't opted into explicit provider configuration
    yet still works, falling back to registration order."""

    manifest_path = repo_root / MANIFEST_FILENAME
    if not manifest_path.is_file():
        return GenerationConfig()

    data = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}
    generation_block = data.get(CONFIG_KEY) or {}

    preferred: dict[str, str] = {}
    for domain, domain_block in generation_block.items():
        if isinstance(domain_block, dict) and domain_block.get("provider"):
            preferred[domain] = str(domain_block["provider"])

    return GenerationConfig(preferred_provider_by_domain=preferred)


def set_preferred_provider(repo_root: Path, *, domain: str, provider_id: str) -> None:
    """`forge generation provider set <domain> <provider_id>`'s own
    write path -- patches only the `generation:` block of
    `<repo_root>/numeria.yaml` via targeted text editing, not a full
    `yaml.safe_load()`/`yaml.safe_dump()` round-trip. `numeria.yaml` is
    a hand-maintained root manifest with real inline comments
    (`# Root of the canonical knowledge base...`); re-serializing the
    whole file through PyYAML would silently discard every one of
    them. This function only ever touches the `generation:` top-level
    key and its own nested `<domain>:` block -- every other line in
    the file, comments included, passes through completely
    unmodified."""

    import re

    manifest_path = repo_root / MANIFEST_FILENAME
    text = manifest_path.read_text(encoding="utf-8") if manifest_path.is_file() else ""

    block_pattern = re.compile(r"^generation:\n((?:[ \t]+.*\n?)*)", re.MULTILINE)
    block_match = block_pattern.search(text)

    new_domain_block = f"  {domain}:\n    provider: {provider_id}\n"

    if block_match is None:
        if text and not text.endswith("\n"):
            text += "\n"
        text += f"\ngeneration:\n{new_domain_block}"
        manifest_path.write_text(text, encoding="utf-8")
        return

    block_body = block_match.group(1)
    domain_pattern = re.compile(
        rf"^  {re.escape(domain)}:\n((?:[ \t]{{4,}}.*\n?)*)", re.MULTILINE
    )
    domain_match = domain_pattern.search(block_body)

    if domain_match is not None:
        new_block_body = (
            block_body[: domain_match.start()]
            + new_domain_block
            + block_body[domain_match.end() :]
        )
    else:
        new_block_body = block_body + new_domain_block

    new_text = (
        text[: block_match.start()]
        + f"generation:\n{new_block_body}"
        + text[block_match.end() :]
    )
    manifest_path.write_text(new_text, encoding="utf-8")
