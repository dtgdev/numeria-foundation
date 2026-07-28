"""`GenerationRequest` -- the one provider-neutral request shape every
domain builds and every `GenerationProvider.generate()` accepts. No
provider-specific fields, per spec: a real OpenAI/Flux/ElevenLabs
adapter reads whatever it needs out of `metadata` (a model id, a
style-strength value, ...) rather than this dataclass growing a field
per vendor."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class GenerationRequest:
    #: One of `numeria_forge.generation.provider.KNOWN_DOMAINS` --
    #: not enforced here (a future domain shouldn't require touching
    #: this dataclass), but every provider's own `generate()` should
    #: reject a `domain` its `capabilities` don't advertise via
    #: `numeria_forge.generation.errors.UnsupportedCapabilityError`.
    domain: str
    #: Already-governed prompt text -- built upstream by e.g.
    #: `artwork.prompt.build_portrait_prompt()`, never free-typed by
    #: this framework itself (that discipline lives entirely in each
    #: domain's own prompt-construction module, unchanged by this
    #: release).
    prompt: str
    negative_prompt: str | None = None
    seed: int | None = None
    width: int | None = None
    height: int | None = None
    duration_seconds: float | None = None
    #: Anything a specific provider needs that isn't one of the
    #: fields above -- e.g. `{"character_id": ..., "category": ...}`
    #: for `PlaceholderArtworkProvider`'s own `ArtworkPrompt`
    #: reconstruction, or a cloud provider's own model-id/style
    #: params. A provider that doesn't recognize a key ignores it,
    #: the same "never inspects, only records" contract
    #: `ArtworkProvider.generate()`'s own `generation_params` already
    #: has.
    metadata: dict[str, Any] = field(default_factory=dict)
