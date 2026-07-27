"""`numeria_forge.production.attempts` -- Production Job Foundation
(v0.87.0).

Schema and durable storage only, in this release: a
`ProductionJobAttempt` records one execution attempt of a
`ProductionJob` -- its attempt number, its own status, start/finish
timestamps, and an optional stable error code plus message if it
failed. Nothing in v0.87.0's own code path ever creates one:
"no worker executes jobs yet" (this release's own explicit
non-goal) means there is nothing to attempt. The type and its storage
functions exist now so a future worker (a later, separately-dated
release) can start recording attempts without a schema migration --
the same "establish the domain model before the thing that uses it"
shape `jobs.py` itself takes for `ProductionJob`.

Storage mirrors `jobs.py`'s own convention: one JSON file per attempt,
under `<operational_root>/attempts/`, named `<job_id>--<attempt_number>.json`
so every attempt for a given job sorts and globs together.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any


class AttemptStatus(str, Enum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class ProductionJobAttempt:
    attempt_id: str
    job_id: str
    attempt_number: int
    status: AttemptStatus
    started_at: str
    finished_at: str | None
    error_code: str | None
    error_message: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "attempt_id": self.attempt_id,
            "job_id": self.job_id,
            "attempt_number": self.attempt_number,
            "status": self.status.value,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "error_code": self.error_code,
            "error_message": self.error_message,
        }

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "ProductionJobAttempt":
        return ProductionJobAttempt(
            attempt_id=str(data["attempt_id"]),
            job_id=str(data["job_id"]),
            attempt_number=int(data["attempt_number"]),
            status=AttemptStatus(data["status"]),
            started_at=str(data["started_at"]),
            finished_at=data.get("finished_at"),
            error_code=data.get("error_code"),
            error_message=data.get("error_message"),
        )


def _attempts_dir(operational_root: Path) -> Path:
    return operational_root / "attempts"


def save_attempt(operational_root: Path, attempt: ProductionJobAttempt) -> None:
    """Unused by any v0.87.0 code path -- provided for a future
    worker. Writes `<job_id>--<attempt_number>.json`, overwriting if
    an attempt with the same job/number is saved again (e.g. a
    worker updating an in-progress attempt's own record as it
    finishes)."""

    directory = _attempts_dir(operational_root)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{attempt.job_id}--{attempt.attempt_number}.json"
    path.write_text(json.dumps(attempt.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def list_attempts(operational_root: Path, job_id: str) -> tuple[ProductionJobAttempt, ...]:
    """Every attempt on disk for `job_id`, oldest first. Always empty
    for a job created by v0.87.0's own `create_job()` -- nothing
    writes an attempt yet."""

    directory = _attempts_dir(operational_root)
    if not directory.is_dir():
        return ()
    attempts = [
        ProductionJobAttempt.from_dict(json.loads(path.read_text(encoding="utf-8")))
        for path in sorted(directory.glob(f"{job_id}--*.json"))
    ]
    return tuple(sorted(attempts, key=lambda a: a.attempt_number))
