"""`PackagePlan`: the validated execution plan for one package
(v0.23.0 -- glossary term "Package plan").

Everything `PackageExecutor` needs to run a package is resolved here,
once, by `PackagePlanner` -- the output directory (absolute, already
confirmed to sit beneath the configured output root), the selected
Canon entities (already filtered by `PackageSelector`), and the
concrete `Publisher` instances (already looked up in
`PublisherTypeRegistry`, alongside each spec's `options`). The
executor never re-resolves any of this or re-touches the Canon; it
only iterates what's already here.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.packaging.definition import PackageDefinition
from numeria_forge.packaging.registry import PublisherGranularity
from numeria_forge.publishing.publisher import Publisher


@dataclass(frozen=True, slots=True)
class ResolvedPublisher:
    """One publisher, ready to run: the instance plus the
    `PublisherSpec.options` it was configured with and the
    `granularity` `PackagePlanner` looked up for it in
    `PublisherTypeRegistry` -- carried here so `PackageExecutor` never
    needs the registry itself, only the plan."""

    publisher: Publisher
    options: dict[str, object]
    granularity: PublisherGranularity


@dataclass(frozen=True, slots=True)
class PackagePlan:
    definition: PackageDefinition
    output_directory: Path
    selected_entities: tuple[CanonEntity, ...]
    publishers: tuple[ResolvedPublisher, ...]

    @property
    def name(self) -> str:
        return self.definition.name

    @property
    def version(self) -> str:
        return self.definition.version
