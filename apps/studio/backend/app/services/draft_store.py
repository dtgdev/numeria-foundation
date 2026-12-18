"""Backend draft store (Studio Draft Lane §4.1, §4.4, §4.9-4.11; D1, D3, D7, D10).

Drafts are not Canon. They live in ``<repository>/var/drafts/<user>/<workspace>/<draft>/``,
which git ignores and no Canon reader scans (Phase 0 §2). Files are JSON,
never ``entity.yaml``:

* ``draft.json``: the draft (kind, title, content, server revision, the
  revision keys already applied, discard state, and for edit drafts the
  target record and its base hash).
* ``promotion.json``: the promotion record (see ``draft_promotion``).
* ``.sync.lock`` / ``.promote.lock``: host-wide ``flock`` files.

**Sync is idempotent** (§4.4): each request carries a revision key
(device ID, device revision, content hash) and the base server revision.
Under the draft's lock the server first checks whether the key was
already applied (then 200, nothing changes, no new draft), and only then
whether the base revision is stale (409 sync conflict). Drafts are
created by their device-generated ID, so a retried create can't make a
second draft.

Draft text is never logged: logs carry the draft ID, kind and failure
category only (§4.12).
"""

from __future__ import annotations

import contextlib
import errno
import fcntl
import hashlib
import json
import logging
import os
import re
import shutil
import time
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.core import repository_root
from numeria_forge.integrity.durable import write_bytes_durably

logger = logging.getLogger("numeria.studio.drafts")

DRAFT_ID_PATTERN = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
SAFE_SEGMENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
MAX_CONTENT_BYTES = 1_000_000
MAX_APPLIED_KEYS = 1000
PROMOTED_RETENTION = timedelta(days=7)  # D3
DISCARDED_RETENTION = timedelta(days=30)  # D3
LOCK_TIMEOUT_SECONDS = 30.0


class DraftError(Exception):
    """A draft request the server refuses. ``status`` and ``code`` map to the HTTP response."""

    def __init__(self, status: int, code: str, message: str, **extra: Any) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.extra = extra

    def detail(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message, **self.extra}


def not_found() -> DraftError:
    return DraftError(404, "not_found", "Not found.")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def content_sha256(content: Any) -> str:
    canonical = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def drafts_root() -> Path:
    return repository_root() / "var" / "drafts"


def _segment(value: str) -> str:
    if not SAFE_SEGMENT.fullmatch(value or ""):
        raise not_found()
    return value


def draft_folder(user_id: str, workspace_id: str, draft_id: str) -> Path:
    if not DRAFT_ID_PATTERN.fullmatch(draft_id or ""):
        raise not_found()
    return drafts_root() / _segment(user_id) / _segment(workspace_id) / draft_id


