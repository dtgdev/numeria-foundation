"""`forge curriculum plan` -- CLI tests.

Same `CliRunner` pattern as `tests/test_cli_learn.py`. Note `forge
init` does not scaffold `knowledge/curriculum/grade-bands.yaml` --
these tests write it manually, the same way `test_cli_learn.py`
writes Concepts manually after `init`.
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


def _seed_one_lesson(tmp_path: Path) -> None:
    init_result = runner.invoke(app, ["init", str(tmp_path)])
    assert init_result.exit_code == 0

    knowledge_root = tmp_path / "knowledge"

    _write_entity(
        knowledge_root / "concepts" / "delta",
        id="CON-DELTA", type="Concept", status="CANON", version="1.0.0",
        name="Delta",
    )
    _write_entity(
        knowledge_root / "objectives" / "recognize",
        id="LO-RECOGNIZE", type="LearningObjective", status="CANON",
        version="1.0.0", name="Recognize Change",
    )
    _write_entity(
        knowledge_root / "lessons" / "lesson-1",
        id="LESSON-1", type="Lesson", status="CANON", version="1.0.0",
        name="Noticing Delta", grade_band="Early",
        estimated_duration_minutes=20,
    )
    _write_entity(
        knowledge_root / "relationships" / "teaches-concept",
        id="REL-001", type="TEACHES_CONCEPT", status="CANON", version="1.0.0",
        source={"id": "LESSON-1", "type": "Lesson"},
        target={"id": "CON-DELTA", "type": "Concept"},
    )
    _write_entity(
        knowledge_root / "relationships" / "teaches-objective",
        id="REL-002", type="TEACHES_OBJECTIVE", status="CANON", version="1.0.0",
        source={"id": "LESSON-1", "type": "Lesson"},
        target={"id": "LO-RECOGNIZE", "type": "LearningObjective"},
    )

    (knowledge_root / "curriculum").mkdir(parents=True, exist_ok=True)
    (knowledge_root / "curriculum" / "grade-bands.yaml").write_text(
        'grade_bands:\n  Early:\n    ages: "5-7"\n', encoding="utf-8"
    )


def test_curriculum_help_lists_plan_subcommand() -> None:
    result = runner.invoke(app, ["curriculum", "--help"])

    assert result.exit_code == 0
    assert "plan" in result.stdout


def test_curriculum_plan_lists_the_scheduled_lesson(tmp_path: Path) -> None:
    _seed_one_lesson(tmp_path)

    result = runner.invoke(app, ["curriculum", "plan", "Early", str(tmp_path)])

    assert result.exit_code == 0
    assert "LESSON-1" in result.stdout
    assert "Noticing Delta" in result.stdout


def test_curriculum_plan_json(tmp_path: Path) -> None:
    _seed_one_lesson(tmp_path)

    result = runner.invoke(
        app, ["curriculum", "plan", "Early", str(tmp_path), "--json"]
    )

    assert result.exit_code == 0
    data = json.loads(result.stdout)
    assert data["grade_band"] == "Early"
    assert data["success"] is True
    assert data["lessons"] == ["LESSON-1"]


def test_curriculum_plan_for_unknown_grade_band_reports_the_error(
    tmp_path: Path,
) -> None:
    _seed_one_lesson(tmp_path)

    result = runner.invoke(
        app, ["curriculum", "plan", "Nonexistent", str(tmp_path)]
    )

    assert result.exit_code == 0
    assert "not a declared grade band" in result.stdout
