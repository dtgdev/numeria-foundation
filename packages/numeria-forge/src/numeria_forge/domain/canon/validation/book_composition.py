"""Five CanonValidators for the v0.70.0 ("Book Composition Pipeline")
entity types -- BookPage/Scene/SceneArtwork/Narration/PageLayout.

Distinct from (and complementary to) `numeria_forge.books.resolver
.resolve_book()`'s own diagnostics: `resolve_book()` only runs when a
specific Book is actually being compiled (gated on that Book having a
non-empty `page_ids`), the same "compile-time, ERROR-severity, build-
blocking" role every other domain package's own resolver plays
(`resolve_lesson`, `CurriculumPlanner.plan`). These five validators run
independently under `forge validate`, over every BookPage/SceneArtwork/
Narration/PageLayout entity that exists regardless of whether its Book
has been wired up with `page_ids` yet -- the same "advisory, opt-in,
WARNING-severity" role `ArtworkGenerationValidator`/
`VoiceGenerationValidator` play relative to their own pipelines'
compile-time gates. All five read only `entity.data`'s embedded
pointer fields (`book`/`scene`/`layout`/`narration`/`published_take`),
never the relationship graph -- `ValidationContext` only carries a
`Canon`, the same constraint every other validator in this module
already works within.
"""

from __future__ import annotations

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

#: The three layouts the Book Composition Pipeline's proof-of-concept
#: standardizes on (see docs/architecture/BOOK_COMPOSITION_PIPELINE.md)
#: -- reusing three layouts across many pages rather than one
#: near-identical layout record per page.
REGISTERED_LAYOUT_TEMPLATES = frozenset(
    {
        "full-bleed-lower-caption",
        "split-artwork-text",
        "full-bleed-overlay-caption",
    }
)

#: Fields a BookPage must never contain -- the central "composition,
#: not duplicated content" rule. Any of these present means prose,
#: an image path, or markup was copied into the page record instead
#: of referenced.
FORBIDDEN_BOOKPAGE_FIELDS = (
    "image_path",
    "narration_text",
    "character_description",
    "scene_description",
    "html",
    "css",
)


class BookCompositionValidator(CanonValidator):
    """Every Book's `page_ids` list: no missing pages, no duplicate
    page ids or page numbers, numbering is contiguous starting at 1,
    and every listed BookPage's own `book` pointer agrees with the
    Book that lists it (dual-modeled consistency, the same check
    `ArtworkValidator` runs between Character.HAS_ARTWORK and
    Artwork.character)."""

    @property
    def name(self) -> str:
        return "canon.book-composition.integrity"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []
        pages_by_id = {page.id: page for page in canon.by_type("BookPage")}
        page_claimed_by: dict[str, str] = {}

        for book in canon.by_type("Book"):
            page_ids = list(book.data.get("page_ids") or ())
            if not page_ids:
                continue

            seen_page_numbers: dict[int, str] = {}

            if len(set(page_ids)) != len(page_ids):
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=self.name,
                        message=(
                            f"Book '{book.id}' lists the same page_id "
                            "more than once in page_ids."
                        ),
                        location=book.source_path,
                    )
                )

            for page_id in page_ids:
                if page_id in page_claimed_by and page_claimed_by[page_id] != book.id:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=self.name,
                            message=(
                                f"BookPage '{page_id}' is listed in both "
                                f"'{page_claimed_by[page_id]}' and "
                                f"'{book.id}''s page_ids."
                            ),
                            location=book.source_path,
                        )
                    )
                page_claimed_by[page_id] = book.id

                page = pages_by_id.get(page_id)
                if page is None:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=self.name,
                            message=(
                                f"Book '{book.id}' references page_id "
                                f"'{page_id}', which does not resolve "
                                "to a BookPage entity."
                            ),
                            location=book.source_path,
                        )
                    )
                    continue

                page_book_id = (page.data.get("book") or {}).get("id")
                if page_book_id != book.id:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=self.name,
                            message=(
                                f"BookPage '{page.id}' is listed in "
                                f"'{book.id}''s page_ids but its own "
                                f"`book` pointer is "
                                f"{page_book_id!r}."
                            ),
                            location=page.source_path,
                        )
                    )

                page_number = page.data.get("page_number")
                if page_number in seen_page_numbers:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=self.name,
                            message=(
                                f"BookPage '{page.id}' and "
                                f"'{seen_page_numbers[page_number]}' "
                                f"both claim page_number {page_number} "
                                f"in Book '{book.id}'."
                            ),
                            location=page.source_path,
                        )
                    )
                elif page_number is not None:
                    seen_page_numbers[page_number] = page.id

            expected = list(range(1, len(page_ids) + 1))
            actual = sorted(n for n in seen_page_numbers if n is not None)
            if actual != expected:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=self.name,
                        message=(
                            f"Book '{book.id}''s page numbers "
                            f"{actual} are not contiguous starting at 1 "
                            f"(expected {expected})."
                        ),
                        location=book.source_path,
                    )
                )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))


