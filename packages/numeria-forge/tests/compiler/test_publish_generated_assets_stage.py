from pathlib import Path

import pytest

from numeria_forge.compiler import CompilerContext
from numeria_forge.compiler.stages import PublishGeneratedAssetsStage
from numeria_forge.domain.artifacts import Artifact


def test_requires_build_directory(tmp_path: Path) -> None:
    context = CompilerContext(project_root=tmp_path)
    context.generated_assets.append(
        Artifact(destination=Path("canon/concept/x/README.md"), content="hi")
    )

    with pytest.raises(RuntimeError):
        PublishGeneratedAssetsStage().execute(context)


def test_writes_every_generated_asset_under_build_directory(tmp_path: Path) -> None:
    context = CompilerContext(
        project_root=tmp_path, build_directory=tmp_path / "build"
    )
    context.generated_assets.append(
        Artifact(destination=Path("canon/concept/x/README.md"), content="hi")
    )
    context.generated_assets.append(
        Artifact(
            destination=Path("stories/scene/y/README.md"), content="scene content"
        )
    )

    PublishGeneratedAssetsStage().execute(context)

    assert (tmp_path / "build" / "canon" / "concept" / "x" / "README.md").read_text(
        encoding="utf-8"
    ) == "hi"
    assert (tmp_path / "build" / "stories" / "scene" / "y" / "README.md").exists()
    assert len(context.published_assets) == 2


def test_overwrites_on_repeated_runs(tmp_path: Path) -> None:
    context = CompilerContext(
        project_root=tmp_path, build_directory=tmp_path / "build"
    )
    context.generated_assets.append(
        Artifact(destination=Path("canon/concept/x/README.md"), content="first")
    )
    PublishGeneratedAssetsStage().execute(context)

    context.generated_assets.clear()
    context.generated_assets.append(
        Artifact(destination=Path("canon/concept/x/README.md"), content="second")
    )
    PublishGeneratedAssetsStage().execute(context)

    written = tmp_path / "build" / "canon" / "concept" / "x" / "README.md"
    assert written.read_text(encoding="utf-8") == "second"


def test_published_assets_are_publish_results(tmp_path: Path) -> None:
    context = CompilerContext(
        project_root=tmp_path, build_directory=tmp_path / "build"
    )
    context.generated_assets.append(
        Artifact(destination=Path("canon/concept/x/README.md"), content="hi")
    )

    PublishGeneratedAssetsStage().execute(context)

    result = context.published_assets[0]
    assert result.publisher == "publish-generated-assets"
    assert result.path == tmp_path / "build" / "canon" / "concept" / "x" / "README.md"
    assert result.media_type == "text/markdown"


# v0.42.0 -- "Stage Metrics".


def test_reports_artifacts_published_and_bytes_written(tmp_path: Path) -> None:
    context = CompilerContext(
        project_root=tmp_path, build_directory=tmp_path / "build"
    )
    context.generated_assets.append(
        Artifact(destination=Path("canon/concept/x/README.md"), content="hi")
    )
    context.generated_assets.append(
        Artifact(
            destination=Path("stories/scene/y/README.md"), content="scene content"
        )
    )

    PublishGeneratedAssetsStage().execute(context)

    metrics = context.last_stage_metrics
    assert metrics["artifacts_published"] == 2
    assert metrics["bytes_written"] == len("hi".encode("utf-8")) + len(
        "scene content".encode("utf-8")
    )


def test_reports_zero_when_nothing_to_publish(tmp_path: Path) -> None:
    context = CompilerContext(
        project_root=tmp_path, build_directory=tmp_path / "build"
    )

    PublishGeneratedAssetsStage().execute(context)

    metrics = context.last_stage_metrics
    assert metrics["artifacts_published"] == 0
    assert metrics["bytes_written"] == 0
