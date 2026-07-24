"""`PackageExecutor`: runs one already-validated `PackagePlan`'s
publishers, collecting an `ArtifactRecord` per emitted artifact and
producing one `PackageResult` (v0.23.0 -- MP-006, MP-007, PKG009/010).

Iterates publishers in declared order; a `"per-entity"` publisher runs
once per selected entity (stable id order, from `PackageSelector`), a
`"per-package"` publisher runs once over every selected entity at
once -- see `ResolvedPublisher.granularity`.

v0.34.0 -- "Incremental Compilation Completion": `execute()` takes an
optional `affected_entity_ids`. A `"per-entity"` publisher skips any
entity not in that set -- unlike `GenerateMissingAssetsStage`, calling
a publisher *is* the write (`resolved.publisher.publish()` writes the
file directly, there's no separate queue-then-publish step here), so
skipping means never calling it, not filtering a queue afterward. A
`"per-package"` publisher still runs whenever *any* of the plan's
selected entities is affected -- it aggregates across all of them, the
same reasoning `CompileCurriculumStage` applies per grade band.
Artifact invalidation (deleting a removed entity's former package
output) is deliberately not covered here -- the real `numeria.yaml`
in this Foundation declares zero packages today (`publishing.packages`
is empty), so there is no real data to design or verify that against;
see `docs/architecture/INCREMENTAL_COMPILATION.md`.

Two diagnostics from the spec's table are checked here, since they
depend on what a publisher actually produced and can't be known before
it runs:

* `PKG009` -- the `PublishResult.path` a publisher returned resolves
  outside `plan.output_directory`.
* `PKG010` -- `sha256_of_file`/`Path.stat()` raised after a publisher
  reported success (e.g. the file vanished before checksumming).

A third failure mode the spec's table has no code for -- a publisher
raising an exception instead of returning a `PublishResult` -- is
reported as `PKG011`. This is a genuine gap in the given PKG001-010
table (section 7 only enumerates *validation* and two narrow
*post-write* failure shapes; it never says what happens if `publish()`
itself raises), and letting an unhandled exception crash the whole
`forge compile` run would work against this feature's own "Trustworthy
Failure" framing. `PKG011` is a deliberate, documented addition -- see
`docs/architecture/MULTI_PACKAGE_PUBLISHING.md`.

`ArtifactRecord.path` is stored *relative to `output_root`* (not
`plan.output_directory`), matching the spec's "resolved relative
output path" (section 8) and determinism requirement #4 ("output path
resolution ... uses normalized relative paths") -- a unified report
covering every package needs each artifact's path to disambiguate
which package produced it (`canon/NUM-CHR-000001.yaml`, not just
`NUM-CHR-000001.yaml`).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.packaging.checksum import sha256_of_file
from numeria_forge.packaging.options import with_publisher_options
from numeria_forge.packaging.plan import PackagePlan, ResolvedPublisher
from numeria_forge.packaging.record import ArtifactRecord, SourceObjectRef
from numeria_forge.packaging.result import PackageResult, PackageStatus
from numeria_forge.publishing.context import PublishContext


@dataclass(slots=True)
class _RunOutcome:
    record: ArtifactRecord | None
    diagnostics: list[Diagnostic]
    failed: bool


class PackageExecutor:
    """Execute one `PackagePlan`, honoring its `PackagePolicy.on_error`."""

    def execute(
        self,
        plan: PackagePlan,
        *,
        output_root: Path,
        affected_entity_ids: frozenset[str] | None = None,
    ) -> PackageResult:
        diagnostics: list[Diagnostic] = []
        artifacts: list[ArtifactRecord] = []
        had_failure = False
        stopped_early = False

        # v0.34.0: whether the "per-package" (aggregate) publishers
        # below should run at all this compile -- None means no
        # filtering (every compile before this version, and every
        # non-incremental compile since); otherwise, only when at
        # least one of this plan's own selected entities changed.
        package_is_affected = affected_entity_ids is None or any(
            entity.id in affected_entity_ids for entity in plan.selected_entities
        )

        # Every builtin publisher already creates its own destination's
        # parent directory before writing, but a package's output
        # directory itself (which may have zero artifacts, e.g. an
        # empty-selection package -- PKG007) is guaranteed to exist
        # here regardless of what any individual publisher does.
        plan.output_directory.mkdir(parents=True, exist_ok=True)

        for resolved in plan.publishers:
            if stopped_early:
                break

            if resolved.granularity == "per-entity":
                for entity in plan.selected_entities:
                    if stopped_early:
                        break

                    if (
                        affected_entity_ids is not None
                        and entity.id not in affected_entity_ids
                    ):
                        # v0.34.0: unaffected -- this entity's package
                        # output is already current, skip re-publishing it.
                        continue

                    outcome = self._run_one(resolved, entity, plan, output_root)
                    diagnostics.extend(outcome.diagnostics)
                    if outcome.record is not None:
                        artifacts.append(outcome.record)
                    if outcome.failed:
                        had_failure = True
                        if plan.definition.policy.stops_on_first_failure:
                            stopped_early = True
            elif package_is_affected:  # "per-package"
                outcome = self._run_one(
                    resolved, plan.selected_entities, plan, output_root
                )
                diagnostics.extend(outcome.diagnostics)
                if outcome.record is not None:
                    artifacts.append(outcome.record)
                if outcome.failed:
                    had_failure = True
                    if plan.definition.policy.stops_on_first_failure:
                        stopped_early = True

        # Stable path order -- determinism requirement #5 ("compilation
        # reports order packages, diagnostics, and artifacts
        # deterministically").
        artifacts.sort(key=lambda record: str(record.path))

        return PackageResult(
            name=plan.name,
            version=plan.version,
            status=self._status_for(had_failure, stopped_early),
            artifacts=tuple(artifacts),
            diagnostics=tuple(diagnostics),
        )

    @staticmethod
    def _status_for(had_failure: bool, stopped_early: bool) -> PackageStatus:
        if not had_failure:
            return "success"
        if stopped_early:
            return "failed"
        return "partial"

    def _run_one(
        self,
        resolved: ResolvedPublisher,
        value: CanonEntity | tuple[CanonEntity, ...],
        plan: PackagePlan,
        output_root: Path,
    ) -> _RunOutcome:
        diagnostics: list[Diagnostic] = []
        context = with_publisher_options(
            PublishContext(output_directory=plan.output_directory), resolved.options
        )

        try:
            result = resolved.publisher.publish(value, context)
        except Exception as exc:  # noqa: BLE001 -- see module docstring (PKG011)
            diagnostics.append(
                Diagnostic(
                    severity=Severity.ERROR,
                    code="PKG011",
                    message=(
                        f"package '{plan.name}': publisher "
                        f"'{resolved.publisher.name}' raised "
                        f"{type(exc).__name__}: {exc}"
                    ),
                )
            )
            return _RunOutcome(record=None, diagnostics=diagnostics, failed=True)

        resolved_path = result.path.resolve()
        if not self._is_within(resolved_path, plan.output_directory.resolve()):
            diagnostics.append(
                Diagnostic(
                    severity=Severity.ERROR,
                    code="PKG009",
                    message=(
                        f"package '{plan.name}': publisher "
                        f"'{resolved.publisher.name}' emitted an artifact "
                        f"outside the package directory: {result.path}"
                    ),
                )
            )
            return _RunOutcome(record=None, diagnostics=diagnostics, failed=True)

        try:
            checksum = sha256_of_file(result.path)
            byte_size = result.path.stat().st_size
        except OSError as exc:
            diagnostics.append(
                Diagnostic(
                    severity=Severity.ERROR,
                    code="PKG010",
                    message=(
                        f"package '{plan.name}': checksum could not be "
                        f"calculated for {result.path}: {exc}"
                    ),
                )
            )
            return _RunOutcome(record=None, diagnostics=diagnostics, failed=True)

        record = ArtifactRecord(
            package_name=plan.name,
            package_version=plan.version,
            publisher_name=resolved.publisher.name,
            publisher_version=getattr(resolved.publisher, "VERSION", "0.0.0"),
            source_objects=self._source_objects(value),
            path=self._relative_path(resolved_path, output_root),
            media_type=result.media_type,
            byte_size=byte_size,
            checksum=checksum,
            status="success",
        )
        return _RunOutcome(record=record, diagnostics=diagnostics, failed=False)

    @staticmethod
    def _source_objects(
        value: CanonEntity | tuple[CanonEntity, ...],
    ) -> tuple[SourceObjectRef, ...]:
        entities: Iterable[CanonEntity] = (
            (value,) if isinstance(value, CanonEntity) else value
        )
        return tuple(
            SourceObjectRef(id=entity.id, version=str(entity.get("version", "0.0.0")))
            for entity in entities
        )

    @staticmethod
    def _relative_path(path: Path, output_root: Path) -> Path:
        try:
            return path.relative_to(output_root.resolve())
        except ValueError:
            # Should be unreachable -- PKG002 already rejects any
            # package whose output directory escapes output_root, and
            # PKG009 above already rejects any artifact path outside
            # plan.output_directory (itself inside output_root). Falls
            # back to the absolute path rather than raising, so a
            # provenance-encoding edge case never crashes a compile.
            return path

    @staticmethod
    def _is_within(path: Path, root: Path) -> bool:
        try:
            return path.is_relative_to(root)
        except ValueError:
            return False
