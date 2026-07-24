"""Unit tests for `PackageSelector`/`SelectorRule` (v0.23.0; refactored
to take a `KnowledgeQuery` in v0.25.0 -- "Graph-Driven Compilation")."""

from __future__ import annotations

from pathlib import Path

from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.knowledge.model import CanonicalKnowledgeModel
from numeria_forge.knowledge.query import KnowledgeQuery
from numeria_forge.packaging.selector import PackageSelector, SelectorRule
from numeria_forge.semantics.ontology import RelationshipOntology


def _entity(entity_id: str, entity_type: str, **data: object) -> CanonEntity:
    return CanonEntity(
        id=entity_id,
        type=entity_type,
        source_path=Path(f"knowledge/x/{entity_id}/entity.yaml"),
        data=data,
    )


def _relationship(entity_id: str) -> CanonEntity:
    return CanonEntity(
        id=entity_id,
        type="REQUIRES",
        source_path=Path(f"knowledge/relationships/{entity_id}/entity.yaml"),
        data={},
    )


def _canon(tmp_path: Path, *entities: CanonEntity) -> Canon:
    canon = Canon(root=tmp_path)
    for entity in entities:
        canon.entities[entity.id] = entity
    return canon


def _query(canon: Canon) -> KnowledgeQuery:
    """A `KnowledgeQuery` over `canon` with an empty ontology --
    `PackageSelector` only ever calls `.non_relationships()`, which
    doesn't need real relationship types, but building a real
    `CanonicalKnowledgeModel` (rather than constructing `KnowledgeQuery`
    by hand) exercises the same path production code goes through.
    """

    ontology = RelationshipOntology(
        path=Path("unused"), version="1.0.0", status="CANON", types={}
    )
    return CanonicalKnowledgeModel.build(canon, ontology).query


def test_empty_rule_matches_nothing(tmp_path: Path) -> None:
    rule = SelectorRule()
    entity = _entity("A", "Character")

    assert rule.is_empty()
    assert rule.matches(entity) is False


def test_type_matching_is_case_insensitive(tmp_path: Path) -> None:
    rule = SelectorRule(types=("character",))
    entity = _entity("A", "Character")

    assert rule.matches(entity) is True


def test_selector_with_empty_include_selects_nothing(tmp_path: Path) -> None:
    canon = _canon(tmp_path, _entity("A", "Character"))
    selector = PackageSelector()

    assert selector.select(_query(canon)) == ()


def test_selector_include_by_type(tmp_path: Path) -> None:
    canon = _canon(
        tmp_path,
        _entity("A", "Character"),
        _entity("B", "Concept"),
        _entity("C", "Character"),
    )
    selector = PackageSelector(include=SelectorRule(types=("character",)))

    assert {e.id for e in selector.select(_query(canon))} == {"A", "C"}


def test_selector_excludes_specific_ids(tmp_path: Path) -> None:
    canon = _canon(
        tmp_path,
        _entity("A", "Character"),
        _entity("B", "Character"),
    )
    selector = PackageSelector(
        include=SelectorRule(types=("character",)),
        exclude=SelectorRule(ids=("B",)),
    )

    assert {e.id for e in selector.select(_query(canon))} == {"A"}


def test_unset_exclude_excludes_nothing(tmp_path: Path) -> None:
    canon = _canon(tmp_path, _entity("A", "Character"), _entity("B", "Character"))
    selector = PackageSelector(include=SelectorRule(types=("character",)))

    assert {e.id for e in selector.select(_query(canon))} == {"A", "B"}


def test_selector_scoped_to_non_relationships(tmp_path: Path) -> None:
    canon = _canon(tmp_path, _entity("A", "Character"), _relationship("REL-1"))
    # A relationship's `type` ("REQUIRES") would never satisfy a
    # Character-type selector anyway, but this proves the exclusion is
    # structural (via canon.non_relationships()), not incidental.
    selector = PackageSelector(include=SelectorRule(types=("requires",)))

    assert selector.select(_query(canon)) == ()


def test_selector_filters_by_status(tmp_path: Path) -> None:
    canon = _canon(
        tmp_path,
        _entity("A", "Character", status="CANON"),
        _entity("B", "Character", status="DRAFT"),
    )
    selector = PackageSelector(
        include=SelectorRule(types=("character",), statuses=("CANON",))
    )

    assert {e.id for e in selector.select(_query(canon))} == {"A"}


def test_selector_filters_by_tags(tmp_path: Path) -> None:
    canon = _canon(
        tmp_path,
        _entity("A", "Character", tags=["math", "hero"]),
        _entity("B", "Character", tags=["villain"]),
    )
    selector = PackageSelector(
        include=SelectorRule(types=("character",), tags=("hero",))
    )

    assert {e.id for e in selector.select(_query(canon))} == {"A"}


def test_selector_result_is_sorted_by_id(tmp_path: Path) -> None:
    canon = _canon(
        tmp_path,
        _entity("Z", "Character"),
        _entity("A", "Character"),
        _entity("M", "Character"),
    )
    selector = PackageSelector(include=SelectorRule(types=("character",)))

    assert [e.id for e in selector.select(_query(canon))] == ["A", "M", "Z"]
