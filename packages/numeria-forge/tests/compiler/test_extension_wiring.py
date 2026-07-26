"""Integration tests for the v0.28.0 ("Extension System") wiring:
`FoundationCompiler.compile()` actually discovering/registering
extensions and running their hooks at the six new foundation-wide
`HookPoint`s.

Uses `FoundationCompiler(extensions=[...], discover_extensions=False)`
throughout -- explicit injection, not real `pip install`-based entry
point discovery (that path is proven separately; see
`docs/architecture/EXTENSION_SYSTEM.md`'s "Proven end to end" section
for how `packages/forge-summary-extension` was used to verify it for
real). `discover_extensions=False` also keeps these tests hermetic
against whatever happens to be installed in the environment running
them.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from numeria_forge.compiler import FoundationCompiler
from numeria_forge.extensions import Extension, ExtensionContext, HookPoint


def _write_entity(path: Path, **fields: object) -> None:
    path.mkdir(parents=True, exist_ok=True)
    (path / "entity.yaml").write_text(
        yaml.safe_dump(fields, sort_keys=False), encoding="utf-8"
    )


def _write_numeria_yaml(root: Path) -> None:
    (root / "numeria.yaml").write_text(
        """
schema_version: "1.0"

foundation:
  id: test-foundation
  name: Test Foundation
  version: "0.1.0"

knowledge_root: knowledge

