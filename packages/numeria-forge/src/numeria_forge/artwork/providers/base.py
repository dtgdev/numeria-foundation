"""Provider abstraction for ArtworkTake image generation (v0.67.0 --
"Artwork Generation Pipeline").

`ArtworkProvider` is the seam a real image-generation adapter (a cloud
diffusion API, an internal renderer, ...) plugs into later, the exact
same role `VoiceProvider` (`numeria_forge.voice.providers.base`) plays
for audio. This release ships exactly one concrete adapter
(`DeterministicRenderProvider`, see `deterministic_render.py`),
deliberately not a cloud API -- this sandbox has no outbound network
access and no image-generation API key is configured anywhere in this
repo, the same reasoning `LocalToneSynthesizerProvider` documents for
audio. The interface itself is provider-agnostic: nothing in
`numeria_forge.artwork.pipeline`, the `forge artwork` CLI, or the
compiler's ArtworkTake handling assumes which provider produced a
given take -- only `generation.provider_id`/`generation.provider_version`
on the resulting record say so.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from numeria_forge.artwork.prompt import ArtworkPrompt


@dataclass(frozen=True)
class GeneratedImage:
    """The raw result of one `ArtworkProvider.generate()` call --
    everything `pipeline.generate_take()` needs to write the take's
    image file and validate/describe it, before any Canon entity
    exists yet.

    `metadata` (v0.97.0 -- "OpenAI Artwork Provider") is empty for
    every provider before this release and stays empty for
    `DeterministicRenderProvider` -- it exists so a real, nondeterministic
    remote provider can hand back the audit provenance a byte-identical
    local renderer never needed (model id, external request id, output/
    prompt checksums, request parameters, ...). `pipeline.generate_take()`
    folds this into the take's `generation.provider_metadata` block only
    when non-empty, so every take generated before this release --
    and every placeholder-provider take generated after it -- is
    byte-for-byte unaffected."""

    image_bytes: bytes
    format: str
    width: int
    height: int
    metadata: dict[str, Any] = field(default_factory=dict)


class ArtworkProvider(ABC):
    """One image-generation backend.

    `provider_id`/`provider_version` are recorded verbatim into every
    ArtworkTake's `generation:` block -- required generation metadata,
    not optional bookkeeping, so a compiled record always shows
    exactly which provider (and which version of it) produced a given
    take, the same convention `VoiceProvider` established.
    """

    @property
    @abstractmethod
    def provider_id(self) -> str:
        """A short, stable identifier (e.g.
        `"deterministic-render"`) -- used both in
        `generation.provider_id` and as the `--provider` CLI flag's
        value."""

    @property
    @abstractmethod
    def provider_version(self) -> str:
        """The provider adapter's own version string, independent of
        this package's version -- a provider can change its rendering
        behavior (and therefore its version) without a new Forge
        release."""

    @abstractmethod
    def generate(
        self, prompt: ArtworkPrompt, generation_params: dict
    ) -> GeneratedImage:
        """Produce a real image for `prompt`. `generation_params` is
        whatever this provider chooses to accept (seed, style
        strength, a cloud provider's own model-id, ...) --
        `pipeline.generate_take()` never inspects its contents, only
        records it verbatim into `generation.generation_params` for
        later audit."""
