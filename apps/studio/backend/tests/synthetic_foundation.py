"""A small synthetic Numeria foundation for backend tests (canon-write-integrity §8).

Every record here is invented for tests. No real Canon record is read or
copied; only the ontology files (schema, not Canon records) are copied
from the repository. The root lives under pytest's ``tmp_path``, inside
the OS temp folder, and the Studio is pointed at it with
``NUMERIA_CANON_ROOT``, so reads, writes, the ledger and build output
all stay there.

IDs use the registered ``NUM-`` prefixes, because the Canon validators
check an ID's prefix against its type; the records' names and text are
marked as synthetic fixtures.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import yaml

REPOSITORY = Path(__file__).resolve().parents[4]

_MANIFEST = {
    "schema_version": "1.0",
    "foundation": {"id": "fix-foundation", "name": "FIX Synthetic Foundation", "version": "0.0.1"},
    "knowledge_root": "knowledge",
    "canon": {"governing_workspace": "NUM-WS-000001"},
    "package_workspaces": [],
}


def _base(record_id: str, record_type: str, **fields) -> dict:
    data = {"id": record_id, "type": record_type, "status": "CANON", "version": "1.0.0"}
    data.update(fields)
    return data


RECORDS: list[tuple[str, dict]] = [
    ("books/NUM-BOOK-000001-fix-book", _base("NUM-BOOK-000001", "Book", title="FIX Book One", name="FIX Book One")),
    ("characters/NUM-CHR-000001-fix-hero", _base("NUM-CHR-000001", "Character", name="FIX Hero", role="FIX hero role")),
    ("locations/NUM-LOC-000001-fix-hill", _base("NUM-LOC-000001", "Location", name="FIX Hill")),
    ("concepts/NUM-CON-000001-fix-counting", _base("NUM-CON-000001", "Concept", name="FIX Counting")),
    ("concepts/NUM-CON-000002-fix-adding", _base("NUM-CON-000002", "Concept", name="FIX Adding")),
    ("concepts/NUM-CON-000003-fix-multiplying", _base("NUM-CON-000003", "Concept", name="FIX Multiplying")),
    (
        "learning-objectives/NUM-LO-000001-fix-objective",
        _base("NUM-LO-000001", "LearningObjective", name="FIX Objective", objective="FIX objective text.", grade_band="Early"),
    ),
    (
        "lessons/NUM-LESSON-000001-fix-lesson",
        _base(
            "NUM-LESSON-000001",
            "Lesson",
            name="FIX Lesson",
            grade_band="Early",
            primary_concept={"id": "NUM-CON-000001"},
            primary_learning_objective={"id": "NUM-LO-000001"},
        ),
    ),
    ("scenes/NUM-SCN-000001-fix-opening", _base("NUM-SCN-000001", "Scene", name="FIX Opening", book={"id": "NUM-BOOK-000001"})),
    # Studio Draft Lane (D10-D12): synthetic workspaces, users and memberships.
    # Owner and editor can write Canon in FIX Workspace; the viewer can only
    # read it; the outsider belongs to another workspace only.
    *[
        (f"workspaces/{ws_id}-{slug}", _base(ws_id, "Workspace", name=name, slug=slug, owner_id=owner))
        for ws_id, slug, name, owner in (
            ("NUM-WS-000001", "fix-workspace", "FIX Workspace", "NUM-USR-000001"),
            ("NUM-WS-000002", "fix-other-workspace", "FIX Other Workspace", "NUM-USR-000004"),
        )
    ],
    *[
        (
            f"users/{user_id}-{slug}",
            _base(
                user_id,
                "User",
                name=name,
                slug=slug,
                email=f"{slug}@example.com",
                display_name=name,
                account_status="active",
            ),
        )
        for user_id, slug, name in (
            ("NUM-USR-000001", "fix-owner", "FIX Owner"),
            ("NUM-USR-000002", "fix-editor", "FIX Editor"),
            ("NUM-USR-000003", "fix-viewer", "FIX Viewer"),
            ("NUM-USR-000004", "fix-outsider", "FIX Outsider"),
        )
    ],
    *[
        (
            f"memberships/{mem_id}-{slug}",
            _base(
                mem_id,
                "WorkspaceMembership",
                name=slug,
                slug=slug,
                user=user_id,
                workspace=ws_id,
                role=role,
                membership_status="active",
            ),
        )
        for mem_id, slug, user_id, ws_id, role in (
            ("NUM-MEM-000001", "fix-owner-ws1", "NUM-USR-000001", "NUM-WS-000001", "owner"),
            ("NUM-MEM-000002", "fix-editor-ws1", "NUM-USR-000002", "NUM-WS-000001", "editor"),
            ("NUM-MEM-000003", "fix-viewer-ws1", "NUM-USR-000003", "NUM-WS-000001", "viewer"),
            ("NUM-MEM-000004", "fix-outsider-ws2", "NUM-USR-000004", "NUM-WS-000002", "owner"),
        )
    ],
]

FIX_WORKSPACE = "NUM-WS-000001"
FIX_OTHER_WORKSPACE = "NUM-WS-000002"
FIX_OWNER, FIX_EDITOR, FIX_VIEWER, FIX_OUTSIDER = "NUM-USR-000001", "NUM-USR-000002", "NUM-USR-000003", "NUM-USR-000004"

RELATIONSHIPS: list[tuple[str, str, str, str, str, str]] = [
    ("NUM-REL-000001", "LIVES_AT", "NUM-CHR-000001", "Character", "NUM-LOC-000001", "Location"),
    ("NUM-REL-000002", "REQUIRES", "NUM-CON-000002", "Concept", "NUM-CON-000001", "Concept"),
    ("NUM-REL-000003", "REQUIRES", "NUM-CON-000003", "Concept", "NUM-CON-000002", "Concept"),
    ("NUM-REL-000004", "PART_OF_BOOK", "NUM-SCN-000001", "Scene", "NUM-BOOK-000001", "Book"),
    ("NUM-REL-000005", "TEACHES_CONCEPT", "NUM-LESSON-000001", "Lesson", "NUM-CON-000001", "Concept"),
    ("NUM-REL-000006", "TEACHES_OBJECTIVE", "NUM-LESSON-000001", "Lesson", "NUM-LO-000001", "LearningObjective"),
]


def build(root: Path, *, with_git: bool = False) -> Path:
    """Create the synthetic foundation at ``root`` and return it."""

    knowledge = root / "knowledge"
    (knowledge / "ontology").mkdir(parents=True)
    for name in ("relationship-types.yaml", "entity-types.yaml"):
        source = REPOSITORY / "knowledge" / "ontology" / name
        if source.is_file():
            shutil.copyfile(source, knowledge / "ontology" / name)
    (root / "numeria.yaml").write_text(yaml.safe_dump(_MANIFEST, sort_keys=False), encoding="utf-8")

    for folder, data in RECORDS:
        path = knowledge / folder / "entity.yaml"
        path.parent.mkdir(parents=True)
        path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    for rel_id, rel_type, source, source_type, target, target_type in RELATIONSHIPS:
        path = knowledge / "relationships" / f"{rel_id}-{rel_type.lower()}" / "entity.yaml"
        path.parent.mkdir(parents=True)
        data = _base(
            rel_id,
            rel_type,
            source={"id": source, "type": source_type},
            target={"id": target, "type": target_type},
        )
        path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    if with_git:
        def git(*args: str) -> None:
            subprocess.run(
                ["git", "-C", str(root), "-c", "user.email=fix@example.com", "-c", "user.name=FIX", *args],
                check=True,
                capture_output=True,
            )

        git("init", "-q")
        git("add", "-A")
        git("commit", "-qm", "FIX synthetic foundation")
    return root


def session_token(response) -> str:
    """The session token a sign-in response set.

    B1: the cookie lives on ``Path=/api``, and sign-in also clears the
    pre-B1 cookie on ``/``, so ``response.cookies.get`` would see two.
    """

    for header in response.headers.get_list("set-cookie"):
        if header.startswith("numeria_session=") and "Path=/api" in header:
            return header.split(";", 1)[0].split("=", 1)[1]
    raise AssertionError(f"no session cookie in {response.status_code} {response.text[:200]}")
