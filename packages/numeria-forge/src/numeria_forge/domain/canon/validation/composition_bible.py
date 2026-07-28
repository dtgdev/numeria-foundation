"""A CanonValidator for `CompositionBible` entities (v1.3.0 --
"Composition Bible Foundation"). Mirrors `StyleBibleValidator`/
`CharacterAppearanceValidator`'s own split field-for-field:
`resolve_composition_bible()` only ever raises on a *structural*
problem (entity missing, wrong status, a required field completely
empty) because it must be usable mid-authoring; this validator instead
flags *semantic* governance problems in an otherwise-structurally-
valid record -- an unrecognized controlled-vocabulary value, more than
one active default, an invalid depth-layer ordering, an empty or
unsupported `target_use`, a page-orientation/text-safe-area mismatch
-- the same "resolver enforces the floor, validator warns about
quality" split every prior Bible validator in this codebase follows.

Two of this validator's checks are deliberately cross-entity rather
than per-`CompositionBible` (`composition.not-found`,
`composition.unsupported-target`): they scan `ArtworkTake` records for
`generation.composition_bible_id` provenance, the same "real usage,
computed from real Canon data" discipline
`artwork_style_service._usage_for()`/
`character_appearance_service._usage_for()` already apply to their own
Usage panels, applied here to validation instead of display.

All WARNING, not ERROR, opt-in (`default_enabled=False`) -- same
reasoning every other brand-new-type validator in this codebase
follows: today only one proof-of-concept Composition Bible exists in
the real Foundation, and nothing here should be build-blocking yet.
Promote once more Composition Bibles exist beyond the one proof-of-
concept.
"""

from __future__ import annotations

from numeria_forge.composition.vocabulary import (
    SINGLE_SELECT_VOCABULARY,
    SUPPORTED_DEPTH_LAYERS,
    SUPPORTED_TARGET_USE,
    TARGET_USE_FOR_ARTWORK_TYPE,
)
from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

MISSING_NAME_CODE = "composition.missing-name"
INVALID_DEFAULT_CODE = "composition.invalid-default"
MULTIPLE_DEFAULTS_CODE = "composition.multiple-defaults"
INVALID_DEPTH_LAYERS_CODE = "composition.invalid-depth-layers"
INVALID_TARGET_USE_CODE = "composition.invalid-target-use"
INCOMPATIBLE_TEXT_SAFE_AREA_CODE = "composition.incompatible-text-safe-area"
NOT_FOUND_CODE = "composition.not-found"
UNSUPPORTED_TARGET_CODE = "composition.unsupported-target"

#: One `composition.invalid-<field-name-with-dashes>` code per
#: controlled-vocabulary field (e.g. `composition.invalid-camera-
#: distance`, `composition.invalid-camera-angle`,
#: `composition.invalid-subject-placement`, ...) -- generated from
#: `SINGLE_SELECT_VOCABULARY`'s own keys rather than hand-typed twelve
#: times, so a field renamed/added there automatically gets a
#: correctly-named diagnostic code here with no separate edit.
INVALID_VOCABULARY_CODE_BY_FIELD: dict[str, str] = {
    field_name: f"composition.invalid-{field_name.replace('_', '-')}"
    for field_name in SINGLE_SELECT_VOCABULARY
}

#: A narrow, tall `portrait` page has little horizontal room to spare
#: for a corner-anchored text-safe area without crowding the subject
#: -- `top_band`/`bottom_band` (full-width bands) or `none` read more
#: reliably there. `landscape`/`square` pages are wide enough that a
#: corner safe area is unremarkable, so only `portrait` combined with
#: a corner value is flagged.
_INCOMPATIBLE_CORNER_TEXT_SAFE_AREAS: frozenset[str] = frozenset(
    {"upper_left", "upper_right", "lower_left", "lower_right"}
)


