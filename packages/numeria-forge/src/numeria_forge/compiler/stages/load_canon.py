"""Compiler stage: the Canon Loader."""

from __future__ import annotations

from pathlib import Path

from numeria_forge.compiler.context import CompilerContext
from numeria_forge.compiler.stage import CompilerStage
from numeria_forge.domain.canon.load_cache import LOAD_CACHE_FILENAME
from numeria_forge.domain.canon.loader import CanonLoader


class LoadCanonStage(CompilerStage):
    """Load the full knowledge base into ``context.loaded_canon``."""

    def __init__(
        self,
        knowledge_root: Path | None = None,
        loader: CanonLoader | None = None,
        *,
        parallel: bool = False,
        cache: bool = False,
    ) -> None:
        self._knowledge_root = knowledge_root
        self._loader = loader or CanonLoader()
        # v0.37.0 -- "Parallel Compilation": threaded through from
        # FoundationCompiler.compile(parallel=...), same opt-in,
        # default-False shape as `incremental` (v0.27.0). Only changes
        # how CanonLoader.load() schedules its read+parse work -- see
        # that method's own docstring for the determinism argument.
        self._parallel = parallel
        # v0.38.0 -- "Persistent Canon Caching": threaded through from
        # FoundationCompiler.compile(cache=...), same opt-in shape.
        # When True, the cache file lives at
        # `context.build_directory / LOAD_CACHE_FILENAME` -- computed
        # in `execute()`, since `context.build_directory` isn't known
        # until then.
        self._cache = cache

    @property
    def name(self) -> str:
        return "load-canon"

    def execute(self, context: CompilerContext) -> CompilerContext:
        knowledge_root = self._knowledge_root or (
            context.source_directory / "knowledge"
        )

        cache_path = (
            context.build_directory / LOAD_CACHE_FILENAME
            if self._cache and context.build_directory is not None
            else None
        )

        context.loaded_canon = self._loader.load(
            knowledge_root, parallel=self._parallel, cache_path=cache_path
        )

        # v0.42.0 -- "Stage Metrics": copy, not reassign -- a stage
        # sets values *on* `context.last_stage_metrics`
        # (`execute_timed()` already reset it to `{}` for this stage's
        # run), rather than replacing the dict object outright.
        context.last_stage_metrics.update(self._loader.last_load_metrics)

        return context
