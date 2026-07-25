"""Unit tests for `numeria_forge.compiler.incremental` (v0.27.0 --
"Incremental Compilation").

Exercises the change-detection module directly, independent of any
compiler stage or `FoundationCompiler` -- see
`tests/compiler/test_incremental_compilation.py` for the end-to-end
behavior through a real compile.
"""

from __future__ import annotations

from pathlib import Path

from numeria_forge.compiler.incremental import (
    IncrementalState,
    STATE_SCHEMA,
    compute_state,
    diff_entity_hashes,
    expand_affected,
    load_state,
    plan_incremental_compile,
    save_state,
)
from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.knowledge.model import CanonicalKnowledgeModel
from numeria_forge.semantics.ontology import RelationshipOntology


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _entity(entity_id: str, entity_type: str, source_path: Path, **data) -> CanonEntity:
    return CanonEntity(id=entity_id, type=entity_type, source_path=source_path, data=data)


def _requires_ontology(root: Path) -> RelationshipOntology:
    ontology_path = _write(
        root / "ontology" / "relationship-types.yaml",
        (
            "version: '1.0.0'\n"
            "status: CANON\n"
            "relationship_types:\n"
            "  REQUIRES:\n"
            "    source: Concept\n"
            "    target: Concept\n"
            "    acyclic: true\n"
            "    category: learning\n"
            "    traversal: learning\n"
        ),
    )
    return RelationshipOntology.load(ontology_path)


def _canon_with_chain(tmp_path: Path) -> Canon:
    """CON-B REQUIRES CON-A: A's own file, B's own file, one
    relationship entity's own file, all real files on disk (hashing
    reads real bytes)."""

    canon = Canon(root=tmp_path)

    a_path = _write(tmp_path / "concepts" / "a" / "entity.yaml", "id: CON-A\nname: A\n")
    b_path = _write(tmp_path / "concepts" / "b" / "entity.yaml", "id: CON-B\nname: B\n")
    rel_path = _write(
        tmp_path / "relationships" / "r1" / "entity.yaml",
        "id: REL-001\ntype: REQUIRES\n",
    )

    canon.entities["CON-A"] = _entity("CON-A", "Concept", a_path, name="A")
    canon.entities["CON-B"] = _entity("CON-B", "Concept", b_path, name="B")
    canon.entities["REL-001"] = _entity(
        "REL-001", "REQUIRES", rel_path,
        source={"id": "CON-B", "type": "Concept"},
        target={"id": "CON-A", "type": "Concept"},
    )

    return canon


def _query(canon: Canon, ontology: RelationshipOntology):
    return CanonicalKnowledgeModel.build(canon, ontology).query


# --------------------------------------------------------- compute_state


def test_compute_state_hashes_every_entity_including_relationships(
    tmp_path: Path,
) -> None:
    canon = _canon_with_chain(tmp_path)

    state = compute_state(canon, forge_version="1.2.3")

    assert set(state.entity_hashes) == {"CON-A", "CON-B", "REL-001"}
    assert state.forge_version == "1.2.3"


def test_compute_state_records_relationship_endpoints(tmp_path: Path) -> None:
    canon = _canon_with_chain(tmp_path)

    state = compute_state(canon, forge_version="1.2.3")

    assert state.relationship_endpoints == {"REL-001": ("CON-B", "CON-A")}
    # Non-relationship entities never get an endpoints entry.
    assert "CON-A" not in state.relationship_endpoints
    assert "CON-B" not in state.relationship_endpoints


def test_compute_state_hash_changes_when_file_content_changes(tmp_path: Path) -> None:
    canon = _canon_with_chain(tmp_path)
    state1 = compute_state(canon, forge_version="1.2.3")

    (tmp_path / "concepts" / "a" / "entity.yaml").write_text(
        "id: CON-A\nname: A Renamed\n", encoding="utf-8"
    )
    state2 = compute_state(canon, forge_version="1.2.3")

    assert state1.entity_hashes["CON-A"] != state2.entity_hashes["CON-A"]
    assert state1.entity_hashes["CON-B"] == state2.entity_hashes["CON-B"]


