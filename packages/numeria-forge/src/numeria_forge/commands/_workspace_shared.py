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

import contextlib
import re
from collections.abc import Iterator
from pathlib import Path

import typer

from numeria_forge.integrity import (
    CanonAccessNotConfigured,
    CanonIdError,
    CanonLockTimeout,
    CanonWrite,
    CanonWriteRejected,
    LedgerError,
    active_write,
    open_canon_write,
)


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug or "entity"


def next_entity_id(knowledge_root: Path, entity_type: str) -> str:
    """The next ID for `entity_type`, from the shared allocator.

    Must be called inside `with CanonWrite(knowledge_root)` (or
    `open_canon_write`): the ID is reserved in the Canon ledger when that
    write commits, so it can never be handed out twice, even after the
    record is deleted (canon-write-integrity §4).
    """

    return active_write(knowledge_root).allocate_for_type(entity_type)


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
    rather than silently overwriting an existing entity. Must run inside
    an open `CanonWrite`; the file is written when that write commits.
    """

    directory = knowledge_root / collection / f"{entity_id}-{slug}"

    if directory.exists():
        raise FileExistsError(directory)

    entity_path = directory / "entity.yaml"
    # Staged in the open CanonWrite: validated and written when it commits.
    active_write(knowledge_root).create_file(entity_path, yaml_body)

    return entity_path


def next_relationship_id(knowledge_root: Path) -> str:
    """The next `NUM-REL` ID, from the shared allocator (see `next_entity_id`)."""

    return active_write(knowledge_root).allocate_for_type("Relationship")


@contextlib.contextmanager
def cli_canon_write(knowledge_root: Path, console) -> Iterator[CanonWrite]:
    """One CLI command's Canon write: allocate, validate and write as a
    single locked, all-or-nothing operation. Integrity rejections are
    printed and exit with code 1; nothing is written."""

    try:
        with open_canon_write(knowledge_root) as write:
            yield write
    except (CanonAccessNotConfigured, CanonWriteRejected, LedgerError, CanonIdError, CanonLockTimeout) as error:
        code = getattr(error, "code", None)
        console.print(f"[bold red]{code or 'Error'}:[/bold red] ", end="")
        console.print(str(error), markup=False, highlight=False)
        raise typer.Exit(code=1) from error
