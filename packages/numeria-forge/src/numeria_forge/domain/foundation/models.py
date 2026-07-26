"""Domain model for the root `numeria.yaml` foundation manifest."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from numeria_forge.packaging.definition import PackageDefinition


@dataclass(frozen=True)
class FoundationMetadata:
    """Descriptive metadata for a Numeria Foundation."""

    id: str
    name: str
    version: str


@dataclass(frozen=True)
class PublishingManifest:
    """The `publishing:` block of `numeria.yaml` (v0.23.0 -- "Multi-
    Package Publishing", MP-002).

    Added *additively* to the existing `numeria.yaml` schema, not as a
    replacement for it: the spec's own example manifest uses different
    top-level keys (`schema:`/`project:`) than this repository's real,
    already-in-use schema (`schema_version:`/`foundation:`). Renaming
    those would break every already-scaffolded Foundation (including
    this one). See `docs/architecture/MULTI_PACKAGE_PUBLISHING.md` for
    the full reasoning.

    Absent from `numeria.yaml` entirely (today's real repo state), a
    Foundation gets an empty `PublishingManifest` (`packages=()`) --
    `PublishPackagesStage` then has nothing to do, so multi-package
    publishing is fully opt-in and changes no existing behavior.
    """

    output_root: Path
    packages: tuple[PackageDefinition, ...] = ()


@dataclass(frozen=True)
class FoundationManifest:
    """The loaded root `numeria.yaml` manifest.

    This is the single source of truth referenced at the top of the
    architecture diagram: it tells the Forge Compiler where the knowledge
    base (canon) lives and which package workspaces contain compilable
    packages.
    """

    root_directory: Path
    metadata: FoundationMetadata
    knowledge_root: Path
    package_workspaces: tuple[Path, ...]
    publishing: PublishingManifest = field(
        default_factory=lambda: PublishingManifest(
            output_root=Path("build/packages"), packages=()
        )
    )
    #: The raw `schema_version:` string from `numeria.yaml` (e.g.
    #: "1.0"). Captured here as of v0.23.0 solely to feed
    #: `packaging.record.CompilationProvenance.schema_version` -- no
    #: part of Forge validated or branched on this value before.
    schema_version: str = "1.0"