class BookMediaValidator(CanonValidator):
    """Every SceneArtwork's `published_take` (when set) resolves to a
    real, published, approved ArtworkTake whose image file exists on
    disk -- mirrors `ArtworkGenerationValidator`'s own missing-image/
    unapproved-published checks, one level up the chain. Also flags a
    Scene that's used by some BookPage but has no SceneArtwork at
    all, or a SceneArtwork with no resolved take yet."""

    @property
    def name(self) -> str:
        return "canon.book-media.unpublished-artwork"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        artwork_takes_by_id = {take.id: take for take in canon.by_type("ArtworkTake")}
        scene_artworks_by_scene: dict[str, list] = {}

        for scene_artwork in canon.by_type("SceneArtwork"):
            scene_id = (scene_artwork.data.get("scene") or {}).get("id")
            if scene_id:
                scene_artworks_by_scene.setdefault(scene_id, []).append(scene_artwork)

            published_take_id = (scene_artwork.data.get("published_take") or {}).get(
                "id"
            )

            if not published_take_id:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=self.name,
                        message=(
                            f"SceneArtwork '{scene_artwork.id}' has no "
                            "published_take -- its illustration "
                            "requirement is not yet fulfilled."
                        ),
                        location=scene_artwork.source_path,
                    )
                )
                continue

            take = artwork_takes_by_id.get(published_take_id)
            if take is None:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=self.name,
                        message=(
                            f"SceneArtwork '{scene_artwork.id}' "
                            f"references published_take "
                            f"'{published_take_id}', which does not "
                            "resolve to an ArtworkTake entity."
                        ),
                        location=scene_artwork.source_path,
                    )
                )
                continue

            if not take.data.get("published"):
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=self.name,
                        message=(
                            f"SceneArtwork '{scene_artwork.id}' "
                            f"references ArtworkTake "
                            f"'{take.id}', which is not published."
                        ),
                        location=scene_artwork.source_path,
                    )
                )

            if take.data.get("approval_status") != "approved":
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=self.name,
                        message=(
                            f"SceneArtwork '{scene_artwork.id}' "
                            f"references ArtworkTake '{take.id}', "
                            f"which has approval_status "
                            f"{take.data.get('approval_status')!r}, "
                            "not 'approved'."
                        ),
                        location=scene_artwork.source_path,
                    )
                )

            image = take.data.get("image") or {}
            image_relative_path = str(image.get("path") or "").strip()
            if image_relative_path:
                image_file = take.source_path.parent / image_relative_path
                if not image_file.is_file():
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=self.name,
                            message=(
                                f"ArtworkTake '{take.id}' (used by "
                                f"SceneArtwork '{scene_artwork.id}') "
                                f"records image path "
                                f"'{image_relative_path}', which does "
                                "not exist on disk."
                            ),
                            location=take.source_path,
                        )
                    )

        used_scene_ids = {
            (page.data.get("scene") or {}).get("id")
            for page in canon.by_type("BookPage")
        }
        used_scene_ids.discard(None)

        for scene_id in sorted(used_scene_ids):
            if scene_id not in scene_artworks_by_scene:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=self.name,
                        message=(
                            f"Scene '{scene_id}' is composed by a "
                            "BookPage but has no SceneArtwork at all."
                        ),
                    )
                )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))


