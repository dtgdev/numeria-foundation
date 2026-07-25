"""Write the Canon Validation Report to `build/reports/` (v0.21.0).

Mirrors `compiler/build_reports.py:write_build_reports` exactly --
same three-file shape (a full report, a diagnostics-only slice, and a
human-readable Markdown rendering), same "overwrite unconditionally,
nothing hand-authored here to protect" reasoning. Kept as a separate
function (not a shared helper both call) because the two report types
(`CanonValidationReport`, `CompilationReport`) are structurally
similar but not the same type, and `forge validate` has no
`stages_executed`/`generated_assets`/`published_by_format` concept to
report -- collapsing them into one generic function would mean either
type-checking or duck-typing across two otherwise-unrelated report
classes for no real benefit.

Filenames are deliberately distinct from `write_build_reports`'s
(`validate.json`/`validate-diagnostics.json`/`validate-diagnostics.md`,
not `compile.json`/`diagnostics.json`/`diagnostics.md`) so running
`forge validate` against a Foundation that's also been `forge
compile`d never silently overwrites the compile report -- both can
coexist under the same `build/reports/` directory.
"""

from __future__ import annotations

import json
from pathlib import Path

from numeria_forge.domain.canon.validation.report import (
    CanonValidationReport,
    sorted_diagnostics_for_display,
)
from numeria_forge.infrastructure.repository import RepositoryWriter


def write_validation_reports(
    build_directory: Path,
    report: CanonValidationReport,
    writer: RepositoryWriter | None = None,
) -> None:
    writer = writer or RepositoryWriter()
    reports_directory = build_directory / "reports"

    report_dict = report.to_dict()

    writer.write(
        destination=reports_directory / "validate.json",
        content=json.dumps(report_dict, indent=2),
        overwrite=True,
    )

    diagnostics_dict = {
        "error_count": report_dict["error_count"],
        "warning_count": report_dict["warning_count"],
        "diagnostics": report_dict["diagnostics"],
    }

    writer.write(
        destination=reports_directory / "validate-diagnostics.json",
        content=json.dumps(diagnostics_dict, indent=2),
        overwrite=True,
    )

    writer.write(
        destination=reports_directory / "validate-diagnostics.md",
        content=_format_diagnostics_markdown(report),
        overwrite=True,
    )


def _format_diagnostics_markdown(report: CanonValidationReport) -> str:
    lines = ["# Validation Diagnostics", ""]

    if not report.diagnostics:
        lines.append("No diagnostics.")
        return "\n".join(lines) + "\n"

    lines.append(
        f"{len(report.errors)} error(s), {len(report.warnings)} warning(s)."
    )
    lines.append("")

    for diagnostic in sorted_diagnostics_for_display(report.diagnostics):
        location = (
            f" ({diagnostic.location})" if diagnostic.location is not None else ""
        )
        lines.append(
            f"- **[{diagnostic.severity.value.upper()}]** "
            f"`{diagnostic.code}`: {diagnostic.message}{location}"
        )

    return "\n".join(lines) + "\n"
