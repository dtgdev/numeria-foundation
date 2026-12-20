"""Promote to Canon: explicit, all-or-nothing and idempotent on the server (Studio Draft Lane §4.5-4.8).

Procedure for ``POST .../drafts/{id}/promote`` with idempotency key K
(the same in every process on the host):

1. Take the draft's promotion lock (``.promote.lock``, a host-wide
   ``flock``). If another request holds it for a *different* key, answer
   409 ``promotion_in_progress`` at once; for the same key, wait.
2. Recover any interrupted Canon write (D9), then read the promotion
   record (``promotion.json``):
   committed with K: return the stored result, write nothing;
   committed with another key: 409 ``draft_already_promoted``;
   failed with K: return that failure;
   started (a dead attempt, since we hold the lock and recovery found
   no journal): never reached its journal, so it is "not started".
3. Durably record K as **started**.
4. One ``CanonWrite`` labelled K (D8). Its guard refuses the transaction
   if K already reserved IDs. Edit drafts are refused unless the target
   record still has the draft's base hash (§4.8, D5). The kind's own
   service code runs inside the transaction, and the **committed record
   is the transaction's companion file**, durable exactly when the Canon
   change is; its rollback content marks K **failed** (D9).
5. Fallbacks, only if the record was lost: for creates, IDs in the ledger
   under K mean K never runs again (committed if all its records exist,
   otherwise "needs review"); for edits, the target's hash decides
   (equal to the recorded result: committed; equal to the base: run;
   neither: "needs review", never replayed).
"""

from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path
from typing import Any

from app.core import repository_root
from app.services.draft_kinds import KINDS, DraftContentInvalid
from app.services.draft_store import (
    DraftError,
    draft_folder,
    file_lock,
    now_iso,
    read_json,
    write_json,
)
from numeria_forge.integrity import (
    CanonAccessNotConfigured,
    AmbiguousCanonIdError,
    CanonIdNotFoundError,
    CanonLockTimeout,
    CanonScanIncompleteError,
    CanonWrite,
    CanonWriteRejected,
    CanonWriteRequired,
    CommitOutcomeUnknown,
    EventLabelAlreadyUsed,
    LedgerError,
    recover_incomplete_writes,
    resolve_record_path,
)
from numeria_forge.integrity.ledger import read_ledger

logger = logging.getLogger("numeria.studio.drafts")

