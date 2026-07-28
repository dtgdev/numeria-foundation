"""A CanonValidator for `StyleBible` entities (v1.1.0 -- "Artwork
Style Bible Foundation"). Distinct from `resolve_style_bible()`
(`numeria_forge.style.resolver`): the resolver only ever raises on a
*structural* problem (entity missing, wrong status, a required field
completely empty) because it must be usable mid-authoring, before a
Style Bible is polished; this validator instead flags *semantic*
governance problems in an otherwise-structurally-valid Style Bible --
an unrecognized vocabulary value, a malformed hex color, a duplicated
palette entry -- the same "resolver enforces the floor, validator
warns about quality" split `ArtworkGenerationValidator`/
`VoiceGenerationValidator` already draw for their own entity types.

All WARNING, not ERROR, opt-in (`default_enabled=False`) -- same
reasoning every other brand-new-type validator in this codebase
follows: today only one proof-of-concept Style Bible exists in the
real Foundation, and nothing here should be build-blocking yet.
Promote once more Style Bibles exist beyond the one proof-of-concept.
"""

from __future__ import annotations

import re

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult
from numeria_forge.style.vocabulary import (
    HEX_COLOR_PATTERN,
    SUPPORTED_CAMERA,
    SUPPORTED_LIGHTING,
    SUPPORTED_LINE_STYLES,
    SUPPORTED_RENDERING,
)

DIAGNOSTIC_CODE = "canon.style-bible.unrecognized-vocabulary"
INVALID_COLOR_CODE = "canon.style-bible.invalid-color"
DUPLICATE_COLOR_CODE = "canon.style-bible.duplicate-palette-color"
MISSING_FIELD_CODE = "canon.style-bible.missing-governed-field"

_HEX_COLOR_RE = re.compile(HEX_COLOR_PATTERN)

#: One (field name on the entity, human label, closed vocabulary)
#: triple per governed enum field -- iterated instead of four
#: hand-written near-identical blocks.
_VOCAB_FIELDS: tuple[tuple[str, str, frozenset[str]], ...] = (
    ("line_style", "line_style", SUPPORTED_LINE_STYLES),
    ("lighting", "lighting", SUPPORTED_LIGHTING),
    ("rendering", "rendering", SUPPORTED_RENDERING),
    ("camera", "camera", SUPPORTED_CAMERA),
)

_REQUIRED_GOVERNED_FIELDS: tuple[str, ...] = (
    "style_family",
    "color_palette",
    "line_style",
    "lighting",
    "rendering",
    "camera",
)


class StyleBibleValidator(CanonValidator):
    """Flag semantic governance problems in `StyleBible` records:
    missing governed fields, an unrecognized `line_style`/`lighting`/
    `rendering`/`camera` value, an invalid (non-hex) or duplicated
    `color_palette.primary` entry."""

    @property
    def name(self) -> str:
        return DIAGNOSTIC_CODE

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        for style_bible in canon.by_type("StyleBible"):
            for field_name in _REQUIRED_GOVERNED_FIELDS:
                value = style_bible.data.get(field_name)
                if not value:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=MISSING_FIELD_CODE,
                            message=(
                                f"StyleBible '{style_bible.id}' has no "
                                f"`{field_name}` -- every governed field "
                                "should be authored before this Style "
                                "Bible is relied on to drive artwork "
                                "generation."
                            ),
                            location=style_bible.source_path,
                        )
                    )

            for field_name, label, vocabulary in _VOCAB_FIELDS:
                value = str(style_bible.data.get(field_name) or "").strip()
                if value and value not in vocabulary:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=DIAGNOSTIC_CODE,
                            message=(
                                f"StyleBible '{style_bible.id}' has "
                                f"`{label}: {value!r}`, which isn't one of "
                                f"the recognized values "
                                f"({', '.join(sorted(vocabulary))}) -- an "
                                "unrecognized value can't be relied on to "
                                "read consistently across every artwork "
                                "provider."
                            ),
                            location=style_bible.source_path,
                        )
                    )

            color_palette = style_bible.data.get("color_palette")
            primary = (
                color_palette.get("primary")
                if isinstance(color_palette, dict)
                else None
            )
            if isinstance(primary, list):
                seen: dict[str, int] = {}
                for color in primary:
                    color_text = str(color).strip()
                    normalized = color_text.lower()

                    if not _HEX_COLOR_RE.match(color_text):
                        diagnostics.append(
                            Diagnostic(
                                severity=Severity.WARNING,
                                code=INVALID_COLOR_CODE,
                                message=(
                                    f"StyleBible '{style_bible.id}' has a "
                                    f"`color_palette.primary` entry "
                                    f"{color_text!r} that isn't a valid "
                                    "`#RRGGBB` hex color."
                                ),
                                location=style_bible.source_path,
                            )
                        )
                        continue

                    seen[normalized] = seen.get(normalized, 0) + 1

                for normalized, count in seen.items():
                    if count > 1:
                        diagnostics.append(
                            Diagnostic(
                                severity=Severity.WARNING,
                                code=DUPLICATE_COLOR_CODE,
                                message=(
                                    f"StyleBible '{style_bible.id}' has "
                                    f"color {normalized!r} repeated "
                                    f"{count} times in `color_palette."
                                    "primary` -- a governed palette should "
                                    "list each color once."
                                ),
                                location=style_bible.source_path,
                            )
                        )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