class BookNarrationValidator(CanonValidator):
    """An approved Narration's text is non-empty, its recorded
    `word_count` (when present) matches its actual text, and it
    declares a `reading_level` -- the reproducibility-adjacent bar
    every approved-for-publication piece of text should clear."""

    @property
    def name(self) -> str:
        return "canon.book-narration.incomplete"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        for narration in canon.by_type("Narration"):
            approval_status = narration.data.get("approval_status")
            text = (narration.data.get("text") or "").strip()

            if approval_status == "approved":
                if not text:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=self.name,
                            message=(
                                f"Narration '{narration.id}' is approved "
                                "but has empty text."
                            ),
                            location=narration.source_path,
                        )
                    )

                if not (narration.data.get("reading_level") or "").strip():
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=self.name,
                            message=(
                                f"Narration '{narration.id}' is approved "
                                "but has no reading_level."
                            ),
                            location=narration.source_path,
                        )
                    )

            recorded_word_count = narration.data.get("word_count")
            if recorded_word_count is not None and text:
                actual_word_count = len(text.split())
                if recorded_word_count != actual_word_count:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=self.name,
                            message=(
                                f"Narration '{narration.id}' records "
                                f"word_count {recorded_word_count}, but "
                                f"its text is actually "
                                f"{actual_word_count} words."
                            ),
                            location=narration.source_path,
                        )
                    )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))


class BookLayoutValidator(CanonValidator):
    """A PageLayout's `template` is one of the registered templates
    (`REGISTERED_LAYOUT_TEMPLATES`) and its `regions` block declares
    both an `artwork` and a `narration` region with sane (0-100,
    percentage-based) coordinates."""

    @property
    def name(self) -> str:
        return "canon.book-layout.invalid-template"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        for layout in canon.by_type("PageLayout"):
            template = layout.data.get("template")
            if template not in REGISTERED_LAYOUT_TEMPLATES:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=self.name,
                        message=(
                            f"PageLayout '{layout.id}' declares "
                            f"template {template!r}, which is not one "
                            f"of the registered templates "
                            f"({sorted(REGISTERED_LAYOUT_TEMPLATES)})."
                        ),
                        location=layout.source_path,
                    )
                )

            regions = layout.data.get("regions") or {}
            for required_region in ("artwork", "narration"):
                if required_region not in regions:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=self.name,
                            message=(
                                f"PageLayout '{layout.id}' has no "
                                f"'{required_region}' region."
                            ),
                            location=layout.source_path,
                        )
                    )
                    continue

                region = regions[required_region]
                for coordinate in ("x", "y", "width", "height"):
                    value = region.get(coordinate)
                    if not isinstance(value, (int, float)) or not (
                        0 <= value <= 100
                    ):
                        diagnostics.append(
                            Diagnostic(
                                severity=Severity.WARNING,
                                code=self.name,
                                message=(
                                    f"PageLayout '{layout.id}''s "
                                    f"'{required_region}' region has "
                                    f"an invalid {coordinate} "
                                    f"({value!r}) -- expected a number "
                                    "0-100."
                                ),
                                location=layout.source_path,
                            )
                        )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))


