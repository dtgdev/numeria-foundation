"""Publisher type `"yaml"`: one YAML file per selected Canon entity
(v0.23.0).

Generalizes `CharacterYamlPublisher`'s shape (a canonical domain
object, published as one YAML document) to any `CanonEntity` rather
than just `Character` -- `entity.data` already *is* the canonical
document (the raw parsed `entity.yaml` mapping, id/type/status
included), so there's no serializer to write, unlike
`CharacterYamlSerializer`, which exists because `Character` is a typed
domain object with no raw mapping of its own.

Honors the manifest's `preserve_order` option (see the spec's own
example: `publishers: - type: yaml, options: {preserve_order: true}`)
-- `True` keeps each entity's authored field order (`sort_keys=False`,
matching `CharacterYamlPublisher`'s default); the default (`False`, or
omitted) sorts keys alphabetically, which is easier to diff across
package regenerations at the cost of not matching the source file's
order. Both are equally deterministic (Compiler Law #1's determinism
requirement #3, "maps and sets are serialized in stable order")
regardless of which is chosen -- `sort_keys=False` is stable because
Python dicts (and `yaml.safe_load`) preserve insertion order, not
because it's arbitrary.
"""

from __future__ import annotations

import yaml

from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.packaging.atomic_write import write_atomic
from numeria_forge.packaging.options import publisher_options
from numeria_forge.publishing.context import PublishContext
from numeria_forge.publishing.publisher import Publisher
from numeria_forge.publishing.result import PublishResult


class PackageEntityYamlPublisher(Publisher[CanonEntity]):
    """Publish one Canon entity as `<output_directory>/<id>.yaml`.

    Reads `PublisherSpec.options` via `PublishContext.metadata` (see
    `packaging.options.publisher_options`) rather than adding an
    `options` parameter to `publish()` -- the base `Publisher.publish
    (value, context)` signature stays exactly as it already was, so
    `CharacterYamlPublisher` and any other existing `Publisher`
    implementation needs no change at all.
    """

    VERSION = "1.0.0"

    @property
    def name(self) -> str:
        return "package-entity-yaml"

    def publish(self, value: CanonEntity, context: PublishContext) -> PublishResult:
        if not isinstance(value, CanonEntity):
            raise TypeError("PackageEntityYamlPublisher requires a CanonEntity.")

        preserve_order = bool(publisher_options(context).get("preserve_order", False))

        output_path = context.output_directory / f"{value.id}.yaml"
        output_path.parent.mkdir(parents=True, exist_ok=True)

        content = yaml.safe_dump(
            dict(value.data),
            sort_keys=not preserve_order,
            allow_unicode=True,
            default_flow_style=False,
        )

        write_atomic(output_path, content)

        return PublishResult(
            publisher=self.name, path=output_path, media_type="application/yaml"
        )
