"""Animation Studio Foundation (v0.84.0) -- a governed *direction*
layered on top of an already-compiled Reel:

    Reel -> forge reel compile -> manifest.json + assets/
         -> AnimationDirection (Canon: camera_plan, transition_plan,
            caption, music, title_cards, export_defaults)
         -> resolve_animation()
         -> ResolvedAnimationManifest
         -> reel.export.export_reel_mp4()

"Animation Studio never edits the Canon directly. It configures how an
already-governed Reel is directed, then hands that direction to the
existing export pipeline." No story text, no narration, no artwork --
everything here references existing Canon (a Reel's frames) rather than
duplicating it. See `docs/architecture/ANIMATION_STUDIO.md` for the
full writeup.
"""

from __future__ import annotations

from numeria_forge.animation.models import (
    AnimationResolutionError,
    ResolvedAnimationManifest,
)
from numeria_forge.animation.resolver import resolve_animation

__all__ = [
    "AnimationResolutionError",
    "ResolvedAnimationManifest",
    "resolve_animation",
]
