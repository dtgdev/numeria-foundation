"""Unit tests for the three builtin publisher types (v0.23.0):
`"yaml"`, `"markdown"`, `"json-index"`.
"""

from __future__ import annotations

from importlib import resources
from pathlib import Path

from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.packaging.options import with_publisher_options
from numeria_forge.packaging.publishers import (
    PackageEntityMarkdownPublisher,
    PackageEntityYamlPublisher,
    PackageJsonIndexPublisher,
    create_builtin_publisher_registry,
)
from numeria_forge.publishing.context import PublishContext

TEMPLATE_ROOT = Path(str(resources.files("numeria_forge") / "templates"))


def _entity(entity_id: str, **data: object) -> CanonEntity:
    return CanonEntity(
        id=entity_id,
        type="Character",
        source_path=Path(f"knowledge/characters/{entity_id}/entity.yaml"),
        data={"name": entity_id, "slug": entity_id.lower(), **data},
    )


def test_yaml_publisher_writes_one_file_per_entity(tmp_path: Path) -> None:
    publisher = PackageEntityYamlPublisher()
    context = PublishContext(output_directory=tmp_path)

    result = publisher.publish(_entity("A", role="Hero"), context)

    assert result.path == tmp_path / "A.yaml"
    assert result.path.is_file()
    assert result.media_type == "application/yaml"
    assert "role: Hero" in result.path.read_text()


def test_yaml_publisher_preserve_order_option_changes_key_order(tmp_path: Path) -> None:
    publisher = PackageEntityYamlPublisher()
    # Insertion order ("zebra" first) deliberately differs from
    # alphabetical order ("apple" first), so the two modes are
    # actually distinguishable by their first line.
    entity = CanonEntity(
        id="A",
        type="Character",
        source_path=Path("knowledge/characters/A/entity.yaml"),
        data={"zebra": 1, "apple": 2},
    )

    sorted_context = PublishContext(output_directory=tmp_path / "sorted")
    preserved_context = with_publisher_options(
        PublishContext(output_directory=tmp_path / "preserved"),
        {"preserve_order": True},
    )

    sorted_result = publisher.publish(entity, sorted_context)
    preserved_result = publisher.publish(entity, preserved_context)

    sorted_first_key = sorted_result.path.read_text().splitlines()[0]
    preserved_first_key = preserved_result.path.read_text().splitlines()[0]
    assert sorted_first_key.startswith("apple:")
    assert preserved_first_key.startswith("zebra:")


def test_markdown_publisher_writes_one_file_per_entity(tmp_path: Path) -> None:
    publisher = PackageEntityMarkdownPublisher(TEMPLATE_ROOT)
    context = PublishContext(output_directory=tmp_path)

    result = publisher.publish(_entity("A"), context)

    assert result.path == tmp_path / "A.md"
    assert result.path.is_file()
    assert result.media_type == "text/markdown"


def test_json_index_publisher_writes_one_file_for_the_whole_package(
    tmp_path: Path,
) -> None:
    publisher = PackageJsonIndexPublisher()
    context = PublishContext(output_directory=tmp_path)
    entities = (_entity("A"), _entity("B"))

    result = publisher.publish(entities, context)

    assert result.path == tmp_path / "index.json"
    assert result.media_type == "application/json"

    import json

    payload = json.loads(result.path.read_text())
    assert payload["entity_count"] == 2
    assert {e["id"] for e in payload["entities"]} == {"A", "B"}


def test_builtin_registry_registers_all_three_types_with_expected_granularity() -> None:
    registry = create_builtin_publisher_registry(TEMPLATE_ROOT)

    assert "yaml" in registry
    assert "markdown" in registry
    assert "json-index" in registry
    assert registry.lookup("yaml").granularity == "per-entity"
    assert registry.lookup("markdown").granularity == "per-entity"
    assert registry.lookup("json-index").granularity == "per-package"