package_workspaces: []
""".strip(),
        encoding="utf-8",
    )


def _seed_one_concept(root: Path) -> None:
    _write_numeria_yaml(root)
    _write_entity(
        root / "knowledge" / "concepts" / "NUM-CON-000001-a",
        id="NUM-CON-000001", type="Concept", status="CANON", version="1.0.0",
        name="A",
    )
    ontology_dir = root / "knowledge" / "ontology"
    ontology_dir.mkdir(parents=True, exist_ok=True)
    (ontology_dir / "relationship-types.yaml").write_text(
        "version: '1.0.0'\nstatus: CANON\nrelationship_types: {}\n",
        encoding="utf-8",
    )


class _RecordingExtension(Extension):
    """Registers a hook at every new foundation-wide HookPoint and
    records which ones fired, in order."""

    def __init__(self) -> None:
        self.events: list[str] = []

    @property
    def name(self) -> str:
        return "recorder"

    def register(self, context: ExtensionContext) -> None:
        for hook_point in (
            HookPoint.AFTER_LOAD_CANON,
            HookPoint.AFTER_VALIDATE_CANON,
            HookPoint.AFTER_BUILD_KNOWLEDGE_MODEL,
            HookPoint.BEFORE_GENERATE,
            HookPoint.AFTER_GENERATE,
            HookPoint.AFTER_COMPILE,
        ):
            context.register_compiler_hook(
                hook_point,
                hook_point.value,
                self._make_hook(hook_point),
            )

    def _make_hook(self, hook_point: HookPoint):
        def hook(compiler_context: Any) -> None:
            self.events.append(hook_point.value)

        return hook


class _BrokenExtension(Extension):
    """A hook that always raises -- proves one broken extension can't
    fail an otherwise-successful compile."""

    @property
    def name(self) -> str:
        return "broken"

    def register(self, context: ExtensionContext) -> None:
        context.register_compiler_hook(
            HookPoint.AFTER_LOAD_CANON,
            "explode",
            lambda compiler_context: (_ for _ in ()).throw(RuntimeError("boom")),
        )


class _BrokenRegisterExtension(Extension):
    """Raises during register() itself, before any hook exists."""

    @property
    def name(self) -> str:
        return "broken-register"

    def register(self, context: ExtensionContext) -> None:
        raise RuntimeError("registration exploded")


def test_all_six_new_hook_points_fire_in_pipeline_order(tmp_path: Path) -> None:
    _seed_one_concept(tmp_path)
    recorder = _RecordingExtension()

    result = FoundationCompiler(
        extensions=[recorder], discover_extensions=False
    ).compile(tmp_path)

    assert result.success is True
    assert recorder.events == [
        "after_load_canon",
        "after_validate_canon",
        "after_build_knowledge_model",
        "before_generate",
        "after_generate",
        "after_compile",
    ]


def test_loaded_extensions_reflects_registered_extension_names(
    tmp_path: Path,
) -> None:
    _seed_one_concept(tmp_path)

    result = FoundationCompiler(
        extensions=[_RecordingExtension()], discover_extensions=False
    ).compile(tmp_path)

    assert result.context.loaded_extensions == ("recorder",)


def test_no_extensions_means_loaded_extensions_is_empty(tmp_path: Path) -> None:
    _seed_one_concept(tmp_path)

    result = FoundationCompiler(discover_extensions=False).compile(tmp_path)

    assert result.context.loaded_extensions == ()


def test_after_build_knowledge_model_hook_can_see_the_knowledge_model(
    tmp_path: Path,
) -> None:
    _seed_one_concept(tmp_path)
    seen: dict[str, Any] = {}

    class GraphInspectingExtension(Extension):
        @property
        def name(self) -> str:
            return "graph-inspector"

        def register(self, context: ExtensionContext) -> None:
            context.register_compiler_hook(
                HookPoint.AFTER_BUILD_KNOWLEDGE_MODEL,
                "inspect",
                lambda ctx: seen.update(
                    entity_count=len(ctx.knowledge_model.query.non_relationships())
                ),
            )

    FoundationCompiler(
        extensions=[GraphInspectingExtension()], discover_extensions=False
    ).compile(tmp_path)

    assert seen == {"entity_count": 1}


def test_after_generate_hook_can_see_generated_assets(tmp_path: Path) -> None:
    _seed_one_concept(tmp_path)
    seen: dict[str, Any] = {}

    class AssetInspectingExtension(Extension):
        @property
        def name(self) -> str:
            return "asset-inspector"

        def register(self, context: ExtensionContext) -> None:
            context.register_compiler_hook(
                HookPoint.AFTER_GENERATE,
                "inspect",
                lambda ctx: seen.update(count=len(ctx.generated_assets)),
            )

    FoundationCompiler(
        extensions=[AssetInspectingExtension()], discover_extensions=False
    ).compile(tmp_path)

    # One Concept -> one "readme" artifact from GenerateMissingAssetsStage.
    assert seen == {"count": 1}


def test_a_broken_hook_becomes_a_warning_not_a_crash(tmp_path: Path) -> None:
    _seed_one_concept(tmp_path)

    result = FoundationCompiler(
        extensions=[_BrokenExtension()], discover_extensions=False
    ).compile(tmp_path)

    assert result.success is True
    hook_errors = [
        d for d in result.report.diagnostics if d.code == "extensions.hook-error"
    ]
    assert len(hook_errors) == 1
    assert "boom" in hook_errors[0].message
    assert hook_errors[0].severity.value == "warning"


def test_a_broken_hook_does_not_prevent_other_extensions_hooks_from_running(
    tmp_path: Path,
) -> None:
    _seed_one_concept(tmp_path)
    recorder = _RecordingExtension()

    result = FoundationCompiler(
        extensions=[_BrokenExtension(), recorder], discover_extensions=False
    ).compile(tmp_path)

    assert result.success is True
    # The broken extension's AFTER_LOAD_CANON hook failed, but the
    # recorder's own AFTER_LOAD_CANON hook (and everything after it)
    # still ran.
    assert "after_load_canon" in recorder.events
    assert len(recorder.events) == 6


def test_a_broken_registration_becomes_a_warning_not_a_crash(tmp_path: Path) -> None:
    _seed_one_concept(tmp_path)
    recorder = _RecordingExtension()

    result = FoundationCompiler(
        extensions=[_BrokenRegisterExtension(), recorder],
        discover_extensions=False,
    ).compile(tmp_path)

    assert result.success is True
    registration_errors = [
        d
        for d in result.report.diagnostics
        if d.code == "extensions.registration-error"
    ]
    assert len(registration_errors) == 1
    assert "registration exploded" in registration_errors[0].message
    # The broken extension registered before the recorder in this
    # list, so its failure stopped registration -- the recorder never
    # got a chance to register, matching "further registration stops"
    # (documented, not silently different) rather than "everyone still
    # gets registered no matter what."
    assert result.context.loaded_extensions == ()
    assert recorder.events == []


def test_default_compiler_with_discovery_disabled_behaves_exactly_as_before(
    tmp_path: Path,
) -> None:
    # No extensions=, discover_extensions=False -- the same shape a
    # pre-v0.28.0 FoundationCompiler() call had, proving nothing about
    # default output changed for a Foundation that opts out entirely.
    _seed_one_concept(tmp_path)

    result = FoundationCompiler(discover_extensions=False).compile(tmp_path)

    assert result.success is True
    assert result.context.loaded_extensions == ()
    assert not any(
        d.code.startswith("extensions.") for d in result.report.diagnostics
    )
