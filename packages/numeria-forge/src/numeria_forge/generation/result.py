"""`GenerationResult` -- the one provider-neutral response shape every
`GenerationProvider.generate()` returns, whatever medium it produced
(`GenerationOutput.kind` names it: `"png"`, `"wav"`, `"mp4"`, `"json"`,
`"pdf"`, or a future kind -- never assumed to be images, per spec)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class GenerationOutput:
    """One produced artifact, in memory -- what a domain's own
    pipeline (`artwork.pipeline.generate_take()`, `voice.pipeline.
    generate_take()`, ...) writes to disk and validates. `kind` is a
    short lowercase format tag (`"png"`/`"wav"`/`"mp4"`/...), not a
    full MIME type -- `media_type` carries that (`"image/png"`)."""

    kind: str
    data: bytes
    media_type: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class GenerationResult:
    """`success=False` is the expected shape for an ordinary
    generation failure (a rejected prompt, a timeout, an
    authentication error) -- `diagnostics` carries human-readable
    detail, mirroring `ValidationResult`'s own `reasons` tuple. A
    caller (a domain's `pipeline.generate_take()`, once this framework
    is actually wired into one) is expected to turn `success=False`
    into its own domain-specific error (e.g. `ArtworkPipelineError`)
    rather than silently writing a failed take."""

    success: bool
    outputs: tuple[GenerationOutput, ...] = field(default_factory=tuple)
    diagnostics: tuple[str, ...] = field(default_factory=tuple)
    metadata: dict[str, Any] = field(default_factory=dict)
