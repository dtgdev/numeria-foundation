from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from numeria_forge.extensions.hooks import HookPoint


from typing import Protocol


class HookContext(Protocol):
    ...
CompilerHook = Callable[[HookContext], None]


@dataclass(frozen=True, slots=True)
class HookError:
    """One hook's failure, from `CompilerHookRegistry.run_collecting_errors`
    (v0.28.0 -- "Extension System"). Carries enough to build a
    diagnostic without `CompilerHookRegistry` needing to know anything
    about `numeria_forge.diagnostics.Diagnostic` itself."""

    hook_point: HookPoint
    hook_name: str
    exception: BaseException


class CompilerHookRegistry:
    """Stores compiler hooks by lifecycle point."""

    def __init__(self) -> None:
        self._hooks: dict[
            HookPoint,
            list[tuple[str, CompilerHook]],
        ] = {
            hook_point: []
            for hook_point in HookPoint
        }

    def register(
        self,
        hook_point: HookPoint,
        name: str,
        hook: CompilerHook,
    ) -> None:
        existing_names = self.names_for(hook_point)

        if name in existing_names:
            raise ValueError(
                f"Compiler hook '{name}' is already registered "
                f"for '{hook_point.value}'."
            )

        self._hooks[hook_point].append(
            (name, hook)
        )

    def hooks_for(
        self,
        hook_point: HookPoint,
    ) -> tuple[CompilerHook, ...]:
        return tuple(
            hook
            for _, hook in self._hooks[hook_point]
        )

    def names_for(
        self,
        hook_point: HookPoint,
    ) -> tuple[str, ...]:
        return tuple(
            name
            for name, _ in self._hooks[hook_point]
        )

    def run(
        self,
        hook_point: HookPoint,
        context: Any,
    ) -> None:
        for hook in self.hooks_for(hook_point):
            hook(context)

    def run_collecting_errors(
        self,
        hook_point: HookPoint,
        context: Any,
    ) -> tuple[HookError, ...]:
        """Like `run`, but isolates each hook from the others: one
        hook raising doesn't prevent the rest (possibly from
        unrelated extensions) from running. Every failure is
        collected and returned rather than raised, so a caller (see
        `FoundationCompiler._run_hooks`) can turn each one into a
        diagnostic instead of crashing an otherwise-successful
        compile over one broken extension. `run` itself is left with
        its original, simpler stop-on-first-exception behavior --
        this is a new, additive method, not a behavior change to the
        existing one, which the legacy per-manifest.yaml pipeline
        machinery (and its tests) already depend on.
        """

        errors: list[HookError] = []

        for name, hook in self._hooks[hook_point]:
            try:
                hook(context)
            except Exception as exc:  # noqa: BLE001 -- see docstring
                errors.append(
                    HookError(hook_point=hook_point, hook_name=name, exception=exc)
                )

        return tuple(errors)
