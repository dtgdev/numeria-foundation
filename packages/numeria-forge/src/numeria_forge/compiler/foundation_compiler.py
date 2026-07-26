"""Top-level orchestrator: numeria.yaml -> ... -> Compilation Report.

v0.28.0 -- "Extension System": discovers and registers installed
Forge extensions (`numeria_forge.extensions`) at the start of every
`compile()` call, then invokes their compiler hooks at six new
foundation-wide `HookPoint`s (`AFTER_LOAD_CANON`,
`AFTER_VALIDATE_CANON`, `AFTER_BUILD_KNOWLEDGE_MODEL`,
`BEFORE_GENERATE`, `AFTER_GENERATE`, `AFTER_COMPILE`) -- the pipeline
that actually matters for a real Foundation, as opposed to the six
legacy hook points named after the per-`manifest.yaml` pipeline, which
remain defined but unwired. One hook raising never fails an otherwise-
successful compile: it becomes an `extensions.hook-error` WARNING
diagnostic instead (`CompilerHookRegistry.run_collecting_errors`). See
`docs/architecture/EXTENSION_SYSTEM.md`.

v0.27.0 -- "Incremental Compilation": `compile(foundation_root,
incremental=True)` computes which entities actually need regenerating
(content-hash diff against the previous compile's persisted state,
expanded through the dependency graph -- see
`numeria_forge.compiler.incremental`) and threads that set through
`context.incremental_affected_entity_ids`, which
`GenerateMissingAssetsStage`/`CompileLessonsStage` use to skip
rewriting output for entities that didn't change and nothing that
changed points at. Default (`incremental=False`) is unchanged from
every prior version: full regeneration, every entity, every run.

Wires together the full pipeline:

    numeria.yaml
        |
        v
    Project Discovery      (FoundationLoader: manifest + workspaces)
        |
        v
    Load Canon              (LoadCanonStage)
        |
        v
    Schema / Relationship /
    Semantic Validation     (ValidateCanonStage -- ten CanonValidators)
        |
        v
    Dependency Graph         (DependencyGraphStage, v0.15.0)
        |
        v
    Topological Ordering     (TopologicalOrderStage, v0.15.0)
        |
        v
    Build Knowledge Model     (BuildKnowledgeModelStage, v0.16.0 --
                               wraps the Canon + SemanticGraph +
                               RelationshipOntology into one
                               CanonicalKnowledgeModel, queryable via
                               context.knowledge_model.query)
        |
        v
    Publish Knowledge Graph    (PublishKnowledgeGraphStage, v0.17.0 --
                               exports the graph to build/graph/
                               knowledge.{json,yaml,graphml})
        |
        v
    Generate Missing Assets   (GenerateMissingAssetsStage, v0.15.0 --
                               renders readme/character_card directly
                               from every Canon entity)
        |
        v
    Compile Lessons            (CompileLessonsStage, v0.20.0 --
                               resolves every Lesson entity's Concept /
                               LearningObjective / Scenes / Characters /
                               Activities / Assessments via
                               KnowledgeQuery and queues lesson.md /
                               teacher-guide.md / metadata.yaml)
        |
        v
    Compile Curriculum          (CompileCurriculumStage, v0.22.0 --
                               "Curriculum Compiler, scoped core";
                               discovers every distinct grade_band
                               among Lesson entities, sequences and
                               paces each into a CurriculumPlan via
                               CurriculumPlanner, and queues
                               curriculum-plan.md / .yaml per band)
        |
        v
    Publish                   (PublishGeneratedAssetsStage writes
                               those to build/canon|stories|lessons|
                               assessments/...; per-package manifest
                               output is published too, via
                               PublishArtifactsStage, next to each
                               manifest.yaml)
        |
        v
    Package                   (write_build_reports writes
                               build/reports/{compile.json,
                               diagnostics.json, diagnostics.md})
        |
        v
    Compilation Report

Canon loading, validation, graph-building, and ordering all run
foundation-wide, over every entity under `knowledge/`. Generation then
runs two ways: `GenerateMissingAssetsStage` renders default output
directly from every Canon entity (closing the gap that used to mean
"generation legitimately compiles zero packages against real
content"), and the pre-existing per-package pipeline
(`LoadManifestStage`/`RegisterBuiltinArtifactsStage`/
`RenderTemplatesStage`) still runs for every hand-authored
`manifest.yaml` found inside the declared workspaces. Both are
published to disk: generated assets under `build/`, package artifacts
next to their `manifest.yaml`.

There is no dedicated "website" output -- the target `build/` layout
sketches one, but nothing in this codebase generates a static site
today, and fabricating an empty `website/` directory would misrepresent
that as done. `Story` in the target layout is also not a literal Canon
entity type; `Scene` and `Book` (the closest narrative-adjacent types)
are routed to `build/stories/` -- see `GenerateMissingAssetsStage`.

v0.19.0 -- "Compiler Hardening": `FoundationCompiler` accepts an
`extra_stages` sequence, run (via the existing `Compiler` class --
already a generic ordered-stage runner; it's what the per-package
sub-pipeline below has always used) right after
`PublishKnowledgeGraphStage`, before the success-gated generation
block. This is the pipeline's extension point: a caller can register
additional analysis/publishing stages without editing this file, the
same way `LoadManifestStage`/`RegisterBuiltinArtifactsStage`/
`RenderTemplatesStage`/`PublishArtifactsStage` are already composed
through `Compiler` for each package. Deliberately not a rename of
`CompilerStage` to some `CompilerPass` concept, and not a new parallel
abstraction -- `Compiler` already *is* Forge's pass-runner; this just
uses it for the foundation-wide pipeline too, in the one place where
"more passes" was a real, concrete ask rather than a stylistic one.
See `docs/architecture/ADR-0008-compiler-hardening.md` for the
reasoning behind keeping the existing `Stage`/`Diagnostic`
vocabulary rather than adopting the `PassManager`/`CompilerPass`
naming a companion proposal sketched.
"""

