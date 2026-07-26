"""Artwork Generation Pipeline (v0.67.0).

The production step v0.52.0 ("Artwork Pipeline Foundation") deliberately
left out: turning an Artwork slot into a real, reviewed, approved,
published image, the same gap v0.64.0 closed for Voice. See
`docs/architecture/ARTWORK_GENERATION_PIPELINE.md` for the full design.

Nothing in this package runs automatically as part of `forge compile`
or any other stage -- every ArtworkTake is the result of an explicit
`forge artwork generate` invocation (see `numeria_forge.artwork.pipeline`
and the `artwork` CLI sub-app in `numeria_forge.cli`).
"""

from __future__ import annotations
