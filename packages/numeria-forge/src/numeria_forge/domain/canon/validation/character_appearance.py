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

from numeria_forge.appearance.vocabulary import (
    DIVERSITY_ATTRIBUTE_VOCABULARY,
    REQUIRED_GOVERNED_FIELDS,
    SUPPORTED_HEIGHT_CATEGORIES,
    SUPPORTED_SKIN_TONE_CATEGORIES,
)
from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

DIAGNOSTIC_CODE = "canon.character-appearance.unrecognized-height"
MISSING_FIELD_CODE = "canon.character-appearance.missing-governed-field"
DUPLICATE_ENTRY_CODE = "canon.character-appearance.duplicate-list-entry"
#: v1.6.8 -- "Character Diversity Attributes". Same "unrecognized
#: value" shape `DIAGNOSTIC_CODE` already carries for `height`, one
#: level down for whichever `diversity_attributes` sub-field the
#: unrecognized value came from.
UNRECOGNIZED_DIVERSITY_VALUE_CODE = "canon.character-appearance.unrecognized-diversity-value"
#: v1.9.0 -- "Character Diversity Attributes" (extension). Same
#: "unrecognized value" shape as `DIAGNOSTIC_CODE` (height), scoped to
#: the pre-existing, already-required top-level `skin_tone` field --
#: advisory only, see `SUPPORTED_SKIN_TONE_CATEGORIES`'s own docstring
#: for why this is a WARNING suggestion, never a new requirement.
UNRECOGNIZED_SKIN_TONE_CODE = "canon.character-appearance.unrecognized-skin-tone"
#: v1.8.0 -- "Character Appearance Approval & Publishing Workflow".
#: Three more governance checks, mirroring
#: `CharacterReferenceSetValidator`'s own `is_active` triad
#: (`INVALID_ACTIVE_CODE`/`MULTIPLE_ACTIVE_CODE`) field-for-field,
#: applied to `CharacterAppearance`'s own per-Character `is_default`
#: flag instead: `INVALID_DEFAULT_CODE` flags a non-bool value or an
#: `is_default: true` on a non-CANON record; `MULTIPLE_DEFAULTS_CODE`
#: flags more than one CANON+`is_default: true` record for the same
#: Character (scoped per-Character, never Foundation-wide -- see that
#: validator's own docstring for why); `ORPHANED_REVISION_CODE` flags
#: a `previous_revision_id` that doesn't resolve to a real
#: `CharacterAppearance` for the same Character.
INVALID_DEFAULT_CODE = "canon.character-appearance.invalid-default"
MULTIPLE_DEFAULTS_CODE = "canon.character-appearance.multiple-defaults"
ORPHANED_REVISION_CODE = "canon.character-appearance.orphaned-revision"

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

        appearances = canon.by_type("CharacterAppearance")

        # v1.8.0 -- "Character Appearance Approval & Publishing
        # Workflow". Group CANON+`is_default: true` candidates per
        # Character first, exactly the same two-pass shape
        # `CharacterReferenceSetValidator` already established for its
        # own `is_active` flag -- ambiguity is only ever flagged among
        # Appearance Bibles that actually belong to the same
        # Character, never Foundation-wide.
        defaults_by_character: dict[str, list] = {}
        for appearance in appearances:
            character = appearance.data.get("character")
            character_id = (
                str(character.get("id") or "").strip()
                if isinstance(character, dict)
                else ""
            )
            if (
                character_id
                and appearance.data.get("status") == "CANON"
                and appearance.data.get("is_default") is True
            ):
                defaults_by_character.setdefault(character_id, []).append(appearance)

        for appearance in appearances:
            character = appearance.data.get("character")
            character_id = (
                str(character.get("id") or "").strip()
                if isinstance(character, dict)
                else ""
            )

            is_default = appearance.data.get("is_default")
            if is_default is not None and not isinstance(is_default, bool):
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=INVALID_DEFAULT_CODE,
                        message=(
                            f"CharacterAppearance '{appearance.id}' has "
                            f"`is_default: {is_default!r}`, which must be "
                            "`true` or `false`."
                        ),
                        location=appearance.source_path,
                    )
                )
            elif is_default and appearance.data.get("status") != "CANON":
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=INVALID_DEFAULT_CODE,
                        message=(
                            f"CharacterAppearance '{appearance.id}' has "
                            "`is_default: true` but status "
                            f"{appearance.data.get('status')!r}, not "
                            "'CANON' -- only an approved Appearance Bible "
                            "can be a Character's default."
                        ),
                        location=appearance.source_path,
                    )
                )

            default_siblings = defaults_by_character.get(character_id, [])
            if len(default_siblings) > 1 and appearance in default_siblings:
                other_ids = ", ".join(
                    sorted(
                        other.id
                        for other in default_siblings
                        if other.id != appearance.id
                    )
                )
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MULTIPLE_DEFAULTS_CODE,
                        message=(
                            f"CharacterAppearance '{appearance.id}' is "
                            "marked `is_default: true` for Character "
                            f"'{character_id}', but so is/are: {other_ids} "
                            "-- at most one CANON Appearance Bible should "
                            "be default per Character at a time; the "
                            "Approval workflow will refuse to approve a "
                            "new default while this conflict exists."
                        ),
                        location=appearance.source_path,
                    )
                )

            previous_revision_id = str(
                appearance.data.get("previous_revision_id") or ""
            ).strip()
            if previous_revision_id:
                previous = canon.entities.get(previous_revision_id)
                previous_character = (
                    str((previous.data.get("character") or {}).get("id") or "").strip()
                    if previous is not None and isinstance(previous.data.get("character"), dict)
                    else None
                )
                if (
                    previous is None
                    or previous.type != "CharacterAppearance"
                    or (character_id and previous_character != character_id)
                ):
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=ORPHANED_REVISION_CODE,
                            message=(
                                f"CharacterAppearance '{appearance.id}' has "
                                f"`previous_revision_id: {previous_revision_id!r}`, "
                                "which doesn't resolve to a real "
                                "CharacterAppearance for the same "
                                "Character -- its revision history is "
                                "broken."
                            ),
                            location=appearance.source_path,
                        )
                    )

            for field_name in REQUIRED_GOVERNED_FIELDS:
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

            # v1.9.0 -- "Character Diversity Attributes" (extension).
            # Same shape, applied to the pre-existing top-level
            # `skin_tone` field -- advisory only (see
            # `SUPPORTED_SKIN_TONE_CATEGORIES`'s own docstring).
            skin_tone = str(appearance.data.get("skin_tone") or "").strip()
            if skin_tone and skin_tone not in SUPPORTED_SKIN_TONE_CATEGORIES:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=UNRECOGNIZED_SKIN_TONE_CODE,
                        message=(
                            f"CharacterAppearance '{appearance.id}' has "
                            f"`skin_tone: {skin_tone!r}`, which isn't one of "
                            "the recognized categories "
                            f"({', '.join(SUPPORTED_SKIN_TONE_CATEGORIES)}) "
                            "-- consider aligning it with the governed "
                            "vocabulary for consistent artwork generation "
                            "across providers. This is advisory only; "
                            "`skin_tone` remains a freeform field."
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

            # v1.6.8 -- "Character Diversity Attributes". Same split as
            # every check above: the optional `diversity_attributes`
            # block's closed-vocabulary sub-fields
            # (`hair_texture`/`body_type`, plus v1.9.0's `eye_shape`/
            # `age_range` -- this loop iterates
            # `DIVERSITY_ATTRIBUTE_VOCABULARY` generically, so those two
            # new fields are validated with zero extra code here) get an
            # "unrecognized value" WARNING; its open freeform list
            # sub-fields (`disability_traits`/`cultural_signifiers`) get
            # the same "did you list the same thing twice" duplicate
            # check `_LIST_FIELDS` already runs for
            # `accessories`/`forbidden`. v1.9.0's eight new freeform
            # *scalar* sub-fields (`hair_style`/`hair_length`/
            # `nose_profile`/`lips`/`jaw_shape`/`cheekbones`/`freckles`/
            # `facial_hair`) get no check at all here -- there's nothing
            # to validate about a single freeform string beyond it being
            # present, which `resolve_character_appearance()`/this
            # validator's own governed-field check already never
            # requires for optional fields. Entirely silent when the
            # block is absent -- most CharacterAppearance records
            # authored before this release have no `diversity_attributes`
            # key at all.
            diversity_block = appearance.data.get("diversity_attributes")
            if isinstance(diversity_block, dict):
                for vocab_field, allowed_values in DIVERSITY_ATTRIBUTE_VOCABULARY.items():
                    raw_value = str(diversity_block.get(vocab_field) or "").strip()
                    if raw_value and raw_value not in allowed_values:
                        diagnostics.append(
                            Diagnostic(
                                severity=Severity.WARNING,
                                code=UNRECOGNIZED_DIVERSITY_VALUE_CODE,
                                message=(
                                    f"CharacterAppearance '{appearance.id}' has "
                                    f"`diversity_attributes.{vocab_field}: "
                                    f"{raw_value!r}`, which isn't one of the "
                                    f"recognized categories "
                                    f"({', '.join(sorted(allowed_values))}) -- "
                                    "an unrecognized value can't be relied on "
                                    "to read consistently across every "
                                    "artwork provider."
                                ),
                                location=appearance.source_path,
                            )
                        )

                for list_field, label in (
                    ("disability_traits", "disability_traits"),
                    ("cultural_signifiers", "cultural_signifiers"),
                ):
                    value = diversity_block.get(list_field)
                    if not isinstance(value, list):
                        continue
                    seen_diversity: dict[str, int] = {}
                    for entry in value:
                        normalized = str(entry).strip().lower()
                        if not normalized:
                            continue
                        seen_diversity[normalized] = seen_diversity.get(normalized, 0) + 1
                    for normalized, count in seen_diversity.items():
                        if count > 1:
                            diagnostics.append(
                                Diagnostic(
                                    severity=Severity.WARNING,
                                    code=DUPLICATE_ENTRY_CODE,
                                    message=(
                                        f"CharacterAppearance '{appearance.id}' "
                                        f"has {normalized!r} repeated {count} "
                                        f"times in `diversity_attributes."
                                        f"{label}` -- a governed list should "
                                        "list each entry once."
                                    ),
                                    location=appearance.source_path,
                                )
                            )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
