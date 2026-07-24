"""Unit tests for `PackageExecutor` (v0.23.0 -- MP-006, PKG009/010/011)."""

from __future__ import annotations

from pathlib import Path

from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.packaging.definition import PackageDefinition, PublisherSpec
from numeria_forge.packaging.executor import PackageExecutor
from numeria_forge.packaging.plan import PackagePlan, ResolvedPublisher
from numeria_forge.packaging.policy import PackagePolicy
from numeria_forge.packaging.selector import PackageSelector, SelectorRule
from numeria_forge.publishing.context import PublishContext
from numeria_forge.publishing.publisher import Publisher
from numeria_forge.publishing.result import PublishResult


def _entities() -> tuple[CanonEntity, ...]:
    return tuple(
        CanonEntity(
            id=f"FAKE-{i}",
            type="Character",
            source_path=Path(f"/tmp/fake{i}.yaml"),
            data={"version": "1.0.0"},
        )
        for i in range(3)
    )


class _AlwaysFails(Publisher):
    VERSION = "1.0.0"

    @property
    def name(self) -> str:
        return "always-fails"

    def publish(self, value, context):
        raise RuntimeError("intentional failure")


class _EscapesPackageDirectory(Publisher):
    VERSION = "1.0.0"

    @property
    def name(self) -> str:
        return "escapes-dir"

    def publish(self, value, context):
        bad_path = context.output_directory.parent / "escaped.txt"
        bad_path.write_text("oops")
        return PublishResult(publisher=self.name, path=bad_path, media_type="text/plain")


class _ChecksumFails(Publisher):
    VERSION = "1.0.0"

    @property
    def name(self) -> str:
        return "checksum-fails"

    def publish(self, value, context):
        path = context.output_directory / f"{value.id}.txt"
        path.write_text("hi")
        path.unlink()
        return PublishResult(publisher=self.name, path=path, media_type="text/plain")


class _WorksFine(Publisher):
    VERSION = "1.0.0"

    @property
    def name(self) -> str:
        return "works-fine"

    def publish(self, value, context):
        path = context.output_directory / f"{value.id}.txt"
        path.write_text("ok")
        return PublishResult(publisher=self.name, path=path, media_type="text/plain")


def _plan(tmp_path: Path, name: str, publishers, policy: PackagePolicy) -> PackagePlan:
    definition = PackageDefinition(
        name=name,
        version="1.0.0",
        output=name,
        selectors=PackageSelector(include=SelectorRule(types=("character",))),
        publishers=(PublisherSpec(type="x"),),  # unused; plan built directly
        policy=policy,
    )
    return PackagePlan(
        definition=definition,
        output_directory=tmp_path / name,
        selected_entities=_entities(),
        publishers=publishers,
    )


def test_successful_execution_produces_one_record_per_entity(tmp_path: Path) -> None:
    plan = _plan(
        tmp_path,
        "good",
        (ResolvedPublisher(publisher=_WorksFine(), options={}, granularity="per-entity"),),
        PackagePolicy(on_error="fail-fast"),
    )

    result = PackageExecutor().execute(plan, output_root=tmp_path)

    assert result.status == "success"
    assert len(result.artifacts) == 3
    assert all(a.checksum for a in result.artifacts)
    assert all(str(a.path).startswith("good/") for a in result.artifacts)


def test_fail_fast_stops_after_first_failure(tmp_path: Path) -> None:
    plan = _plan(
        tmp_path,
        "failfast",
        (ResolvedPublisher(publisher=_AlwaysFails(), options={}, granularity="per-entity"),),
        PackagePolicy(on_error="fail-fast"),
    )

    result = PackageExecutor().execute(plan, output_root=tmp_path)

    assert result.status == "failed"
    assert result.artifacts == ()
    assert len(result.diagnostics) == 1
    assert result.diagnostics[0].code == "PKG011"


def test_continue_runs_every_entity_and_reports_partial(tmp_path: Path) -> None:
    plan = _plan(
        tmp_path,
        "continue",
        (
            ResolvedPublisher(publisher=_WorksFine(), options={}, granularity="per-entity"),
            ResolvedPublisher(publisher=_AlwaysFails(), options={}, granularity="per-entity"),
        ),
        PackagePolicy(on_error="continue"),
    )

    result = PackageExecutor().execute(plan, output_root=tmp_path)

    assert result.status == "partial"
    assert len(result.artifacts) == 3
    assert len(result.diagnostics) == 3


def test_pkg009_artifact_outside_package_directory(tmp_path: Path) -> None:
    plan = _plan(
        tmp_path,
        "escape",
        (ResolvedPublisher(publisher=_EscapesPackageDirectory(), options={}, granularity="per-package"),),
        PackagePolicy(on_error="fail-fast"),
    )

    result = PackageExecutor().execute(plan, output_root=tmp_path)

    assert result.status == "failed"
    assert [d.code for d in result.diagnostics] == ["PKG009"]


def test_pkg010_checksum_failure(tmp_path: Path) -> None:
    plan = _plan(
        tmp_path,
        "checksum",
        (ResolvedPublisher(publisher=_ChecksumFails(), options={}, granularity="per-entity"),),
        PackagePolicy(on_error="continue"),
    )

    result = PackageExecutor().execute(plan, output_root=tmp_path)

    assert result.status == "partial"
    assert all(d.code == "PKG010" for d in result.diagnostics)
    assert len(result.diagnostics) == 3


def test_per_package_publisher_runs_once_with_every_selected_entity(
    tmp_path: Path,
) -> None:
    captured = []

    class _Capturing(Publisher):
        VERSION = "1.0.0"

        @property
        def name(self) -> str:
            return "capturing"

        def publish(self, value, context):
            captured.append(value)
            path = context.output_directory / "index.txt"
            path.write_text("x")
            return PublishResult(publisher=self.name, path=path, media_type="text/plain")

    plan = _plan(
        tmp_path,
        "per-package",
        (ResolvedPublisher(publisher=_Capturing(), options={}, granularity="per-package"),),
        PackagePolicy(),
    )

    result = PackageExecutor().execute(plan, output_root=tmp_path)

    assert result.status == "success"
    assert len(result.artifacts) == 1
    assert len(captured) == 1
    assert len(captured[0]) == 3  # the whole tuple of selected entities, once