KEY_PATTERN = re.compile(r"promote-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


class _EditConflict(Exception):
    def __init__(self, current: str | None) -> None:
        super().__init__("edit conflict")
        self.current = current


def _knowledge() -> Path:
    return repository_root() / "knowledge"


def _relative(path: Path) -> str:
    try:
        return Path(path).resolve().relative_to(repository_root().resolve()).as_posix()
    except ValueError:
        return str(path)


def _sha(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def record_base(canon_id: str) -> dict[str, Any]:
    """The target of an edit draft: the one file declaring ``canon_id`` and its hash now."""

    try:
        path = resolve_record_path(_knowledge(), canon_id)
    except CanonIdNotFoundError as error:
        raise DraftError(404, "not_found", f"{canon_id} was not found.") from error
    return {"canon_id": canon_id, "path": _relative(path), "base_sha256": _sha(path)}


def _key_rows(key: str) -> list[str]:
    """IDs the ledger holds under ``key``. Raises ``LedgerError`` if the
    ledger can't be read: an unreadable ledger never means "no rows"."""

    return sorted(r.canon_id for r in read_ledger(repository_root()).reservations_for_event(key))


def _reserved(key: str) -> bool | None:
    """Whether a promotion with this key reserved any ID: the durable ledger
    decides. ``None`` (unknown) if the ledger can't be read."""

    try:
        return bool(_key_rows(key))
    except LedgerError:
        return None


def _outcome_unavailable(key: str, error: LedgerError) -> DraftError:
    return DraftError(
        503,
        "outcome_unavailable",
        f"The promotion's outcome can't be determined because the Canon ledger can't be read ({error}). "
        "Nothing will be applied twice; try again once the ledger is readable.",
        promotion={"state": "unknown", "key": key},
    )


def _all_present(ids: list[str]) -> bool:
    for canon_id in ids:
        try:
            resolve_record_path(_knowledge(), canon_id)
        except Exception:  # noqa: BLE001 - missing or ambiguous: not proven committed
            return False
    return True


def _error_detail(error: BaseException) -> tuple[int, dict[str, Any]]:
    """The same response shapes as the direct endpoints' integrity handlers (F1 shows ``message``)."""

    if isinstance(error, DraftContentInvalid):
        return 422, {"code": "draft_invalid", "message": str(error), "diagnostics": error.diagnostics}
    if isinstance(error, CanonAccessNotConfigured):
        return 503, {"code": "canon_access_not_configured", "message": str(error)}
    if isinstance(error, AmbiguousCanonIdError):
        return 409, {
            "code": "ambiguous_id",
            "id": error.canon_id,
            "message": "This ID is declared by more than one entity file; nothing was written.",
            "paths": [_relative(p) for p in error.paths],
        }
    if isinstance(error, (CanonIdNotFoundError, FileNotFoundError)):
        return 404, {"code": "not_found", "message": str(error)}
    if isinstance(error, CanonWriteRejected):
        return 422, {
            "code": "canon_write_rejected",
            "message": str(error),
            "findings": [
                {"code": f.code, "id": f.canon_id, "paths": list(f.paths), "message": f.message}
                for f in error.findings
            ],
        }
    if isinstance(error, CanonScanIncompleteError):
        return 503, {
            "code": "canon_scan_incomplete",
            "id": error.canon_id,
            "message": "Part of the Canon couldn't be read, so this write can't be checked; nothing was written.",
            "paths": [_relative(p) for p in error.paths],
        }
    if isinstance(error, (LedgerError, CanonLockTimeout, CanonWriteRequired)):
        return 503, {"code": "canon_write_unavailable", "message": f"Canon writes are unavailable: {error}"}
    if isinstance(error, (ValueError, FileExistsError)):
        return 409, {"code": "promotion_rejected", "message": str(error)}
    return 500, {"code": "promotion_failed", "message": "Promotion failed; nothing was left half-written."}


class DraftPromotion:
    # -- records -----------------------------------------------------------

    def _write_record(self, folder: Path, record: dict[str, Any]) -> None:
        record["updated_at"] = now_iso()
        write_json(folder / "promotion.json", record)

    def _failure(self, folder: Path, base: dict[str, Any], status: int, detail: dict[str, Any]) -> DraftError:
        # Whether IDs were reserved is never stored: it's read from the
        # durable ledger whenever it's reported (see `_reserved`).
        reserved = _reserved(base["key"])
        record = {**base, "state": "failed", "http_status": status, "error": detail}
        self._write_record(folder, record)
        logger.warning(
            "draft_promotion_failed id=%s kind=%s code=%s reserved=%s",
            base["draft_id"],
            base["kind"],
            detail.get("code"),
            reserved,
        )
        return self._error_from_record(record)

    @staticmethod
    def _error_from_record(record: dict[str, Any]) -> DraftError:
        detail = dict(record.get("error") or {"code": "promotion_failed", "message": "Promotion failed."})
        code = detail.pop("code", "promotion_failed")
        message = detail.pop("message", "Promotion failed.")
        detail["promotion"] = {"state": "failed", "key": record["key"], "reserved": _reserved(record["key"])}
        return DraftError(int(record.get("http_status") or 500), code, message, **detail)

    @staticmethod
    def _committed_response(record: dict[str, Any], *, replayed: bool) -> dict[str, Any]:
        return {
            "state": "committed",
            "key": record["key"],
            "canon_ids": record.get("canon_ids", []),
            "records": record.get("records", []),
            "result": record.get("result"),
            "replayed": replayed,
        }

    # -- promote -----------------------------------------------------------

    def promote(self, user_id: str, workspace_id: str, draft_id: str, *, key: str, draft_revision: int) -> dict[str, Any]:
        if not KEY_PATTERN.fullmatch(key or ""):
            raise DraftError(422, "invalid_key", "The promotion key must be promote-<uuid>.")
        folder = draft_folder(user_id, workspace_id, draft_id)
        if read_json(folder / "draft.json") is None:
            raise DraftError(404, "not_found", "Not found.")
        lock = folder / ".promote.lock"
        with file_lock(lock, blocking=False) as got:
            if got:
                return self._promote_locked(folder, user_id, workspace_id, draft_id, key, draft_revision)
        record = read_json(folder / "promotion.json") or {}
        if record.get("state") == "started" and record.get("key") != key:
            raise DraftError(
                409,
                "promotion_in_progress",
                "This draft is already being promoted.",
                promotion={"state": "in_progress", "key": record.get("key")},
            )
        with file_lock(lock):
            return self._promote_locked(folder, user_id, workspace_id, draft_id, key, draft_revision)

    def _promote_locked(
        self, folder: Path, user_id: str, workspace_id: str, draft_id: str, key: str, draft_revision: int
    ) -> dict[str, Any]:
        recover_incomplete_writes(_knowledge())
        record = read_json(folder / "promotion.json") or {}
        if record.get("state") == "committed":
            if record.get("key") == key:
                return self._committed_response(record, replayed=True)
            raise DraftError(
                409,
                "draft_already_promoted",
                "This draft has already been promoted to Canon.",
                canon_ids=record.get("canon_ids", []),
            )
        if record.get("state") == "failed" and record.get("key") == key:
            raise self._error_from_record(record)
        previous_attempt = record.get("state") == "started" and record.get("key") == key

        with file_lock(folder / ".sync.lock"):
            draft = read_json(folder / "draft.json")
        if draft is None:
            raise DraftError(404, "not_found", "Not found.")
        if draft.get("discarded_at"):
            raise DraftError(409, "draft_discarded", "This draft was discarded; restore it first.")
        if draft["server_revision"] != draft_revision:
            raise DraftError(
                409,
                "stale_revision",
                "Sync this draft's latest changes before promoting it.",
                server_revision=draft["server_revision"],
            )
        kind = KINDS[draft["kind"]]
        target = draft.get("target")
        if kind.mode == "edit" and not (target and target.get("canon_id") and target.get("base_sha256")):
            raise DraftError(422, "draft_invalid", "This edit draft doesn't name the record it edits.")

        base = {
            "key": key,
            "draft_id": draft_id,
            "kind": draft["kind"],
            "user": user_id,
            "workspace": workspace_id,
            "draft_revision": draft_revision,
            "started_at": now_iso(),
        }
        self._write_record(folder, {**base, "state": "started"})
        record_path = folder / "promotion.json"
        knowledge = _knowledge()
        try:
            with CanonWrite(knowledge, event=key) as write:
                if kind.mode == "edit":
                    target_path = resolve_record_path(knowledge, target["canon_id"])
                    current = _sha(target_path)
                    if current != target["base_sha256"]:
                        raise _EditConflict(current)
                result, ids = kind.run(draft["content"], target)
                ids = ids or write.pending_ids()
                records = [
                    {"path": _relative(path), "kind": change_kind, "sha256": sha}
                    for path, change_kind, sha in write.staged_files()
                    if change_kind != "companion"
                ]
                committed = {
                    **base,
                    "state": "committed",
                    "canon_ids": ids,
                    "records": records,
                    "result": result,
                    "updated_at": now_iso(),
                }
                # Written by a rollback (in-process or crash recovery), which may
                # happen before or after the ledger append, and edits reserve
                # nothing: so no "reserved" here; it's read from the ledger.
                failed = {
                    **base,
                    "state": "failed",
                    "http_status": 500,
                    "error": {"code": "promotion_rolled_back", "message": "The write was interrupted and rolled back; nothing was left half-written."},
                    "updated_at": now_iso(),
                }
                import json

                write.write_companion(
                    record_path,
                    json.dumps(committed, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
                    on_rollback=json.dumps(failed, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
                )
        except EventLabelAlreadyUsed as error:
            return self._resolve_reserved_key(folder, base, error.reserved_ids)
        except CommitOutcomeUnknown:
            # The write reached its commit marker but it couldn't be confirmed
            # durable. Write no failure record (the companion may already hold
            # the committed one); recovery decides, and a retry with the same
            # key returns that outcome.
            logger.error("draft_promotion_outcome_unknown id=%s kind=%s", draft_id, draft["kind"])
            raise DraftError(
                503,
                "promotion_outcome_unknown",
                "The promotion reached Canon, but its completion couldn't be confirmed. Nothing will be applied "
                "twice: promote again (same request) to get the final result.",
                promotion={"state": "in_progress", "key": key},
            ) from None
        except _EditConflict as conflict:
            return self._resolve_edit_conflict(folder, base, draft, conflict.current, previous_attempt)
        except Exception as error:  # noqa: BLE001 - every failure is recorded and mapped
            status, detail = _error_detail(error)
            if status == 500:
                logger.exception("draft_promotion_error id=%s kind=%s", draft_id, draft["kind"])
            raise self._failure(folder, base, status, detail) from error

        self._after_commit(folder, draft_id, key)
        committed_record = read_json(record_path) or {}
        logger.info("draft_promoted id=%s kind=%s ids=%s", draft_id, draft["kind"], ",".join(committed_record.get("canon_ids", [])))
        return self._committed_response(committed_record, replayed=False)

    def _after_commit(self, folder: Path, draft_id: str, key: str) -> None:
        from app.services import graph_service
        from app.services.compiler_service import CompilerService

        graph_service.refresh()
        CompilerService._clear_knowledge_model_cache()
        # A second copy of the result in the draft, for the lost-record fallback.
        record = read_json(folder / "promotion.json") or {}
        with file_lock(folder / ".sync.lock"):
            draft = read_json(folder / "draft.json")
            if draft is not None:
                history = draft.setdefault("promotions", {})
                history[key] = {"canon_ids": record.get("canon_ids", []), "records": record.get("records", [])}
                write_json(folder / "draft.json", draft)

    # -- fallbacks (promotion record lost) ------------------------------------

    def _resolve_reserved_key(self, folder: Path, base: dict[str, Any], reserved: list[str]) -> dict[str, Any]:
        if _all_present(reserved):
            record = {**base, "state": "committed", "canon_ids": reserved, "records": [], "result": None, "recovered": True}
            self._write_record(folder, record)
            return self._committed_response(record, replayed=True)
        self._write_record(folder, {**base, "state": "needs_review", "canon_ids": reserved})
        raise DraftError(
            409,
            "needs_review",
            "This promotion reserved IDs, but not all of their records exist. It won't be run again; review it.",
            canon_ids=reserved,
            promotion={"state": "needs_review", "key": base["key"]},
        )

    def _resolve_edit_conflict(
        self, folder: Path, base: dict[str, Any], draft: dict[str, Any], current: str | None, previous_attempt: bool
    ) -> dict[str, Any]:
        earlier = (draft.get("promotions") or {}).get(base["key"])
        target = draft["target"]
        if earlier:
            expected = {r["sha256"] for r in earlier.get("records", []) if r.get("kind") == "update"}
            if current in expected:
                record = {**base, "state": "committed", **earlier, "result": None, "recovered": True}
                self._write_record(folder, record)
                return self._committed_response(record, replayed=True)
            previous_attempt = True
        if previous_attempt:
            self._write_record(folder, {**base, "state": "needs_review"})
            raise DraftError(
                409,
                "needs_review",
                f"{target['canon_id']} changed after this promotion was attempted, so its outcome can't be "
                "confirmed. It won't be applied again; review the record.",
                target=target["canon_id"],
                promotion={"state": "needs_review", "key": base["key"]},
            )
        raise self._failure(
            folder,
            base,
            409,
            {
                "code": "edit_conflict",
                "message": f"{target['canon_id']} changed since this draft started. Your draft is kept; "
                "review the record's current version before promoting.",
                "target": target["canon_id"],
                "path": target.get("path"),
            },
        )

    # -- outcome (read-only) -------------------------------------------------

    def outcome(self, user_id: str, workspace_id: str, draft_id: str, key: str) -> dict[str, Any]:
        folder = draft_folder(user_id, workspace_id, draft_id)
        draft = read_json(folder / "draft.json")
        if draft is None:
            raise DraftError(404, "not_found", "Not found.")
        record = read_json(folder / "promotion.json") or {}
        from numeria_forge.integrity.journal import journal_files

        if record.get("key") == key and journal_files(repository_root()):
            # A Canon write was interrupted and not yet recovered: the record
            # (written by that write) isn't final until recovery has run.
            return {"state": "in_progress", "key": key}
        if record.get("key") == key:
            state = record.get("state")
            if state == "committed":
                return self._committed_response(record, replayed=True)
            if state == "failed":
                error = record.get("error") or {}
                return {"state": "failed", "key": key, "reserved": _reserved(key), "error": error}
            if state == "needs_review":
                return {"state": "needs_review", "key": key}
            if state == "started":
                with file_lock(folder / ".promote.lock", blocking=False) as free:
                    if not free:
                        return {"state": "in_progress", "key": key}
        earlier = (draft.get("promotions") or {}).get(key)
        if earlier:
            return {"state": "committed", "key": key, "canon_ids": earlier.get("canon_ids", []), "records": earlier.get("records", []), "result": None, "replayed": True}
        try:
            reserved = _key_rows(key)
        except LedgerError as error:
            # Without the ledger, "not started" can't be told apart from a
            # create that reserved IDs: report unknown, never "not started".
            raise _outcome_unavailable(key, error) from error
        if reserved:
            return {"state": "committed" if _all_present(reserved) else "needs_review", "key": key, "canon_ids": reserved}
        return {"state": "not_started", "key": key}


draft_promotion = DraftPromotion()
