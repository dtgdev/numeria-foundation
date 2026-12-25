"""Canon Write Access Hardening, Phase A-2 (§5.2 items 1-3).

Book release (A4), ``forge animation edit`` (A5) and generated or uploaded
media (A6) all go through ``CanonWrite``. A child process runs one real
operation against a synthetic FIX- Canon and is killed with SIGKILL at a
named D9 crash point (the hook only works for roots under the OS temp
folder). The test then runs recovery and checks what is on disk:

* killed before the complete marker -> the Canon (every file under
  ``knowledge/``, media included) is byte-identical to before;
* killed after the marker -> the new or changed record and its media file
  are both present.

The template root is the §5.1 route-success walk's end state, so every
record these operations need already exists. Placeholder providers only;
no network (C4). Synthetic data only.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

import route_success_steps as steps
import synthetic_foundation as fx
from app.main import app
from numeria_forge.integrity import CanonWrite, CanonWriteRejected, recover_incomplete_writes
from numeria_forge.integrity.journal import CRASH_ENV, journal_files
from numeria_forge.integrity.snapshot import WorkingTreeSnapshot
from numeria_forge.integrity.validator import ORPHAN_MEDIA, validate

BACKEND = Path(__file__).resolve().parents[1]
FORGE_SRC = BACKEND.parents[2] / "packages" / "numeria-forge" / "src"

BEFORE_COMPLETE = ["journal-pending", "ledger-appended", "applied-1", "applied-last"]
AFTER_COMPLETE = ["complete-marked"]
MEDIA_SUFFIXES = (".png", ".wav", ".mp3", ".jpg", ".jpeg", ".webp")


@pytest.fixture(scope="module")
def template(tmp_path_factory) -> dict:
    """A Canon in the route-success walk's end state, plus the IDs it made."""

    from app.core import CANON_ROOT_ENV
    from app.services import GraphService
    from app.services.compiler_service import CompilerService
    from app.services.session import SESSION_COOKIE_NAME

    root = fx.build(tmp_path_factory.mktemp("media-template") / "fix-repo", with_git=True)
    steps.seed(root)
    steps.CALLED.clear()
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(CANON_ROOT_ENV, str(root))
        GraphService.graph.cache_clear()
        CompilerService._clear_knowledge_model_cache()
        client = TestClient(app)
        login = client.post("/api/auth/login", json={"identifier": fx.FIX_OWNER})
        assert login.status_code == 200, login.text
        client.cookies.set(SESSION_COOKIE_NAME, fx.session_token(login))
        ctx = {"root": root, "client": client}
        for _, run in steps.STEPS:
            run(ctx)
    GraphService.graph.cache_clear()
    CompilerService._clear_knowledge_model_cache()
    steps.CALLED.clear()
    assert not journal_files(root)
    return {"root": root, "ids": {k: v for k, v in ctx.items() if isinstance(v, str)}}


@pytest.fixture
def root(template: dict, tmp_path: Path) -> Path:
    copy = tmp_path / "fix-repo"
    shutil.copytree(template["root"], copy, symlinks=True)
    return copy


def _knowledge(root: Path) -> dict[str, bytes]:
    base = root / "knowledge"
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(base.rglob("*"))
        if path.is_file() and not path.is_symlink()
    }


# One real Studio request in a child process, signed in as the FIX owner,
# with the Studio's cross-site headers.
API_CHILD = textwrap.dedent(
    """
    import json, os, sys
    from pathlib import Path
    from fastapi.testclient import TestClient
    from app.main import app
    from app.services.session import SESSION_COOKIE_NAME

    owner, method, url, body_kind, body = sys.argv[1:6]
    headers = {"Origin": "http://127.0.0.1:5173", "X-Numeria-Request": "1"}
    client = TestClient(app, base_url="http://127.0.0.1:8001", headers=headers)
    login = client.post("/api/auth/login", json={"identifier": owner})
    assert login.status_code == 200, login.text
    token = next(h.split(';', 1)[0].split('=', 1)[1] for h in login.headers.get_list('set-cookie')
                 if h.startswith(SESSION_COOKIE_NAME + '=') and 'Path=/api' in h)
    client.cookies.set(SESSION_COOKIE_NAME, token)
    kwargs = {}
    if body_kind == "json":
        kwargs["json"] = json.loads(body)
    elif body_kind == "file":
        kwargs["files"] = {"file": (Path(body).name, Path(body).read_bytes(), "image/png")}
    response = client.request(method, url, **kwargs)
    print(response.status_code, response.text[:400])
    sys.exit(0 if response.status_code < 300 else 3)
    """
)


