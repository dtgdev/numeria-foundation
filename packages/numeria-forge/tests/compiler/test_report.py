from pathlib import Path

from numeria_forge.compiler.context import CompilerContext
from numeria_forge.compiler.diagnostic import Diagnostic
from numeria_forge.compiler.report import CompilationReport
from numeria_forge.compiler.timing import StageTiming
from numeria_forge.domain.canon import Canon, CanonEntity
from numeria_forge.knowledge.statistics import GraphStatistics
from numeria_forge.publishing import PublishResult


def test_report_success() -> None:
    report = CompilationReport()

    assert report.success


def test_graph_statistics_defaults_to_none() -> None:
    report = CompilationReport()

    assert report.graph_statistics is None
    assert report.to_dict()["graph_statistics"] is None


def test_graph_statistics_appear_in_to_dict_when_present() -> None:
    stats = GraphStatistics(
        node_count=3, edge_count=2, edge_type_counts={"REQUIRES": 2},
        orphaned_node_count=1, acyclic_relationship_types=("REQUIRES",),
    )
    report = CompilationReport(graph_statistics=stats)

    assert report.to_dict()["graph_statistics"] == stats.to_dict()


def test_graph_statistics_appear_in_the_human_readable_summary() -> None:
    stats = GraphStatistics(node_count=3, edge_count=2, orphaned_node_count=1)
    report = CompilationReport(graph_statistics=stats)

    summary = report.format_human_readable()

    assert "Knowledge graph: 3 node(s), 2 edge(s), 1 orphaned entity." in summary


def test_report_failure() -> None:
    report = CompilationReport(
        diagnostics=[
            Diagnostic(
                severity="error",
                code="ERR001",
                message="Boom",
            )
        ]
    )

    assert not report.success


def _entity(entity_id: str, entity_type: str) -> CanonEntity:
    return CanonEntity(
        id=entity_id,
        type=entity_type,
        source_path=Path(f"knowledge/x/{entity_id}/entity.yaml"),
        data={},
    )


def _relationship_entity(entity_id: str, entity_type: str) -> CanonEntity:
    # Canon.is_relationship is keyed off the source_path's directory
    # (`RELATIONSHIPS_DIRECTORY_NAME in source_path.parts`), not the
    # entity's `type` string -- match the real convention here.
    return CanonEntity(
        id=entity_id,
        type=entity_type,
        source_path=Path(f"knowledge/relationships/{entity_id}/entity.yaml"),
        data={},
    )


def test_duration_seconds_defaults_to_none_and_is_passed_through() -> None:
    assert CompilationReport().duration_seconds is None

    report = CompilationReport(duration_seconds=1.5)
    assert report.duration_seconds == 1.5
    assert report.to_dict()["duration_seconds"] == 1.5


def test_duration_appears_in_the_human_readable_summary() -> None:
    report = CompilationReport(duration_seconds=1.75)

    assert "in 1.75s" in report.format_human_readable()


def test_no_duration_omits_the_duration_phrase() -> None:
    report = CompilationReport()

    summary = report.format_human_readable()
    assert "Compiled 0 stage(s): " in summary
    assert " in " not in summary.splitlines()[0]


def test_from_context_computes_entity_counts_and_relationship_count(
    tmp_path: Path,
) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-CHR-000001"] = _entity("NUM-CHR-000001", "Character")
    canon.entities["NUM-CHR-000002"] = _entity("NUM-CHR-000002", "Character")
    canon.entities["NUM-CON-000001"] = _entity("NUM-CON-000001", "Concept")
    canon.entities["NUM-REL-000001"] = _relationship_entity("NUM-REL-000001", "REQUIRES")

    context = CompilerContext(project_root=tmp_path)
    context.loaded_canon = canon

    report = CompilationReport.from_context(context)

    assert report.entity_counts == {"Character": 2, "Concept": 1}
    assert report.relationship_count == 1
    assert report.to_dict()["entity_counts"] == {"Character": 2, "Concept": 1}
    assert report.to_dict()["relationship_count"] == 1


