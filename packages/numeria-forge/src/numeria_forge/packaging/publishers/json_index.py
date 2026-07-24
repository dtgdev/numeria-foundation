"""Publisher type `"json-index"`: one JSON file per *package*, listing
every entity the package selected (v0.23.0).

Unlike `"yaml"`/`"markdown"` (`per-entity` granularity -- one output
file per selected `CanonEntity`), this publisher is `per-package`
granularity: `PackageExecutor` calls it once per package, passing the
entire selected-entity tuple as `value` in one shot, and it writes a
single `index.json` describing the whole selection. This is the
publisher type `PublisherTypeRegistry` distinguishes with the
`granularity="per-package"` tag -- see `registry.py`'s module
docstring.

Deliberately not the spec example manifest's `"tutor-json"` type: that
name implies a specific AI-tutor consumption schema this codebase has
no precedent for (no tutor-runtime payload shape exists anywhere in
Forge today). `"json-index"` is the generic, precedent-justified
shape -- an index/manifest of what a package contains -- and is reused
(named `tutor-runtime` at the *package* level, not the publisher
level) to satisfy the golden-path acceptance scenario's "three
packages" structure. See `MULTI_PACKAGE_PUBLISHING.md` for the full
reasoning.
"""

from __future__ import annotations

import json

from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.packaging.atomic_write import write_atomic
from numeria_forge.publishing.context import PublishContext
from numeria_forge.publishing.publisher import Publisher
from numeria_forge.publishing.result import PublishResult


def _entity_summary(entity: CanonEntity) -> dict:
    return {
        "id": entity.id,
        "type": entity.type,
        "title": entity.get("title") or entity.get("name") or entity.id,
    }


class PackageJsonIndexPublisher(Publisher[tuple]):
    """Publish every selected entity in a package as one `index.json`."""

    VERSION = "1.0.0"

    @property
    def name(self) -> str:
        return "package-json-index"

    def publish(self, value: tuple, context: PublishContext) -> PublishResult:
        entities = tuple(value)
        if not all(isinstance(item, CanonEntity) for item in entities):
            raise TypeError(
                "PackageJsonIndexPublisher requires a tuple of CanonEntity."
            )

        # Entities arrive pre-sorted by id (`PackageSelector.select`),
        # so this list is already in stable order -- no re-sort needed
        # for Compiler Law #1 determinism.
        payload = {
            "entity_count": len(entities),
            "entities": [_entity_summary(entity) for entity in entities],
        }
        content = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False)

        output_path = context.output_directory / "index.json"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(output_path, content)

        return PublishResult(
            publisher=self.name, path=output_path, media_type="application/json"
        )