def _run_api(root: Path, method: str, url: str, body_kind: str = "none", body: str = "", crash_at: str | None = None):
    from app.core import CANON_ROOT_ENV

    env = dict(os.environ)
    env.pop(CRASH_ENV, None)
    env.update({
        CANON_ROOT_ENV: str(root),
        "NUMERIA_NO_DOTENV": "1",
        "PYTHONPATH": os.pathsep.join([str(BACKEND), str(FORGE_SRC)]),
        "PYTHONDONTWRITEBYTECODE": "1",
    })
    if crash_at:
        env[CRASH_ENV] = crash_at
    script = root.parent / "api-child.py"
    script.write_text(API_CHILD)
    return subprocess.run(
        [sys.executable, str(script), fx.FIX_OWNER, method, url, body_kind, body],
        capture_output=True, text=True, env=env, timeout=120, cwd=str(BACKEND),
    )


def _run_cli(root: Path, args: list[str], crash_at: str | None = None):
    env = dict(os.environ)
    env.pop(CRASH_ENV, None)
    env.update({"PYTHONPATH": str(FORGE_SRC), "PYTHONDONTWRITEBYTECODE": "1"})
    if crash_at:
        env[CRASH_ENV] = crash_at
    return subprocess.run(
        [sys.executable, "-m", "numeria_forge.cli", *args, "--path", str(root / "knowledge")],
        capture_output=True, text=True, env=env, timeout=120,
    )


#: A picture that differs from every one the walk already stored.
NEW_PNG = steps.png(48, 48)


def _png_file(root: Path, name: str) -> str:
    path = root.parent / name
    path.write_bytes(NEW_PNG)
    return str(path)


def _operations(ids: dict) -> dict:
    """Each operation: how to run it, and how to tell it committed."""

    return {
        "artwork-generate": ("POST", f"/api/artwork-authoring/artwork/{ids['artwork_to_generate']}/generate", "none", None),
        "artwork-upload-take": ("POST", f"/api/artwork-authoring/artwork/{ids['artwork']}/takes/upload", "file", "fix-crash-take.png"),
        "artwork-attach-asset": ("POST", f"/api/artwork-authoring/artwork/{ids['artwork']}/asset", "file", "fix-crash-asset.png"),
        "voice-generate": ("POST", f"/api/voice-authoring/voice-lines/{ids['voice_line']}/generate", "none", None),
        "book-release": ("POST", f"/api/production-studio/productions/{ids['production']}/release", "json",
                         json.dumps({"version": "9.9"})),
    }


def _changed(before: dict[str, bytes], after: dict[str, bytes]) -> tuple[set[str], set[str]]:
    added = set(after) - set(before)
    modified = {k for k in set(after) & set(before) if after[k] != before[k]}
    return added, modified


def _run_operation(root: Path, ids: dict, name: str, crash_at: str | None = None):
    method, url, body_kind, body = _operations(ids)[name]
    if body_kind == "file":
        body = _png_file(root, body)
    return _run_api(root, method, url, body_kind, body or "", crash_at)


OPERATIONS = ["artwork-generate", "artwork-upload-take", "artwork-attach-asset", "voice-generate", "book-release"]


def _assert_committed(name: str, before: dict[str, bytes], after: dict[str, bytes]) -> None:
    added, modified = _changed(before, after)
    media_added = {p for p in added if p.endswith(MEDIA_SUFFIXES)}
    if name in ("artwork-generate", "artwork-upload-take", "voice-generate"):
        assert len(media_added) == 1, added
        media = next(iter(media_added))
        record = str(Path(media).parent / "entity.yaml")
        assert record in added, (media, added)
        data = yaml.safe_load(after[record])
        declared = (data.get("image") or data.get("audio") or {}).get("path")
        assert declared == Path(media).name
    elif name == "artwork-attach-asset":
        media_changed = {p for p in added | modified if p.endswith(MEDIA_SUFFIXES)}
        assert len(media_changed) == 1, (added, modified)
        media = next(iter(media_changed))
        record = str(Path(media).parent / "entity.yaml")
        assert yaml.safe_load(after[record])["image_path"] == Path(media).name
        assert after[media] == NEW_PNG
    else:  # book-release
        records = [p for p in modified if p.startswith("knowledge/productions/")]
        assert len(records) == 1, modified
        data = yaml.safe_load(after[records[0]])
        assert data["release"]["version"] == "9.9"
        assert data["release"]["released_by"] == fx.FIX_OWNER


