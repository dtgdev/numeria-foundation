"""Unit tests for the v0.28.0 ("Extension System") additions to
`numeria_forge.extensions`: the six new foundation-wide `HookPoint`s
and `CompilerHookRegistry.run_collecting_errors`.

See `tests/compiler/test_extension_wiring.py` for the real
`FoundationCompiler` integration -- these tests exercise the registry
in isolation, the same way `test_compiler_hooks.py` already does for
the pre-existing legacy hook points.
"""

from __future__ import annotations

from numeria_forge.extensions import CompilerHookRegistry, HookPoint
from numeria_forge.extensions.hook_registry import HookError


def test_all_six_foundation_wide_hook_points_exist() -> None:
    expected = {
        "AFTER_LOAD_CANON",
        "AFTER_VALIDATE_CANON",
        "AFTER_BUILD_KNOWLEDGE_MODEL",
        "BEFORE_GENERATE",
        "AFTER_GENERATE",
        "AFTER_COMPILE",
    }

    assert expected.issubset({member.name for member in HookPoint})


def test_legacy_hook_points_are_unchanged() -> None:
    # The six v0.19.0-era hook points must still exist, unrenamed --
    # this version only adds to HookPoint, never removes/renames.
    legacy = {
        "AFTER_LOAD_MANIFEST",
        "AFTER_REGISTER_ARTIFACTS",
        "BEFORE_RENDER",
        "AFTER_RENDER",
        "BEFORE_PUBLISH",
        "AFTER_PUBLISH",
    }

    assert legacy.issubset({member.name for member in HookPoint})


def test_new_hook_points_run_registered_hooks() -> None:
    registry = CompilerHookRegistry()
    events: list[str] = []

    registry.register(
        HookPoint.AFTER_BUILD_KNOWLEDGE_MODEL, "observer", events.append
    )
    registry.run(HookPoint.AFTER_BUILD_KNOWLEDGE_MODEL, "fired")

    assert events == ["fired"]


def test_run_collecting_errors_isolates_one_hooks_failure_from_the_rest() -> None:
    registry = CompilerHookRegistry()
    events: list[str] = []

    def first(context) -> None:
        events.append("first")

    def broken(context) -> None:
        raise RuntimeError("boom")

    def third(context) -> None:
        events.append("third")

    registry.register(HookPoint.AFTER_COMPILE, "first", first)
    registry.register(HookPoint.AFTER_COMPILE, "broken", broken)
    registry.register(HookPoint.AFTER_COMPILE, "third", third)

    errors = registry.run_collecting_errors(HookPoint.AFTER_COMPILE, None)

    # Both well-behaved hooks ran despite the one in between raising.
    assert events == ["first", "third"]
    assert len(errors) == 1
    assert isinstance(errors[0], HookError)
    assert errors[0].hook_point is HookPoint.AFTER_COMPILE
    assert errors[0].hook_name == "broken"
    assert isinstance(errors[0].exception, RuntimeError)
    assert str(errors[0].exception) == "boom"


def test_run_collecting_errors_returns_empty_tuple_when_nothing_registered() -> None:
    registry = CompilerHookRegistry()

    assert registry.run_collecting_errors(HookPoint.AFTER_LOAD_CANON, None) == ()


def test_run_collecting_errors_returns_empty_tuple_when_all_hooks_succeed() -> None:
    registry = CompilerHookRegistry()
    registry.register(HookPoint.AFTER_GENERATE, "ok", lambda context: None)

    assert registry.run_collecting_errors(HookPoint.AFTER_GENERATE, None) == ()


def test_run_is_unchanged_and_still_stops_on_first_exception() -> None:
    # The pre-existing `run()` method's simpler behavior (stop-on-
    # first-exception, propagate) must be untouched --
    # `run_collecting_errors` is a new, additive method, not a
    # behavior change to the one the legacy pipeline machinery (and
    # its own tests) already depend on.
    import pytest

    registry = CompilerHookRegistry()
    events: list[str] = []

    def broken(context) -> None:
        raise RuntimeError("boom")

    def never_runs(context) -> None:
        events.append("should not happen")

    registry.register(HookPoint.BEFORE_RENDER, "broken", broken)
    registry.register(HookPoint.BEFORE_RENDER, "never_runs", never_runs)

    with pytest.raises(RuntimeError, match="boom"):
        registry.run(HookPoint.BEFORE_RENDER, None)

    assert events == []
