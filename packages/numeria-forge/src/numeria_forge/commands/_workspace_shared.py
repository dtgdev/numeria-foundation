"""Shared helpers for `forge workspace` and `forge project` (v0.78.0 --
"Workspace Foundation"): sequential id assignment and entity.yaml
authoring. Split out from `commands/workspace.py` so `commands/
project.py` can reuse the identical id-assignment and directory-write
logic rather than duplicating it -- both commands create brand-new,
`slug`-required-from-day-one entity types (same Canon Law #1
convention as Realm/Shot/Page/Asset/... before them), so their
authoring mechanics are identical; only their YAML *content* differs.
"""

from __future__ import annotations

import re
from pathlib import Path

from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.domain.canon.prefixes import PREFIX_BY_TYPE, RELATIONSHIP_PREFIX


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug or "entity"


def next_entity_id(knowledge_root: Path, entity_type: str) -> str:
    """The next sequential id for `entity_type` (e.g. NUM-WS-000004),
    one past the highest-numbered entity of that type already in the
    Canon. Scans the real, currently-loaded Canon (not just directory
    names) so a stale or hand-renamed directory can never produce a
    duplicate id.
    """

    prefix = PREFIX_BY_TYPE[entity_type]
    canon = CanonLoader().load(knowledge_root)

    highest = 0
    pattern = re.compile(rf"^{re.escape(prefix)}-(\d{{6}})$")

    for entity in canon.by_type(entity_type):
        match = pattern.match(entity.id)
        if match:
            highest = max(highest, int(match.group(1)))

    return f"{prefix}-{highest + 1:06d}"


def write_entity(
    knowledge_root: Path,
    *,
    collection: str,
    entity_id: str,
    slug: str,
    yaml_body: str,
) -> Path:
    """Write a new `entity.yaml` to
    `<knowledge_root>/<collection>/<entity_id>-<slug>/entity.yaml`,
    matching Canon Law #1's `<id>-<slug>` directory convention.
    Raises `FileExistsError` if that directory is already taken,
    rather than silently overwriting an existing entity.
    """

    directory = knowledge_root / collection / f"{entity_id}-{slug}"

    if directory.exists():
        raise FileExistsError(directory)

    directory.mkdir(parents=True)
    entity_path = directory / "entity.yaml"
    entity_path.write_text(yaml_body, encoding="utf-8")

    return entity_path


def next_relationship_id(knowledge_root: Path) -> str:
    """The next sequential relationship id (e.g. NUM-REL-000697), one
    past the highest-numbered relationship entity already in the
    Canon (v0.80.0 -- "Project References", for `forge project
    reference add`). A relationship-specific sibling of
    `next_entity_id` above: relationship entities are id'd under one
    shared `NUM-REL` prefix (`RELATIONSHIP_PREFIX`) regardless of
    their `type` (`PROJECT_REFERENCES`, `HAS_ARTWORK_TAKE`, ...), so
    `next_entity_id`'s "scan `canon.by_type(entity_type)`" approach
    doesn't apply -- every relationship entity's `type` field holds
    its specific relationship type name, never the literal string
    'Relationship'. Scans `canon.relationships()` instead, matching
    `Canon.relationships()`'s own `entity.is_relationship` definition.
    """

    canon = CanonLoader().load(knowledge_root)

    highest = 0
    pattern = re.compile(rf"^{re.escape(RELATIONSHIP_PREFIX)}-(\d{{6}})$")

    for entity in canon.relationships():
        match = pattern.match(entity.id)
        if match:
            highest = max(highest, int(match.group(1)))

    return f"{RELATIONSHIP_PREFIX}-{highest + 1:06d}"
