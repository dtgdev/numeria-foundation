"""Load a Numeria Forge build workspace from workspace.yaml.

v0.78.0 -- "Workspace Foundation": renamed from `WorkspaceLoader`
(see `domain/build_workspaces/models.py`'s `BuildWorkspace` docstring
for why). The `workspace.yaml` file format itself is unchanged.
"""

from pathlib import Path

import yaml

from numeria_forge.domain.build_workspaces import (
    BuildWorkspace,
    BuildWorkspaceMetadata,
    BuildWorkspacePackage,
)


class BuildWorkspaceLoader:
    """Load a Numeria Forge build workspace from workspace.yaml."""

    def load(self, workspace_root: Path) -> BuildWorkspace:
        workspace_file = workspace_root / "workspace.yaml"

        if not workspace_file.exists():
            raise FileNotFoundError(workspace_file)

        data = yaml.safe_load(
            workspace_file.read_text(encoding="utf-8")
        )

        workspace_data = data["workspace"]

        metadata = BuildWorkspaceMetadata(
            id=workspace_data["id"],
            name=workspace_data["name"],
            version=workspace_data["version"],
        )

        packages: list[BuildWorkspacePackage] = []

        for pattern in data.get("packages", []):
            matches = sorted(workspace_root.glob(pattern))

            if not matches:
                raise FileNotFoundError(
                    f"No packages matched '{pattern}'"
                )

            for package_directory in matches:
                manifest_file = (
                    package_directory / "manifest.yaml"
                )

                if not manifest_file.exists():
                    raise FileNotFoundError(
                        f"Package '{package_directory.relative_to(workspace_root)}' "
                        "is missing manifest.yaml"
                    )

                packages.append(
                    BuildWorkspacePackage(
                        path=package_directory.relative_to(
                            workspace_root
                        )
                    )
                )

        return BuildWorkspace(
            root_directory=workspace_root,
            metadata=metadata,
            packages=tuple(packages),
        )