@pytest.mark.parametrize("name", OPERATIONS)
def test_each_operation_commits_its_record_and_media_together(template: dict, root: Path, name: str) -> None:
    before = _knowledge(root)
    result = _run_operation(root, template["ids"], name)
    assert result.returncode == 0, result.stdout + result.stderr
    assert not journal_files(root)
    _assert_committed(name, before, _knowledge(root))
    assert validate(WorkingTreeSnapshot(root), check_media=True).passed


@pytest.mark.parametrize("point", BEFORE_COMPLETE)
@pytest.mark.parametrize("name", OPERATIONS)
def test_killed_before_the_complete_marker_leaves_no_media_and_no_change(
    template: dict, root: Path, name: str, point: str
) -> None:
    before = _knowledge(root)
    result = _run_operation(root, template["ids"], name, crash_at=point)
    assert result.returncode == -signal.SIGKILL, result.stdout + result.stderr

    recover_incomplete_writes(root / "knowledge")

    after = _knowledge(root)
    assert after == before  # byte-identical: no media file, no take folder, no record change
    assert not journal_files(root)
    report = validate(WorkingTreeSnapshot(root), check_media=True)
    assert report.passed
    assert not [f for f in report.findings if f.code == ORPHAN_MEDIA]


@pytest.mark.parametrize("point", AFTER_COMPLETE)
@pytest.mark.parametrize("name", OPERATIONS)
def test_killed_after_the_complete_marker_keeps_record_and_media(
    template: dict, root: Path, name: str, point: str
) -> None:
    before = _knowledge(root)
    result = _run_operation(root, template["ids"], name, crash_at=point)
    assert result.returncode == -signal.SIGKILL, result.stdout + result.stderr

    recover_incomplete_writes(root / "knowledge")

    assert not journal_files(root)
    _assert_committed(name, before, _knowledge(root))
    assert validate(WorkingTreeSnapshot(root), check_media=True).passed


# ------------------------------------------------------------ animation edit (A5)


def _record_path(root: Path, direction_id: str) -> Path:
    matches = [
        p for p in (root / "knowledge").rglob("entity.yaml")
        if (yaml.safe_load(p.read_text()) or {}).get("id") == direction_id
    ]
    assert len(matches) == 1, matches
    return matches[0]


EDIT_ARGS = ["animation", "edit", "{id}", "--camera", "1:zoom_out:0.2", "--intro-title", "FIX Crash Title"]


def _edit_args(direction_id: str) -> list[str]:
    return [a.replace("{id}", direction_id) for a in EDIT_ARGS]


@pytest.mark.parametrize("point", BEFORE_COMPLETE)
def test_animation_edit_killed_before_the_marker_changes_nothing(template: dict, root: Path, point: str) -> None:
    before = _knowledge(root)
    result = _run_cli(root, _edit_args(template["ids"]["direction"]), crash_at=point)
    assert result.returncode == -signal.SIGKILL, result.stdout + result.stderr
    recover_incomplete_writes(root / "knowledge")
    assert _knowledge(root) == before
    assert not journal_files(root)


@pytest.mark.parametrize("point", [None, *AFTER_COMPLETE])
def test_animation_edit_commits(template: dict, root: Path, point: str | None) -> None:
    direction = template["ids"]["direction"]
    result = _run_cli(root, _edit_args(direction), crash_at=point)
    if point:
        assert result.returncode == -signal.SIGKILL, result.stdout + result.stderr
        recover_incomplete_writes(root / "knowledge")
    else:
        assert result.returncode == 0, result.stdout + result.stderr
    assert not journal_files(root)
    data = yaml.safe_load(_record_path(root, direction).read_text())
    assert data["title_cards"]["intro_title"] == "FIX Crash Title"
    assert {"frame": 1, "mode": "zoom_out", "zoom": 0.2} in data["camera_plan"]


