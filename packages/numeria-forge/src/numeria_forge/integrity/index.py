"""An ID-level index of the Canon in one snapshot.

Only what integrity checks need is kept: each record's ID, type and
path, each relationship's type and endpoint IDs, and per-file problems.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

import yaml

from numeria_forge.integrity.ids import parse_id
from numeria_forge.integrity.snapshot import CANON_ROOT, Snapshot, UnreadableFile

try:  # pragma: no cover - depends on how PyYAML was built
    _Loader: Any = yaml.CSafeLoader
except AttributeError:  # pragma: no cover
    _Loader = yaml.SafeLoader

ENTITY_FILENAME = "entity.yaml"
RELATIONSHIPS_COLLECTION = "relationships"
ONTOLOGY_RELATIVE = "ontology/relationship-types.yaml"
ONTOLOGY_RELATIONSHIP_TYPES = f"{CANON_ROOT}/{ONTOLOGY_RELATIVE}"


@dataclass(frozen=True)
class Record:
    canon_id: str
    type: str
    path: str


@dataclass(frozen=True)
class RelationshipRecord:
    canon_id: str
    type: str
    source: str | None
    target: str | None
    path: str


@dataclass(frozen=True)
class FileProblem:
    code: str
    path: str
    message: str


@dataclass
class CanonIndex:
    records: list[Record] = field(default_factory=list)
    relationships: list[RelationshipRecord] = field(default_factory=list)
    legacy_declarations: list[Record] = field(default_factory=list)
    problems: list[FileProblem] = field(default_factory=list)
    canonical_relationship_types: dict[str, str] = field(default_factory=dict)
    """Maps ``type.casefold()`` to the ontology's canonical spelling."""

    def paths_by_id(self) -> dict[str, list[str]]:
        by_id: dict[str, list[str]] = defaultdict(list)
        for record in self.records:
            by_id[record.canon_id].append(record.path)
        return {canon_id: sorted(paths) for canon_id, paths in by_id.items()}

    def all_declared_ids(self) -> set[str]:
        """Every ID declared anywhere in the Canon roots, legacy files included."""

        return {r.canon_id for r in self.records} | {r.canon_id for r in self.legacy_declarations}


def is_entity_file(path: str, canon_name: str = CANON_ROOT) -> bool:
    return path.startswith(f"{canon_name}/") and PurePosixPath(path).name == ENTITY_FILENAME


def is_relationship_file(path: str, canon_name: str = CANON_ROOT) -> bool:
    parts = PurePosixPath(path).parts
    return is_entity_file(path, canon_name) and len(parts) >= 3 and parts[1] == RELATIONSHIPS_COLLECTION


def parse_yaml_mapping(content: bytes) -> dict[str, Any]:
    data = yaml.load(content.decode("utf-8"), Loader=_Loader)
    if not isinstance(data, dict):
        raise ValueError("Top level is not a mapping.")
    return data


def endpoint_id(value: Any) -> str | None:
    if isinstance(value, dict):
        candidate = value.get("id")
        return candidate if isinstance(candidate, str) and candidate else None
    return None


def build_index(snapshot: Snapshot) -> CanonIndex:
    index = CanonIndex()
    canon_name = snapshot.canon_name
    ontology_path = f"{canon_name}/{ONTOLOGY_RELATIVE}"

    for path in snapshot:
        if not path.startswith(f"{canon_name}/"):
            continue
        content = snapshot[path]
        entity_file = is_entity_file(path, canon_name)
        if isinstance(content, UnreadableFile):
            index.problems.append(FileProblem("canon.unreadable-file", path, content.reason))
            continue
        try:
            data = parse_yaml_mapping(content)
        except (UnicodeDecodeError, yaml.YAMLError, ValueError) as error:
            if entity_file:
                index.problems.append(
                    FileProblem("canon.malformed-file", path, f"{type(error).__name__}: {error}")
                )
            continue

        canon_id = data.get("id")
        record_type = data.get("type")
        type_text = record_type if isinstance(record_type, str) else ""

        if path == ontology_path:
            types = data.get("relationship_types")
            if isinstance(types, dict):
                index.canonical_relationship_types = {
                    str(name).casefold(): str(name) for name in types
                }
            continue

        if not entity_file:
            if isinstance(canon_id, str) and (canon_id.startswith("NUM-") or parse_id(canon_id)):
                index.legacy_declarations.append(Record(canon_id, type_text, path))
            continue

        if not isinstance(canon_id, str) or not canon_id.strip():
            index.problems.append(FileProblem("canon.missing-id", path, "No `id` field."))
            continue

        index.records.append(Record(canon_id, type_text, path))

        if is_relationship_file(path, canon_name):
            index.relationships.append(
                RelationshipRecord(
                    canon_id,
                    type_text,
                    endpoint_id(data.get("source")),
                    endpoint_id(data.get("target")),
                    path,
                )
            )

    return index


def relationship_identity(record_type: str, source: str, target: str) -> tuple[str, str, str]:
    """The approved duplicate rule (§12.1, §12.1a Option A).

    The type is compared after trimming and case folding; source and
    target IDs are compared exactly.
    """

    return (record_type.strip().casefold(), source, target)
