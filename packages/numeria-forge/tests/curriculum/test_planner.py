from __future__ import annotations

from pathlib import Path

from numeria_forge.curriculum.planner import CurriculumPlanner
from numeria_forge.diagnostics import Severity
from numeria_forge.knowledge import CanonicalKnowledgeModel
from numeria_forge.semantics import RelationshipOntology, topological_sort


def _topological_order(model: CanonicalKnowledgeModel) -> tuple[str, ...]:
    ontology = RelationshipOntology.load(
        model.query.canon.root / "ontology" / "relationship-types.yaml"
    )
    return topological_sort(model.graph, types=ontology.acyclic_type_names())


def test_plan_sequences_and_paces_lessons_in_the_target_band(
    model: CanonicalKnowledgeModel,
) -> None:
    planner = CurriculumPlanner(weekly_minutes=150)
    topo = _topological_order(model)

    plan = planner.plan(model.query, topo, "Early")

    lesson_ids = [lesson.id for lesson in plan.lessons]
    # LESSON-A (teaches CON-A, no prerequisites) must come before
    # LESSON-B (teaches CON-B, REQUIRES CON-A); LESSON-NO-DURATION
    # teaches an unordered concept (CON-D has no REQUIRES edges) so it
    # sorts after both, tiebroken by id.
    assert lesson_ids.index("LESSON-A") < lesson_ids.index("LESSON-B")
    assert "LESSON-NO-DURATION" in lesson_ids

    # 100 + 100 = 200 > 150 -> LESSON-A and LESSON-B land in separate
    # weeks.
    assert plan.total_weeks >= 2


def test_plan_flags_unfilled_prerequisite(model: CanonicalKnowledgeModel) -> None:
    planner = CurriculumPlanner()
    topo = _topological_order(model)

    plan = planner.plan(model.query, topo, "Early")

    # LESSON-B teaches CON-B, which REQUIRES CON-A (taught in-band by
    # LESSON-A -- no warning) and CON-C (taught nowhere -- warning).
    unfilled = [d for d in plan.diagnostics if d.code == "curriculum.unfilled-prerequisite"]
    assert len(unfilled) == 1
    assert "CON-C" in unfilled[0].message
    assert plan.success  # warnings don't fail the plan


def test_plan_flags_missing_lesson_duration(model: CanonicalKnowledgeModel) -> None:
    planner = CurriculumPlanner()
    topo = _topological_order(model)

    plan = planner.plan(model.query, topo, "Early")

    missing = [d for d in plan.diagnostics if d.code == "curriculum.pacing.missing-duration"]
    assert len(missing) == 1
    assert "LESSON-NO-DURATION" in missing[0].message


def test_plan_for_undeclared_grade_band_warns_but_succeeds(
    model: CanonicalKnowledgeModel,
) -> None:
    # "Nonexistent" isn't in grade-bands.yaml -- the catalog is
    # advisory (see CurriculumPlanner's module docstring), so this
    # warns rather than failing. No Lesson is tagged "Nonexistent"
    # either, so the plan ends up empty.
    planner = CurriculumPlanner()
    topo = _topological_order(model)

    plan = planner.plan(model.query, topo, "Nonexistent")

    assert plan.success
    assert plan.lessons == ()
    assert any(d.code == "curriculum.unknown-grade-band" for d in plan.warnings)
    assert any(d.code == "curriculum.empty-grade-band" for d in plan.warnings)


def test_plan_for_empty_declared_band_warns_but_succeeds(
    model: CanonicalKnowledgeModel,
) -> None:
    planner = CurriculumPlanner()
    topo = _topological_order(model)

    # "Scholar" is declared in grade-bands.yaml but no Lesson is
    # tagged with it.
    plan = planner.plan(model.query, topo, "Scholar")

    assert plan.success
    assert plan.lessons == ()
    assert any(d.code == "curriculum.empty-grade-band" for d in plan.warnings)


def test_plan_scopes_to_the_requested_grade_band_only(
    model: CanonicalKnowledgeModel,
) -> None:
    planner = CurriculumPlanner()
    topo = _topological_order(model)

    plan = planner.plan(model.query, topo, "Explorer")

    assert [lesson.id for lesson in plan.lessons] == ["LESSON-EXPLORER"]


def test_grade_band_catalog_missing_warns_but_succeeds(tmp_path: Path) -> None:
    from numeria_forge.domain.canon.canon import Canon
    from numeria_forge.knowledge.model import CanonicalKnowledgeModel as _Model
    from numeria_forge.semantics.ontology import RelationshipOntology as _Ontology

    # v0.26.0: `plan()` takes only a `KnowledgeQuery` now, not a raw
    # `Canon` -- build one over an empty Canon (no grade-bands.yaml,
    # no ontology file on disk) the same way
    # `tests/packaging/test_selector.py`'s `_query` helper does.
    empty_canon = Canon(root=tmp_path)
    empty_ontology = _Ontology(
        path=tmp_path / "unused", version="1.0.0", status="CANON", types={}
    )
    query = _Model.build(empty_canon, empty_ontology).query
    planner = CurriculumPlanner()

    plan = planner.plan(query, topological_order=(), target_grade_band="Early")

    assert plan.success
    assert any(d.code == "curriculum.grade-band-catalog-error" for d in plan.warnings)
