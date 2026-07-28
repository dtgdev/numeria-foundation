"""A CanonValidator for `CharacterAppearance` entities (v1.2.0 --
"Character Appearance Bible"). Mirrors `StyleBibleValidator`'s own
split field-for-field: `resolve_character_appearance()` only ever
raises on a *structural* problem (entity missing, wrong status, a
required field completely empty) because it must be usable
mid-authoring, before an Appearance Bible is polished; this validator
instead flags *semantic* governance problems in an otherwise-
structurally-valid record -- an unrecognized `height` category, a
duplicated accessory/forbidden-trait entry -- the same "resolver
enforces the floor, validator warns about quality" split.

All WARNING, not ERROR, opt-in (`default_enabled=False`) -- same
reasoning every other brand-new-type validator in this codebase
follows: today only one proof-of-concept Appearance Bible exists in
the real Foundation, and nothing here should be build-blocking yet.
Promote once more Appearance Bibles exist beyond the one
proof-of-concept.
"""

from __future__ import annotations

from numeria_forge.appearance.vocabulary import SUPPORTED_HEIGHT_CATEGORIES
from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

DIAGNOSTIC_CODE = "canon.character-appearance.unrecognized-height"
MISSING_FIELD_CODE = "canon.character-appearance.missing-governed-field"
DUPLICATE_ENTRY_CODE = "canon.character-appearance.duplicate-list-entry"

_REQUIRED_GOVERNED_FIELDS: tuple[str, ...] = (
    "character",
    "hair",
    "eyes",
    "face_shape",
    "build",
    "height",
    "skin_tone",
    "smile",
    "expression_range",
)

#: `(field name on the entity, human label)` pairs for the two
#: freeform list fields worth a "did you list the same thing twice"
#: check -- unlike `StyleBible`'s four closed-vocabulary enums,
#: `accessories`/`forbidden` are open freeform lists, so there's
#: nothing to validate here except internal duplication.
_LIST_FIELDS: tuple[tuple[str, str], ...] = (
    ("accessories", "accessories"),
    ("forbidden", "forbidden"),
)


class CharacterAppearanceValidator(CanonValidator):
    """Flag semantic governance problems in `CharacterAppearance`
    records: missing governed fields, an unrecognized `height`
    category, a duplicated `accessories`/`forbidden` entry."""

    @property
    def name(self) -> str:
        return DIAGNOSTIC_CODE

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        for appearance in canon.by_type("CharacterAppearance"):
            for field_name in _REQUIRED_GOVERNED_FIELDS:
                value = appearance.data.get(field_name)
                if not value:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=MISSING_FIELD_CODE,
                            message=(
                                f"CharacterAppearance '{appearance.id}' has "
                                f"no `{field_name}` -- every governed field "
                                "should be authored before this Appearance "
                                "Bible is relied on to drive portrait "
                                "generation."
                            ),
                            location=appearance.source_path,
                        )
                    )

            height = str(appearance.data.get("height") or "").strip()
            if height and height not in SUPPORTED_HEIGHT_CATEGORIES:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=DIAGNOSTIC_CODE,
                        message=(
                            f"CharacterAppearance '{appearance.id}' has "
                            f"`height: {height!r}`, which isn't one of the "
                            "recognized categories "
                            f"({', '.join(sorted(SUPPORTED_HEIGHT_CATEGORIES))})"
                            " -- an unrecognized value can't be relied on "
                            "to read consistently across every artwork "
                            "provider."
                        ),
                        location=appearance.source_path,
                    )
                )

            for field_name, label in _LIST_FIELDS:
                value = appearance.data.get(field_name)
                if not isinstance(value, list):
                    continue
                seen: dict[str, int] = {}
                for entry in value:
                    normalized = str(entry).strip().lower()
                    if not normalized:
                        continue
                    seen[normalized] = seen.get(normalized, 0) + 1
                for normalized, count in seen.items():
                    if count > 1:
                        diagnostics.append(
                            Diagnostic(
                                severity=Severity.WARNING,
                                code=DUPLICATE_ENTRY_CODE,
                                message=(
                                    f"CharacterAppearance '{appearance.id}' "
                                    f"has {normalized!r} repeated {count} "
                                    f"times in `{label}` -- a governed list "
                                    "should list each entry once."
                                ),
                                location=appearance.source_path,
                            )
                        )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
