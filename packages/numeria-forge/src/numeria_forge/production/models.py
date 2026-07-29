"""View models for Production Foundation (v0.85.0).

`ResolvedProduction` is the one output `resolver.resolve_production()`
produces -- mirrors `animation.models.ResolvedAnimationManifest`'s own
"one resolved view model, not several parallel structures" shape,
applied one layer up: where an `AnimationDirection` resolves against a
single Reel manifest, a `Production` resolves against four *already
governed* pipelines at once (Book Composition, the narration voice
pipeline, and Animation Studio itself) and rolls their independent
readiness signals into one board. Nothing downstream of this module
generates anything -- see resolver.py's own module docstring for why.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from numeria_forge.diagnostics import Diagnostic, Severity

#: Fixed, deterministic dependency order -- the Timeline. Not a graph
#: solver: v1 of Production Foundation only ever had four stages,
#: always in that order (Story feeds Artwork/Voice, all three feed
#: Animation), per the roadmap's own "no AI planning required" scope
#: decision. v1.6.0 -- "Scene Planning Foundation" -- extends this
#: tuple with a `"scenes"` stage ahead of `"story"`: a ScenePlan
#: orchestrates a Book's Scenes *before* Book Composition resolves
#: Story/Artwork, the same "pivot from asset production to story
#: production" ordering `ScenePlanningStudio` itself sits ahead of
#: Worlds for in the Studio nav. A future release that adds more
#: stages (Music, Captions, Publishing -- explicitly deferred, see
#: PRODUCTION_FOUNDATION.md) would extend this tuple further, not
#: replace it with a real dependency-graph traversal.
STAGE_ORDER: tuple[str, ...] = ("scenes", "story", "artwork", "voice", "animation")


class ProductionResolutionError(Exception):
    """Raised for a precondition failure that prevents even attempting
    resolution: an unknown Production id, or a `book` pointer that
    doesn't resolve to a real Book. Mirrors `animation.models.
    AnimationResolutionError`'s single-flat-exception-type
    convention."""


class StageState(str, Enum):
    """Deliberately three states, not a richer per-pipeline vocabulary
    (draft/approved/published/rejected, ...) -- those already exist
    on the underlying entities themselves (an ArtworkTake's own
    `approval_status`, a VoiceTake's own `published`) and are
    preserved verbatim on each stage's `diagnostics`. This enum is
    only the roll-up a Dashboard renders as one glyph per stage."""

    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    READY = "ready"


@dataclass(frozen=True, slots=True)
class ProductionStage:
    """One row of the Timeline/Dashboard: `name` is one of
    `STAGE_ORDER`, `state` is the roll-up, `diagnostics` are the
    underlying pipeline's own findings verbatim (already-established
    codes like `books.artwork-not-published` or `animation.missing-
    music` -- this module invents no new diagnostic vocabulary for
    anything an existing pipeline already reports on)."""

    name: str
    state: StageState
    diagnostics: tuple[Diagnostic, ...]


@dataclass(frozen=True, slots=True)
class ResolvedProduction:
    production_id: str
    book_id: str
    name: str
    #: Always exactly `len(STAGE_ORDER)` entries, in `STAGE_ORDER`
    #: order -- the Timeline is simply this tuple rendered top to
    #: bottom (or left to right) with an arrow between consecutive
    #: entries.
    stages: tuple[ProductionStage, ...]
    #: Graph-level issues (a broken `book` pointer, a missing formal
    #: `HAS_PRODUCTION` edge) that aren't about any one stage's own
    #: content -- kept separate from `stages` so a Dashboard can
    #: surface "this Production's own wiring is broken" distinctly
    #: from "Scene 4's artwork isn't published yet."
    graph_diagnostics: tuple[Diagnostic, ...]

    def stage(self, name: str) -> ProductionStage | None:
        return next((s for s in self.stages if s.name == name), None)

    @property
    def overall_ready(self) -> bool:
        """True iff every stage is READY and nothing in
        `graph_diagnostics` is ERROR-severity. Mirrors
        `ResolvedAnimationManifest.ready`'s own "only ERROR blocks"
        rule, generalized across four stages instead of one
        readiness tuple."""
        if any(d.severity == Severity.ERROR for d in self.graph_diagnostics):
            return False
        return all(stage.state == StageState.READY for stage in self.stages)

    @property
    def overall_percent(self) -> int:
        """`ready_stage_count / len(stages) * 100`, rounded --
        exactly the "Overall: 78%" figure the spec's own Dashboard
        mockup shows. Deliberately coarse (whole stages, not
        weighted by page/frame count) -- a per-asset-weighted
        percentage is a legitimate future refinement, not something
        v1's "just visibility, deterministic" scope needs."""
        if not self.stages:
            return 0
        ready_count = sum(1 for stage in self.stages if stage.state == StageState.READY)
        return round(100 * ready_count / len(self.stages))