def test_from_context_with_no_loaded_canon_reports_empty_counts(
    tmp_path: Path,
) -> None:
    context = CompilerContext(project_root=tmp_path)

    report = CompilationReport.from_context(context)

    assert report.entity_counts == {}
    assert report.relationship_count == 0


def test_from_context_computes_published_by_format(tmp_path: Path) -> None:
    context = CompilerContext(project_root=tmp_path)
    context.published_assets = [
        PublishResult(publisher="p", path=tmp_path / "a.yaml", media_type="yaml"),
        PublishResult(publisher="p", path=tmp_path / "b.yaml", media_type="yaml"),
        PublishResult(publisher="p", path=tmp_path / "c.md", media_type="markdown"),
    ]

    report = CompilationReport.from_context(context)

    assert report.published_by_format == {"markdown": 1, "yaml": 2}


def test_entity_counts_and_published_by_format_appear_in_human_readable(
    tmp_path: Path,
) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-CHR-000001"] = _entity("NUM-CHR-000001", "Character")

    context = CompilerContext(project_root=tmp_path)
    context.loaded_canon = canon
    context.published_assets = [
        PublishResult(publisher="p", path=tmp_path / "a.yaml", media_type="yaml"),
    ]

    report = CompilationReport.from_context(context)
    summary = report.format_human_readable()

    assert "Canon: 1 Character, 0 relationship(s)." in summary
    assert "Published: 1 yaml." in summary


# v0.23.0 -- "Multi-Package Publishing": `packages`/`provenance` on
# `CompilationReport`, and the `"schema"` key in `to_dict()`.

from numeria_forge.packaging.record import ArtifactRecord, CompilationProvenance
from numeria_forge.packaging.result import PackageResult


def test_report_schema_key() -> None:
    report = CompilationReport()

    assert report.to_dict()["schema"] == "numeria.compile-report.v1"


def test_packages_default_to_empty_and_appear_in_to_dict() -> None:
    report = CompilationReport()

    assert report.packages == ()
    assert report.to_dict()["packages"] == []


def test_provenance_defaults_to_none_and_appears_in_to_dict() -> None:
    report = CompilationReport()

    assert report.provenance is None
    assert report.to_dict()["provenance"] is None


def test_provenance_round_trips_through_to_dict() -> None:
    provenance = CompilationProvenance(
        project_name="Fixture",
        project_version="1.0.0",
        forge_version="0.1.0",
        schema_version="1.0",
        compilation_id="abc-123",
        compiled_at="2026-07-23T00:00:00+00:00",
    )
    report = CompilationReport(provenance=provenance)

    assert report.to_dict()["provenance"] == provenance.to_dict()


def test_package_results_appear_in_to_dict_with_full_artifact_detail() -> None:
    artifact = ArtifactRecord(
        package_name="canon",
        package_version="1.0.0",
        publisher_name="package-entity-yaml",
        publisher_version="1.0.0",
        source_objects=(),
        path=Path("canon/A.yaml"),
        media_type="application/yaml",
        byte_size=42,
        checksum="deadbeef",
        status="success",
    )
    package_result = PackageResult(
        name="canon", version="1.0.0", status="success", artifacts=(artifact,)
    )
    report = CompilationReport(packages=(package_result,))

    data = report.to_dict()
    assert data["packages"][0]["name"] == "canon"
    assert data["packages"][0]["status"] == "success"
    assert data["packages"][0]["artifacts"][0]["checksum"] == "deadbeef"


def test_package_results_appear_in_the_human_readable_summary() -> None:
    package_result = PackageResult(name="canon", version="1.0.0", status="success")
    report = CompilationReport(packages=(package_result,))

    summary = report.format_human_readable()

    assert "canon v1.0.0: success (0 artifact(s))" in summary


