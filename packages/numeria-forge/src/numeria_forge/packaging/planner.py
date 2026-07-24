"""`PackagePlanner`: validates every declared package *before* any
publisher runs, producing one `PackagePlan` per package that's safe to
execute (v0.23.0 -- section 6 "Compilation Architecture" /
section 7 "Validation, Diagnostics, and Failure Behavior", PKG001-PKG007).

Diagnostics accumulate across all packages in one pass (per the spec:
"Diagnostics should be accumulated where possible so users can correct
several manifest issues in one pass") rather than stopping at the
first bad package -- a manifest with three broken packages should
report all three, not just the first.

PKG008 ("disabled package contains deprecated configuration") is
deliberately not implemented: no "deprecated configuration" concept
exists anywhere in Forge to check a package against, so there is
nothing this diagnostic could actually detect today. PKG009
("publisher emitted an artifact outside the package directory") and
PKG010 ("artifact checksum could not be calculated") are *execution*-time
diagnostics -- they depend on what a publisher actually writes, which
isn't knowable before it runs -- and belong to `PackageExecutor`, not
here. See `docs/architecture/MULTI_PACKAGE_PUBLISHING.md`.

PKG005 ("invalid selector field or unsupported Canon type") is
narrowed to the half this planner can actually check: a selector's
`types` entry that names something not among the non-relationship
entity types present in the *loaded* Canon. It does not separately
validate "unknown YAML keys" inside a `selectors:` block -- nothing
else in Forge's manifest loading validates unknown keys either (see
`FoundationLoader`, which silently ignores unrecognized top-level
keys), so adding that check only here would be new, unscoped surface
area with no precedent.

PKG006 ("resolved artifact path conflicts with another package") is
scoped to *package output directories*, not individual artifact
paths: detecting finer-grained, per-artifact collisions across
packages would require knowing every publisher's exact output-naming
scheme ahead of actually running it, which isn't a generic property
`PackagePlanner` can query. Two enabled packages resolving to the same
output directory is the unambiguous, tractable case this class
catches; anything narrower is deferred.

v0.25.0 -- "Graph-Driven Compilation": takes a `KnowledgeQuery`
rather than a `Canon` directly (both here and in the
`PackageSelector.select()` call this class makes internally),
removing this package's last direct `Canon` dependency. See
`docs/architecture/ROADMAP_GAP_ANALYSIS.md`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.knowledge.query import KnowledgeQuery
from numeria_forge.packaging.definition import PackageDefinition
from numeria_forge.packaging.plan import PackagePlan, ResolvedPublisher
from numeria_forge.packaging.registry import PublisherTypeRegistry


@dataclass(frozen=True, slots=True)
class PackagePlanningResult:
    """Everything `PackageExecutor` (and the compiler stage assembling
    `PackageResult`s) needs after planning: which packages are ready
    to run, which were disabled, which failed planning outright (and
    why -- see `diagnostics`), and every diagnostic collected along
    the way."""

    plans: tuple[PackagePlan, ...]
    skipped: tuple[str, ...]
    failed: tuple[str, ...]
    diagnostics: tuple[Diagnostic, ...]
    #: The same diagnostics as `diagnostics`, grouped by the package
    #: name they belong to -- lets a caller (e.g. `PublishPackagesStage`)
    #: attach the right diagnostics to a specific `PackageResult`
    #: without re-parsing message text. Packages with no diagnostics
    #: (the common case) simply aren't a key here.
    diagnostics_by_package: dict[str, tuple[Diagnostic, ...]]


class PackagePlanner:
    """Validate every package definition and build a `PackagePlan` for
    each one that's safe to execute."""

    def plan(
        self,
        definitions: tuple[PackageDefinition, ...],
        *,
        query: KnowledgeQuery,
        publisher_registry: PublisherTypeRegistry,
        output_root: Path,
    ) -> PackagePlanningResult:
        diagnostics: list[Diagnostic] = []
        diagnostics_by_package: dict[str, list[Diagnostic]] = {}
        plans: list[PackagePlan] = []
        skipped: list[str] = []
        failed: list[str] = []

        duplicate_names = self._duplicate_names(definitions)
        for name in sorted(duplicate_names):
            duplicate_diagnostic = Diagnostic(
                severity=Severity.ERROR,
                code="PKG001",
                message=f"Duplicate package name: '{name}'.",
            )
            diagnostics.append(duplicate_diagnostic)
            diagnostics_by_package.setdefault(name, []).append(duplicate_diagnostic)

        known_types = {
            entity.type.lower() for entity in query.non_relationships()
        }
        output_root_resolved = output_root.resolve()

        # Tracks which package first claimed each resolved output
        # directory, so a later package targeting the same directory
        # reports PKG006 against the actual prior claimant.
        claimed_outputs: dict[Path, str] = {}

        for definition in definitions:
            if definition.name in duplicate_names:
                failed.append(definition.name)
                continue

            if not definition.enabled:
                skipped.append(definition.name)
                continue

            plan, package_diagnostics, ok = self._plan_one(
                definition,
                query=query,
                publisher_registry=publisher_registry,
                known_types=known_types,
                output_root=output_root,
                output_root_resolved=output_root_resolved,
                claimed_outputs=claimed_outputs,
            )
            diagnostics.extend(package_diagnostics)
            if package_diagnostics:
                diagnostics_by_package.setdefault(definition.name, []).extend(
                    package_diagnostics
                )

            if ok:
                plans.append(plan)
            else:
                failed.append(definition.name)

        return PackagePlanningResult(
            plans=tuple(plans),
            skipped=tuple(skipped),
            failed=tuple(failed),
            diagnostics=tuple(diagnostics),
            diagnostics_by_package={
                name: tuple(items) for name, items in diagnostics_by_package.items()
            },
        )

    @staticmethod
    def _duplicate_names(definitions: tuple[PackageDefinition, ...]) -> set[str]:
        seen: set[str] = set()
        duplicates: set[str] = set()
        for definition in definitions:
            if definition.name in seen:
                duplicates.add(definition.name)
            seen.add(definition.name)
        return duplicates

    def _plan_one(
        self,
        definition: PackageDefinition,
        *,
        query: KnowledgeQuery,
        publisher_registry: PublisherTypeRegistry,
        known_types: set[str],
        output_root: Path,
        output_root_resolved: Path,
        claimed_outputs: dict[Path, str],
    ) -> tuple[PackagePlan | None, list[Diagnostic], bool]:
        diagnostics: list[Diagnostic] = []

        output_directory = (output_root / definition.output).resolve()

        if not self._is_within(output_directory, output_root_resolved):
            diagnostics.append(
                Diagnostic(
                    severity=Severity.ERROR,
                    code="PKG002",
                    message=(
                        f"package '{definition.name}': output "
                        f"'{definition.output}' escapes the configured "
                        "output root."
                    ),
                )
            )

        if not definition.publishers:
            diagnostics.append(
                Diagnostic(
                    severity=Severity.ERROR,
                    code="PKG003",
                    message=f"package '{definition.name}': has no publishers.",
                )
            )

        resolved_publishers: list[ResolvedPublisher] = []
        for spec in definition.publishers:
            if spec.type not in publisher_registry:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.ERROR,
                        code="PKG004",
                        message=(
                            f"package '{definition.name}': unknown "
                            f"publisher type '{spec.type}'."
                        ),
                    )
                )
                continue
            registered = publisher_registry.lookup(spec.type)
            resolved_publishers.append(
                ResolvedPublisher(
                    publisher=registered.factory(),
                    options=dict(spec.options),
                    granularity=registered.granularity,
                )
            )

        for rule, side in (
            (definition.selectors.include, "include"),
            (definition.selectors.exclude, "exclude"),
        ):
            for entity_type in rule.types:
                if entity_type.lower() not in known_types:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.ERROR,
                            code="PKG005",
                            message=(
                                f"package '{definition.name}': "
                                f"selectors.{side} references unsupported "
                                f"Canon type '{entity_type}'."
                            ),
                        )
                    )

        if any(d.severity is Severity.ERROR for d in diagnostics):
            # Don't run selection or claim an output directory for a
            # package that's already known to be broken.
            return None, diagnostics, False

        selected = definition.selectors.select(query)

        if not selected:
            diagnostics.append(
                Diagnostic(
                    severity=Severity.WARNING,
                    code="PKG007",
                    message=f"package '{definition.name}': selected zero Canon objects.",
                )
            )

        if output_directory in claimed_outputs:
            diagnostics.append(
                Diagnostic(
                    severity=Severity.ERROR,
                    code="PKG006",
                    message=(
                        f"package '{definition.name}': resolved output "
                        f"directory conflicts with package "
                        f"'{claimed_outputs[output_directory]}'."
                    ),
                )
            )
            return None, diagnostics, False

        claimed_outputs[output_directory] = definition.name

        plan = PackagePlan(
            definition=definition,
            output_directory=output_directory,
            selected_entities=selected,
            publishers=tuple(resolved_publishers),
        )
        return plan, diagnostics, True

    @staticmethod
    def _is_within(path: Path, root: Path) -> bool:
        try:
            return path.is_relative_to(root)
        except ValueError:
            return False
