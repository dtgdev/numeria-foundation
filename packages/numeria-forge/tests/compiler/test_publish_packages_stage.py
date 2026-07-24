"""Stage-level tests for `PublishPackagesStage` (v0.23.0; updated in v0.25.0 -- "Graph-Driven Compilation" -- for the new `BuildKnowledgeModelStage` prerequisite)."""

from __future__ import annotations

from importlib import resources
from pathlib import Path

import yaml

from numeria_forge.compiler.context import CompilerContext
from numeria_forge.compiler.stages import (
    BuildKnowledgeModelStage,
    DependencyGraphStage,
    LoadCanonStage,
    PublishPackagesStage,
)
from numeria_forge.packaging.definition import PackageDefinition, PublisherSpec
from numeria_forge.packaging.selector import PackageSelector, SelectorRule

TEMPLATE_ROOT = Path(str(resources.files("numeria_forge") / "templates"))


def _write_entity(path: Path, **fields: object) -> None:
    path.mkdir(parents=True, exist_ok=True)
    (path / "entity.yaml").write_text(
        yaml.safe_dump(fields, sort_keys=False), encoding="utf-8"
    )


def _knowledge_root(tmp_path: Path) -> Path:
    root = tmp_path / "knowledge"
    _write_entity(
        root / "characters" / "A",
        id="A", type="Character", status="CANON", version="1.0.0", name="A",
    )
    _write_entity(
        root / "characters" / "B",
        id="B", type="Character", status="CANON", version="1.0.0", name="B",
    )
    return root


def test_no_packages_declared_is_a_no_op(tmp_path: Path) -> None:
    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=_knowledge_root(tmp_path)).execute(context)

    PublishPackagesStage(
        packages=(), output_root=tmp_path / "out", template_root=TEMPLATE_ROOT
    ).execute(context)

    assert context.published_packages == ()
    assert context.diagnostics == []


def test_declared_package_is_planned_executed_and_recorded(tmp_path: Path) -> None:
    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=_knowledge_root(tmp_path)).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)

    package = PackageDefinition(
        name="canon",
        version="1.0.0",
        output="canon",
        selectors=PackageSelector(include=SelectorRule(types=("character",))),
        publishers=(PublisherSpec(type="yaml"),),
    )
    output_root = tmp_path / "out"

    PublishPackagesStage(
        packages=(package,), output_root=output_root, template_root=TEMPLATE_ROOT
    ).execute(context)

    assert len(context.published_packages) == 1
    result = context.published_packages[0]
    assert result.name == "canon"
    assert result.status == "success"
    assert len(result.artifacts) == 2
    assert (output_root / "canon" / "A.yaml").is_file()


def test_planning_failure_surfaces_as_an_error_diagnostic_on_context(
    tmp_path: Path,
) -> None:
    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=_knowledge_root(tmp_path)).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)

    package = PackageDefinition(
        name="broken",
        version="1.0.0",
        output="broken",
        selectors=PackageSelector(include=SelectorRule(types=("character",))),
        publishers=(PublisherSpec(type="not-a-real-type"),),
    )

    PublishPackagesStage(
        packages=(package,), output_root=tmp_path / "out", template_root=TEMPLATE_ROOT
    ).execute(context)

    assert context.success is False
    assert any(d.code == "PKG004" for d in context.diagnostics)
    assert context.published_packages[0].status == "failed"


def test_results_are_ordered_by_manifest_declaration_order(tmp_path: Path) -> None:
    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=_knowledge_root(tmp_path)).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)

    selector = PackageSelector(include=SelectorRule(types=("character",)))
    packages = (
        PackageDefinition(
            name="third", version="1.0.0", output="third",
            selectors=selector, publishers=(PublisherSpec(type="yaml"),),
        ),
        PackageDefinition(
            name="first", version="1.0.0", output="first",
            selectors=selector, publishers=(PublisherSpec(type="yaml"),),
        ),
        PackageDefinition(
            name="second", version="1.0.0", output="second",
            selectors=selector, publishers=(PublisherSpec(type="yaml"),),
        ),
    )

    PublishPackagesStage(
        packages=packages, output_root=tmp_path / "out", template_root=TEMPLATE_ROOT
    ).execute(context)

    assert [p.name for p in context.published_packages] == ["third", "first", "second"]