# ---------------------------------------------------- diff_entity_hashes


def test_diff_entity_hashes_finds_added_changed_removed() -> None:
    previous = {"A": "hash-a", "B": "hash-b", "C": "hash-c"}
    current = {"A": "hash-a", "B": "hash-b-changed", "D": "hash-d"}

    added, changed, removed = diff_entity_hashes(previous, current)

    assert added == {"D"}
    assert changed == {"B"}
    assert removed == {"C"}


def test_diff_entity_hashes_is_empty_when_nothing_changed() -> None:
    hashes = {"A": "hash-a", "B": "hash-b"}

    added, changed, removed = diff_entity_hashes(hashes, dict(hashes))

    assert added == frozenset()
    assert changed == frozenset()
    assert removed == frozenset()


# --------------------------------------------------- load_state/save_state


def test_save_and_load_state_round_trips(tmp_path: Path) -> None:
    state = IncrementalState(
        forge_version="1.2.3",
        entity_hashes={"CON-A": "abc", "REL-001": "def"},
        relationship_endpoints={"REL-001": ("CON-B", "CON-A")},
    )
    path = tmp_path / "build" / ".forge-incremental-state.json"

    save_state(path, state)
    loaded = load_state(path)

    assert loaded == state


def test_load_state_returns_none_for_a_missing_file(tmp_path: Path) -> None:
    assert load_state(tmp_path / "does-not-exist.json") is None


def test_load_state_returns_none_for_malformed_json(tmp_path: Path) -> None:
    path = _write(tmp_path / "state.json", "{not valid json")

    assert load_state(path) is None


def test_load_state_returns_none_for_an_unrecognized_schema(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "state.json",
        '{"schema": "some-other-schema", "forge_version": "1.0.0", '
        '"entity_hashes": {}}',
    )

    assert load_state(path) is None


def test_state_schema_constant_is_embedded_on_save(tmp_path: Path) -> None:
    state = IncrementalState(forge_version="1.2.3", entity_hashes={})
    path = tmp_path / "state.json"

    save_state(path, state)

    assert f'"schema": "{STATE_SCHEMA}"' in path.read_text(encoding="utf-8")


# ------------------------------------------------------- expand_affected


def test_expand_affected_includes_dependents_via_ancestors(tmp_path: Path) -> None:
    canon = _canon_with_chain(tmp_path)
    ontology = _requires_ontology(tmp_path)
    query = _query(canon, ontology)

    # CON-B REQUIRES CON-A -- changing CON-A affects CON-B too (CON-B's
    # rendered output could embed CON-A's data).
    affected = expand_affected(frozenset({"CON-A"}), query)

    assert affected == {"CON-A", "CON-B"}


def test_expand_affected_of_a_leaf_dependent_is_just_itself(tmp_path: Path) -> None:
    canon = _canon_with_chain(tmp_path)
    ontology = _requires_ontology(tmp_path)
    query = _query(canon, ontology)

    # Nothing points at CON-B.
    affected = expand_affected(frozenset({"CON-B"}), query)

    assert affected == {"CON-B"}


# ------------------------------------------------- plan_incremental_compile


def test_plan_with_no_previous_state_is_not_incremental(tmp_path: Path) -> None:
    canon = _canon_with_chain(tmp_path)
    ontology = _requires_ontology(tmp_path)
    query = _query(canon, ontology)
    state_path = tmp_path / "build" / ".forge-incremental-state.json"

    plan = plan_incremental_compile(
        canon=canon, query=query, state_path=state_path, forge_version="1.2.3"
    )

    assert plan.is_incremental is False
    assert plan.affected_entity_ids is None
    assert plan.current_state is not None
    assert set(plan.current_state.entity_hashes) == {"CON-A", "CON-B", "REL-001"}


