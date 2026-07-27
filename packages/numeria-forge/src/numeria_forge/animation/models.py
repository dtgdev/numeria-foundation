"""View models for Animation Studio Foundation (v0.84.0).

`ResolvedAnimationManifest` is the one output `resolver.resolve_animation()`
produces and the one input `numeria_forge.reel.export.export_reel_mp4()`
(or a future live-preview renderer) ever needs -- mirrors `reel.models.
ReelTimeline`'s own "one resolved view model, not several parallel
structures" shape, and enforces the same rule `reel.export`'s own module
docstring states for itself one layer down: nothing downstream of this
module ever re-resolves the Book graph or reads an AnimationDirection
entity directly.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.reel.export import ExportConfig


class AnimationResolutionError(Exception):
    """Raised for a precondition failure that prevents even attempting
    resolution: an unknown AnimationDirection id, a direction whose
    `reel` pointer does not resolve, or a Reel that has never been
    compiled (no `manifest.json` on disk yet). Mirrors `reel.models.
    ReelCompositionError`'s single-flat-exception-type convention."""


@dataclass(frozen=True, slots=True)
class ResolvedAnimationManifest:
    """A Reel's already-compiled `manifest.json` (as a plain dict) plus
    an `AnimationDirection`, translated into the one `ExportConfig`
    `export_reel_mp4()` needs -- plus `readiness`, the diagnostics the
    Studio's Inspector surfaces as "Story: ready / Artwork: ready /
    Voice: ready / Music: none configured / Credits: none configured",
    exactly like compile diagnostics (the spec's own phrase)."""

    reel_id: str
    animation_direction_id: str
    manifest: dict
    assets_root: Path
    export_config: ExportConfig
    readiness: tuple[Diagnostic, ...]

    @property
    def ready(self) -> bool:
        """True iff nothing in `readiness` is ERROR-severity. WARNING
        entries (missing music, missing credits, ...) never block
        export -- they are informational nudges, not gates, per the
        spec's own diagnostics example (warnings shown, export still
        implied to proceed)."""
        return not any(d.severity == Severity.ERROR for d in self.readiness)
