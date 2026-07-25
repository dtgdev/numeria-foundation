from __future__ import annotations

import json
from pathlib import Path

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.build_reports import (
    write_validation_reports,
)
from numeria_forge.domain.canon.validation.report import CanonValidationReport


def _report(diagnostics: tuple[Diagnostic, ...] = ()) -> CanonValidationReport:
    return CanonValidationReport(
        knowledge_root=Path("knowledge"),
        entity_count=3,
        diagnostics=diagnostics,
    )


def test_writes_three_files(tmp_path: Path) -> None:
    write_validation_reports(tmp_path / "build", _report())

    reports_directory = tmp_path / "build" / "reports"
    assert (reports_directory / "validate.json").exists()
    assert (reports_directory / "validate-diagnostics.json").exists()
    assert (reports_directory / "validate-diagnostics.md").exists()


def test_does_not_collide_with_compile_report_filenames(tmp_path: Path) -> None:
    build_directory = tmp_path / "build"
    reports_directory = build_directory / "reports"
    reports_directory.mkdir(parents=True)
    (reports_directory / "compile.json").write_text("compile-report", encoding="utf-8")
    (reports_directory / "diagnostics.json").write_text("compile-diagnostics", encoding="utf-8")
    (reports_directory / "diagnostics.md").write_text("compile-diagnostics-md", encoding="utf-8")

    write_validation_reports(build_directory, _report())

    assert (reports_directory / "compile.json").read_text(encoding="utf-8") == "compile-report"
    assert (
        reports_directory / "diagnostics.json"
    ).read_text(encoding="utf-8") == "compile-diagnostics"
    assert (
        reports_directory / "diagnostics.md"
    ).read_text(encoding="utf-8") == "compile-diagnostics-md"


def test_validate_json_matches_report_to_dict(tmp_path: Path) -> None:
    diagnostic = Diagnostic(severity=Severity.WARNING, code="x.y", message="hi")
    report = _report((diagnostic,))

    write_validation_reports(tmp_path / "build", report)

    written = json.loads(
        (tmp_path / "build" / "reports" / "validate.json").read_text(encoding="utf-8")
    )
    assert written == report.to_dict()


def test_diagnostics_markdown_reports_no_diagnostics(tmp_path: Path) -> None:
    write_validation_reports(tmp_path / "build", _report())

    content = (
        tmp_path / "build" / "reports" / "validate-diagnostics.md"
    ).read_text(encoding="utf-8")
    assert "No diagnostics." in content


# v0.36.0 -- "Build Reports": validate-diagnostics.md sorted the same
# way compiler/build_reports.py's diagnostics.md is.

def test_validate_diagnostics_md_sorts_errors_before_warnings(
    tmp_path: Path,
) -> None:
    report = _report(
        diagnostics=(
            Diagnostic(
                severity=Severity.WARNING,
                code="canon.identity",
                message="a warning, written first",
            ),
            Diagnostic(
                severity=Severity.ERROR,
                code="canon.schema",
                message="an error, written second",
            ),
        ),
    )

    write_validation_reports(tmp_path / "build", report)

    markdown = (
        tmp_path / "build" / "reports" / "validate-diagnostics.md"
    ).read_text()
    error_index = markdown.index("an error, written second")
    warning_index = markdown.index("a warning, written first")
    assert error_index < warning_index
