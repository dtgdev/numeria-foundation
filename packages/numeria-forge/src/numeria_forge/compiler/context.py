from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from numeria_forge.diagnostics import Diagnostic
from numeria_forge.diagnostics import Severity as DiagnosticSeverity
from numeria_forge.domain.artifacts import ArtifactCollection
from numeria_forge.compiler.timing import StageTiming
from numeria_forge.domain.canon.validation.report import ValidatorSummary
from numeria_forge.publishing import PublishResult


@dataclass(slots=True)
class CompilerContext:
    """Shared mutable state passed through the compiler pipeline."""

    project_root: Path

    source_directory: Path | None = None

    project: Any | None = None

    manifest: Any | None = None

    loaded_canon: Any | None = None

    artifact_registry: Any | None = None

    artifacts: ArtifactCollection = field(default_factory=ArtifactCollection)

    canon: dict[str, Any] = field(default_factory=dict)

    characters: list[Any] = field(default_factory=list)

    metadata: dict[str, Any] = field(default_factory=dict)

    output_directory: Path | None = None

    build_directory: Path | None = None

    diagnostics: list[Diagnostic] = field(default_factory=list)

    # Populated by ValidateCanonStage (v0.35.0 -- "Diagnostics"): one
    # ValidatorSummary per Canon validator that ran this compile,
    # mirroring what CanonValidationReport (the `forge validate` path)
    # has had since v0.21.0 -- the per-validator/per-category
    # breakdown a flat `diagnostics` list can't answer on its own.
    # Empty until ValidateCanonStage runs; empty forever for a
    # compile that never reaches it.
    validator_summaries: list[ValidatorSummary] = field(default_factory=list)

    generated_assets: list[Any] = field(default_factory=list)

    published_assets: list[PublishResult] = field(default_factory=list)

    # Populated by DependencyGraphStage / TopologicalOrderStage
    # (v0.15.0). Typed loosely (Any / bare tuple), matching
    # `loaded_canon`'s existing style, rather than importing
    # `numeria_forge.semantics.SemanticGraph` here -- CompilerContext
    # stays a plain data holder that doesn't need to know the concrete
    # shape of what each stage produces.
    semantic_graph: Any | None = None

    topological_order: tuple[str, ...] = ()

    # Populated by BuildKnowledgeModelStage (v0.16.0). Typed loosely
    # for the same reason as `semantic_graph` above -- see
    # `numeria_forge.knowledge.CanonicalKnowledgeModel` for the
    # concrete shape.
    knowledge_model: Any | None = None

    # Populated by PublishPackagesStage (v0.23.0 -- "Multi-Package
    # Publishing"). One `packaging.result.PackageResult` per package
    # declared in `numeria.yaml`'s `publishing.packages` block --
    # empty when none are declared. Typed loosely for the same reason
    # as `semantic_graph`/`knowledge_model` above.
    published_packages: tuple[Any, ...] = ()

    # Populated by FoundationCompiler.compile() when called with
    # `incremental=True` (v0.27.0 -- "Incremental Compilation"). None
    # means "no filtering" -- every entity-producing stage
    # (GenerateMissingAssetsStage, CompileLessonsStage) generates
    # output for every entity, exactly like every compile before
    # v0.27.0. A `frozenset[str]` means "only regenerate output for
    # entities whose id is in this set" -- everything else is left
    # untouched on disk. Diagnostics are never gated on this: stages
    # still resolve/validate every entity regardless, so a compile's
    # reported diagnostics are always complete -- only the
    # (potentially expensive) render-and-write step is skipped for
    # entities not in this set. See `numeria_forge.compiler.incremental`.
    incremental_affected_entity_ids: frozenset[str] | None = None

    # Populated by GenerateMissingAssetsStage / CompileLessonsStage /
    # CompileCurriculumStage as they queue artifacts into
    # `generated_assets` (v0.34.0 -- "Incremental Compilation
    # Completion"). Maps entity id (or, for CompileCurriculumStage's
    # whole-band artifacts, a `GRADE_BAND_PSEUDO_ID_PREFIX`-prefixed
    # pseudo-id -- see `numeria_forge.compiler.incremental`) to every
    # build/-relative destination path produced for it this run. Used
    # by `FoundationCompiler` to build the next `IncrementalState` via
    # `finalize_incremental_state`, so a future compile can find and
    # delete an entity's stale output after it's removed. Always
    # populated during generation, even on a non-incremental compile --
    # cheap to collect and it's what makes the *next* compile able to
    # go incremental with a complete destinations baseline.
    entity_destinations: dict[str, list[str]] = field(default_factory=dict)

    # Populated by FoundationCompiler.compile() (v0.28.0 -- "Extension
    # System"): the names of every extension that was successfully
    # discovered/registered for this compile, in the order
    # ExtensionManager reports them (sorted by name). Empty when no
    # extensions are installed or `discover_extensions=False` -- the
    # common case for every Foundation today, matching every other
    # opt-in feature this session has added.
    loaded_extensions: tuple[str, ...] = ()

    # Populated by every top-level stage call (v0.36.0 -- "Build
    # Reports"), via `numeria_forge.compiler.timing.execute_timed()`.
    # One `StageTiming` per `CompilerStage.execute()` call, in
    # execution order -- the per-stage breakdown `duration_seconds`
    # (v0.19.0, compile-wide only) could never answer. Also collects
    # `extra_stages`/extension-contributed stages that run against
    # this same context (see `Compiler.compile()`), but not stages run
    # against a *different* `CompilerContext` (the legacy
    # per-manifest.yaml package pipeline builds its own child
    # context per workspace package -- its timings land on that
    # child, not here).
    stage_timings: list[StageTiming] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.source_directory is None:
            self.source_directory = self.project_root

    @property
    def success(self) -> bool:
        """True when no diagnostic recorded on this context is an error."""

        return not any(self._is_error(d) for d in self.diagnostics)

    @staticmethod
    def _is_error(diagnostic: Diagnostic) -> bool:
        severity = diagnostic.severity

        if isinstance(severity, DiagnosticSeverity):
            return severity is DiagnosticSeverity.ERROR

        return str(severity).lower() == "error"
