from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field

from numeria_forge.compiler.context import CompilerContext
from numeria_forge.compiler.timing import StageTiming
from numeria_forge.diagnostics import Diagnostic
from numeria_forge.diagnostics import Severity as DiagnosticSeverity
from numeria_forge.domain.canon.validation.report import (
    ValidatorSummary,
    format_validator_breakdown,
    sorted_diagnostics_for_display,
)
from numeria_forge.knowledge.statistics import GraphStatistics
from numeria_forge.packaging.record import CompilationProvenance
from numeria_forge.packaging.result import PackageResult
from numeria_forge.publishing import PublishResult

#: v0.42.0 -- "Stage Metrics" formatting helpers for
#: `CompilationReport.format_human_readable()`. Deliberately simple,
#: convention-based rendering rather than each stage supplying its own
#: formatter -- every metric a stage reports is a plain int, float, or
#: str (see `CompilerContext.last_stage_metrics`), and a small,
#: predictable set of naming/typing conventions (a `_rate` suffix
#: means "0.0-1.0, render as a percentage"; an int gets thousands
#: separators; anything else renders via `str()`) covers every metric
#: this version actually reports without needing a richer type.


def _format_metric_key(key: str) -> str:
    return key.replace("_", " ")


def _format_metric_value(key: str, value: int | float | str) -> str:
    if key.endswith("_rate") and isinstance(value, float):
        return f"{value * 100:.1f}%"

    if isinstance(value, bool):
        return str(value)

    if isinstance(value, int):
        return f"{value:,}"

    if isinstance(value, float):
        return f"{value:.3f}"

    return str(value)


