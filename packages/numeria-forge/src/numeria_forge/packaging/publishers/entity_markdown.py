"""Publisher type `"markdown"`: one Markdown file per selected Canon
entity (v0.23.0), rendered from the existing `"readme"` artifact
template (`concept/README.md.j2`, registered by
`domain.artifacts.create_builtin_registry`).

Reuses `GenerateMissingAssetsStage`'s `_entity_view(entity)` shape
(duplicated here, not imported -- that function is a private module
detail of a compiler stage, not a public API; see this module's
`_entity_view` docstring) so the same template that already renders
default per-entity READMEs into `build/` can also render into a
package's output directory without changes to the template itself.

Deliberately does not add a distinct package-specific template: the
spec's MP-004 asks for a `"markdown"` publisher *type*, not a specific
document shape, and `concept/README.md.j2` is the only Markdown
artifact template in Forge that renders generically for every Canon
entity type (`character_card`/`lesson_body`/`teacher_guide` are all
type-specific, so none of them fit a general-purpose "markdown
package").
"""

from __future__ import annotations

from pathlib import Path

from numeria_forge.domain.artifacts import create_builtin_registry
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.packaging.atomic_write import write_atomic
from numeria_forge.publishing.context import PublishContext
from numeria_forge.publishing.publisher import Publisher
from numeria_forge.publishing.result import PublishResult
from numeria_forge.rendering import TemplateEnvironment, TemplateRenderer

_ARTIFACT_NAME = "readme"


def _entity_view(entity: CanonEntity) -> dict:
    """Template-friendly dict for `entity`.

    Duplicated from `compiler.stages.generate_missing_assets._entity_view`
    rather than imported, since that function is a private helper of a
    compiler stage module, not something `packaging` should reach into.
    Kept in lockstep with the same fallback rules (`title` -> name ->
    id, `slug` -> id) so `concept/README.md.j2` renders identically
    here and in the main build pipeline for the same entity.
    """

    return {
        "id": entity.id,
        "type": entity.type,
        "title": entity.get("title") or entity.get("name") or entity.id,
        "slug": entity.get("slug") or entity.id,
    }


class PackageEntityMarkdownPublisher(Publisher[CanonEntity]):
    """Publish one Canon entity as `<output_directory>/<id>.md`."""

    VERSION = "1.0.0"

    def __init__(self, template_root: Path) -> None:
        self._renderer = TemplateRenderer(TemplateEnvironment(template_root))
        self._definition = create_builtin_registry().lookup(_ARTIFACT_NAME)

    @property
    def name(self) -> str:
        return "package-entity-markdown"

    def publish(self, value: CanonEntity, context: PublishContext) -> PublishResult:
        if not isinstance(value, CanonEntity):
            raise TypeError("PackageEntityMarkdownPublisher requires a CanonEntity.")

        content = self._renderer.render(
            self._definition.template, {"entity": _entity_view(value)}
        )

        output_path = context.output_directory / f"{value.id}.md"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(output_path, content)

        return PublishResult(
            publisher=self.name, path=output_path, media_type="text/markdown"
        )
