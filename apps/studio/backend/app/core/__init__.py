from __future__ import annotations

import logging
import os
import re
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import yaml

from app.models import (
    CanonDuplicateId,
    CanonDuplicateRelationship,
    CanonEntity,
    CanonGraph,
    CanonIdPathMismatch,
    CanonIntegrity,
    CanonLoadIssue,
    CanonMultipleProductions,
    CanonRelationship,
    CanonSummary,
)


# Canon-Safe Story Workspace (plan rev 4, Phase 1): optional fixture root
# for manual verification against synthetic data. Accepted only when it
# points inside the system temp directory and is not itself (or inside)
# a `knowledge/` directory -- it is never a way to point the Studio at a
# real Foundation.
CANON_ROOT_ENV = "NUMERIA_CANON_ROOT"

_ID_PREFIX = re.compile(r"^([A-Z]+-[A-Z]+-\d+)")

# Phase 6 observability: IDs, paths and categories only -- never story
# text, prompts or image contents.
integrity_logger = logging.getLogger("numeria.canon.integrity")


class CanonRootRejected(RuntimeError):
    """Raised when a fixture root fails the synthetic-only guard."""


def repository_root() -> Path:
    """The repository root, or the guarded synthetic root in NUMERIA_CANON_ROOT.

    Honouring the override here (canon-write-integrity §8) sends every
    Studio read *and write* -- Canon records, the ledger, build output --
    to the synthetic temp root during tests and walkthroughs, never to
    the real checkout.
    """
    override = os.environ.get(CANON_ROOT_ENV)
    if override:
        return guard_fixture_root(Path(override))

    current = Path(__file__).resolve()

    for parent in current.parents:
        if (parent / "knowledge").is_dir():
            return parent

    raise RuntimeError(
        "Unable to locate repository root containing knowledge/."
    )


def guard_fixture_root(root: Path) -> Path:
    """Synthetic-only guard (plan §4a.3). Returns the resolved root."""
    resolved = root.resolve()
    temp_dir = Path(tempfile.gettempdir()).resolve()

    if "knowledge" in resolved.parts:
        raise CanonRootRejected(
            f"{resolved} is inside a knowledge/ directory; refusing."
        )

    if temp_dir != resolved and temp_dir not in resolved.parents:
        raise CanonRootRejected(
            f"{resolved} is not under the system temp directory "
            f"({temp_dir}); refusing."
        )

    if not (resolved / "knowledge").is_dir():
        raise CanonRootRejected(
            f"{resolved} has no knowledge/ directory."
        )

    return resolved


def canon_root() -> Path:
    override = os.environ.get(CANON_ROOT_ENV)
    if override:
        return guard_fixture_root(Path(override))
    return repository_root()


def load_yaml(path: Path) -> dict[str, Any]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise RuntimeError(f"Failed to load {path}: {exc}") from exc

    if not isinstance(data, dict):
        raise RuntimeError(f"{path} must contain a YAML mapping.")

    return data