@dataclass(slots=True, frozen=True)
class CompilationReport:
    """Summary of a Forge compilation."""

    #: v0.23.0 -- matches the spec's "Recommended report shape"
    #: (section 8): `{"schema": "numeria.compile-report.v1", ...}`.
    REPORT_SCHEMA = "numeria.compile-report.v1"

    stages_executed: int = 0

    characters_processed: int = 0

    assets_published: int = 0

    generated_assets: int = 0

    diagnostics: list[Diagnostic] = field(default_factory=list)

    # v0.17.0: populated from context.knowledge_model when present.
    # None (not an all-zero GraphStatistics) when compilation never
    # reached BuildKnowledgeModelStage, so a caller can tell "no graph
    # was built" apart from "the graph was empty."
    graph_statistics: GraphStatistics | None = None

    # v0.19.0 -- "Compiler Hardening": observability additions. None of
    # these change what a compile *does*; they only report more about
    # what it did.

    # Wall-clock time for the whole FoundationCompiler.compile() call,
    # measured by the caller (see foundation_compiler.py) and passed
    # in here rather than timed internally -- CompilationReport stays
    # a plain summary object with no side effects of its own.
    duration_seconds: float | None = None

    # Non-relationship Canon entities grouped by type (Character,
    # Concept, Scene, ...), from context.loaded_canon. Deliberately
    # generic rather than hardcoding a fixed set of categories --
    # "Story" has no literal Canon entity type (see
    # GenerateMissingAssetsStage's note on this), so a report that
    # hardcoded "Stories" would either always read zero or silently
    # mean something else (Scene/Book). Whatever types actually exist
    # in the Canon show up here, nothing invented.
    entity_counts: dict[str, int] = field(default_factory=dict)

    # Total relationship entities (REQUIRES, FOLLOWS_SCENE, ... all
    # combined) -- one flat count, not broken down by predicate, to
    # match the intended report shape (a per-predicate breakdown is
    # already available via graph_statistics.edge_type_counts).
    relationship_count: int = 0

    # Published assets grouped by PublishResult.media_type (e.g.
    # "yaml", "markdown", "json"), from context.published_assets.
    published_by_format: dict[str, int] = field(default_factory=dict)

    # v0.23.0 -- Multi-Package Publishing. One `PackageResult` per
    # package declared in numeria.yaml's `publishing.packages` block
    # (empty when none are declared -- see PublishPackagesStage).
    packages: tuple[PackageResult, ...] = ()

    # v0.23.0 -- compile-wide provenance (project/forge/schema
    # versions, a fresh compilation_id/compiled_at pair). Always
    # populated by FoundationCompiler regardless of whether any
    # packages are declared, since it describes the compile itself,
    # not specifically the packaging feature. See
    # `packaging.record.CompilationProvenance`'s docstring for why
    # this lives once here instead of being repeated on every
    # `ArtifactRecord`.
    provenance: CompilationProvenance | None = None

    # v0.27.0 -- "Incremental Compilation". `incremental` is True only
    # when this compile actually filtered entity regeneration (i.e.
    # `context.incremental_affected_entity_ids` was not None --
    # `FoundationCompiler.compile(incremental=True)` found a usable
    # previous state to diff against). `affected_entity_count` is the
    # size of that set; None when `incremental` is False (nothing was
    # filtered, so the concept doesn't apply -- not "zero", which
    # would misleadingly suggest every entity was found unaffected).
    incremental: bool = False
    affected_entity_count: int | None = None

    # v0.35.0 -- "Diagnostics": one ValidatorSummary per Canon
    # validator that ran (populated from context.validator_summaries,
    # itself populated by ValidateCanonStage) -- the per-validator/
    # per-category breakdown CanonValidationReport (forge validate)
    # has had since v0.21.0, now also on the forge compile path.
    # Empty when ValidateCanonStage never ran (e.g. a report built by
    # hand in a test), same "nothing invented" pattern as
    # graph_statistics being None rather than a fabricated zero value.
    validator_summaries: tuple[ValidatorSummary, ...] = ()

    # v0.36.0 -- "Build Reports": one StageTiming per top-level
    # CompilerStage.execute() call this compile made, in execution
    # order. duration_seconds on each entry is real wall-clock time
    # (same non-determinism caveat as the report's own top-level
    # duration_seconds) -- but the set of stage *names* and their
    # *order* is exactly as deterministic as everything else this
    # compiler produces (Compiler Law #1), since the same Canon always
    # runs the same stages in the same order.
    stage_timings: tuple[StageTiming, ...] = ()

    # v0.36.0 -- "Build Reports": every PublishResult this compile
    # actually wrote to disk (from context.published_assets), sorted
    # by path for a stable, scannable manifest -- previously only
    # available as aggregate counts (published_by_format below), so a
    # caller wanting "which exact files changed this compile" had to
    # re-scan build/ by convention (see build_explorer_service.py)
    # instead of reading it off the report. Deliberately built from
    # published_assets (what actually landed on disk), not
    # generated_assets (what was queued before publishing) -- the
    # manifest describes the compile's real output, not its
    # intermediate state.
    published_artifacts: tuple[PublishResult, ...] = ()

    # v0.42.0 -- "Stage Metrics": how many build/ files
    # FoundationCompiler._invalidate_stale_artifacts actually deleted
    # this compile (from context.stale_artifacts_deleted) -- a count
    # of successful unlinks, not just how many were *candidates* for
    # deletion. 0 whenever incremental compilation isn't in play or
    # nothing needed deleting, matching the "0 means not applicable"
    # convention `incremental`/`affected_entity_count` already use.
    stale_artifacts_deleted: int = 0

    def category_summary(self) -> dict[str, dict[str, int]]:
        """`{category: {"error_count": N, "warning_count": N}}`, one
        entry per distinct category present in `validator_summaries`,
        in first-seen order. Mirrors
        `CanonValidationReport.category_summary()` -- see that
        docstring for why this lives per-summary rather than on
        `Diagnostic` itself."""

        summary: dict[str, dict[str, int]] = {}

        for validator_summary in self.validator_summaries:
            bucket = summary.setdefault(
                validator_summary.category, {"error_count": 0, "warning_count": 0}
            )
            bucket["error_count"] += validator_summary.error_count
            bucket["warning_count"] += validator_summary.warning_count

        return summary

    @property
    def errors(self) -> tuple[Diagnostic, ...]:
        return tuple(
            d for d in self.diagnostics if d.severity is DiagnosticSeverity.ERROR
        )

    @property
    def warnings(self) -> tuple[Diagnostic, ...]:
        return tuple(
            d for d in self.diagnostics if d.severity is DiagnosticSeverity.WARNING
        )

    @property
    def success(self) -> bool:
        return not any(self._is_error(d) for d in self.diagnostics)

    @staticmethod
    def _is_error(diagnostic: Diagnostic) -> bool:
        severity = diagnostic.severity

        if isinstance(severity, DiagnosticSeverity):
            return severity is DiagnosticSeverity.ERROR

        return str(severity).lower() == "error"

    @classmethod
    def from_context(
        cls,
        context: CompilerContext,
        stages_executed: int = 0,
        duration_seconds: float | None = None,
        provenance: CompilationProvenance | None = None,
    ) -> "CompilationReport":
        """Build a report by summarizing a compiled context."""

        knowledge_model = context.knowledge_model
        canon = context.loaded_canon

        entity_counts: dict[str, int] = {}
        relationship_count = 0

        if canon is not None:
            entity_counts = dict(
                sorted(Counter(e.type for e in canon.non_relationships()).items())
            )
            relationship_count = len(canon.relationships())

        published_by_format = dict(
            sorted(Counter(a.media_type for a in context.published_assets).items())
        )

        affected_ids = context.incremental_affected_entity_ids

        return cls(
            stages_executed=stages_executed,
            characters_processed=len(context.characters),
            assets_published=len(context.published_assets),
            generated_assets=len(context.generated_assets),
            diagnostics=list(context.diagnostics),
            graph_statistics=(
                GraphStatistics.from_model(knowledge_model)
                if knowledge_model is not None
                else None
            ),
            duration_seconds=duration_seconds,
            entity_counts=entity_counts,
            relationship_count=relationship_count,
            published_by_format=published_by_format,
            packages=tuple(context.published_packages),
            provenance=provenance,
            incremental=affected_ids is not None,
            affected_entity_count=(
                len(affected_ids) if affected_ids is not None else None
            ),
            validator_summaries=tuple(context.validator_summaries),
            stage_timings=tuple(context.stage_timings),
            published_artifacts=tuple(
                sorted(context.published_assets, key=lambda result: str(result.path))
            ),
            stale_artifacts_deleted=context.stale_artifacts_deleted,
        )

    def to_dict(self) -> dict:
        return {
            "schema": self.REPORT_SCHEMA,
            "success": self.success,
            "stages_executed": self.stages_executed,
            "duration_seconds": self.duration_seconds,
            "characters_processed": self.characters_processed,
            "assets_published": self.assets_published,
            "generated_assets": self.generated_assets,
            "entity_counts": self.entity_counts,
            "relationship_count": self.relationship_count,
            "published_by_format": self.published_by_format,
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "graph_statistics": (
                self.graph_statistics.to_dict()
                if self.graph_statistics is not None
                else None
            ),
            "diagnostics": [
                {
                    "severity": diagnostic.severity.value,
                    "code": diagnostic.code,
                    "message": diagnostic.message,
                    "location": (
                        str(diagnostic.location)
                        if diagnostic.location is not None
                        else None
                    ),
                }
                for diagnostic in self.diagnostics
            ],
            "packages": [package.to_dict() for package in self.packages],
            "provenance": (
                self.provenance.to_dict() if self.provenance is not None else None
            ),
            "incremental": self.incremental,
            "affected_entity_count": self.affected_entity_count,
            # v0.35.0 -- "Diagnostics": same shape as
            # CanonValidationReport.to_dict()'s "validators"/
            # "categories" keys.
            "validators": [
                {
                    "id": summary.id,
                    "name": summary.name,
                    "category": summary.category,
                    "error_count": summary.error_count,
                    "warning_count": summary.warning_count,
                }
                for summary in self.validator_summaries
            ],
            "categories": self.category_summary(),
            # v0.36.0 -- "Build Reports".
            "stage_timings": [
                {
                    "name": timing.name,
                    "duration_seconds": timing.duration_seconds,
                    # v0.42.0 -- "Stage Metrics".
                    "metrics": timing.metrics,
                }
                for timing in self.stage_timings
            ],
            "published_artifacts": [
                {
                    "publisher": artifact.publisher,
                    "path": str(artifact.path),
                    "media_type": artifact.media_type,
                }
                for artifact in self.published_artifacts
            ],
            # v0.42.0 -- "Stage Metrics".
            "stale_artifacts_deleted": self.stale_artifacts_deleted,
        }

    def to_json(self, *, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    def format_human_readable(self) -> str:
        duration = (
            f" in {self.duration_seconds:.2f}s"
            if self.duration_seconds is not None
            else ""
        )

        incremental_note = (
            f" (incremental: {self.affected_entity_count} entit"
            f"{'y' if self.affected_entity_count == 1 else 'ies'} affected)"
            if self.incremental
            else ""
        )

        lines = [
            f"Compiled {self.stages_executed} stage(s){duration}: "
            f"{self.characters_processed} character(s) processed, "
            f"{self.generated_assets} asset(s) generated, "
            f"{self.assets_published} asset(s) published{incremental_note}.",
        ]

        if self.entity_counts or self.relationship_count:
            counts = ", ".join(
                f"{count} {type_name}" for type_name, count in self.entity_counts.items()
            )
            lines.append(
                f"Canon: {counts}{', ' if counts else ''}"
                f"{self.relationship_count} relationship(s)."
            )

        if self.published_by_format:
            by_format = ", ".join(
                f"{count} {media_type}"
                for media_type, count in self.published_by_format.items()
            )
            lines.append(f"Published: {by_format}.")

        if self.graph_statistics is not None:
            stats = self.graph_statistics
            lines.append(
                f"Knowledge graph: {stats.node_count} node(s), "
                f"{stats.edge_count} edge(s), "
                f"{stats.orphaned_node_count} orphaned entit"
                f"{'y' if stats.orphaned_node_count == 1 else 'ies'}."
            )

        if self.stage_timings:
            lines.append("Stage timings:")
            for timing in sorted(
                self.stage_timings, key=lambda t: t.duration_seconds, reverse=True
            ):
                lines.append(f"  - {timing.name}: {timing.duration_seconds:.3f}s")
                # v0.42.0 -- "Stage Metrics": nested under the stage
                # that reported them, in the order each stage wrote
                # them (dicts preserve insertion order) -- not
                # alphabetized, so a stage can put its most-telling
                # metric first (e.g. LoadCanonStage's cache hit rate).
                for key, value in timing.metrics.items():
                    lines.append(
                        f"      {_format_metric_key(key)}: "
                        f"{_format_metric_value(key, value)}"
                    )

        if self.stale_artifacts_deleted:
            lines.append(
                f"Deleted {self.stale_artifacts_deleted} stale build "
                f"artifact(s)."
            )

        if self.packages:
            lines.append("Packages:")
            for package in self.packages:
                lines.append(
                    f"  - {package.name} v{package.version}: "
                    f"{package.status} ({len(package.artifacts)} artifact(s))"
                )

        lines.append("")

        if not self.diagnostics:
            lines.append("No diagnostics.")
        else:
            # v0.35.0 -- "Diagnostics": surface the per-validator
            # breakdown this report already computes, before the flat
            # diagnostics list -- previously only visible via --json,
            # and previously not computed at all on this report (only
            # on CanonValidationReport, the forge validate path).
            breakdown = format_validator_breakdown(self.validator_summaries)

            if breakdown:
                lines.extend(breakdown)
                lines.append("")

            for diagnostic in sorted_diagnostics_for_display(self.diagnostics):
                location = (
                    f" ({diagnostic.location})"
                    if diagnostic.location is not None
                    else ""
                )

                lines.append(
                    f"[{diagnostic.severity.value.upper()}] "
                    f"{diagnostic.code}: {diagnostic.message}{location}"
                )

            lines.append("")
            lines.append(
                f"{len(self.errors)} error(s), {len(self.warnings)} warning(s)."
            )

        lines.append("Build succeeded." if self.success else "Build failed.")

        return "\n".join(lines)
