"""A CanonValidator for `CharacterDna` entities (v2.7.0 -- "Character
DNA Studio"). Mirrors `CharacterAppearanceValidator`'s own split:
`resolve_character_dna()` only ever raises on a structural problem
(entity missing, wrong status, a required governed field completely
empty); this validator flags semantic governance problems in an
otherwise-structurally-valid record -- an unrecognized `species`/
`gender`/`ethnicity`/`age_category` value, more than one CANON
`is_default` record for the same Character, an orphaned
`previous_revision_id`, a duplicated list entry in a freeform Clothing
field.

WARNING, opt-in (`default_enabled=False`) -- same reasoning every
brand-new-type validator in this codebase follows.
"""

from __future__ import annotations

from numeria_forge.character_dna.vocabulary import (
    AGE_CATEGORY_OPTIONS,
    ETHNICITY_OPTIONS,
    GENDER_OPTIONS,
    REQUIRED_GOVERNED_FIELDS,
    SPECIES_OPTIONS,
)
from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

DIAGNOSTIC_CODE = "canon.character-dna.unrecognized-biology-value"
MISSING_FIELD_CODE = "canon.character-dna.missing-governed-field"
INVALID_DEFAULT_CODE = "canon.character-dna.invalid-default"
MULTIPLE_DEFAULTS_CODE = "canon.character-dna.multiple-defaults"
ORPHANED_REVISION_CODE = "canon.character-dna.orphaned-revision"
DUPLICATE_ENTRY_CODE = "canon.character-dna.duplicate-list-entry"

_BIOLOGY_VOCABULARY: dict[str, tuple[str, ...]] = {
    "species": SPECIES_OPTIONS,
    "gender": GENDER_OPTIONS,
    "ethnicity": ETHNICITY_OPTIONS,
    "age_category": AGE_CATEGORY_OPTIONS,
}

_LIST_FIELDS: tuple[tuple[str, str], ...] = (
    ("primary_colors", "clothing.primary_colors"),
    ("secondary_colors", "clothing.secondary_colors"),
    ("accessories", "clothing.accessories"),
    ("jewelry", "clothing.jewelry"),
    ("weapons", "clothing.weapons"),
)


def _block(data: dict, name: str) -> dict:
    block = data.get(name)
    return block if isinstance(block, dict) else {}


class CharacterDnaValidator(CanonValidator):
    """Flag semantic governance problems in `CharacterDna` records."""

    @property
    def name(self) -> str:
        return DIAGNOSTIC_CODE

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        records = canon.by_type("CharacterDna")

        defaults_by_character: dict[str, list] = {}
        for record in records:
            character = record.data.get("character")
            character_id = (
                str(character.get("id") or "").strip() if isinstance(character, dict) else ""
            )
            if (
                character_id
                and record.data.get("status") == "CANON"
                and record.data.get("is_default") is True
            ):
                defaults_by_character.setdefault(character_id, []).append(record)

        for record in records:
            character = record.data.get("character")
            character_id = (
                str(character.get("id") or "").strip() if isinstance(character, dict) else ""
            )

            is_default = record.data.get("is_default")
            if is_default is not None and not isinstance(is_default, bool):
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=INVALID_DEFAULT_CODE,
                        message=(
                            f"CharacterDna '{record.id}' has `is_default: "
                            f"{is_default!r}`, which must be `true` or `false`."
                        ),
                        location=record.source_path,
                    )
                )
            elif is_default and record.data.get("status") != "CANON":
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=INVALID_DEFAULT_CODE,
                        message=(
                            f"CharacterDna '{record.id}' has `is_default: true` "
                            f"but status {record.data.get('status')!r}, not "
                            "'CANON' -- only an approved DNA record can be a "
                            "Character's default."
                        ),
                        location=record.source_path,
                    )
                )

            default_siblings = defaults_by_character.get(character_id, [])
            if len(default_siblings) > 1 and record in default_siblings:
                other_ids = ", ".join(
                    sorted(other.id for other in default_siblings if other.id != record.id)
                )
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MULTIPLE_DEFAULTS_CODE,
                        message=(
                            f"CharacterDna '{record.id}' is marked "
                            f"`is_default: true` for Character "
                            f"'{character_id}', but so is/are: {other_ids} -- "
                            "at most one CANON DNA record should be default "
                            "per Character at a time."
                        ),
                        location=record.source_path,
                    )
                )

            previous_revision_id = str(record.data.get("previous_revision_id") or "").strip()
            if previous_revision_id:
                previous = canon.entities.get(previous_revision_id)
                previous_character = (
                    str((previous.data.get("character") or {}).get("id") or "").strip()
                    if previous is not None and isinstance(previous.data.get("character"), dict)
                    else None
                )
                if (
                    previous is None
                    or previous.type != "CharacterDna"
                    or (character_id and previous_character != character_id)
                ):
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=ORPHANED_REVISION_CODE,
                            message=(
                                f"CharacterDna '{record.id}' has "
                                f"`previous_revision_id: {previous_revision_id!r}`, "
                                "which doesn't resolve to a real CharacterDna "
                                "for the same Character -- its revision history "
                                "is broken."
                            ),
                            location=record.source_path,
                        )
                    )

            biology = _block(record.data, "biology")
            identity = _block(record.data, "identity")
            for field_name in REQUIRED_GOVERNED_FIELDS:
                if field_name == "character":
                    continue
                block = biology if field_name in _BIOLOGY_VOCABULARY else identity
                if not str(block.get(field_name) or "").strip():
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=MISSING_FIELD_CODE,
                            message=(
                                f"CharacterDna '{record.id}' has no governed "
                                f"field for `{field_name}` -- every governed "
                                "field should be authored before this DNA "
                                "record is relied on to drive generation."
                            ),
                            location=record.source_path,
                        )
                    )

            for field_name, allowed_values in _BIOLOGY_VOCABULARY.items():
                value = str(biology.get(field_name) or "").strip()
                if value and value not in allowed_values:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=DIAGNOSTIC_CODE,
                            message=(
                                f"CharacterDna '{record.id}' has "
                                f"`biology.{field_name}: {value!r}`, which "
                                "isn't one of the recognized categories "
                                f"({', '.join(allowed_values)})."
                            ),
                            location=record.source_path,
                        )
                    )

            clothing = _block(record.data, "clothing")
            for field_name, label in _LIST_FIELDS:
                value = clothing.get(field_name)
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
                                    f"CharacterDna '{record.id}' has "
                                    f"{normalized!r} repeated {count} times "
                                    f"in `{label}` -- a governed list should "
                                    "list each entry once."
                                ),
                                location=record.source_path,
                            )
                        )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