def test_from_context_pulls_packages_from_published_packages(tmp_path: Path) -> None:
    package_result = PackageResult(name="canon", version="1.0.0", status="success")
    context = CompilerContext(project_root=tmp_path)
    context.published_packages = (package_result,)

    report = CompilationReport.from_context(context)

    assert report.packages == (package_result,)


def test_from_context_attaches_the_provenance_it_is_given(tmp_path: Path) -> None:
    provenance = CompilationProvenance(
        project_name="Fixture", project_version="1.0.0", forge_version="0.1.0",
        schema_version="1.0", compilation_id="id-1", compiled_at="t",
    )
    context = CompilerContext(project_root=tmp_path)

    report = CompilationReport.from_context(context, provenance=provenance)

    assert report.provenance is provenance


# v0.36.0 -- "Build Reports": stage_timings/published_artifacts on
# CompilationReport.

def test_stage_timings_default_to_empty() -> None:
    report = CompilationReport()

    assert report.stage_timings == ()
    assert report.to_dict()["stage_timings"] == []


def test_from_context_carries_stage_timings(tmp_path: Path) -> None:
    context = CompilerContext(project_root=tmp_path)
    context.stage_timings = [
        StageTiming(name="LoadCanonStage", duration_seconds=0.01),
        StageTiming(name="ValidateCanonStage", duration_seconds=0.02),
    ]

    report = CompilationReport.from_context(context)

    assert report.stage_timings == (
        StageTiming(name="LoadCanonStage", duration_seconds=0.01),
        StageTiming(name="ValidateCanonStage", duration_seconds=0.02),
    )
    assert report.to_dict()["stage_timings"] == [
        {"name": "LoadCanonStage", "duration_seconds": 0.01, "metrics": {}},
        {"name": "ValidateCanonStage", "duration_seconds": 0.02, "metrics": {}},
    ]


def test_stage_timings_appear_in_human_readable_sorted_slowest_first() -> None:
    report = CompilationReport(
        stage_timings=(
            StageTiming(name="Fast", duration_seconds=0.001),
            StageTiming(name="Slow", duration_seconds=0.5),
        ),
    )

    summary = report.format_human_readable()
    slow_index = summary.index("Slow")
    fast_index = summary.index("Fast")

    assert "Stage timings:" in summary
    assert slow_index < fast_index


def test_no_stage_timings_omits_the_stage_timings_section() -> None:
    report = CompilationReport()

    assert "Stage timings:" not in report.format_human_readable()


def test_published_artifacts_default_to_empty() -> None:
    report = CompilationReport()

    assert report.published_artifacts == ()
    assert report.to_dict()["published_artifacts"] == []


def test_from_context_carries_published_artifacts_sorted_by_path(
    tmp_path: Path,
) -> None:
    context = CompilerContext(project_root=tmp_path)
    context.published_assets = [
        PublishResult(publisher="p", path=tmp_path / "z.yaml", media_type="yaml"),
        PublishResult(publisher="p", path=tmp_path / "a.yaml", media_type="yaml"),
    ]

    report = CompilationReport.from_context(context)

    assert [a.path.name for a in report.published_artifacts] == ["a.yaml", "z.yaml"]
    assert report.to_dict()["published_artifacts"] == [
        {"publisher": "p", "path": str(tmp_path / "a.yaml"), "media_type": "yaml"},
        {"publisher": "p", "path": str(tmp_path / "z.yaml"), "media_type": "yaml"},
    ]


def test_published_artifacts_do_not_appear_in_human_readable(tmp_path: Path) -> None:
    """Deliberately JSON-only (like package artifact detail) -- a
    manifest can have hundreds of entries, which would clutter the
    terminal summary; published_by_format already covers the
    human-readable count."""

    report = CompilationReport(
        published_artifacts=(
            PublishResult(publisher="p", path=tmp_path / "a.yaml", media_type="yaml"),
        ),
    )

    assert "a.yaml" not in report.format_human_readable()