class CompositionBibleValidator(CanonValidator):
    """Flag semantic governance problems in `CompositionBible`
    records and in the `ArtworkTake` records that reference one:
    unrecognized controlled-vocabulary values, an invalid/ambiguous
    default configuration, an invalid depth-layer ordering, an empty
    or unsupported `target_use`, an incompatible text-safe-area/page-
    orientation pairing, a dangling `composition_bible_id` reference,
    and a Composition Bible used by a take kind it doesn't declare
    support for."""

    @property
    def name(self) -> str:
        return "canon.composition-bible.governance"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        composition_bibles = canon.by_type("CompositionBible")

        active_defaults = [
            candidate
            for candidate in composition_bibles
            if candidate.data.get("status") == "CANON"
            and candidate.data.get("is_default") is True
        ]

        for entity in composition_bibles:
            data = entity.data

            if not str(data.get("name") or "").strip():
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MISSING_NAME_CODE,
                        message=(
                            f"CompositionBible '{entity.id}' has no `name` "
                            "-- every Composition Bible should be named "
                            "before it's relied on to drive artwork "
                            "generation."
                        ),
                        location=entity.source_path,
                    )
                )

            for field_name, allowed_values in SINGLE_SELECT_VOCABULARY.items():
                value = str(data.get(field_name) or "").strip()
                if value and value not in allowed_values:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=INVALID_VOCABULARY_CODE_BY_FIELD[field_name],
                            message=(
                                f"CompositionBible '{entity.id}' has "
                                f"`{field_name}: {value!r}`, which isn't one "
                                "of the recognized values "
                                f"({', '.join(allowed_values)}) -- an "
                                "unrecognized value can't be relied on to "
                                "read consistently across every artwork "
                                "provider."
                            ),
                            location=entity.source_path,
                        )
                    )

            is_default = data.get("is_default")
            if not isinstance(is_default, bool):
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=INVALID_DEFAULT_CODE,
                        message=(
                            f"CompositionBible '{entity.id}' has "
                            f"`is_default: {is_default!r}`, which must be "
                            "`true` or `false`."
                        ),
                        location=entity.source_path,
                    )
                )
            elif is_default and data.get("status") != "CANON":
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=INVALID_DEFAULT_CODE,
                        message=(
                            f"CompositionBible '{entity.id}' has "
                            "`is_default: true` but status "
                            f"{data.get('status')!r}, not 'CANON' -- only "
                            "an already-reviewed Composition Bible can be "
                            "the Foundation's active default."
                        ),
                        location=entity.source_path,
                    )
                )

            if len(active_defaults) > 1 and entity in active_defaults:
                other_ids = ", ".join(
                    sorted(other.id for other in active_defaults if other.id != entity.id)
                )
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MULTIPLE_DEFAULTS_CODE,
                        message=(
                            f"CompositionBible '{entity.id}' is marked "
                            "`is_default: true`, but so is/are: "
                            f"{other_ids} -- at most one CANON Composition "
                            "Bible should be the active default at a time; "
                            "default resolution will treat this as "
                            "ambiguous (no default) until it's resolved."
                        ),
                        location=entity.source_path,
                    )
                )

            depth_layers = data.get("depth_layers")
            if isinstance(depth_layers, list) and depth_layers:
                normalized = [str(layer).strip() for layer in depth_layers]
                unrecognized = [
                    layer for layer in normalized if layer not in SUPPORTED_DEPTH_LAYERS
                ]
                duplicated = len(set(normalized)) != len(normalized)
                recognized_indices = [
                    SUPPORTED_DEPTH_LAYERS.index(layer)
                    for layer in normalized
                    if layer in SUPPORTED_DEPTH_LAYERS
                ]
                out_of_order = recognized_indices != sorted(recognized_indices)

                if unrecognized or duplicated or out_of_order:
                    reasons = []
                    if unrecognized:
                        reasons.append(f"unrecognized layer(s) {unrecognized}")
                    if duplicated:
                        reasons.append("a duplicated layer")
                    if out_of_order:
                        reasons.append(
                            "an order inconsistent with the canonical "
                            f"{list(SUPPORTED_DEPTH_LAYERS)} front-to-back ordering"
                        )
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=INVALID_DEPTH_LAYERS_CODE,
                            message=(
                                f"CompositionBible '{entity.id}' has "
                                f"`depth_layers: {normalized}`, which has "
                                f"{' and '.join(reasons)}."
                            ),
                            location=entity.source_path,
                        )
                    )

            target_use = data.get("target_use")
            if isinstance(target_use, list):
                if not target_use:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=INVALID_TARGET_USE_CODE,
                            message=(
                                f"CompositionBible '{entity.id}' has an "
                                "empty `target_use` -- it won't be "
                                "auto-resolved for any artwork-generation "
                                "context until at least one value is added."
                            ),
                            location=entity.source_path,
                        )
                    )
                else:
                    unsupported = [
                        str(use)
                        for use in target_use
                        if str(use) not in SUPPORTED_TARGET_USE
                    ]
                    if unsupported:
                        diagnostics.append(
                            Diagnostic(
                                severity=Severity.WARNING,
                                code=INVALID_TARGET_USE_CODE,
                                message=(
                                    f"CompositionBible '{entity.id}' has "
                                    f"unsupported `target_use` value(s) "
                                    f"{unsupported}, which aren't among "
                                    f"{list(SUPPORTED_TARGET_USE)}."
                                ),
                                location=entity.source_path,
                            )
                        )

            page_orientation = str(data.get("page_orientation") or "").strip()
            text_safe_area = str(data.get("text_safe_area") or "").strip()
            if (
                page_orientation == "portrait"
                and text_safe_area in _INCOMPATIBLE_CORNER_TEXT_SAFE_AREAS
            ):
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=INCOMPATIBLE_TEXT_SAFE_AREA_CODE,
                        message=(
                            f"CompositionBible '{entity.id}' pairs "
                            "`page_orientation: portrait` with "
                            f"`text_safe_area: {text_safe_area}` -- a "
                            "narrow portrait page rarely has room for a "
                            "corner-anchored safe area without crowding "
                            "the subject; prefer `top_band`, `bottom_band`, "
                            "or `none`."
                        ),
                        location=entity.source_path,
                    )
                )

        # Cross-entity checks: which ArtworkTakes actually used a
        # Composition Bible, read from their own recorded
        # `generation.composition_bible_id` provenance.
        for take in canon.by_type("ArtworkTake"):
            generation = take.data.get("generation") or {}
            composition_bible_id = generation.get("composition_bible_id")
            if not composition_bible_id:
                continue

            composition_entity = canon.entities.get(composition_bible_id)
            if composition_entity is None or composition_entity.type != "CompositionBible":
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=NOT_FOUND_CODE,
                        message=(
                            f"ArtworkTake '{take.id}' records "
                            f"`generation.composition_bible_id: "
                            f"{composition_bible_id!r}`, but no such "
                            "CompositionBible exists in the Canon."
                        ),
                        location=take.source_path,
                    )
                )
                continue

            artwork_pointer = take.data.get("artwork") or {}
            artwork_id = artwork_pointer.get("id") if isinstance(artwork_pointer, dict) else None
            artwork_entity = canon.entities.get(artwork_id) if artwork_id else None
            expected_use = (
                TARGET_USE_FOR_ARTWORK_TYPE.get(artwork_entity.type)
                if artwork_entity is not None
                else None
            )

            target_use = composition_entity.data.get("target_use")
            if (
                expected_use is not None
                and isinstance(target_use, list)
                and expected_use not in target_use
            ):
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=UNSUPPORTED_TARGET_CODE,
                        message=(
                            f"CompositionBible '{composition_bible_id}' was "
                            f"used to generate ArtworkTake '{take.id}' "
                            f"(a {expected_use!r} target), but its own "
                            f"`target_use` ({list(target_use)}) doesn't "
                            f"declare support for {expected_use!r}."
                        ),
                        location=composition_entity.source_path,
                    )
                )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
