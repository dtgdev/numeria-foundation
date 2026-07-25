"""`forge compile` -- CLI tests.

Same `CliRunner` pattern as `tests/test_cli_graph.py` / `test_cli_learn.py`.

Until v0.20.0, `forge compile` had no dedicated CLI-level test at all --
only `FoundationCompiler` (the class it wraps) was tested directly. The
reason became clear while trying to write one: `forge compile`, run as
a real CLI command against a freshly `forge init`-ed project (i.e. any
project other than this monorepo) with real content, raised an
unhandled TemplateNotFound. See foundation_compiler.py's
_resolve_template_root and pyproject.toml's package-data entry for the
fix (templates now ship inside the installed package, located via
importlib.resources, rather than being resolved relative to the
*target* project's directory layout). These tests exercise exactly the
scenario that used to crash.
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


def test_compile_on_a_freshly_initialized_empty_canon_succeeds(
    tmp_path: Path,
) -> None:
    init_result = runner.invoke(app, ["init", str(tmp_path)])
    assert init_result.exit_code == 0

    result = runner.invoke(app, ["compile", str(tmp_path)])

    assert result.exit_code == 0
    assert "Build succeeded." in result.stdout


def test_compile_with_real_content_and_no_template_root_flag(
    tmp_path: Path,
) -> None:
    """The regression case: a standalone project (not this monorepo)
    with one real, valid Canon entity, compiled through the actual CLI
    entry point -- no way to pass template_root even if you wanted to,
    since `forge compile` exposes no such flag. Must succeed."""

    init_result = runner.invoke(app, ["init", str(tmp_path)])
    assert init_result.exit_code == 0

    _write_entity(
        tmp_path / "knowledge" / "characters" / "NUM-CHR-000001-derivative",
        id="NUM-CHR-000001",
        type="Character",
        status="CANON",
        version="1.0.0",
        name="Derivative",
        slug="derivative",
        role="Detective",
    )

    result = runner.invoke(app, ["compile", str(tmp_path)])

    assert result.exit_code == 0
    assert "Build succeeded." in result.stdout
    assert "1 Character" in result.stdout

    readme = (
        tmp_path
        / "build"
        / "canon"
        / "character"
        / "NUM-CHR-000001-derivative"
        / "README.md"
    )
    assert readme.is_file()
    assert "Derivative" in readme.read_text(encoding="utf-8")


def test_compile_json_output_is_valid_and_matches_the_report(
    tmp_path: Path,
) -> None:
    init_result = runner.invoke(app, ["init", str(tmp_path)])
    assert init_result.exit_code == 0

    result = runner.invoke(app, ["compile", str(tmp_path), "--json"])

    assert result.exit_code == 0

    data = json.loads(result.stdout)
    assert data["success"] is True
    assert "stages_executed" in data
    assert "duration_seconds" in data
    assert "entity_counts" in data
    assert "diagnostics" in data


def test_compile_fails_on_invalid_canon(tmp_path: Path) -> None:
    init_result = runner.invoke(app, ["init", str(tmp_path)])
    assert init_result.exit_code == 0

    # Wrong directory name -- violates Canon Law #1.
    _write_entity(
        tmp_path / "knowledge" / "characters" / "wrong-directory-name",
        id="NUM-CHR-000001",
        type="Character",
        status="CANON",
        version="1.0.0",
        name="Derivative",
        slug="derivative",
        role="Detective",
    )

    result = runner.invoke(app, ["compile", str(tmp_path)])

    assert result.exit_code == 1
    assert "Build failed." in result.stdout


def test_compile_appears_in_help(tmp_path: Path) -> None:
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "compile" in result.stdout


def test_compile_profile_writes_a_profile_report_and_says_so(tmp_path: Path) -> None:
    init_result = runner.invoke(app, ["init", str(tmp_path)])
    assert init_result.exit_code == 0

    result = runner.invoke(app, ["compile", str(tmp_path), "--profile"])

    assert result.exit_code == 0
    assert "Build succeeded." in result.stdout

    profile_path = tmp_path / "build" / "reports" / "profile.txt"
    assert profile_path.is_file()
    # Rich's console wraps long lines (and, for a long enough path, can
    # even split a single word across the wrap), so only the stable
    # message prefix is checked here -- the real assertion is that the
    # file actually exists, above.
    assert "Profile written to" in result.stdout


def test_compile_without_profile_flag_never_writes_a_profile_report(
    tmp_path: Path,
) -> None:
    init_result = runner.invoke(app, ["init", str(tmp_path)])
    assert init_result.exit_code == 0

    result = runner.invoke(app, ["compile", str(tmp_path)])

    assert result.exit_code == 0
    assert not (tmp_path / "build" / "reports" / "profile.txt").is_file()