def test_animation_edit_refuses_an_ambiguous_id(template: dict, root: Path) -> None:
    direction = template["ids"]["direction"]
    original = _record_path(root, direction)
    duplicate = original.parent.parent / f"{original.parent.name}-copy" / "entity.yaml"
    duplicate.parent.mkdir()
    duplicate.write_bytes(original.read_bytes())
    before = _knowledge(root)

    result = _run_cli(root, _edit_args(direction))

    assert result.returncode == 1, result.stdout + result.stderr
    assert "refusing to choose one" in result.stdout
    assert _knowledge(root) == before


def test_book_release_refuses_an_ambiguous_production_id(template: dict, root: Path) -> None:
    production = template["ids"]["production"]
    original = _record_path(root, production)
    duplicate = original.parent.parent / f"{original.parent.name}-copy" / "entity.yaml"
    duplicate.parent.mkdir()
    duplicate.write_bytes(original.read_bytes())
    before = _knowledge(root)

    result = _run_operation(root, template["ids"], "book-release")

    assert result.returncode == 3, result.stdout + result.stderr
    assert result.stdout.startswith("409"), result.stdout
    assert _knowledge(root) == before


# ------------------------------------------------------------ rejected writes (A6)


@pytest.mark.parametrize("name", ["artwork-generate", "artwork-upload-take", "artwork-attach-asset", "voice-generate"])
def test_a_rejected_write_leaves_no_media_file(
    template: dict, root: Path, name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Validation refuses the write at commit: nothing, media included, lands."""

    from app.core import CANON_ROOT_ENV
    from app.services import GraphService
    from app.services.compiler_service import CompilerService
    from app.services.session import SESSION_COOKIE_NAME

    def refuse(self) -> None:
        if any(p.suffix.lower() in MEDIA_SUFFIXES for p in self._changes):
            raise CanonWriteRejected("FIX: refused by the test")

    monkeypatch.setenv(CANON_ROOT_ENV, str(root))
    monkeypatch.setattr(CanonWrite, "_check", refuse)
    GraphService.graph.cache_clear()
    CompilerService._clear_knowledge_model_cache()
    try:
        client = TestClient(app)
        login = client.post("/api/auth/login", json={"identifier": fx.FIX_OWNER})
        client.cookies.set(SESSION_COOKIE_NAME, fx.session_token(login))
        before = _knowledge(root)
        method, url, body_kind, body = _operations(template["ids"])[name]
        kwargs = {}
        if body_kind == "file":
            kwargs["files"] = {"file": (body, NEW_PNG, "image/png")}
        response = client.request(method, url, **kwargs)
        assert response.status_code >= 400, response.text
        assert _knowledge(root) == before
        assert not journal_files(root)
    finally:
        GraphService.graph.cache_clear()
        CompilerService._clear_knowledge_model_cache()


# ------------------------------------------------------------ Publishing agent (A4)


def test_publishing_agent_release_runs_inside_a_canon_write(
    template: dict, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The Publishing agent's release goes through the same CanonWrite."""

    from numeria_forge.agents.context import ProductionContext
    from numeria_forge.agents.specialists.publishing import PublishingAgent
    from numeria_forge.agents.task import AgentTask
    from numeria_forge.knowledge import CanonicalKnowledgeModel
    from numeria_forge.production import release as release_module

    opened: list[Path] = []
    real_open = release_module.open_canon_write

    def spy(knowledge_root, **options):
        opened.append(Path(knowledge_root))
        return real_open(knowledge_root, **options)

    monkeypatch.setattr(release_module, "open_canon_write", spy)
    production = template["ids"]["production"]
    knowledge = root / "knowledge"
    context = ProductionContext.build(
        production,
        query=CanonicalKnowledgeModel.build_from_root(knowledge).query,
        repository_root=root,
        compiled_root=root / "build",
        knowledge_root=knowledge,
        acting_as=fx.FIX_OWNER,
    )
    result = PublishingAgent().execute(
        AgentTask(production_id=production, action_id="release_book", parameters={"version": "7.0"}), context
    )

    assert result.category.value != "invalid_input", result.message
    assert "Released version '7.0'" in result.message, result.message
    assert [p.resolve() for p in opened] == [knowledge.resolve()]
    data = yaml.safe_load(_record_path(root, production).read_text())
    assert data["release"]["version"] == "7.0"
    assert not journal_files(root)
    assert validate(WorkingTreeSnapshot(root), check_media=True).passed
