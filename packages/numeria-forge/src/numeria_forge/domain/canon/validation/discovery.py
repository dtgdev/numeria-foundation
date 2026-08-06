"""StoryDiscoveryValidator (v4.32.0 -- "Story Discovery & Emotional
Engagement").

Deterministic checks that every published (CANON) Book carries the
narrative identity discovery depends on: a ``story_hook`` (the central
mystery in one sentence -- what a reader sees *before* any educational
metadata), a ``genre``, a non-empty ``mood`` list drawn from the
governed vocabulary, at least one primary Character, and
``educational_concepts``. Structural completeness only -- no judgment
of whether a hook is *good*, ever.

All WARNING, opt-in (``default_enabled=False``) -- promote once the
shelf is authored (it is, as of this release: all 5 real Books carry
full identity, so this validator reports 0 findings against today's
Canon and exists to keep it that way).
"""

from __future__ import annotations

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

MISSING_HOOK_CODE = "discovery.missing-story-hook"
MISSING_GENRE_CODE = "discovery.missing-genre"
MISSING_MOOD_CODE = "discovery.missing-mood"
UNKNOWN_MOOD_CODE = "discovery.unknown-mood"
MISSING_HERO_CODE = "discovery.missing-primary-hero"
MISSING_CONCEPTS_CODE = "discovery.missing-educational-concepts"

#: The governed Story Mood vocabulary (PRD v4.32.0 item 3).
STORY_MOODS = (
    "Adventure",
    "Mystery",
    "Wonder",
    "Discovery",
    "Friendship",
    "Humor",
    "Courage",
    "Curiosity",
)


class StoryDiscoveryValidator(CanonValidator):
    """Flag published Books missing the governed narrative-identity
    fields (story_hook, genre, mood, primary hero, concepts)."""

    @property
    def name(self) -> str:
        return "canon.story-discovery"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        books = [
            entity
            for entity in canon.by_type("Book")
            if entity.data.get("status") == "CANON"
        ]

        for book in sorted(books, key=lambda entity: entity.id):
            data = book.data
            where = book.source_path

            hook = data.get("story_hook")
            if not (isinstance(hook, str) and hook.strip()):
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MISSING_HOOK_CODE,
                        message=(
                            f"Book '{book.id}' has no story_hook -- the "
                            "central mystery a reader should see before "
                            "any educational metadata."
                        ),
                        location=where,
                    )
                )

            genre = data.get("genre")
            if not (isinstance(genre, str) and genre.strip()):
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MISSING_GENRE_CODE,
                        message=f"Book '{book.id}' has no genre.",
                        location=where,
                    )
                )

            mood = data.get("mood")
            moods = (
                [m for m in mood if isinstance(m, str) and m.strip()]
                if isinstance(mood, list)
                else []
            )
            if not moods:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MISSING_MOOD_CODE,
                        message=(
                            f"Book '{book.id}' declares no mood -- the "
                            "governed vocabulary is: "
                            + ", ".join(STORY_MOODS)
                            + "."
                        ),
                        location=where,
                    )
                )
            else:
                for entry in moods:
                    if entry not in STORY_MOODS:
                        diagnostics.append(
                            Diagnostic(
                                severity=Severity.WARNING,
                                code=UNKNOWN_MOOD_CODE,
                                message=(
                                    f"Book '{book.id}' mood '{entry}' is "
                                    "outside the governed vocabulary ("
                                    + ", ".join(STORY_MOODS)
                                    + ")."
                                ),
                                location=where,
                            )
                        )

            heroes = data.get("primary_characters")
            if not (isinstance(heroes, list) and any(
                isinstance(h, str) and h.strip() for h in heroes
            )):
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MISSING_HERO_CODE,
                        message=f"Book '{book.id}' has no primary_characters.",
                        location=where,
                    )
                )

            concepts = data.get("educational_concepts")
            if not (isinstance(concepts, list) and any(
                isinstance(c, str) and c.strip() for c in concepts
            )):
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MISSING_CONCEPTS_CODE,
                        message=(
                            f"Book '{book.id}' has no educational_concepts."
                        ),
                        location=where,
                    )
                )

        return ValidationResult(
            validator=self.name, diagnostics=tuple(diagnostics)
        )
