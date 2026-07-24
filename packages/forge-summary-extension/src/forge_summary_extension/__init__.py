"""A real, working Numeria Forge extension (v0.28.0 -- "Extension
System"): summarizes one compile into `build/reports/extension-summary.json`.

Exists to prove the v0.28.0 extension system end to end -- discovery
via a real `pip install`-registered entry point, hook registration,
hook execution during a real `FoundationCompiler.compile()` call, and
new output that `numeria_forge` itself never wrote -- not just to
assert it in a unit test with a hand-constructed `Extension` instance.
See `docs/architecture/EXTENSION_SYSTEM.md`.
"""

from __future__ import annotations

import json
from typing import Any

from numeria_forge.extensions import Extension, ExtensionContext, HookPoint

__version__ = "0.1.0"


class SummaryExtension(Extension):
    """Writes a small JSON summary of one compile."""

    def __init__(self) -> None:
        self._entity_count: int | None = None
        self._relationship_count: int | None = None
        self._generated_asset_count: int | None = None

    @property
    def name(self) -> str:
        return "summary"

    def register(self, context: ExtensionContext) -> None:
        context.register_compiler_hook(
            HookPoint.AFTER_BUILD_KNOWLEDGE_MODEL,
            "capture-graph-shape",
            self._capture_graph_shape,
        )
        context.register_compiler_hook(
            HookPoint.AFTER_GENERATE,
            "capture-generated-assets",
            self._capture_generated_assets,
        )
        context.register_compiler_hook(
            HookPoint.AFTER_COMPILE,
            "write-summary",
            self._write_summary,
        )

    def _capture_graph_shape(self, compiler_context: Any) -> None:
        knowledge_model = compiler_context.knowledge_model

        if knowledge_model is None:
            return

        self._entity_count = len(knowledge_model.query.non_relationships())
        self._relationship_count = len(knowledge_model.canon.relationships())

    def _capture_generated_assets(self, compiler_context: Any) -> None:
        self._generated_asset_count = len(compiler_context.generated_assets)

    def _write_summary(self, compiler_context: Any) -> None:
        build_directory = compiler_context.build_directory

        if build_directory is None:
            return

        reports_directory = build_directory / "reports"
        reports_directory.mkdir(parents=True, exist_ok=True)

        summary = {
            "extension": self.name,
            "extension_version": __version__,
            "entity_count": self._entity_count,
            "relationship_count": self._relationship_count,
            "generated_asset_count": self._generated_asset_count,
            "diagnostic_count": len(compiler_context.diagnostics),
            "success": compiler_context.success,
        }

        (reports_directory / "extension-summary.json").write_text(
            json.dumps(summary, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