def test_plan_with_unchanged_canon_affects_nothing(tmp_path: Path) -> None:
    canon = _canon_with_chain(tmp_path)
    ontology = _requires_ontology(tmp_path)
    query = _query(canon, ontology)
    state_path = tmp_path / "build" / ".forge-incremental-state.json"

    first = plan_incremental_compile(
        canon=canon, query=query, state_path=state_path, forge_version="1.2.3"
    )
    save_state(state_path, first.current_state)

    second = plan_incremental_compile(
        canon=canon, query=query, state_path=state_path, forge_version="1.2.3"
    )

    assert second.is_incremental is True
    assert second.affected_entity_ids == frozenset()
    assert second.added_count == 0
    assert second.changed_count == 0
    assert second.removed_count == 0


def test_plan_with_a_changed_entity_expands_through_the_graph(tmp_path: Path) -> None:
    canon = _canon_with_chain(tmp_path)
    ontology = _requires_ontology(tmp_path)
    query = _query(canon, ontology)
    state_path = tmp_path / "build" / ".forge-incremental-state.json"

    first = plan_incremental_compile(
        canon=canon, query=query, state_path=state_path, forge_version="1.2.3"
    )
    save_state(state_path, first.current_state)

    (tmp_path / "concepts" / "a" / "entity.yaml").write_text(
        "id: CON-A\nname: A Renamed\n", encoding="utf-8"
    )

    second = plan_incremental_compile(
        canon=canon, query=query, state_path=state_path, forge_version="1.2.3"
    )

    assert second.is_incremental is True
    assert second.changed_count == 1
    # CON-A changed directly; CON-B is affected via REQUIRES.
    assert second.affected_entity_ids == {"CON-A", "CON-B"}


def test_plan_with_an_added_relationship_affects_both_endpoints(
    tmp_path: Path,
) -> None:
    canon = Canon(root=tmp_path)
    a_path = _write(tmp_path / "concepts" / "a" / "entity.yaml", "id: CON-A\n")
    b_path = _write(tmp_path / "concepts" / "b" / "entity.yaml", "id: CON-B\n")
    canon.entities["CON-A"] = _entity("CON-A", "Concept", a_path)
    canon.entities["CON-B"] = _entity("CON-B", "Concept", b_path)

    ontology = _requires_ontology(tmp_path)
    query = _query(canon, ontology)
    state_path = tmp_path / "build" / ".forge-incremental-state.json"

    first = plan_incremental_compile(
        canon=canon, query=query, state_path=state_path, forge_version="1.2.3"
    )
    save_state(state_path, first.current_state)

    # Now add the REQUIRES relationship -- no entity file changed, but
    # a new edge did.
    rel_path = _write(
        tmp_path / "relationships" / "r1" / "entity.yaml",
        "id: REL-001\ntype: REQUIRES\n",
    )
    canon.entities["REL-001"] = _entity(
        "REL-001", "REQUIRES", rel_path,
        source={"id": "CON-B", "type": "Concept"},
        target={"id": "CON-A", "type": "Concept"},
    )
    query = _query(canon, ontology)

    second = plan_incremental_compile(
        canon=canon, query=query, state_path=state_path, forge_version="1.2.3"
    )

    assert second.added_count == 1
    # The relationship entity itself has no rendered output -- its
    # two endpoints are what's affected.
    assert second.affected_entity_ids == {"CON-A", "CON-B"}


def test_plan_with_a_removed_relationship_affects_its_former_endpoints(
    tmp_path: Path,
) -> None:
    canon = _canon_with_chain(tmp_path)
    ontology = _requires_ontology(tmp_path)
    query = _query(canon, ontology)
    state_path = tmp_path / "build" / ".forge-incremental-state.json"

    first = plan_incremental_compile(
        canon=canon, query=query, state_path=state_path, forge_version="1.2.3"
    )
    save_state(state_path, first.current_state)

    del canon.entities["REL-001"]
    query = _query(canon, ontology)

    second = plan_incremental_compile(
        canon=canon, query=query, state_path=state_path, forge_version="1.2.3"
    )

    assert second.removed_count == 1
    assert second.affected_entity_ids == {"CON-A", "CON-B"}


