"""Compiler stage: v0.23.0 "Multi-Package Publishing".

Wires `PackagePlanner` + `PackageExecutor` into the foundation-wide
pipeline: plans and runs every package declared in `numeria.yaml`'s
`publishing.packages` block against the already-loaded, already
-validated Canon, and records one `PackageResult` per declared package
(including disabled ones, and ones that failed planning outright) on
`context.published_packages`.

A no-op when no packages are declared (the real repo's `numeria.yaml`
has no `publishing:` block today), so this stage changes nothing for
any Foundation that hasn't opted in -- matching `PublishingManifest`'s
own backward-compatibility guarantee (see `domain.foundation.models`).

Both planning-time diagnostics (PKG001-007) and execution-time
diagnostics (PKG009/010/011) are folded into `context.diagnostics`
alongside every other stage's findings, so a required package failure
makes `context.success` False the same way an invalid Canon does --
this is what drives the spec's exit-code rule (section 9's CLI table
/ section 7's "the overall command exits non-zero when any required
package fails"), without `PublishPackagesStage` needing any special
casing of its own.

v0.25.0 -- "Graph-Driven Compilation": requires `context.knowledge_model`
(built by `BuildKnowledgeModelStage`, which already runs
unconditionally before this stage in `FoundationCompiler`'s pipeline)
and passes `context.knowledge_model.query` into `PackagePlanner.plan()`
instead of `context.loaded_canon` directly -- the same change
`GenerateMissingAssetsStage` gets in the same release. See
`docs/architecture/ROADMAP_GAP_ANALYSIS.md`.

v0.34.0 -- "Incremental Compilation Completion": passes
`context.incremental_affected_entity_ids` through to
`PackageExecutor.execute()` unchanged -- planning (which entities
*would* be selected) always runs in full regardless, only execution
(actually calling each publisher) is filtered. See
`PackageExecutor`'s own module docstring for exactly how per-entity
vs. per-package publishers are each affected, and for why artifact
invalidation isn't covered here.
"""

from __future__ import annotations

from pathlib import Path

from numeria_forge.compiler.context import CompilerContext
from numeria_forge.compiler.stage import CompilerStage
from numeria_forge.packaging.definition import PackageDefinition
from numeria_forge.packaging.executor import PackageExecutor
from numeria_forge.packaging.planner import PackagePlanner
from numeria_forge.packaging.publishers import create_builtin_publisher_registry
from numeria_forge.packaging.result import PackageResult


class PublishPackagesStage(CompilerStage):
    """Plan and execute every declared package."""

    def __init__(
        self,
        packages: tuple[PackageDefinition, ...],
        output_root: Path,
        template_root: Path,
    ) -> None:
        self._packages = packages
        self._output_root = output_root
        self._registry = create_builtin_publisher_registry(template_root)
        self._planner = PackagePlanner()
        self._executor = PackageExecutor()

    @property
    def name(self) -> str:
        return "publish-packages"

    def execute(self, context: CompilerContext) -> None:
        if not self._packages:
            return

        if context.knowledge_model is None:
            raise RuntimeError(
                "PublishPackagesStage requires BuildKnowledgeModelStage "
                "to run first."
            )

        planning = self._planner.plan(
            self._packages,
            query=context.knowledge_model.query,
            publisher_registry=self._registry,
            output_root=self._output_root,
        )

        definitions_by_name = {definition.name: definition for definition in self._packages}
        results: list[PackageResult] = []

        affected_ids = context.incremental_affected_entity_ids

        for plan in planning.plans:
            result = self._executor.execute(
                plan,
                output_root=self._output_root,
                affected_entity_ids=affected_ids,
            )
            results.append(result)
            # Execution-time diagnostics only (PKG009/010/011) --
            # planning-time diagnostics for this same package (if any,
            # e.g. a PKG007 zero-selection warning) are added once
            # below via `planning.diagnostics`, not duplicated here.
            context.diagnostics.extend(result.diagnostics)

        for name in planning.skipped:
            definition = definitions_by_name[name]
            results.append(
                PackageResult(name=name, version=definition.version, status="skipped")
            )

        for name in planning.failed:
            definition = definitions_by_name[name]
            results.append(
                PackageResult(
                    name=name,
                    version=definition.version,
                    status="failed",
                    diagnostics=planning.diagnostics_by_package.get(name, ()),
                )
            )

        context.diagnostics.extend(planning.diagnostics)

        # Manifest declaration order (section 6: "Packages execute in
        # manifest order by default to preserve intuitive behavior"),
        # not execution or alphabetical order.
        declared_order = {definition.name: i for i, definition in enumerate(self._packages)}
        results.sort(key=lambda result: declared_order.get(result.name, len(declared_order)))

        context.published_packages = tuple(results)
