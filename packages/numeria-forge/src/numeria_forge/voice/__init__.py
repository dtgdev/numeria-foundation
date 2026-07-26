"""Voice Generation Pipeline (v0.64.0).

The production step v0.61.0 ("Character Voice Canon") deliberately
left out: turning a VoiceLine's authored `script` into real, reviewed,
approved, published audio. See
`docs/architecture/VOICE_GENERATION_PIPELINE.md` for the full design.

Nothing in this package runs automatically as part of `forge compile`
or any other stage -- every VoiceTake is the result of an explicit
`forge voice generate` invocation (see `numeria_forge.voice.pipeline`
and the `voice` CLI sub-app in `numeria_forge.cli`).
"""

from __future__ import annotations
