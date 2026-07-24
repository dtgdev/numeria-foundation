"""`create_builtin_publisher_registry`: the standard set of publisher
types shipped with Numeria Forge (v0.23.0).

Mirrors `domain.artifacts.create_builtin_registry()`'s shape -- a
single factory function building a populated registry -- but takes a
`template_root`, since `"markdown"`'s publisher needs one to construct
its `TemplateRenderer` (the same `template_root` `FoundationCompiler`
already resolves and threads into `GenerateMissingAssetsStage` /
`CompileLessonsStage` / `RenderTemplatesStage`).

`PublisherTypeRegistry.register()` takes a zero-argument
`Callable[[], Publisher]` factory, so `template_root` is captured via
closure rather than threaded through the registry itself -- the
registry stays ignorant of what any individual publisher type needs
to construct itself.
"""

from __future__ import annotations

from pathlib import Path

from numeria_forge.packaging.publishers.entity_markdown import (
    PackageEntityMarkdownPublisher,
)
from numeria_forge.packaging.publishers.entity_yaml import PackageEntityYamlPublisher
from numeria_forge.packaging.publishers.json_index import PackageJsonIndexPublisher
from numeria_forge.packaging.registry import PublisherTypeRegistry


def create_builtin_publisher_registry(template_root: Path) -> PublisherTypeRegistry:
    """Create the standard publisher-type registry: `"yaml"`,
    `"markdown"`, and `"json-index"`."""

    registry = PublisherTypeRegistry()

    registry.register(
        "yaml", PackageEntityYamlPublisher, granularity="per-entity"
    )

    registry.register(
        "markdown",
        lambda: PackageEntityMarkdownPublisher(template_root),
        granularity="per-entity",
    )

    registry.register(
        "json-index", PackageJsonIndexPublisher, granularity="per-package"
    )

    return registry
