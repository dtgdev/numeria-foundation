from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class BuildWorkspaceMetadata:
    """Descriptive metadata for a Numeria Forge build workspace."""

    id: str
    name: str
    version: str


@dataclass(frozen=True)
class BuildWorkspacePackage:
    """A package declared inside a build workspace."""

    path: Path

    @property
    def name(self) -> str:
        return self.path.name


@dataclass(frozen=True)
class BuildWorkspace:
    """A loaded Numeria Forge build workspace -- a monorepo directory
    (declared via `workspace.yaml`) that groups multiple `manifest.yaml`
    packages for the Generation and Publishing Engines.

    v0.78.0 -- "Workspace Foundation": renamed from the bare `Workspace`
    (`WorkspaceMetadata`/`WorkspacePackage`/`WorkspaceLoader`/
    `WorkspaceCompiler`) this type used before v0.78.0, to free up the
    unqualified name `Workspace` for the new multi-tenant Canon entity
    type (`numeria_forge.domain.canon`, prefix `NUM-WS`) introduced in
    that version -- see docs/architecture/WORKSPACE_FOUNDATION.md. This
    is a purely mechanical rename: the shape, behavior, and `workspace.yaml`
    file format are unchanged, and (as of v0.78.0) this type is not wired
    into `FoundationCompiler`'s real compile path at all -- `manifest.
    package_workspaces` (the `numeria.yaml` `package_workspaces:` list)
    is walked directly via `Path.rglob("manifest.yaml")` instead, so this
    class and its loader/compiler exist only for direct programmatic use
    and their own tests today.
    """

    root_directory: Path
    metadata: BuildWorkspaceMetadata
    packages: tuple[BuildWorkspacePackage, ...]
