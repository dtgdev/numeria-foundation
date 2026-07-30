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
    SUPPORTED_HEIGHT_CATEGORIES,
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

            # v1.6.8 -- "Character Diversity Attributes". Same split as
            # every check above: the optional `diversity_attributes`
            # block's two closed-vocabulary sub-fields
            # (`hair_texture`/`body_type`) get an "unrecognized value"
            # WARNING; its two open freeform list sub-fields
            # (`disability_traits`/`cultural_signifiers`) get the same
            # "did you list the same thing twice" duplicate check
            # `_LIST_FIELDS` already runs for `accessories`/`forbidden`.
            # Entirely silent when the block is absent -- most
            # CharacterAppearance records authored before this release
            # have no `diversity_attributes` key at all.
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
