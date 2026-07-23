import json
from pathlib import Path

from numeria_forge.domain.canon.validation import CanonDiagnostic, CanonSeverity
from numeria_forge.domain.canon.validation.report import (
    CanonValidationReport,
    ValidatorSummary,
)


def test_empty_report_is_successful() -> None:
    report = CanonValidationReport(
        knowledge_root=Path("knowledge"), entity_count=3, diagnostics=()
    )

    assert report.success is True
    assert report.errors == ()
    assert report.warnings == ()
    assert "internally consistent" in report.format_human_readable()


def test_report_with_only_warnings_is_still_successful() -> None:
    report = CanonValidationReport(
        knowledge_root=Path("knowledge"),
        entity_count=1,
        diagnostics=(
            CanonDiagnostic(
                severity=CanonSeverity.WARNING, code="x", message="a warning"
            ),
        ),
    )

    assert report.success is True
    assert len(report.warnings) == 1
    assert len(report.errors) == 0


def test_report_with_an_error_fails() -> None:
    report = CanonValidationReport(
        knowledge_root=Path("knowledge"),
        entity_count=1,
        diagnostics=(
            CanonDiagnostic(
                severity=CanonSeverity.ERROR,
                code="x",
                message="an error",
                location=Path("knowledge/x/entity.yaml"),
            ),
        ),
    )

    assert report.success is False
    assert len(report.errors) == 1

    human = report.format_human_readable()
    assert "[ERROR] x: an error" in human
    assert "NOT internally consistent" in human


def test_to_json_round_trips() -> None:
    report = CanonValidationReport(
        knowledge_root=Path("knowledge"),
        entity_count=2,
        diagnostics=(
            CanonDiagnostic(
                severity=CanonSeverity.ERROR,
                code="canon.naming",
                message="bad id",
                location=Path("knowledge/x/entity.yaml"),
            ),
        ),
    )

    data = json.loads(report.to_json())

    assert data["success"] is False
    assert data["entity_count"] == 2
    assert data["error_count"] == 1
    assert data["warning_count"] == 0
    assert data["diagnostics"][0]["code"] == "canon.naming"
    assert data["diagnostics"][0]["location"] == "knowledge/x/entity.yaml"


def test_validator_summaries_default_to_empty() -> None:
    report = CanonValidationReport(
        knowledge_root=Path("knowledge"), entity_count=0, diagnostics=()
    )

    assert report.validator_summaries == ()
    assert report.to_dict()["validators"] == []
    assert report.category_summary() == {}


def test_category_summary_aggregates_by_category() -> None:
    report = CanonValidationReport(
        knowledge_root=Path("knowledge"),
        entity_count=0,
        diagnostics=(),
        validator_summaries=(
            ValidatorSummary(
                id="a", name="A", category="structural",
                error_count=1, warning_count=0,
            ),
            ValidatorSummary(
                id="b", name="B", category="structural",
                error_count=0, warning_count=2,
            ),
            ValidatorSummary(
                id="c", name="C", category="creative",
                error_count=0, warning_count=1,
            ),
        ),
    )

    assert report.category_summary() == {
        "structural": {"error_count": 1, "warning_count": 2},
        "creative": {"error_count": 0, "warning_count": 1},
    }


def test_to_dict_includes_validators_and_categories() -> None:
    report = CanonValidationReport(
        knowledge_root=Path("knowledge"),
        entity_count=0,
        diagnostics=(),
        validator_summaries=(
            ValidatorSummary(
                id="canon.schema", name="Entity Schema", category="structural",
                error_count=0, warning_count=0,
            ),
        ),
    )

    data = report.to_dict()

    assert data["validators"] == [
        {
            "id": "canon.schema",
            "name": "Entity Schema",
            "category": "structural",
            "error_count": 0,
            "warning_count": 0,
        }
    ]
    assert data["categories"] == {
        "structural": {"error_count": 0, "warning_count": 0}
    }