def _read_entity_file(
    path: Path,
) -> tuple[dict[str, Any] | None, CanonLoadIssue | None]:
    """Per-file read that never raises: (data, issue). The caller fills
    in the issue's relative path."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return None, CanonLoadIssue(
            path="", category="unreadable", message=str(exc)
        )

    try:
        data = yaml.safe_load(text) or {}
    except yaml.YAMLError as exc:
        return None, CanonLoadIssue(
            path="", category="malformed", message=str(exc)
        )

    if not isinstance(data, dict):
        return None, CanonLoadIssue(
            path="",
            category="malformed",
            message="File must contain a YAML mapping.",
        )

    return data, None


def _pointer_id(value: Any) -> str | None:
    if isinstance(value, dict):
        candidate = value.get("id")
        return str(candidate) if candidate else None
    return None


def _build_integrity(
    entities: list[CanonEntity],
    relationships: list[CanonRelationship],
    load_issues: list[CanonLoadIssue],
) -> CanonIntegrity:
    paths_by_id: dict[str, list[str]] = defaultdict(list)
    for record in [*entities, *relationships]:
        paths_by_id[record.id].append(record.path)

    duplicate_ids = [
        CanonDuplicateId(id=entity_id, paths=sorted(paths))
        for entity_id, paths in sorted(paths_by_id.items())
        if len(paths) > 1
    ]

    mismatches: list[CanonIdPathMismatch] = []
    for record in [*entities, *relationships]:
        directory = Path(record.path).parent.name
        match = _ID_PREFIX.match(directory)
        if match and match.group(1) != record.id:
            mismatches.append(
                CanonIdPathMismatch(
                    id=record.id,
                    path=record.path,
                    directory_id=match.group(1),
                )
            )

    edges: dict[tuple[str, str, str], list[CanonRelationship]] = defaultdict(list)
    for relationship in relationships:
        edges[
            (relationship.type, relationship.source, relationship.target)
        ].append(relationship)

    duplicate_relationships = [
        CanonDuplicateRelationship(
            type=key[0],
            source=key[1],
            target=key[2],
            relationship_ids=sorted(r.id for r in group),
            paths=sorted(r.path for r in group),
        )
        for key, group in sorted(edges.items())
        if len(group) > 1
    ]

    entity_types = {entity.id: entity.type for entity in entities}
    productions_by_book: dict[str, set[str]] = defaultdict(set)
    for entity in entities:
        if entity.type == "Production":
            book_id = _pointer_id(entity.data.get("book"))
            if book_id:
                productions_by_book[book_id].add(entity.id)
    for relationship in relationships:
        if (
            relationship.type == "HAS_PRODUCTION"
            and entity_types.get(relationship.target, "Production")
            == "Production"
        ):
            productions_by_book[relationship.source].add(relationship.target)

    multiple_productions = [
        CanonMultipleProductions(
            book_id=book_id, production_ids=sorted(production_ids)
        )
        for book_id, production_ids in sorted(productions_by_book.items())
        if len(production_ids) > 1
    ]

    return CanonIntegrity(
        load_issues=sorted(load_issues, key=lambda issue: issue.path),
        duplicate_ids=duplicate_ids,
        id_path_mismatches=mismatches,
        duplicate_relationships=duplicate_relationships,
        multiple_productions=multiple_productions,
    )


def load_canon(root: Path | None = None) -> CanonGraph:
    """Load the Canon under the shared read lock (canon-write-integrity
    §5.2.4), so the graph never reflects half of a multi-file write."""
    from numeria_forge.integrity.lock import canon_read_lock

    resolved = guard_fixture_root(root) if root is not None else canon_root()
    with canon_read_lock(resolved):
        return _load_canon_unlocked(resolved)


def _load_canon_unlocked(root: Path) -> CanonGraph:
    """Walk `<root>/knowledge/**/entity.yaml` into a CanonGraph.

    Per-file collection: a single unreadable or malformed file no longer
    fails the whole load, and nothing is skipped silently -- every such
    file becomes a `CanonLoadIssue` in `graph.integrity`. Duplicate ids,
    id/path mismatches, duplicate relationships and multiple Productions
    per Book are reported, never resolved. Read-only.
    """
    knowledge_root = root / "knowledge"

    entities: list[CanonEntity] = []
    relationships: list[CanonRelationship] = []
    load_issues: list[CanonLoadIssue] = []

    for path in sorted(knowledge_root.rglob("entity.yaml")):
        relative_path = str(path.relative_to(root))
        data, issue = _read_entity_file(path)

        if issue is not None:
            issue.path = relative_path
            load_issues.append(issue)
            continue

        assert data is not None
        entity_id = data.get("id")
        entity_type = data.get("type")

        if not entity_id or not entity_type:
            load_issues.append(
                CanonLoadIssue(
                    path=relative_path,
                    category="missing_id",
                    message="Entity file has no id or no type.",
                )
            )
            continue

        if "relationships" in path.parts:
            source = data.get("source") or {}
            target = data.get("target") or {}

            source_id = source.get("id") if isinstance(source, dict) else None
            target_id = target.get("id") if isinstance(target, dict) else None

            if not source_id or not target_id:
                load_issues.append(
                    CanonLoadIssue(
                        path=relative_path,
                        category="missing_endpoint",
                        message=(
                            f"Relationship {entity_id} is missing "
                            "source.id or target.id."
                        ),
                    )
                )
                continue

            relationships.append(
                CanonRelationship(
                    id=str(entity_id),
                    type=str(entity_type),
                    source=str(source_id),
                    target=str(target_id),
                    path=relative_path,
                    data=data,
                )
            )
            continue

        name = data.get("name") or data.get("title") or entity_id

        entities.append(
            CanonEntity(
                id=str(entity_id),
                type=str(entity_type),
                name=str(name),
                path=relative_path,
                data=data,
            )
        )

    summary = CanonSummary(
        entities=len(entities),
        relationships=len(relationships),
        entity_types=dict(
            sorted(Counter(entity.type for entity in entities).items())
        ),
        relationship_types=dict(
            sorted(
                Counter(
                    relationship.type for relationship in relationships
                ).items()
            )
        ),
    )

    integrity = _build_integrity(entities, relationships, load_issues)
    _log_integrity(integrity)

    return CanonGraph(
        entities=entities,
        relationships=relationships,
        summary=summary,
        integrity=integrity,
    )


def _log_integrity(integrity: CanonIntegrity) -> None:
    for issue in integrity.load_issues:
        integrity_logger.warning(
            "canon_load_issue category=%s path=%s", issue.category, issue.path
        )
    for duplicate in integrity.duplicate_ids:
        integrity_logger.warning(
            "canon_duplicate_id id=%s paths=%s",
            duplicate.id,
            ",".join(duplicate.paths),
        )
    for mismatch in integrity.id_path_mismatches:
        integrity_logger.warning(
            "canon_id_path_mismatch id=%s directory_id=%s path=%s",
            mismatch.id,
            mismatch.directory_id,
            mismatch.path,
        )
    for edge in integrity.duplicate_relationships:
        integrity_logger.warning(
            "canon_duplicate_relationship type=%s source=%s target=%s ids=%s",
            edge.type,
            edge.source,
            edge.target,
            ",".join(edge.relationship_ids),
        )
    for multi in integrity.multiple_productions:
        integrity_logger.warning(
            "canon_multiple_productions book_id=%s production_ids=%s",
            multi.book_id,
            ",".join(multi.production_ids),
        )
