"""`PackageResult`: one package's outcome (v0.23.0 -- section 7
"Status model").

Four statuses, exactly as specified:

* `"success"` -- every publisher ran and completed; no ERROR
  diagnostics.
* `"partial"` -- `on_error: continue` let execution finish despite at
  least one failed artifact/publisher.
* `"failed"` -- the package could not produce a valid result: either
  `on_error: fail-fast` stopped it after the first failure, or it
  never got to execute at all (a planning-time ERROR -- unknown
  publisher type, path conflict, output escaping the output root).
* `"skipped"` -- `enabled: false` (v0.23 Must scope has no CLI
  `--package` filtering yet -- see `docs/architecture/
  MULTI_PACKAGE_PUBLISHING.md`'s deferred-Shoulds list -- so this is
  the only way a package is skipped today).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from numeria_forge.diagnostics import Diagnostic
from numeria_forge.packaging.record import ArtifactRecord

PackageStatus = Literal["success", "partial", "failed", "skipped"]


@dataclass(frozen=True, slots=True)
class PackageResult:
    name: str
    version: str
    status: PackageStatus
    artifacts: tuple[ArtifactRecord, ...] = ()
    diagnostics: tuple[Diagnostic, ...] = field(default_factory=tuple)

    def to_dict(self, *, include_artifacts: bool = True) -> dict[str, object]:
        data: dict[str, object] = {
            "name": self.name,
            "version": self.version,
            "status": self.status,
            "artifact_count": len(self.artifacts),
            "diagnostics": [
                {
                    "severity": d.severity.value,
                    "code": d.code,
                    "message": d.message,
                }
                for d in self.diagnostics
            ],
        }

        if include_artifacts:
            data["artifacts"] = [artifact.to_dict() for artifact in self.artifacts]

        return data
