"""`forge project reference add/remove/list` -- CLI tests (v0.80.0 --
"Project References").

Uses `typer.testing.CliRunner` for real CLI invocation, the same
pattern `tests/test_cli_graph.py` uses. `forge init`'s default
ontology doesn't declare `PROJECT_REFERENCES` (it only ships a
`REQUIRES` example, see `commands/init.py`'s `DEFAULT_ONTOLOGY`), so
`_seed_foundation` below overwrites it with one that does, mirroring
`test_cli_graph.py`'s own `write_ontology`-after-`init` pattern.
"""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from typer.testing import CliRunner

from numeria_forge.cli import app

runner = CliRunner()


def _write_entity(directory: Path, **fields: object) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "entity.yaml").write_text(
        yaml.safe_dump(fields, sort_keys=False), encoding="utf-8"
    )


ONTOLOGY = """
version: "1.0.0"
status: CANON

relationship_types:
  PROJECT_REFERENCES:
    source: Project
    target: [Character, Concept]
    category: platform
""".strip()


def _seed_foundation(tmp_path: Path) -> None:
    """`forge init`, a PROJECT_REFERENCES-aware ontology, one
    Workspace, two Projects (Alpha/Beta), and three Canon entities:
    a global Character, a Concept local to Alpha, and a Concept local
    to Beta -- enough to exercise valid references, redundant-local
    references, and cross-boundary references."""

    init_result = runner.invoke(app, ["init", str(tmp_path)])
    assert init_result.exit_code == 0

    knowledge_root = tmp_path / "knowledge"
    manifest_path = tmp_path / "numeria.yaml"
    manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    manifest["canon"] = {"governing_workspace": "NUM-WS-000001"}
    manifest_path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
    (knowledge_root / "ontology" / "relationship-types.yaml").write_text(
        ONTOLOGY, encoding="utf-8"
    )

    _write_entity(
        knowledge_root / "workspaces" / "main",
        id="NUM-WS-000001", type="Workspace", status="CANON", version="1.0.0",
        name="Main", slug="main",
    )
    _write_entity(
        knowledge_root / "users" / "owner",
        id="NUM-USR-000001", type="User", status="CANON", version="1.0.0",
        name="FIX Owner", slug="fix-owner", email="owner@example.com",
        display_name="FIX Owner", account_status="active",
    )
    _write_entity(
        knowledge_root / "memberships" / "owner-of-main",
        id="NUM-MEM-000001", type="WorkspaceMembership", status="CANON", version="1.0.0",
        name="FIX Owner membership", slug="fix-owner-main", user="NUM-USR-000001",
        workspace="NUM-WS-000001", role="owner", membership_status="active",
    )
    _write_entity(
        knowledge_root / "projects" / "alpha",
        id="NUM-PROJ-000001", type="Project", status="CANON", version="1.0.0",
        name="Alpha", slug="alpha", workspace={"id": "NUM-WS-000001"},
    )
    _write_entity(
        knowledge_root / "projects" / "beta",
        id="NUM-PROJ-000002", type="Project", status="CANON", version="1.0.0",
        name="Beta", slug="beta", workspace={"id": "NUM-WS-000001"},
    )
    _write_entity(
        knowledge_root / "characters" / "detective",
        id="NUM-CHR-000001", type="Character", status="CANON", version="1.0.0",
        name="Detective Derivative",
    )
    _write_entity(
        knowledge_root / "concepts" / "alpha-local",
        id="NUM-CON-000001", type="Concept", status="CANON", version="1.0.0",
        name="Alpha-Local Concept", project={"id": "NUM-PROJ-000001"},
    )
    _write_entity(
        knowledge_root / "concepts" / "beta-local",
        id="NUM-CON-000002", type="Concept", status="CANON", version="1.0.0",
        name="Beta-Local Concept", project={"id": "NUM-PROJ-000002"},
    )


def test_project_help_lists_reference_group() -> None:
    result = runner.invoke(app, ["project", "--help"])

    assert result.exit_code == 0
    assert "reference" in result.stdout


def test_reference_help_lists_all_three_subcommands() -> None:
    result = runner.invoke(app, ["project", "reference", "--help"])

    assert result.exit_code == 0

    for name in ("add", "remove", "list"):
        assert name in result.stdout


# ------------------------------------------------------------------ add


def test_reference_add_writes_a_project_references_relationship(
    tmp_path: Path,
) -> None:
    _seed_foundation(tmp_path)

    result = runner.invoke(
        app,
        [
            "project", "reference", "add",
            "NUM-PROJ-000001", "NUM-CHR-000001",
            "--as-user", "NUM-USR-000001",
            "--path", str(tmp_path),
        ],
    )

    assert result.exit_code == 0
    assert "NUM-CHR-000001" in result.stdout

    relationship_dirs = list((tmp_path / "knowledge" / "relationships").glob("NUM-REL-*"))
    assert len(relationship_dirs) == 1

    body = yaml.safe_load((relationship_dirs[0] / "entity.yaml").read_text())
    assert body["type"] == "PROJECT_REFERENCES"
    assert body["source"]["id"] == "NUM-PROJ-000001"
    assert body["target"]["id"] == "NUM-CHR-000001"
    assert body["target"]["type"] == "Character"


def test_reference_add_json_output(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)

    result = runner.invoke(
        app,
        [
            "project", "reference", "add",
            "NUM-PROJ-000001", "NUM-CHR-000001",
            "--as-user", "NUM-USR-000001",
            "--path", str(tmp_path), "--json",
        ],
    )

    assert result.exit_code == 0
    data = json.loads(result.stdout)
    assert data["project"] == "NUM-PROJ-000001"
    assert data["entity"] == "NUM-CHR-000001"


