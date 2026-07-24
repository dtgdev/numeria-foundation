"""Enforce that every bare-ID reference actually resolves (v0.33.0 --
"Validation Hardening").

`IdOnlyReferenceValidator` (Canon Law #3, v0.14.0) only recognizes
``{id, type}``-shaped mappings -- the shape used by relationship
``source``/``target``. It does not, and by its own docstring never
intended to, cover the *other* reference shape that's pervasive across
real Canon content: a bare ID string sitting directly in a field or
list, with no ``type`` alongside it -- ``represents: {concept:
NUM-CON-000001}``, ``first_appearance: {work_id: NUM-BOOK-000002}``,
``primary_characters: [NUM-CHR-000001, NUM-CHR-000002]``, ``book: {id:
NUM-BOOK-000001}`` (no ``type`` key), ``participants: [...]``,
``associatedConcepts: [...]``, and so on.

Confirmed via a full read of every real `entity.yaml` in this
Foundation (v0.33.0 design pass) that this is not a hypothetical gap:
six of the nine real Character entities declare
``first_appearance.work_id`` (or the legacy ``firstAppearance``
spelling) pointing at ``NUM-BOOK-000002``/``NUM-BOOK-000003``/
``NUM-BOOK-000004`` -- none of which exist as real `Book` entities
today (only `NUM-BOOK-000001` has been authored). Nothing in the
validator set caught this before this validator existed.

Approach: walk every entity's raw data recursively; any string value
that, in its *entirety* (`re.fullmatch`, not a substring search --
prose that merely *mentions* an ID inline must not trigger this) looks
like a canonical ID token (one of the registered prefixes from
`PREFIX_BY_TYPE`/`RELATIONSHIP_PREFIX`, followed by `-` and six
digits) is treated as a reference and must resolve to a real entity in
the Canon. A resolved reference whose target's actual `type` doesn't
match what the ID's own prefix promises (e.g. an ID shaped like
`NUM-ART-######` resolving to something whose `type` isn't `Artifact`)
is also flagged -- cheap, deterministic, and closes the same kind of
silent-mismatch gap `RelationshipValidator` already closes for
relationship `source`/`target`.

This also directly satisfies the roadmap's "Missing artifact
detection" bullet as a special case (an `NUM-ART-*` reference that
doesn't resolve) rather than needing a second, narrower validator that
would just re-solve the identical problem for one prefix -- see
`docs/architecture/VALIDATION_HARDENING.md` for that scoping decision.

Deliberately NOT covered: the entity's own top-level `id` field (its
identity, not a reference -- skipped by path, matching
`IdOnlyReferenceValidator`'s own `path == ""` skip), and self-references
that resolve to the entity's own id (a real oddity was found in the
Canon during design -- `NUM-CON-000001` declares `represents.concept:
NUM-CON-000001`, i.e. itself -- but a self-reference that *resolves* is
not a broken reference, so it is not flagged here; that entity's other
structural peculiarities are a schema/authoring concern, not a
reference-integrity one).
"""

from __future__ import annotations

import re
from typing import Any

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.prefixes import PREFIX_BY_TYPE, RELATIONSHIP_PREFIX
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

_TYPE_BY_PREFIX: dict[str, str] = {prefix: type_ for type_, prefix in PREFIX_BY_TYPE.items()}

_ID_PATTERN = re.compile(
    r"^(?P<prefix>"
    + "|".join(re.escape(prefix) for prefix in (*PREFIX_BY_TYPE.values(), RELATIONSHIP_PREFIX))
    + r")-(?P<digits>\d{6})$"
)


class CrossReferenceIntegrityValidator(CanonValidator):
    """Every bare-ID-shaped reference must resolve to a real entity of
    the matching type."""

    #: v0.35.0 -- "Diagnostics": a dangling reference and a
    #: type-mismatched reference are different findings.
    _REFERENCE_NOT_FOUND = "canon.cross-reference-integrity.reference-not-found"
    _REFERENCE_TYPE_MISMATCH = (
        "canon.cross-reference-integrity.reference-type-mismatch"
    )

    @property
    def name(self) -> str:
        return "canon.cross-reference-integrity"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        for entity in canon:
            for field_path, reference_id in self._find_bare_id_references(entity.data):
                target = canon.entities.get(reference_id)

                if target is None:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.ERROR,
                            code=self._REFERENCE_NOT_FOUND,
                            message=(
                                f"field '{field_path}' references "
                                f"'{reference_id}', which does not exist "
                                "in the Canon"
                            ),
                            location=entity.source_path,
                        )
                    )
                    continue

                match = _ID_PATTERN.match(reference_id)
                expected_type = _TYPE_BY_PREFIX.get(match.group("prefix")) if match else None

                if (
                    expected_type is not None
                    and target.type != expected_type
                    and reference_id != entity.id
                ):
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.ERROR,
                            code=self._REFERENCE_TYPE_MISMATCH,
                            message=(
                                f"field '{field_path}' references "
                                f"'{reference_id}' as if it were a "
                                f"{expected_type}, but it is a "
                                f"{target.type}"
                            ),
                            location=entity.source_path,
                        )
                    )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))

    def _find_bare_id_references(
        self, value: Any, path: str = ""
    ) -> list[tuple[str, str]]:
        """Recursively find every string value shaped like a bare
        canonical ID token, returning (field_path, id_value) pairs.
        The entity's own top-level `id` (path == "id") is its
        identity, not a reference, and is skipped."""

        found: list[tuple[str, str]] = []

        if path == "id":
            return found

        if isinstance(value, str):
            if _ID_PATTERN.match(value):
                found.append((path, value))
        elif isinstance(value, dict):
            for key, child in value.items():
                child_path = f"{path}.{key}" if path else key
                found.extend(self._find_bare_id_references(child, child_path))
        elif isinstance(value, list):
            for index, child in enumerate(value):
                child_path = f"{path}[{index}]"
                found.extend(self._find_bare_id_references(child, child_path))

        return found
