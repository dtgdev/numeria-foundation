"""A single loaded knowledge-base entity."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from numeria_forge.domain.canon.prefixes import RELATIONSHIPS_DIRECTORY_NAME


@dataclass(frozen=True, slots=True)
class CanonEntity:
    """Permissive, loosely-typed representation of one `entity.yaml`.

    Unlike :class:`numeria_forge.domain.canon.character.Character`, this
    does not enforce a fixed schema -- the real knowledge base contains
    many entity types (Concept, Scene, Book, relationship entities, ...)
    with very different shapes, so this wraps the raw parsed mapping and
    lets validators decide what's required.
    """

    id: str
    type: str
    source_path: Path
    data: dict[str, Any] = field(default_factory=dict)
    #: v0.40.0 -- "Hash Unification". SHA-256 of `source_path`'s raw
    #: bytes, if this entity was loaded via `CanonLoader` (which has
    #: computed this hash unconditionally, cache enabled or not, since
    #: v0.37.0/v0.38.0's restructuring -- see that module's docstring).
    #: `None` for a `CanonEntity` built any other way (most test
    #: fixtures construct one directly, without going through a real
    #: load). `numeria_forge.compiler.incremental._hash_entity` prefers
    #: this field when present, falling back to its own read+hash
    #: otherwise -- see that module's docstring for why a second,
    #: independent read of every file on every incremental compile was
    #: worth eliminating.
    content_hash: str | None = None

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    @property
    def is_relationship(self) -> bool:
        return RELATIONSHIPS_DIRECTORY_NAME in self.source_path.parts
