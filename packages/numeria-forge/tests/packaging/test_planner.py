"""Unit tests for `PackagePlanner` (v0.23.0 -- PKG001-PKG007; updated
in v0.25.0 -- "Graph-Driven Compilation" -- for `plan()`'s `Canon` ->
`KnowledgeQuery` parameter change)."""

from __future__ import annotations

from importlib import resources
from pathlib import Path

from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.knowledge.model import CanonicalKnowledgeModel
from numeria_forge.knowledge.query import KnowledgeQuery
from numeria_forge.packaging.definition import PackageDefinition, PublisherSpec
from numeria_forge.packaging.planner import PackagePlanner
from numeria_forge.packaging.publishers import create_builtin_publisher_registry
from numeria_forge.packaging.selector import PackageSelector, SelectorRule
from numeria_forge.semantics.ontology import RelationshipOntology

TEMPLATE_ROOT = Path(str(resources.files("numeria_forge") / "templates"))


def _entity(entity_id: str, entity_type: str = "Character") -> CanonEntity:
    return CanonEntity(
        id=entity_id,
        type=entity_type,
        source_path=Path(f"knowledge/x/{entity_id}/entity.yaml"),
        data={"name": entity_id},
    )


def _canon(tmp_path: Path) -> Canon:
    canon = Canon(root=tmp_path)
    for entity_id in ("A", "B", "C"):
        entity = _entity(entity_id)
        canon.entities[entity.id] = entity
    return canon


def _query(canon: Canon) -> KnowledgeQuery:
    """A `KnowledgeQuery` over `canon` with an empty ontology --
    `PackagePlanner.plan()` only needs `.non_relationships()`, exactly
    like `tests/packaging/test_selector.py`'s identical helper."""

    ontology = RelationshipOntology(
        path=Path("unused"), version="1.0.0", status="CANON", types={}
    )
    return CanonicalKnowledgeModel.build(canon, ontology).query


def _registry():
    return create_builtin_publisher_registry(TEMPLATE_ROOT)


def _package(name: str, **overrides: object) -> PackageDefinition:
    kwargs = dict(
        name=name,
        version="1.0.0",
        output=name,
        selectors=PackageSelector(include=SelectorRule(types=("character",))),
        publishers=(PublisherSpec(type="yaml"),),
    )
    kwargs.update(overrides)
    return PackageDefinition(**kwargs)


def test_valid_package_produces_a_plan(tmp_path: Path) -> None:
    canon = _canon(tmp_path)
    result = PackagePlanner().plan(
        (_package("canon"),),
        query=_query(canon),
        publisher_registry=_registry(),
        output_root=tmp_path / "out",
    )

    assert [p.name for p in result.plans] == ["canon"]
    assert result.diagnostics == ()
    assert len(result.plans[0].selected_entities) == 3


def test_disabled_package_is_skipped_not_failed(tmp_path: Path) -> None:
    canon = _canon(tmp_path)
    result = PackagePlanner().plan(
        (_package("canon", enabled=False),),
        query=_query(canon),
        publisher_registry=_registry(),
        output_root=tmp_path / "out",
    )

    assert result.plans == ()
    assert result.skipped == ("canon",)
    assert result.failed == ()


def test_pkg001_duplicate_package_names(tmp_path: Path) -> None:
    canon = _canon(tmp_path)
    result = PackagePlanner().plan(
        (_package("dup"), _package("dup")),
        query=_query(canon),
        publisher_registry=_registry(),
        output_root=tmp_path / "out",
    )

    assert result.plans == ()
    assert result.failed == ("dup", "dup")
    assert [d.code for d in result.diagnostics] == ["PKG001"]


def test_pkg002_output_escapes_output_root(tmp_path: Path) -> None:
    canon = _canon(tmp_path)
    result = PackagePlanner().plan(
        (_package("escape", output="../../etc"),),
        query=_query(canon),
        publisher_registry=_registry(),
        output_root=tmp_path / "out",
    )

    assert result.failed == ("escape",)
    assert result.diagnostics_by_package["escape"][0].code == "PKG002"


def test_pkg003_enabled_package_with_no_publishers(tmp_path: Path) -> None:
    canon = _canon(tmp_path)
    result = PackagePlanner().plan(
        (_package("no-publishers", publishers=()),),
        query=_query(canon),
        publisher_registry=_registry(),
        output_root=tmp_path / "out",
    )

    assert result.failed == ("no-publishers",)
    assert result.diagnostics_by_package["no-publishers"][0].code == "PKG003"


def test_pkg004_unknown_publisher_type(tmp_path: Path) -> None:
    canon = _canon(tmp_path)
    result = PackagePlanner().plan(
        (_package("bad-publisher", publishers=(PublisherSpec(type="not-a-type"),)),),
        query=_query(canon),
        publisher_registry=_registry(),
        output_root=tmp_path / "out",
    )

    assert result.failed == ("bad-publisher",)
    assert result.diagnostics_by_package["bad-publisher"][0].code == "PKG004"


def test_pkg005_unsupported_canon_type_in_selector(tmp_path: Path) -> None:
    canon = _canon(tmp_path)
    package = _package(
        "bad-type",
        selectors=PackageSelector(include=SelectorRule(types=("NotARealType",))),
    )
    result = PackagePlanner().plan(
        (package,),
        query=_query(canon),
        publisher_registry=_registry(),
        output_root=tmp_path / "out",
    )

    assert result.failed == ("bad-type",)
    assert result.diagnostics_by_package["bad-type"][0].code == "PKG005"


def test_pkg006_two_packages_resolve_to_the_same_output_directory(
    tmp_path: Path,
) -> None:
    canon = _canon(tmp_path)
    first = _package("first", output="shared")
    second = _package("second", output="shared")
    result = PackagePlanner().plan(
        (first, second),
        query=_query(canon),
        publisher_registry=_registry(),
        output_root=tmp_path / "out",
    )

    assert [p.name for p in result.plans] == ["first"]
    assert result.failed == ("second",)
    assert result.diagnostics_by_package["second"][0].code == "PKG006"


def test_pkg007_zero_selected_objects_is_a_warning_not_a_failure(
    tmp_path: Path,
) -> None:
    canon = _canon(tmp_path)
    package = _package(
        "empty-selection",
        selectors=PackageSelector(include=SelectorRule(ids=("does-not-exist",))),
    )
    result = PackagePlanner().plan(
        (package,),
        query=_query(canon),
        publisher_registry=_registry(),
        output_root=tmp_path / "out",
    )

    assert [p.name for p in result.plans] == ["empty-selection"]
    assert result.failed == ()
    assert result.diagnostics[0].severity.value == "warning"
    assert result.diagnostics[0].code == "PKG007"


def test_diagnostics_accumulate_across_multiple_broken_packages(
    tmp_path: Path,
) -> None:
    canon = _canon(tmp_path)
    result = PackagePlanner().plan(
        (
            _package("bad-1", publishers=(PublisherSpec(type="nope"),)),
            _package("bad-2", output="../escape"),
        ),
        query=_query(canon),
        publisher_registry=_registry(),
        output_root=tmp_path / "out",
    )

    assert set(result.failed) == {"bad-1", "bad-2"}
    codes = {d.code for d in result.diagnostics}
    assert codes == {"PKG004", "PKG002"}
