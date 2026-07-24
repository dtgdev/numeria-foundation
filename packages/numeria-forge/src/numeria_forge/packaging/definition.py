"""`PackageDefinition`: the immutable, manifest-backed configuration
for one declared package (v0.23.0 -- "Multi-Package Publishing",
MP-002).

A package's `name` is its key in `numeria.yaml`'s `publishing.packages`
mapping, not a separate field inside the package body -- the same
mapping-keyed-by-name idiom `knowledge/curriculum/grade-bands.yaml`
and `ontology/relationship-types.yaml` already use in this codebase,
and the shape the spec's own manifest example uses (`packages:
canon: ...`, not `packages: - name: canon ...`).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from numeria_forge.packaging.policy import PackagePolicy
from numeria_forge.packaging.selector import PackageSelector


class InvalidPackageDefinitionError(ValueError):
    """Raised when a package's own fields are structurally invalid --
    independent of anything cross-package (duplicate names, path
    conflicts) or Canon-dependent (unknown publisher type), which are
    `PackagePlanner`'s job, not this dataclass's `__post_init__`."""


@dataclass(frozen=True, slots=True)
class PublisherSpec:
    """One entry in a package's `publishers` list: which publisher
    *type* to run (looked up in `PublisherTypeRegistry` at planning
    time, not here -- this dataclass doesn't know what publisher
    types exist), plus free-form `options` passed through unchanged
    (e.g. `preserve_order: true`)."""

    type: str
    options: dict[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.type.strip():
            raise InvalidPackageDefinitionError(
                "a publisher spec's 'type' cannot be empty"
            )


@dataclass(frozen=True, slots=True)
class PackageDefinition:
    """Everything `numeria.yaml` declares about one package."""

    name: str
    version: str
    output: str
    enabled: bool = True
    selectors: PackageSelector = field(default_factory=PackageSelector)
    publishers: tuple[PublisherSpec, ...] = ()
    policy: PackagePolicy = field(default_factory=PackagePolicy)
    metadata: dict[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise InvalidPackageDefinitionError("a package's name cannot be empty")

        if not self.version.strip():
            raise InvalidPackageDefinitionError(
                f"package '{self.name}': version cannot be empty"
            )

        if not self.output.strip():
            raise InvalidPackageDefinitionError(
                f"package '{self.name}': output cannot be empty"
            )
