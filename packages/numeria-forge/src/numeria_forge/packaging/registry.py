"""`PublisherTypeRegistry`: maps a manifest publisher `type` string
(`"yaml"`, `"markdown"`, `"json-index"`) to a `Publisher` factory
(v0.23.0 -- MP-004's `publishers: - type: ...` list).

Mirrors `domain.artifacts.ArtifactRegistry`'s shape (mutable,
register-once, raise on duplicate, `lookup`/`__contains__`) rather
than `CanonValidatorRegistry`'s immutable-functional one -- publisher
types have no category/dependency/ordering concerns to model, so the
simpler of this codebase's two existing registry shapes is the right
fit, not the more elaborate one.

Each registration also declares a `granularity`:

* `"per-entity"` -- the publisher runs once per selected Canon entity
  (`"yaml"`, `"markdown"`).
* `"per-package"` -- the publisher runs once per package, given every
  selected entity at once (`"json-index"` -- an index file describing
  the whole selection, not one file per entity).

`PackageExecutor` reads this to decide how to call each publisher --
see its module docstring.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Literal

from numeria_forge.publishing.publisher import Publisher

PublisherGranularity = Literal["per-entity", "per-package"]


class DuplicatePublisherTypeError(ValueError):
    """Raised when two factories are registered under the same type name."""


class UnknownPublisherTypeError(KeyError):
    """Raised when a package references a publisher `type` that was
    never registered -- surfaces as `PKG004` at planning time."""


@dataclass(frozen=True, slots=True)
class RegisteredPublisherType:
    factory: Callable[[], Publisher]
    granularity: PublisherGranularity


class PublisherTypeRegistry:
    """Registry of known publisher types."""

    def __init__(self) -> None:
        self._types: dict[str, RegisteredPublisherType] = {}

    def register(
        self,
        type_name: str,
        factory: Callable[[], Publisher],
        *,
        granularity: PublisherGranularity = "per-entity",
    ) -> None:
        if type_name in self._types:
            raise DuplicatePublisherTypeError(
                f"Publisher type '{type_name}' is already registered."
            )

        self._types[type_name] = RegisteredPublisherType(
            factory=factory, granularity=granularity
        )

    def lookup(self, type_name: str) -> RegisteredPublisherType:
        try:
            return self._types[type_name]
        except KeyError as exc:
            raise UnknownPublisherTypeError(
                f"Unknown publisher type '{type_name}'."
            ) from exc

    def __contains__(self, type_name: str) -> bool:
        return type_name in self._types

    def __len__(self) -> int:
        return len(self._types)