def test_reference_add_unknown_project_exits_1(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)

    result = runner.invoke(
        app,
        [
            "project", "reference", "add",
            "NUM-PROJ-999999", "NUM-CHR-000001",
            "--as-user", "NUM-USR-000001",
            "--path", str(tmp_path),
        ],
    )

    assert result.exit_code == 1
    assert "no Project found" in result.stdout


def test_reference_add_unknown_entity_exits_1(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)

    result = runner.invoke(
        app,
        [
            "project", "reference", "add",
            "NUM-PROJ-000001", "NUM-CHR-999999",
            "--as-user", "NUM-USR-000001",
            "--path", str(tmp_path),
        ],
    )

    assert result.exit_code == 1
    assert "no entity found" in result.stdout


def test_reference_add_invalid_target_type_exits_1(tmp_path: Path) -> None:
    """The seeded ontology only allows PROJECT_REFERENCES ->
    {Character, Concept} -- a Project referencing another Project
    isn't a registered target type."""

    _seed_foundation(tmp_path)

    result = runner.invoke(
        app,
        [
            "project", "reference", "add",
            "NUM-PROJ-000001", "NUM-PROJ-000002",
            "--as-user", "NUM-USR-000001",
            "--path", str(tmp_path),
        ],
    )

    assert result.exit_code == 1
    assert "not a valid" in result.stdout


def test_reference_add_duplicate_exits_1(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)

    first = runner.invoke(
        app,
        [
            "project", "reference", "add",
            "NUM-PROJ-000001", "NUM-CHR-000001",
            "--as-user", "NUM-USR-000001",
            "--path", str(tmp_path),
        ],
    )
    assert first.exit_code == 0

    second = runner.invoke(
        app,
        [
            "project", "reference", "add",
            "NUM-PROJ-000001", "NUM-CHR-000001",
            "--as-user", "NUM-USR-000001",
            "--path", str(tmp_path),
        ],
    )

    assert second.exit_code == 1
    assert "Already referenced" in second.stdout


# --------------------------------------------------------------- remove


def test_reference_remove_deletes_the_relationship(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)

    runner.invoke(
        app,
        [
            "project", "reference", "add",
            "NUM-PROJ-000001", "NUM-CHR-000001",
            "--as-user", "NUM-USR-000001",
            "--path", str(tmp_path),
        ],
    )

    relationships_dir = tmp_path / "knowledge" / "relationships"
    assert len(list(relationships_dir.glob("NUM-REL-*"))) == 1

    result = runner.invoke(
        app,
        [
            "project", "reference", "remove",
            "NUM-PROJ-000001", "NUM-CHR-000001",
            "--as-user", "NUM-USR-000001",
            "--path", str(tmp_path),
        ],
    )

    assert result.exit_code == 0
    assert len(list(relationships_dir.glob("NUM-REL-*"))) == 0


def test_reference_remove_nonexistent_exits_1(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)

    result = runner.invoke(
        app,
        [
            "project", "reference", "remove",
            "NUM-PROJ-000001", "NUM-CHR-000001",
            "--as-user", "NUM-USR-000001",
            "--path", str(tmp_path),
        ],
    )

    assert result.exit_code == 1
    assert "no PROJECT_REFERENCES" in result.stdout


# ----------------------------------------------------------------- list


def test_reference_list_shows_referenced_and_counts(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)

    runner.invoke(
        app,
        [
            "project", "reference", "add",
            "NUM-PROJ-000001", "NUM-CHR-000001",
            "--as-user", "NUM-USR-000001",
            "--path", str(tmp_path),
        ],
    )

    result = runner.invoke(
        app, ["project", "reference", "list", "NUM-PROJ-000001", "--path", str(tmp_path)]
    )

    assert result.exit_code == 0
    assert "NUM-CHR-000001" in result.stdout
    assert "1" in result.stdout  # referenced count
    assert "local" in result.stdout.lower()


def test_reference_list_json(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)

    runner.invoke(
        app,
        [
            "project", "reference", "add",
            "NUM-PROJ-000001", "NUM-CHR-000001",
            "--as-user", "NUM-USR-000001",
            "--path", str(tmp_path),
        ],
    )

    result = runner.invoke(
        app,
        [
            "project", "reference", "list", "NUM-PROJ-000001",
            "--path", str(tmp_path), "--json",
        ],
    )

    assert result.exit_code == 0
    data = json.loads(result.stdout)
    assert data["project"] == "NUM-PROJ-000001"
    assert data["local_count"] == 1  # Alpha's own local Concept
    assert [entry["id"] for entry in data["referenced"]] == ["NUM-CHR-000001"]


def test_reference_list_unknown_project_exits_1(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)

    result = runner.invoke(
        app, ["project", "reference", "list", "NUM-PROJ-999999", "--path", str(tmp_path)]
    )

    assert result.exit_code == 1
    assert "no Project found" in result.stdout


def test_reference_list_excludes_other_projects_local_entities(tmp_path: Path) -> None:
    """Beta's local Concept must never show up in Alpha's reference
    listing -- `for_project()`'s cross-Project isolation, exercised
    end-to-end through the CLI."""

    _seed_foundation(tmp_path)

    result = runner.invoke(
        app,
        [
            "project", "reference", "list", "NUM-PROJ-000001",
            "--path", str(tmp_path), "--json",
        ],
    )

    assert result.exit_code == 0
    data = json.loads(result.stdout)
    referenced_ids = {entry["id"] for entry in data["referenced"]}
    assert "NUM-CON-000002" not in referenced_ids
