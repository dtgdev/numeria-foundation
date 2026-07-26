"""Load the root `numeria.yaml` manifest for a Numeria Foundation."""

from __future__ import annotations

from pathlib import Path

import yaml

from numeria_forge.domain.foundation import (
    FoundationManifest,
    FoundationMetadata,
    PublishingManifest,
)
from numeria_forge.packaging.definition import PackageDefinition, PublisherSpec
from numeria_forge.packaging.policy import PackagePolicy
from numeria_forge.packaging.selector import PackageSelector, SelectorRule

#: Default location for package output when `publishing.output_root`
#: is omitted -- alongside the existing `build/graph/`, `build/reports/`
#: conventions.
DEFAULT_PACKAGE_OUTPUT_ROOT = "build/packages"


class FoundationLoader:
    """Load `numeria.yaml` from a Numeria Foundation's root directory."""

    MANIFEST_FILENAME = "numeria.yaml"

    def load(self, root: Path) -> FoundationManifest:
        manifest_path = root / self.MANIFEST_FILENAME

        if not manifest_path.is_file():
            raise FileNotFoundError(manifest_path)

        data = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))

        if not isinstance(data, dict):
            raise ValueError(f"{manifest_path}: root must be a mapping")

        foundation_data = data.get("foundation")

        if not isinstance(foundation_data, dict):
            raise ValueError(
                f"{manifest_path}: missing required 'foundation' mapping"
            )

        try:
            metadata = FoundationMetadata(
                id=foundation_data["id"],
                name=foundation_data["name"],
                version=foundation_data["version"],
            )
        except KeyError as exc:
            raise ValueError(
                f"{manifest_path}: foundation is missing required field {exc}"
            ) from exc

        knowledge_root = root / data.get("knowledge_root", "knowledge")

        package_workspaces = tuple(
            root / workspace
            for workspace in data.get("package_workspaces", [])
        )

        publishing = self._parse_publishing(data, root, manifest_path)

        return FoundationManifest(
            root_directory=root,
            metadata=metadata,
            knowledge_root=knowledge_root,
            package_workspaces=package_workspaces,
            publishing=publishing,
            schema_version=str(data.get("schema_version", "1.0")),
        )

    # -- v0.23.0: `publishing:` block (additive; absent today in the
    # real repo's numeria.yaml, so every branch below has a safe
    # empty-default fallback and existing manifests parse unchanged). --

    def _parse_publishing(
        self, data: dict, root: Path, manifest_path: Path
    ) -> PublishingManifest:
        publishing_data = data.get("publishing")

        if publishing_data is None:
            return PublishingManifest(
                output_root=root / DEFAULT_PACKAGE_OUTPUT_ROOT, packages=()
            )

        if not isinstance(publishing_data, dict):
            raise ValueError(f"{manifest_path}: 'publishing' must be a mapping")

        output_root = root / publishing_data.get(
            "output_root", DEFAULT_PACKAGE_OUTPUT_ROOT
        )

        packages_data = publishing_data.get("packages", {})

        if not isinstance(packages_data, dict):
            raise ValueError(
                f"{manifest_path}: 'publishing.packages' must be a mapping "
                "of package name -> package definition"
            )

        packages = tuple(
            self._parse_package(name, package_data, manifest_path)
            for name, package_data in packages_data.items()
        )

        return PublishingManifest(output_root=output_root, packages=packages)

    def _parse_package(
        self, name: str, data: object, manifest_path: Path
    ) -> PackageDefinition:
        if not isinstance(data, dict):
            raise ValueError(
                f"{manifest_path}: publishing.packages.{name} must be a mapping"
            )

        try:
            return PackageDefinition(
                name=name,
                version=str(data.get("version", "")),
                output=str(data.get("output", name)),
                enabled=bool(data.get("enabled", True)),
                selectors=self._parse_selector(data.get("selectors")),
                publishers=tuple(
                    self._parse_publisher_spec(spec, name, manifest_path)
                    for spec in data.get("publishers", [])
                ),
                policy=self._parse_policy(data.get("policy")),
                metadata=dict(data.get("metadata", {})),
            )
        except ValueError as exc:
            # PackageDefinition/PublisherSpec/PackagePolicy already raise
            # descriptive ValueErrors (InvalidPackageDefinitionError,
            # InvalidPackagePolicyError) -- re-raised as-is rather than
            # wrapped, so callers see the real cause.
            raise ValueError(f"{manifest_path}: {exc}") from exc

    def _parse_selector_rule(self, data: object) -> SelectorRule:
        if data is None:
            return SelectorRule()

        if not isinstance(data, dict):
            raise ValueError("a selector rule must be a mapping")

        return SelectorRule(
            types=tuple(data.get("types", ())),
            ids=tuple(data.get("ids", ())),
            tags=tuple(data.get("tags", ())),
            realms=tuple(data.get("realms", ())),
            statuses=tuple(data.get("statuses", ())),
        )

    def _parse_selector(self, data: object) -> PackageSelector:
        if data is None:
            return PackageSelector()

        if not isinstance(data, dict):
            raise ValueError("'selectors' must be a mapping")

        return PackageSelector(
            include=self._parse_selector_rule(data.get("include")),
            exclude=self._parse_selector_rule(data.get("exclude")),
        )

    def _parse_publisher_spec(
        self, data: object, package_name: str, manifest_path: Path
    ) -> PublisherSpec:
        if not isinstance(data, dict) or "type" not in data:
            raise ValueError(
                f"package '{package_name}': each publisher entry needs a 'type'"
            )

        return PublisherSpec(
            type=str(data["type"]), options=dict(data.get("options", {}))
        )

    def _parse_policy(self, data: object) -> PackagePolicy:
        if data is None:
            return PackagePolicy()

        if not isinstance(data, dict):
            raise ValueError("'policy' must be a mapping")

        kwargs = {}
        if "on_error" in data:
            kwargs["on_error"] = data["on_error"]

        return PackagePolicy(**kwargs)
