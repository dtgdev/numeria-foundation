from .definition import ArtifactDefinition
from .registry import ArtifactRegistry


def create_builtin_registry() -> ArtifactRegistry:
    """Create the standard registry shipped with Numeria Forge."""

    registry = ArtifactRegistry()

    registry.register(
        ArtifactDefinition(
            name="readme",
            template="concept/README.md.j2",
            media_type="text/markdown",
            default_destination="README.md",
        )
    )

    registry.register(
        ArtifactDefinition(
            name="character_card",
            template="concept/CHARACTER_CARD.md.j2",
            media_type="text/markdown",
            default_destination="CHARACTER_CARD.md",
        )
    )

    # v0.46.0 -- Story Experience Expansion.
    registry.register(
        ArtifactDefinition(
            name="scene_production_card",
            template="concept/SCENE_PRODUCTION_CARD.md.j2",
            media_type="text/markdown",
            default_destination="SCENE_PRODUCTION_CARD.md",
        )
    )

    # v0.48.0 -- Production Planning Canon. One shared template for
    # all four new types (Shot/Page/Asset/Sequence), each rendering
    # its own section based on entity.type -- see
    # docs/architecture/PRODUCTION_PLANNING_CANON.md.
    registry.register(
        ArtifactDefinition(
            name="production_element",
            template="concept/PRODUCTION_ELEMENT.md.j2",
            media_type="text/markdown",
            default_destination="PRODUCTION_ELEMENT.md",
        )
    )

    # v0.52.0 -- Artwork Pipeline Foundation. One record per piece of
    # character art (turnaround/expression/pose/palette/costume/prop),
    # approved vs. draft, with source prompt/generation metadata and
    # version/provenance -- see docs/architecture/ARTWORK_PIPELINE.md.
    registry.register(
        ArtifactDefinition(
            name="artwork_record",
            template="concept/ARTWORK_RECORD.md.j2",
            media_type="text/markdown",
            default_destination="ARTWORK_RECORD.md",
        )
    )

    # v0.61.0 -- Character Voice Canon. One record per spoken audio
    # line for a character (prerecorded or generated), the audio-asset
    # counterpart to Artwork above -- approved vs. draft, with script/
    # provenance and version/supersedes -- see
    # docs/architecture/VOICE_CANON.md.
    registry.register(
        ArtifactDefinition(
            name="voice_line_record",
            template="concept/VOICE_LINE_RECORD.md.j2",
            media_type="text/markdown",
            default_destination="VOICE_LINE_RECORD.md",
        )
    )

    # v0.64.0 -- Voice Generation Pipeline. One record per generation
    # attempt (a "take") for a VoiceLine's audio -- provider/generation
    # metadata, the actual produced file's format/duration, validation
    # result, and approval/publish state -- see
    # docs/architecture/VOICE_GENERATION_PIPELINE.md.
    registry.register(
        ArtifactDefinition(
            name="voice_take_record",
            template="concept/VOICE_TAKE_RECORD.md.j2",
            media_type="text/markdown",
            default_destination="VOICE_TAKE_RECORD.md",
        )
    )

    # v0.67.0 -- Artwork Generation Pipeline. One record per generation
    # attempt (a "take") for an Artwork slot's image -- provider/prompt
    # metadata, the actual produced file's format/dimensions,
    # validation result, and approval/publish state -- see
    # docs/architecture/ARTWORK_GENERATION_PIPELINE.md.
    registry.register(
        ArtifactDefinition(
            name="artwork_take_record",
            template="concept/ARTWORK_TAKE_RECORD.md.j2",
            media_type="text/markdown",
            default_destination="ARTWORK_TAKE_RECORD.md",
        )
    )

    # v0.70.0 -- Book Composition Pipeline. One shared template for
    # all four new types (BookPage/SceneArtwork/Narration/PageLayout),
    # each rendering its own section based on entity.type -- same
    # convention PRODUCTION_ELEMENT.md.j2 established for
    # Shot/Page/Asset/Sequence -- see
    # docs/architecture/BOOK_COMPOSITION_PIPELINE.md.
    registry.register(
        ArtifactDefinition(
            name="book_composition_element",
            template="concept/BOOK_COMPOSITION_ELEMENT.md.j2",
            media_type="text/markdown",
            default_destination="BOOK_COMPOSITION_ELEMENT.md",
        )
    )

    # v0.20.0 -- Lesson Compiler.
    registry.register(
        ArtifactDefinition(
            name="lesson_body",
            template="lesson/LESSON.md.j2",
            media_type="text/markdown",
            default_destination="lesson.md",
        )
    )

    registry.register(
        ArtifactDefinition(
            name="teacher_guide",
            template="lesson/TEACHER_GUIDE.md.j2",
            media_type="text/markdown",
            default_destination="teacher-guide.md",
        )
    )

    # v0.43.0 -- Lesson Content Generation. Hand-authored content
    # (CompiledLesson.worksheet_items/practice_questions/
    # challenge_problems/discussion_prompts), templated the same way
    # as every other lesson artifact above.
    registry.register(
        ArtifactDefinition(
            name="worksheet",
            template="lesson/WORKSHEET.md.j2",
            media_type="text/markdown",
            default_destination="worksheet.md",
        )
    )

    registry.register(
        ArtifactDefinition(
            name="practice_questions",
            template="lesson/PRACTICE_QUESTIONS.md.j2",
            media_type="text/markdown",
            default_destination="practice-questions.md",
        )
    )

    registry.register(
        ArtifactDefinition(
            name="challenge_problems",
            template="lesson/CHALLENGE_PROBLEMS.md.j2",
            media_type="text/markdown",
            default_destination="challenge-problems.md",
        )
    )

    registry.register(
        ArtifactDefinition(
            name="discussion_prompts",
            template="lesson/DISCUSSION_PROMPTS.md.j2",
            media_type="text/markdown",
            default_destination="discussion-prompts.md",
        )
    )

    return registry