from __future__ import annotations

import cProfile
import time
import uuid
from datetime import datetime, timezone
from importlib import resources
from pathlib import Path
from typing import Sequence

from numeria_forge import __version__
from numeria_forge.compiler.build_reports import write_build_reports
from numeria_forge.compiler.profiling import write_profile_report
from numeria_forge.diagnostics import Diagnostic
from numeria_forge.diagnostics import Severity as DiagnosticSeverity
from numeria_forge.compiler.compiler import Compiler
from numeria_forge.compiler.context import CompilerContext
from numeria_forge.compiler.foundation_result import FoundationCompilationResult
from numeria_forge.compiler.incremental import (
    STATE_FILENAME,
    IncrementalPlan,
    finalize_incremental_state,
    plan_incremental_compile,
    save_state,
)
from numeria_forge.extensions import (
    CompilerHookRegistry,
    Extension,
    ExtensionContext,
    ExtensionManager,
    ForgeRegistries,
    HookPoint,
)
from numeria_forge.compiler.report import CompilationReport
from numeria_forge.compiler.stage import CompilerStage
from numeria_forge.compiler.timing import execute_timed
from numeria_forge.packaging.record import CompilationProvenance
from numeria_forge.compiler.stages import (
    BuildKnowledgeModelStage,
    CompileBooksStage,
    CompileCurriculumStage,
    CompileReelsStage,
    CompileLessonsStage,
    DependencyGraphStage,
    GenerateMissingAssetsStage,
    LoadCanonStage,
    LoadManifestStage,
    PublishArtifactsStage,
    PublishGeneratedAssetsStage,
    PublishKnowledgeGraphStage,
    PublishPackagesStage,
    RegisterBuiltinArtifactsStage,
    RenderTemplatesStage,
    TopologicalOrderStage,
    ValidateCanonStage,
)
from numeria_forge.domain.validators import ValidatorRegistry
from numeria_forge.infrastructure.foundation_loader import FoundationLoader


