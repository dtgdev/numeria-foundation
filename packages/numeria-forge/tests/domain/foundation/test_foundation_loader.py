from pathlib import Path

import pytest

from numeria_forge.infrastructure.foundation_loader import FoundationLoader


def test_loads_numeria_yaml(tmp_path: Path) -> None:
    (tmp_path / "numeria.yaml").write_text(
        """
schema_version: "1.0"

foundation:
  id: numeria-foundation
  name: Numeria Foundation
  version: "0.1.0"

knowledge_root: knowledge

package_workspaces:
  - packages/numeria-forge
""".strip(),
        encoding="utf-8",
    )

    manifest = FoundationLoader().load(tmp_path)

    assert manifest.metadata.id == "numeria-foundation"
    assert manifest.metadata.name == "Numeria Foundation"
    assert manifest.knowledge_root == tmp_path / "knowledge"
    assert manifest.package_workspaces == (tmp_path / "packages/numeria-forge",)


def test_missing_manifest_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        FoundationLoader().load(tmp_path)


def test_missing_foundation_section_raises(tmp_path: Path) -> None:
    (tmp_path / "numeria.yaml").write_text(
        "schema_version: \"1.0\"\n", encoding="utf-8"
    )

    with pytest.raises(ValueError):
        FoundationLoader().load(tmp_path)


# v0.23.0 -- "Multi-Package Publishing": the `publishing:` block is
# additive to the existing schema (see `docs/architecture/
# MULTI_PACKAGE_PUBLISHING.md`). These tests cover both halves of that
# guarantee: a manifest with no `publishing:` block parses exactly as
# it always did (empty PublishingManifest), and a manifest that does
# declare packages is parsed into real `PackageDefinition`s.


def test_missing_publishing_block_yields_an_empty_publishing_manifest(
    tmp_path: Path,
) -> None:
    (tmp_path / "numeria.yaml").write_text(
        """
schema_version: "1.0"

foundation:
  id: numeria-foundation
  name: Numeria Foundation
  version: "0.1.0"

knowledge_root: knowledge
package_workspaces: []
""".strip(),
        encoding="utf-8",
    )

    manifest = FoundationLoader().load(tmp_path)

    assert manifest.publishing.packages == ()
    assert manifest.publishing.output_root == tmp_path / "build" / "packages"
    assert manifest.schema_version == "1.0"


def test_publishing_block_is_parsed_into_package_definitions(tmp_path: Path) -> None:
    (tmp_path / "numeria.yaml").write_text(
        """
schema_version: "1.0"

foundation:
  id: numeria-foundation
  name: Numeria Foundation
  version: "0.1.0"

knowledge_root: knowledge
package_workspaces: []

publishing:
  output_root: build/packages
  packages:
    canon:
      version: "1.0.0"
      output: canon
      selectors:
        include:
          types: [character, concept]
      publishers:
        - type: yaml
          options:
            preserve_order: true
        - type: markdown
      policy:
        on_error: fail-fast
    tutor-runtime:
      version: "1.0.0"
      enabled: false
      output: tutor-runtime
      selectors:
        include:
          types: [lesson]
      publishers:
        - type: json-index
""".strip(),
        encoding="utf-8",
    )

    manifest = FoundationLoader().load(tmp_path)

    assert manifest.publishing.output_root == tmp_path / "build" / "packages"
    assert [p.name for p in manifest.publishing.packages] == ["canon", "tutor-runtime"]

    canon = manifest.publishing.packages[0]
    assert canon.version == "1.0.0"
    assert canon.enabled is True
    assert canon.selectors.include.types == ("character", "concept")
    assert [p.type for p in canon.publishers] == ["yaml", "markdown"]
    assert canon.publishers[0].options == {"preserve_order": True}
    assert canon.policy.on_error == "fail-fast"

    tutor = manifest.publishing.packages[1]
    assert tutor.enabled is False


def test_publisher_entry_without_a_type_raises(tmp_path: Path) -> None:
    (tmp_path / "numeria.yaml").write_text(
        """
schema_version: "1.0"
foundation:
  id: x
  name: X
  version: "0.1.0"
knowledge_root: knowledge
package_workspaces: []
publishing:
  packages:
    broken:
      version: "1.0.0"
      publishers:
        - options: {}
""".strip(),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="each publisher entry needs a 'type'"):
        FoundationLoader().load(tmp_path)


def test_non_mapping_publishing_block_raises(tmp_path: Path) -> None:
    (tmp_path / "numeria.yaml").write_text(
        """
schema_version: "1.0"
foundation:
  id: x
  name: X
  version: "0.1.0"
knowledge_root: knowledge
package_workspaces: []
publishing: "not-a-mapping"
""".strip(),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="'publishing' must be a mapping"):
        FoundationLoader().load(tmp_path)