def test_plan_with_a_forge_version_mismatch_is_not_incremental(tmp_path: Path) -> None:
    canon = _canon_with_chain(tmp_path)
    ontology = _requires_ontology(tmp_path)
    query = _query(canon, ontology)
    state_path = tmp_path / "build" / ".forge-incremental-state.json"

    first = plan_incremental_compile(
        canon=canon, query=query, state_path=state_path, forge_version="1.0.0"
    )
    save_state(state_path, first.current_state)

    # A later compiler version shouldn't trust a cache built by an
    # earlier one -- Compiler Law #1 only guarantees identical output
    # for the *same* compiler version.
    second = plan_incremental_compile(
        canon=canon, query=query, state_path=state_path, forge_version="2.0.0"
    )

    assert second.is_incremental is False
    assert second.affected_entity_ids is None


def test_hash_entity_prefers_content_hash_when_present() -> None:
    """v0.40.0 -- "Hash Unification": when `content_hash` is set,
    `_hash_entity` must return exactly that value, not whatever the
    file on disk currently hashes to -- proven by pointing
    `source_path` at a file whose real contents don't match the given
    `content_hash` at all."""

    from numeria_forge.compiler.incremental import _hash_entity

    entity = CanonEntity(
        id="NUM-CON-000001",
        type="Concept",
        source_path=Path("/does/not/exist/entity.yaml"),
        content_hash="deadbeef",
    )

    assert _hash_entity(entity) == "deadbeef"


def test_hash_entity_falls_back_to_reading_the_file_when_content_hash_is_none(
    tmp_path: Path,
) -> None:
    """Every existing fixture in this file constructs a `CanonEntity`
    via `_entity()`, which never sets `content_hash` -- this is that
    same fallback path, made explicit and locked on its own."""

    import hashlib

    from numeria_forge.compiler.incremental import _hash_entity

    source = _write(tmp_path / "concept.yaml", "id: NUM-CON-000001\n")
    entity = _entity("NUM-CON-000001", "Concept", source)

    assert entity.content_hash is None
    assert _hash_entity(entity) == hashlib.sha256(source.read_bytes()).hexdigest()


def test_compute_state_reuses_a_loaded_entitys_content_hash_without_rereading(
    tmp_path: Path,
) -> None:
    """The actual point of this version: prove `compute_state` no
    longer performs its own independent read of a file `CanonLoader`
    already read and hashed. Loads a real entity through `CanonLoader`
    (populating `content_hash`), then overwrites the file on disk
    *without* updating the in-memory `Canon` -- if `compute_state`
    were still reading the file itself, it would pick up the new
    (different) content and report a different hash than the one
    `CanonLoader` actually saw."""

    from numeria_forge.domain.canon.loader import CanonLoader

    entity_dir = tmp_path / "concepts" / "NUM-CON-000001-derivative"
    entity_dir.mkdir(parents=True)
    entity_path = entity_dir / "entity.yaml"
    entity_path.write_text(
        "id: NUM-CON-000001\ntype: Concept\nstatus: CANON\nversion: '1.0.0'\n",
        encoding="utf-8",
    )

    canon = CanonLoader().load(tmp_path)
    loaded_hash = canon.entities["NUM-CON-000001"].content_hash
    assert loaded_hash is not None

    # Mutate the file on disk *after* loading -- a real re-read would
    # now see different bytes.
    entity_path.write_text(
        "id: NUM-CON-000001\ntype: Concept\nstatus: CANON\nversion: '2.0.0'\n",
        encoding="utf-8",
    )

    state = compute_state(canon, forge_version="test")

    assert state.entity_hashes["NUM-CON-000001"] == loaded_hash
