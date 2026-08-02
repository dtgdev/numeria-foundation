"""A CanonValidator for `Constellation` entities (v3.2.0 -- "Task 3:
Constellation Framework"). Mirrors `GalaxyValidator`'s own split:
`resolve_constellation()` only ever raises on a *structural* problem
(no PUBLISHED record with that slug); this validator instead flags
*semantic* governance problems across the whole Constellation roster
-- a duplicate slug, a missing governed field on a record that has
progressed past DRAFT, a dangling `previous_revision_id` pointer, and
one check `GalaxyValidator` doesn't need (Galaxy has no parent of its
own): an `orphaned-galaxy` check -- a `galaxy` pointer that doesn't
match any real Galaxy's `slug`.

Opt-in (`default_enabled=False`), same reasoning as every other
brand-new-type validator in this codebase: only a handful of
Constellation records exist today (this release's own proof-of-
concept content), and nothing here should be build-blocking yet.
"""

from __future__ import annotations

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

DUPLICATE_SLUG_CODE = "constellation.duplicate-slug"
MISSING_GOVERNED_FIELD_CODE = "constellation.missing-governed-field"
DANGLING_REVISION_CODE = "constellation.dangling-previous-revision"
INVALID_STATUS_CODE = "constellation.invalid-status"
ORPHANED_GALAXY_CODE = "constellation.orphaned-galaxy"

_VALID_STATUSES = frozenset({"DRAFT", "APPROVED", "PUBLISHED"})

#: Fields a Constellation must carry once it's past DRAFT -- mirrors
#: `GalaxyValidator`'s own "resolver enforces the floor, validator
#: warns about quality" split, applied to governance stage rather
#: than purely to status.
_GOVERNED_FIELDS = (
    "slug",
    "galaxy",
    "name",
    "display_name",
    "description",
)


class ConstellationValidator(CanonValidator):
    """Flag semantic governance problems across the `Constellation`
    roster: duplicate slugs, incomplete non-DRAFT records,
    unrecognized status values, dangling revision pointers, and
    constellations whose `galaxy` pointer names no real Galaxy."""

    @property
    def name(self) -> str:
        return "canon.constellation.governance"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        constellations = canon.by_type("Constellation")
        galaxy_slugs = {
            str(entity.data.get("slug") or "") for entity in canon.by_type("Galaxy")
        }
        by_slug: dict[str, list[str]] = {}

        for entity in constellations:
            slug = str(entity.data.get("slug") or "")
            by_slug.setdefault(slug, []).append(entity.id)

            status = entity.data.get("status")
            if status not in _VALID_STATUSES:
                diagnostics.append(
                    Diagnostic(
                        code=INVALID_STATUS_CODE,
                        severity=Severity.WARNING,
                        message=(
                            f"Constellation '{entity.id}' has an unrecognized status "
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
                                    f"Constellation '{entity.id}' (status {status}) is "
                                    f"missing governed field '{field}'."
                                ),
                                location=entity.source_path,
                            )
                        )

            galaxy_slug = str(entity.data.get("galaxy") or "")
            if galaxy_slug and galaxy_slug not in galaxy_slugs:
                diagnostics.append(
                    Diagnostic(
                        code=ORPHANED_GALAXY_CODE,
                        severity=Severity.WARNING,
                        message=(
                            f"Constellation '{entity.id}' points at galaxy "
                            f"'{galaxy_slug}', which does not match any real Galaxy slug."
                        ),
                        location=entity.source_path,
                    )
                )

            previous_id = entity.data.get("previous_revision_id")
            if previous_id and not any(other.id == previous_id for other in constellations):
                diagnostics.append(
                    Diagnostic(
                        code=DANGLING_REVISION_CODE,
                        severity=Severity.WARNING,
                        message=(
                            f"Constellation '{entity.id}' points at previous_revision_id "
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
                            f"Slug '{slug}' is claimed by more than one Constellation "
                            f"record: {', '.join(sorted(ids))}."
                        ),
                        location=None,
                    )
                )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
