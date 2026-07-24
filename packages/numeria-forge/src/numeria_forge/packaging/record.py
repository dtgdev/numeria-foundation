"""`ArtifactRecord`: per-artifact provenance (v0.23.0 -- MP-007,
section 8 "Required provenance per artifact").

The spec lists nine required provenance fields per artifact,
including project name/version, Forge version, and schema version --
identical across *every* artifact in one compile. Rather than
repeating those six invariant fields on every single `ArtifactRecord`
(a real Canon-scale compile can produce dozens of artifacts), they
live once on `CompilationProvenance`, attached once to the
`CompilationReport`. This carries exactly the same information the
spec asks for -- nothing is dropped, a consumer reconstructs the full
per-artifact record by combining `CompilationProvenance` with one
`ArtifactRecord` -- just encoded without pointless duplication, the
same engineering call this codebase already made for the numeria.yaml
schema shape (see `docs/architecture/MULTI_PACKAGE_PUBLISHING.md`).

`SourceObjectRef` covers "canonical source object IDs and versions":
most artifacts (one YAML file per entity) reference exactly one;
index-style artifacts (one JSON file listing many entities) reference
several -- both are just a tuple of these.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from numeria_forge.diagnostics import Diagnostic


@dataclass(frozen=True, slots=True)
class SourceObjectRef:
    id: str
    version: str


@dataclass(frozen=True, slots=True)
class CompilationProvenance:
    """Compile-wide provenance, identical across every artifact and
    package in one `forge compile` run. Not part of the Compiler Law
    #1 determinism contract -- `compilation_id`/`compiled_at` are, by
    construction, never reproducible between two runs (the same
    reasoning `CompilationReport.duration_seconds` already documents),
    so callers comparing two reports for determinism exclude these two
    fields exactly the way they already exclude `duration_seconds`.
    """

    project_name: str
    project_version: str
    forge_version: str
    schema_version: str
    compilation_id: str
    compiled_at: str

    def to_dict(self) -> dict[str, str]:
        return {
            "project_name": self.project_name,
            "project_version": self.project_version,
            "forge_version": self.forge_version,
            "schema_version": self.schema_version,
            "compilation_id": self.compilation_id,
            "compiled_at": self.compiled_at,
        }


@dataclass(frozen=True, slots=True)
class ArtifactRecord:
    """One published artifact's identity, content, and status."""

    package_name: str
    package_version: str
    publisher_name: str
    publisher_version: str
    source_objects: tuple[SourceObjectRef, ...]
    path: Path
    media_type: str
    byte_size: int
    checksum: str
    status: str  # "success" | "failed"
    diagnostics: tuple[Diagnostic, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, object]:
        return {
            "package_name": self.package_name,
            "package_version": self.package_version,
            "publisher_name": self.publisher_name,
            "publisher_version": self.publisher_version,
            "source_objects": [
                {"id": ref.id, "version": ref.version} for ref in self.source_objects
            ],
            "path": str(self.path),
            "media_type": self.media_type,
            "byte_size": self.byte_size,
            "checksum": self.checksum,
            "status": self.status,
            "diagnostics": [
                {
                    "severity": d.severity.value,
                    "code": d.code,
                    "message": d.message,
                }
                for d in self.diagnostics
            ],
        }