class FoundationCompiler:
    """Compile an entire Numeria Foundation from its root `numeria.yaml`."""

    def __init__(
        self,
        validators: ValidatorRegistry | None = None,
        template_root: Path | None = None,
        loader: FoundationLoader | None = None,
        extra_stages: Sequence[CompilerStage] = (),
        extensions: Sequence[Extension] = (),
        discover_extensions: bool = True,
    ) -> None:
        self._validators = validators
        self._template_root = template_root
        self._loader = loader or FoundationLoader()
        self._extra_stages = tuple(extra_stages)
        # v0.28.0 -- "Extension System". `extensions` are registered
        # explicitly (mainly for tests/embedders that want a specific
        # extension without relying on what's installed in the
        # environment); `discover_extensions=True` (the default) also
        # auto-discovers anything installed under the
        # `numeria_forge.extensions` entry-point group
        # (`ExtensionLoader`/`importlib.metadata.entry_points`).
        self._explicit_extensions = tuple(extensions)
        self._discover_extensions = discover_extensions

    def compile(
        self,
        foundation_root: Path,
        *,
        incremental: bool = False,
        parallel: bool = False,
        cache: bool = False,
        profile: bool = False,
    ) -> FoundationCompilationResult:
        """Run the full pipeline. `profile=True` (v0.41.0 -- "Compiler
        Profiling") runs the entire call under `cProfile` and writes a
        function-level report to `build/reports/profile.txt`
        (`numeria_forge.compiler.profiling`) -- purely observational,
        never changes what gets built or what `CompilationReport`
        contains. See `docs/architecture/COMPILER_PROFILING.md`.
        """

        if not profile:
            return self._compile_impl(
                foundation_root,
                incremental=incremental,
                parallel=parallel,
                cache=cache,
            )

        profiler = cProfile.Profile()
        profiler.enable()
        try:
            result = self._compile_impl(
                foundation_root,
                incremental=incremental,
                parallel=parallel,
                cache=cache,
            )
        finally:
            # Always disabled, even if `_compile_impl` raises -- but a
            # raised exception means there's no `result.context` to
            # write a report against, so (matching every other report
            # this compiler writes) nothing is written for a compile
            # that didn't get far enough to produce one.
            profiler.disable()

        if result.context.build_directory is not None:
            write_profile_report(result.context.build_directory, profiler)

        return result

    def _compile_impl(
        self,
        foundation_root: Path,
        *,
        incremental: bool = False,
        parallel: bool = False,
        cache: bool = False,
    ) -> FoundationCompilationResult:
        started_at = time.perf_counter()

        manifest = self._loader.load(foundation_root)
        template_root = self._resolve_template_root(foundation_root)

        context = CompilerContext(
            project_root=foundation_root,
            source_directory=foundation_root,
            build_directory=foundation_root / "build",
        )

        compiler_hooks = self._register_extensions(context)

        stages_executed = 0

        execute_timed(
            context,
            LoadCanonStage(
                knowledge_root=manifest.knowledge_root,
                parallel=parallel,
                cache=cache,
            ),
        )
        stages_executed += 1
        self._run_hooks(compiler_hooks, HookPoint.AFTER_LOAD_CANON, context)

        execute_timed(context, ValidateCanonStage(validators=self._validators))
        stages_executed += 1
        self._run_hooks(compiler_hooks, HookPoint.AFTER_VALIDATE_CANON, context)

        execute_timed(context, DependencyGraphStage())
        stages_executed += 1

        execute_timed(context, TopologicalOrderStage())
        stages_executed += 1

        execute_timed(context, BuildKnowledgeModelStage())
        stages_executed += 1
        self._run_hooks(compiler_hooks, HookPoint.AFTER_BUILD_KNOWLEDGE_MODEL, context)

        execute_timed(context, PublishKnowledgeGraphStage())
        stages_executed += 1

        if self._extra_stages:
            Compiler(stages=list(self._extra_stages)).compile(context)
            stages_executed += len(self._extra_stages)

        package_results: list[CompilerContext] = []
        incremental_plan: IncrementalPlan | None = None

        if context.success:
            if incremental:
                incremental_plan = self._plan_incremental(context)
                context.incremental_affected_entity_ids = (
                    incremental_plan.affected_entity_ids
                    if incremental_plan is not None
                    else None
                )

                # v0.34.0 -- "Incremental Compilation Completion":
                # artifact invalidation. Delete build/ output that no
                # longer has an owner -- a removed entity's former
                # artifacts, or a vanished grade band's former
                # curriculum plan (see `_stale_destinations` in
                # `numeria_forge.compiler.incremental`). Best-effort,
                # same as every other incremental-compilation path:
                # a file that's already gone, or a permissions hiccup,
                # never turns a compile that would otherwise succeed
                # into a failure.
                if incremental_plan is not None:
                    self._invalidate_stale_artifacts(context, incremental_plan)

            self._run_hooks(compiler_hooks, HookPoint.BEFORE_GENERATE, context)

            execute_timed(context, GenerateMissingAssetsStage(template_root))
            stages_executed += 1

            # v0.20.0 -- Lesson Compiler. Resolves every Lesson
            # entity's dependency graph (Concept, LearningObjective,
            # Scenes/Characters, Activities, Assessments, prerequisite
            # Concepts) via KnowledgeQuery and queues lesson.md /
            # teacher-guide.md / metadata.yaml alongside whatever
            # GenerateMissingAssetsStage already queued. Gated the
            # same way GenerateMissingAssetsStage is -- an invalid
            # Canon never reaches lesson compilation.
            execute_timed(context, CompileLessonsStage(template_root))
            stages_executed += 1

            # v0.22.0 -- Curriculum Compiler (scoped core). Discovers
            # every distinct grade_band among Lesson entities and
            # compiles a sequenced, paced CurriculumPlan for each into
            # build/curriculum/<slug>/. Runs after CompileLessonsStage
            # since it operates on the same Lesson entities (though it
            # re-resolves each one independently via CurriculumPlanner
            # -- see numeria_forge.curriculum -- rather than reusing
            # CompileLessonsStage's already-resolved CompiledLessons,
            # which aren't threaded through context).
            execute_timed(context, CompileCurriculumStage())
            stages_executed += 1

            # v0.70.0 -- "Book Composition Pipeline". Compiles every
            # Book entity that has an ordered `page_ids` list into a
            # real HTML + PDF book under build/books/<book_id>/,
            # resolving each BookPage's Scene/SceneArtwork/
            # ArtworkTake/Narration/PageLayout references -- a page is
            # composition, never duplicated content. Runs after
            # CompileCurriculumStage (independent of it -- books don't
            # depend on curriculum/lesson output) and writes its own
            # binary output directly to disk (PDF bytes and copied
            # PNG assets can't go through context.generated_assets,
            # which is text-only).
            execute_timed(context, CompileBooksStage())
            stages_executed += 1

            # v0.75.0 -- "Reel Composition Pipeline". Runs right after
            # CompileBooksStage (see CompileReelsStage's own module
            # docstring for why): resolves every Reel entity's
            # underlying Book/BookPage/Scene/Narration graph (reusing
            # books.resolver.resolve_book(), not a second walk),
            # computes real per-frame timing from published voice
            # takes' own duration_seconds, and writes
            # build/reels/<id>/{reel.html,manifest.json,assets/}.
            execute_timed(context, CompileReelsStage())
            stages_executed += 1

            self._run_hooks(compiler_hooks, HookPoint.AFTER_GENERATE, context)

            execute_timed(context, PublishGeneratedAssetsStage())
            stages_executed += 1

            # v0.23.0 -- Multi-Package Publishing. Plans and runs
            # every package declared in numeria.yaml's
            # `publishing.packages` block against the already-loaded,
            # already-validated Canon -- a no-op when none are
            # declared (see PublishPackagesStage's module docstring).
            # Deliberately independent of, and does not replace, the
            # legacy per-manifest.yaml pipeline immediately below.
            execute_timed(
                context,
                PublishPackagesStage(
                    packages=manifest.publishing.packages,
                    output_root=manifest.publishing.output_root,
                    template_root=template_root,
                ),
            )
            stages_executed += 1

            package_compiler = Compiler(
                stages=[
                    LoadManifestStage(),
                    RegisterBuiltinArtifactsStage(),
                    RenderTemplatesStage(template_root),
                    PublishArtifactsStage(),
                ]
            )

            for workspace_root in manifest.package_workspaces:
                if not workspace_root.is_dir():
                    continue

                for manifest_path in sorted(
                    workspace_root.rglob("manifest.yaml")
                ):
                    package_directory = manifest_path.parent

                    package_results.append(
                        package_compiler.compile(package_directory)
                    )

                    stages_executed += package_compiler.stage_count

            # Persist this compile's state for the *next* incremental
            # compile to diff against -- only when this compile
            # actually succeeded end to end. A failed compile's
            # snapshot is never baselined: if it were, fixing the
            # error on the next run could be misread as "nothing
            # changed" for whatever was already broken before the fix.
            if (
                incremental
                and incremental_plan is not None
                and incremental_plan.current_state is not None
                and context.success
            ):
                # v0.34.0: persist the *post-generation* state --
                # `incremental_plan.current_state` alone only has
                # hashes/grade_bands (computed before generation ran);
                # `finalize_incremental_state` merges in what
                # generation actually produced
                # (`context.entity_destinations`) plus whatever
                # unaffected entities' destinations carried forward
                # unchanged from the previous state, so the *next*
                # incremental compile has a complete destinations
                # baseline to invalidate against.
                save_state(
                    context.build_directory / STATE_FILENAME,
                    finalize_incremental_state(
                        incremental_plan, context.entity_destinations
                    ),
                )

        # Fires regardless of context.success -- an extension may
        # want to react to a failed compile too (e.g. a notification
        # hook), and this is the last point at which a hook's
        # mutations to context.diagnostics/context.generated_assets
        # are still reflected in the CompilationReport built below.
        self._run_hooks(compiler_hooks, HookPoint.AFTER_COMPILE, context)

        duration_seconds = time.perf_counter() - started_at

        # v0.23.0 -- compile-wide provenance (section 8: "Required
        # provenance per artifact" -- project/forge/schema versions,
        # compilation identifier, timestamp). Built once per compile,
        # regardless of whether any packages are declared, since it
        # describes the compile itself. `compilation_id`/`compiled_at`
        # are deliberately excluded from any determinism comparison --
        # see `CompilationProvenance`'s own docstring.
        provenance = CompilationProvenance(
            project_name=manifest.metadata.name,
            project_version=manifest.metadata.version,
            forge_version=__version__,
            schema_version=manifest.schema_version,
            compilation_id=str(uuid.uuid4()),
            compiled_at=datetime.now(timezone.utc).isoformat(),
        )

        report = CompilationReport.from_context(
            context,
            stages_executed=stages_executed,
            duration_seconds=duration_seconds,
            provenance=provenance,
        )

        # "Package": write the Compilation Report to build/reports/
        # before returning it, matching Publish -> Package ->
        # Compilation Report in the target pipeline. Written even when
        # the Canon was invalid (context.success is False) -- that's
        # exactly when build/reports/diagnostics.md is most useful.
        write_build_reports(context.build_directory, report)

        return FoundationCompilationResult(
            context=context,
            report=report,
            package_results=tuple(package_results),
        )

    def _register_extensions(self, context: CompilerContext) -> CompilerHookRegistry:
        """Discover/register this compile's extensions and return the
        `CompilerHookRegistry` they populated (v0.28.0 -- "Extension
        System"). A fresh `ForgeRegistries`/`ExtensionManager` every
        call -- extensions are re-discovered per `compile()` call
        rather than cached on `self`, since what's installed in the
        environment could change between two calls on a long-lived
        `FoundationCompiler` instance (e.g. a test process that
        installs a package mid-run).

        Best-effort: a broken extension's `register()` (or a broken
        `ExtensionLoader.discover()`/entry-point load) becomes a
        `extensions.registration-error` WARNING diagnostic rather than
        crashing a compile that would otherwise succeed -- matching
        the same fail-open philosophy `_plan_incremental` and every
        other optional-input path in this pipeline already follows.
        Whatever registered successfully before the failure still
        runs; this only stops *further* registration attempts.
        """

        registries = ForgeRegistries()
        extension_context = ExtensionContext(registries=registries)
        manager = ExtensionManager()

        try:
            for extension in self._explicit_extensions:
                manager.register(extension, extension_context)

            if self._discover_extensions:
                manager.load_installed(extension_context)
        except Exception as exc:  # noqa: BLE001 -- see docstring
            context.diagnostics.append(
                Diagnostic(
                    severity=DiagnosticSeverity.WARNING,
                    code="extensions.registration-error",
                    message=(
                        f"failed to register an extension: "
                        f"{type(exc).__name__}: {exc}"
                    ),
                )
            )

        context.loaded_extensions = manager.names

        return registries.compiler_hooks

    @staticmethod
    def _run_hooks(
        compiler_hooks: CompilerHookRegistry,
        hook_point: HookPoint,
        context: CompilerContext,
    ) -> None:
        """Run every hook registered for `hook_point`, in isolation
        from each other (`run_collecting_errors` -- one hook raising
        doesn't block the rest). Each failure becomes an
        `extensions.hook-error` WARNING diagnostic, never an
        exception -- an extension's bug should never be able to turn
        a compile that would otherwise succeed into a failure.
        """

        for error in compiler_hooks.run_collecting_errors(hook_point, context):
            context.diagnostics.append(
                Diagnostic(
                    severity=DiagnosticSeverity.WARNING,
                    code="extensions.hook-error",
                    message=(
                        f"extension hook '{error.hook_name}' at "
                        f"'{hook_point.value}' raised "
                        f"{type(error.exception).__name__}: {error.exception}"
                    ),
                )
            )

    @staticmethod
    def _plan_incremental(context: CompilerContext) -> IncrementalPlan | None:
        """Best-effort: any unexpected failure here (an unreadable
        entity file mid-run, a corrupt cache with a schema this
        version happens to parse but then chokes on, ...) falls back
        to `None` -- treated by the caller exactly like
        `incremental=False`, so a broken cache can never turn a
        compile that would otherwise succeed into a failure. Matches
        every other "best-effort, optional input" pattern already in
        this pipeline (missing ontology, missing grade-band catalog).
        """

        try:
            return plan_incremental_compile(
                canon=context.loaded_canon,
                query=context.knowledge_model.query,
                state_path=context.build_directory / STATE_FILENAME,
                forge_version=__version__,
            )
        except Exception:
            return None

    @staticmethod
    def _invalidate_stale_artifacts(
        context: CompilerContext, incremental_plan: IncrementalPlan
    ) -> None:
        """v0.34.0 -- "Incremental Compilation Completion". Delete
        every path in `incremental_plan.stale_destinations` (already
        resolved to build/-relative strings by
        `numeria_forge.compiler.incremental._stale_destinations`).
        Best-effort per file: a path that's already gone (e.g. `build/`
        was wiped since the last compile, the common "give me a clean
        rebuild" action) or that can't be removed for some other
        reason is silently skipped rather than failing the compile --
        the file not existing is, if anything, exactly the outcome
        this method was trying to achieve.

        v0.42.0 -- "Stage Metrics": records how many files were
        *actually* deleted (not just how many were candidates) onto
        `context.stale_artifacts_deleted` -- `path.exists()` is
        checked before the `unlink(missing_ok=True)` call specifically
        so a stale-destination candidate that was already gone doesn't
        inflate the count of real deletions this compile performed.
        """

        if context.build_directory is None:
            return

        deleted_count = 0

        for destination in incremental_plan.stale_destinations:
            path = context.build_directory / destination
            existed = path.exists()

            try:
                path.unlink(missing_ok=True)
            except OSError:
                continue

            if existed:
                deleted_count += 1

            # Best-effort tidiness: an entity/band's destination
            # folder (e.g. `canon/concept/NUM-CON-000002/`) has no
            # other purpose once its last file is gone. `rmdir()`
            # only succeeds on an empty directory, so this is a no-op
            # (correctly) whenever anything else still lives there --
            # no need to check emptiness first.
            try:
                path.parent.rmdir()
            except OSError:
                pass

        context.stale_artifacts_deleted += deleted_count

    def _resolve_template_root(self, foundation_root: Path) -> Path:
        if self._template_root is not None:
            return self._template_root

        # v0.20.0 -- fixed a real bug: this used to default to
        # `foundation_root / "packages" / "numeria-forge" / "templates"`,
        # which only ever existed for this one monorepo checkout. Any
        # standalone project created by `forge init` elsewhere hit an
        # unhandled TemplateNotFound the moment it had any real content
        # to generate output for. Templates now ship *inside* the
        # installed package (`numeria_forge/templates/`, package data
        # declared in pyproject.toml) and are located via
        # importlib.resources, so this works the same whether Forge is
        # run from a source checkout or a real `pip install`, and
        # regardless of the target project's directory layout.
        return Path(str(resources.files("numeria_forge") / "templates"))