@contextlib.contextmanager
def file_lock(path: Path, *, blocking: bool = True, timeout: float = LOCK_TIMEOUT_SECONDS) -> Iterator[bool]:
    """Host-wide exclusive ``flock``. Yields False (without the lock) if non-blocking and busy."""

    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as error:
                if error.errno not in (errno.EAGAIN, errno.EACCES):
                    raise
                if not blocking:
                    yield False
                    return
                if time.monotonic() >= deadline:
                    raise DraftError(503, "draft_busy", "This draft is busy; try again.") from error
                time.sleep(0.02)
        try:
            yield True
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def read_json(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    write_bytes_durably(path, payload, mode=0o600, prefix=".draft-")


def _summary(draft: dict[str, Any], promotion: dict[str, Any] | None) -> dict[str, Any]:
    return {
        "id": draft["id"],
        "kind": draft["kind"],
        "title": draft.get("title") or "",
        "server_revision": draft["server_revision"],
        "updated_at": draft["updated_at"],
        "created_at": draft["created_at"],
        "discarded_at": draft.get("discarded_at"),
        "target": draft.get("target"),
        "promotion": _promotion_summary(promotion),
    }


def _promotion_summary(promotion: dict[str, Any] | None) -> dict[str, Any] | None:
    if not promotion:
        return None
    return {k: promotion.get(k) for k in ("key", "state", "canon_ids", "updated_at", "reserved")}


class DraftStore:
    # -- reading -----------------------------------------------------------

    def load(self, user_id: str, workspace_id: str, draft_id: str) -> tuple[Path, dict[str, Any]]:
        folder = draft_folder(user_id, workspace_id, draft_id)
        draft = read_json(folder / "draft.json")
        if draft is None:
            raise not_found()
        return folder, draft

    def get(self, user_id: str, workspace_id: str, draft_id: str) -> dict[str, Any]:
        folder, draft = self.load(user_id, workspace_id, draft_id)
        promotion = read_json(folder / "promotion.json")
        return {**_summary(draft, promotion), "content": draft["content"], "content_sha256": draft["content_sha256"]}

    def list(self, user_id: str, workspace_id: str, *, discarded: bool = False) -> list[dict[str, Any]]:
        """§4.9/§4.11: only this user's drafts in this workspace; never counts others."""

        base = drafts_root() / _segment(user_id) / _segment(workspace_id)
        if not base.is_dir():
            return []
        out: list[dict[str, Any]] = []
        now = datetime.now(timezone.utc)
        for folder in sorted(p for p in base.iterdir() if p.is_dir() and DRAFT_ID_PATTERN.fullmatch(p.name)):
            draft = read_json(folder / "draft.json")
            if draft is None:
                continue
            promotion = read_json(folder / "promotion.json")
            if self._expired(draft, promotion, now):
                self._purge(folder)
                continue
            if promotion and promotion.get("state") == "committed":
                continue  # promoted: no longer an unpublished draft
            if bool(draft.get("discarded_at")) != discarded:
                continue
            out.append(_summary(draft, promotion))
        out.sort(key=lambda d: d["updated_at"], reverse=True)
        return out

    @staticmethod
    def _expired(draft: dict[str, Any], promotion: dict[str, Any] | None, now: datetime) -> bool:
        if promotion and promotion.get("state") == "committed":
            committed = _parse_time(promotion.get("updated_at"))
            return committed is not None and now - committed > PROMOTED_RETENTION
        discarded = _parse_time(draft.get("discarded_at"))
        return discarded is not None and now - discarded > DISCARDED_RETENTION

    def _purge(self, folder: Path) -> None:
        with file_lock(folder / ".promote.lock", blocking=False) as got:
            if got:
                shutil.rmtree(folder, ignore_errors=True)
                logger.info("draft_purged id=%s", folder.name)

    # -- sync --------------------------------------------------------------

    def sync(
        self,
        user_id: str,
        workspace_id: str,
        draft_id: str,
        *,
        kind: str,
        title: str,
        content: Any,
        revision_key: dict[str, Any],
        base_server_revision: int,
        target: dict[str, Any] | None,
    ) -> dict[str, Any]:
        from app.services.draft_kinds import KINDS

        if kind not in KINDS:
            raise DraftError(422, "unknown_kind", f"Unknown draft kind {kind!r}.")
        encoded = json.dumps(content, ensure_ascii=False).encode("utf-8")
        if len(encoded) > MAX_CONTENT_BYTES:
            raise DraftError(
                413, "draft_too_large", f"Drafts are limited to {MAX_CONTENT_BYTES // 1000} KB.", limit=MAX_CONTENT_BYTES
            )
        key = "|".join(
            str(revision_key.get(part, "")) for part in ("device_id", "device_revision", "content_sha256")
        )
        folder = draft_folder(user_id, workspace_id, draft_id)
        with file_lock(folder / ".sync.lock"):
            draft = read_json(folder / "draft.json")
            # Deduplication first: an applied key returns 200 whatever its base.
            if draft is not None and key in draft.get("applied_keys", []):
                return {"server_revision": draft["server_revision"], "deduplicated": True}
            if draft is not None:
                if draft["kind"] != kind:
                    raise DraftError(409, "kind_mismatch", "This draft ID belongs to a different kind of draft.")
                promotion = read_json(folder / "promotion.json")
                if promotion and promotion.get("state") == "committed":
                    raise DraftError(409, "draft_promoted", "This draft has already been promoted to Canon.")
                if draft.get("discarded_at"):
                    raise DraftError(409, "draft_discarded", "This draft was discarded; restore it first.")
                if base_server_revision != draft["server_revision"]:
                    logger.info("draft_sync_conflict id=%s", draft_id)
                    raise DraftError(
                        409,
                        "sync_conflict",
                        "This draft changed on another device. Both versions are kept.",
                        server_revision=draft["server_revision"],
                    )
            elif base_server_revision != 0:
                # The account copy is gone (purged or discarded elsewhere).
                raise DraftError(409, "sync_conflict", "The account copy of this draft no longer exists.", server_revision=0)
            stamp = now_iso()
            if draft is None:
                draft = {
                    "id": draft_id,
                    "kind": kind,
                    "user": user_id,
                    "workspace": workspace_id,
                    "created_at": stamp,
                    "server_revision": 0,
                    "applied_keys": [],
                    "target": target,
                }
            draft["title"] = (title or "")[:200]
            draft["content"] = content
            draft["content_sha256"] = content_sha256(content)
            draft["server_revision"] += 1
            draft["updated_at"] = stamp
            if target and not draft.get("target"):
                draft["target"] = target
            draft["applied_keys"] = (draft.get("applied_keys", []) + [key])[-MAX_APPLIED_KEYS:]
            write_json(folder / "draft.json", draft)
            logger.info("draft_synced id=%s kind=%s revision=%d", draft_id, kind, draft["server_revision"])
            return {"server_revision": draft["server_revision"], "deduplicated": False}

    # -- discard / restore -------------------------------------------------

    def set_discarded(self, user_id: str, workspace_id: str, draft_id: str, discarded: bool) -> dict[str, Any]:
        folder = draft_folder(user_id, workspace_id, draft_id)
        with file_lock(folder / ".sync.lock"):
            draft = read_json(folder / "draft.json")
            if draft is None:
                raise not_found()
            promotion = read_json(folder / "promotion.json")
            if promotion and promotion.get("state") == "committed":
                raise DraftError(409, "draft_promoted", "This draft has already been promoted to Canon.")
            if not discarded and draft.get("discarded_at"):
                at = _parse_time(draft["discarded_at"])
                if at and datetime.now(timezone.utc) - at > DISCARDED_RETENTION:
                    raise not_found()
            draft["discarded_at"] = now_iso() if discarded else None
            draft["updated_at"] = now_iso()
            write_json(folder / "draft.json", draft)
            return _summary(draft, promotion)


draft_store = DraftStore()
