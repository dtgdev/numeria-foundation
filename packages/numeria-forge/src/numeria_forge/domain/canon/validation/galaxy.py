"""A CanonValidator for `Galaxy` entities (v3.1.0 -- "Task 2: Galaxy
Canon System"). Mirrors `CompositionBibleValidator`/`CharacterDnaValidator`'s
own split: `resolve_galaxy()` only ever raises on a *structural*
problem (no PUBLISHED record with that slug); this validator instead
flags *semantic* governance problems across the whole Galaxy roster --
a duplicate slug (two Galaxy records claiming the same stable
identity, which would make `resolve_galaxy()` ambiguous), a missing
governed field on a record that has progressed past DRAFT (a DRAFT is
allowed to be incomplete mid-authoring; an APPROVED or PUBLISHED
record should not be), and a dangling `previous_revision_id` pointer.

Opt-in (`default_enabled=False`), same reasoning as every other
brand-new-type validator in this codebase: today only twelve Galaxy
records exist (the proof-of-concept content for this same release),
and nothing here should be build-blocking yet.
"""

from __future__ import annotations

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

DUPLICATE_SLUG_CODE = "galaxy.duplicate-slug"
MISSING_GOVERNED_FIELD_CODE = "galaxy.missing-governed-field"
DANGLING_REVISION_CODE = "galaxy.dangling-previous-revision"
INVALID_STATUS_CODE = "galaxy.invalid-status"

_VALID_STATUSES = frozenset({"DRAFT", "APPROVED", "PUBLISHED"})

#: Fields a Galaxy must carry once it's past DRAFT -- mirrors the
#: "resolver enforces the floor, validator warns about quality" split
#: every prior Bible validator follows, just applied to *governance
#: stage* here (DRAFT may be incomplete; APPROVED/PUBLISHED should
#: not be) rather than purely to status.
_GOVERNED_FIELDS = (
    "slug",
    "name",
    "display_name",
    "description",
    "branch",
)


class GalaxyValidator(CanonValidator):
    """Flag semantic governance problems across the `Galaxy` roster:
    duplicate slugs, incomplete non-DRAFT records, unrecognized status
    values, and dangling revision pointers."""

    @property
    def name(self) -> str:
        return "canon.galaxy.governance"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        galaxies = canon.by_type("Galaxy")
        by_slug: dict[str, list[str]] = {}

        for entity in galaxies:
            slug = str(entity.data.get("slug") or "")
            by_slug.setdefault(slug, []).append(entity.id)

            status = entity.data.get("status")
            if status not in _VALID_STATUSES:
                diagnostics.append(
                    Diagnostic(
                        code=INVALID_STATUS_CODE,
                        severity=Severity.WARNING,
                        message=(
                            f"Galaxy '{entity.id}' has an unrecognized status "
                            f"{status!r} (expected one of DRAFT/APPROVED/PUBLISHED)."
                        ),
                        location=entity.source_path,
                    )
                )
                continue

            if status != "DRAFT":
                for field in _GOVERNED_FIELDS:
                    if not str(entity.data.get(field) or "").strip():
                        diagnostics.append(
                            Diagnostic(
                                code=MISSING_GOVERNED_FIELD_CODE,
                                severity=Severity.WARNING,
                                message=(
                                    f"Galaxy '{entity.id}' (status {status}) is "
                                    f"missing governed field '{field}'."
                                ),
                                location=entity.source_path,
                            )
                        )

            previous_id = entity.data.get("previous_revision_id")
            if previous_id and not any(other.id == previous_id for other in galaxies):
                diagnostics.append(
                    Diagnostic(
                        code=DANGLING_REVISION_CODE,
                        severity=Severity.WARNING,
                        message=(
                            f"Galaxy '{entity.id}' points at previous_revision_id "
                            f"'{previous_id}', which does not exist."
                        ),
                        location=entity.source_path,
                    )
                )

        for slug, ids in by_slug.items():
            if slug and len(ids) > 1:
                diagnostics.append(
                    Diagnostic(
                        code=DUPLICATE_SLUG_CODE,
                        severity=Severity.WARNING,
                        message=(
                            f"Slug '{slug}' is claimed by more than one Galaxy "
                            f"record: {', '.join(sorted(ids))}."
                        ),
                        location=None,
                    )
                )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
