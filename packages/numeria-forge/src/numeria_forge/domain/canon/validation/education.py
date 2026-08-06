"""EducationalCompletenessValidator (v4.31.0 -- "Story Intelligence &
Educational Authoring").

Deterministic completeness checks over the Chapter Learning Model:
for every CANON Book, each of its Scenes (resolved by the Scene's own
``book`` pointer, the same walk Book Studio's `bookExperience.ts`
performs client-side) should carry the governed educational fields
that turn a story into a complete educational artifact:

* a ``learning`` block with ``mathematical_focus``,
  ``learning_objective``, ``misconception`` and a non-empty
  ``vocabulary`` list (entries: ``{term, definition}``);
* the v0.63.0 ``atmosphere`` block (time_of_day / weather / mood);
* a resolvable ``location`` pointer.

Book-level: ``educational_concepts`` and ``target_age``.

This is validation, never critique: every finding names exactly the
missing Canon field and where it belongs -- no analysis of prose, no
quality judgment, no scoring. All WARNING, opt-in
(``default_enabled=False``), the same posture every brand-new-model
validator in this codebase starts with -- promote once the existing
back-catalogue has been authored up to the model.
"""

from __future__ import annotations

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

MISSING_LEARNING_BLOCK_CODE = "education.missing-learning-block"
MISSING_MATH_FOCUS_CODE = "education.missing-mathematical-focus"
MISSING_OBJECTIVE_CODE = "education.missing-learning-objective"
MISSING_MISCONCEPTION_CODE = "education.missing-misconception"
MISSING_VOCABULARY_CODE = "education.missing-vocabulary"
MISSING_ATMOSPHERE_CODE = "education.missing-atmosphere"
MISSING_LOCATION_CODE = "education.missing-location"
DANGLING_LOCATION_CODE = "education.dangling-location"
MISSING_CONCEPTS_CODE = "education.missing-educational-concepts"
MISSING_TARGET_AGE_CODE = "education.missing-target-age"


def _pointer_id(value: object) -> str:
    return str(value.get("id") or "").strip() if isinstance(value, dict) else ""


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


class EducationalCompletenessValidator(CanonValidator):
    """Flag missing Chapter Learning Model fields on every CANON
    Book's Scenes, plus missing Book-level educational metadata."""

    @property
    def name(self) -> str:
        return "canon.education.completeness"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        known_ids = set(canon.entities)

        books = [
            entity
            for entity in canon.by_type("Book")
            if entity.data.get("status") == "CANON"
        ]

        for book in books:
            data = book.data
            if not isinstance(data.get("educational_concepts"), list) or not [
                item
                for item in data.get("educational_concepts") or []
                if _text(item)
            ]:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MISSING_CONCEPTS_CODE,
                        message=(
                            f"Book '{book.id}' declares no "
                            "educational_concepts -- the Learning panel "
                            "cannot resolve what this story teaches."
                        ),
                        location=book.source_path,
                    )
                )
            age = data.get("target_age")
            if not (
                isinstance(age, dict)
                and isinstance(age.get("min"), int)
                and isinstance(age.get("max"), int)
            ):
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MISSING_TARGET_AGE_CODE,
                        message=(
                            f"Book '{book.id}' has no target_age "
                            "{min, max} -- reader-age surfaces have "
                            "nothing to show."
                        ),
                        location=book.source_path,
                    )
                )

        book_ids = {book.id for book in books}
        scenes = [
            entity
            for entity in canon.by_type("Scene")
            if _pointer_id(entity.data.get("book")) in book_ids
        ]

        for scene in sorted(scenes, key=lambda entity: entity.id):
            data = scene.data
            where = scene.source_path

            learning = data.get("learning")
            if not isinstance(learning, dict) or not learning:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MISSING_LEARNING_BLOCK_CODE,
                        message=(
                            f"Scene '{scene.id}' has no learning block -- "
                            "the Chapter Learning Model (mathematical_focus, "
                            "learning_objective, misconception, vocabulary) "
                            "is unauthored."
                        ),
                        location=where,
                    )
                )
            else:
                for field, code, label in (
                    (
                        "mathematical_focus",
                        MISSING_MATH_FOCUS_CODE,
                        "mathematical_focus (the chapter's one primary "
                        "mathematical objective)",
                    ),
                    (
                        "learning_objective",
                        MISSING_OBJECTIVE_CODE,
                        "learning_objective",
                    ),
                    (
                        "misconception",
                        MISSING_MISCONCEPTION_CODE,
                        "misconception (what learners commonly believe, "
                        "and how the story corrects it)",
                    ),
                ):
                    if not _text(learning.get(field)):
                        diagnostics.append(
                            Diagnostic(
                                severity=Severity.WARNING,
                                code=code,
                                message=(
                                    f"Scene '{scene.id}' learning block is "
                                    f"missing {label}."
                                ),
                                location=where,
                            )
                        )
                vocabulary = learning.get("vocabulary")
                has_vocab = isinstance(vocabulary, list) and any(
                    isinstance(entry, dict)
                    and _text(entry.get("term"))
                    and _text(entry.get("definition"))
                    for entry in vocabulary
                )
                if not has_vocab:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=MISSING_VOCABULARY_CODE,
                            message=(
                                f"Scene '{scene.id}' learning block has no "
                                "vocabulary entries ({term, definition})."
                            ),
                            location=where,
                        )
                    )

            atmosphere = data.get("atmosphere")
            if not isinstance(atmosphere, dict) or not atmosphere:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MISSING_ATMOSPHERE_CODE,
                        message=(
                            f"Scene '{scene.id}' has no atmosphere block "
                            "(time_of_day, weather, mood) -- artwork, "
                            "narration and animation guidance have nothing "
                            "to read."
                        ),
                        location=where,
                    )
                )

            location_id = _pointer_id(data.get("location"))
            if not location_id:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MISSING_LOCATION_CODE,
                        message=(
                            f"Scene '{scene.id}' has no location pointer -- "
                            "Book Studio shows 'No location resolved'."
                        ),
                        location=where,
                    )
                )
            elif location_id not in known_ids:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=DANGLING_LOCATION_CODE,
                        message=(
                            f"Scene '{scene.id}' location points at "
                            f"'{location_id}', which does not exist."
                        ),
                        location=where,
                    )
                )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