class BookNarrationVoiceValidator(CanonValidator):
    """The read-along counterpart to `BookMediaValidator`, one media
    type over (v0.73.0 -- "Narrated Reel"): every narration-purposed
    `VoiceLine` (one carrying an embedded `narration: {id: ...}`
    pointer, the `MAY_HAVE_VOICE_LINE` dual-model) resolves to a real,
    published, approved `VoiceTake` whose audio file exists on disk.
    Also flags a `Narration` that's used by some `BookPage` but has no
    narration `VoiceLine` pointing at it at all -- a book can compile
    and print without read-along audio (`MAY_HAVE_VOICE_LINE` is
    optional by design), so this is advisory, never build-blocking."""

    @property
    def name(self) -> str:
        return "canon.book-narration-voice.unpublished-audio"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        voice_takes_by_line: dict[str, list] = {}
        for take in canon.by_type("VoiceTake"):
            line_id = (take.data.get("voice_line") or {}).get("id")
            if line_id:
                voice_takes_by_line.setdefault(line_id, []).append(take)

        narration_voice_lines_by_narration: dict[str, list] = {}

        for voice_line in canon.by_type("VoiceLine"):
            narration_id = (voice_line.data.get("narration") or {}).get("id")
            if not narration_id:
                # An ordinary character signature-line VoiceLine, not a
                # narration one -- out of scope for this validator
                # (VoiceValidator/VoiceGenerationValidator already
                # cover those).
                continue

            narration_voice_lines_by_narration.setdefault(narration_id, []).append(
                voice_line
            )

            if narration_id not in canon.entities or canon.entities[narration_id].type != "Narration":
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=self.name,
                        message=(
                            f"VoiceLine '{voice_line.id}' has a "
                            f"`narration` pointer to '{narration_id}', "
                            "which does not resolve to a Narration "
                            "entity."
                        ),
                        location=voice_line.source_path,
                    )
                )

            takes = voice_takes_by_line.get(voice_line.id, [])
            published = [take for take in takes if take.data.get("published")]

            if not published:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=self.name,
                        message=(
                            f"Narration VoiceLine '{voice_line.id}' "
                            "(for Narration "
                            f"'{narration_id}') has no published take "
                            "yet -- its read-along audio is not "
                            "fulfilled."
                        ),
                        location=voice_line.source_path,
                    )
                )
                continue

            if len(published) > 1:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=self.name,
                        message=(
                            f"Narration VoiceLine '{voice_line.id}' has "
                            f"{len(published)} published takes "
                            f"({sorted(take.id for take in published)}) "
                            "-- exactly one take should ever be "
                            "published at a time."
                        ),
                        location=voice_line.source_path,
                    )
                )

            for take in published:
                if take.data.get("approval_status") != "approved":
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=self.name,
                            message=(
                                f"Narration VoiceLine "
                                f"'{voice_line.id}' references "
                                f"published VoiceTake '{take.id}', "
                                "which has approval_status "
                                f"{take.data.get('approval_status')!r}, "
                                "not 'approved'."
                            ),
                            location=take.source_path,
                        )
                    )

                audio = take.data.get("audio") or {}
                audio_relative_path = str(audio.get("path") or "").strip()
                if audio_relative_path:
                    audio_file = take.source_path.parent / audio_relative_path
                    if not audio_file.is_file():
                        diagnostics.append(
                            Diagnostic(
                                severity=Severity.WARNING,
                                code=self.name,
                                message=(
                                    f"VoiceTake '{take.id}' (published "
                                    f"for narration VoiceLine "
                                    f"'{voice_line.id}') records audio "
                                    f"path '{audio_relative_path}', "
                                    "which does not exist on disk."
                                ),
                                location=take.source_path,
                            )
                        )

        used_narration_ids = {
            (page.data.get("narration") or {}).get("id")
            for page in canon.by_type("BookPage")
        }
        used_narration_ids.discard(None)

        for narration_id in sorted(used_narration_ids):
            if narration_id not in narration_voice_lines_by_narration:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=self.name,
                        message=(
                            f"Narration '{narration_id}' is composed "
                            "by a BookPage but has no narration "
                            "VoiceLine (no read-along audio "
                            "requirement) at all."
                        ),
                    )
                )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))


class BookReferenceIntegrityValidator(CanonValidator):
    """Enforces the central rule: a BookPage references Canon
    entities, it never embeds their content. Rejects any of
    `FORBIDDEN_BOOKPAGE_FIELDS` appearing on a BookPage record."""

    @property
    def name(self) -> str:
        return "canon.book-reference-integrity.embedded-content"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        for page in canon.by_type("BookPage"):
            present = [f for f in FORBIDDEN_BOOKPAGE_FIELDS if f in page.data]
            if present:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=self.name,
                        message=(
                            f"BookPage '{page.id}' embeds forbidden "
                            f"field(s) {present} -- a page must "
                            "reference Canon entities (scene/layout/"
                            "narration), never copy their content."
                        ),
                        location=page.source_path,
                    )
                )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
