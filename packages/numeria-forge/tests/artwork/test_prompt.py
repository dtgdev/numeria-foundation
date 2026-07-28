from __future__ import annotations

from pathlib import Path

from numeria_forge.appearance import ResolvedAppearance
from numeria_forge.artwork.prompt import (
    PROMPT_BUILDER_VERSION,
    PROMPT_BUILDER_VERSION_WITH_APPEARANCE,
    PROMPT_BUILDER_VERSION_WITH_COMPOSITION,
    PROMPT_BUILDER_VERSION_WITH_STYLE,
    build_portrait_prompt,
    build_scene_prompt,
)
from numeria_forge.composition import ResolvedCompositionBible
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.style import ResolvedStyle


def _character(**overrides) -> CanonEntity:
    data = {
        "name": "Detective Derivative",
        "status": "CANON",
        "artwork_prompt": "A confident detective in a graph-paper coat.",
    }
    data.update(overrides)
    return CanonEntity(
        id="NUM-CHR-000001",
        type="Character",
        source_path=Path("knowledge/characters/NUM-CHR-000001/entity.yaml"),
        data=data,
    )


def _artwork(**overrides) -> CanonEntity:
    data = {"category": "turnaround", "character": {"id": "NUM-CHR-000001"}}
    data.update(overrides)
    return CanonEntity(
        id="NUM-ARTWORK-000001",
        type="Artwork",
        source_path=Path("knowledge/artwork/NUM-ARTWORK-000001/entity.yaml"),
        data=data,
    )


def _scene(**overrides) -> CanonEntity:
    data = {
        "name": "The Sliding Clue",
        "status": "CANON",
        "summary": "A chalk curve slides across the pavement.",
        "visual_action": "Derivative kneels beside the glowing line.",
    }
    data.update(overrides)
    return CanonEntity(
        id="NUM-SCN-000001",
        type="Scene",
        source_path=Path("knowledge/scenes/NUM-SCN-000001/entity.yaml"),
        data=data,
    )


def _scene_artwork(**overrides) -> CanonEntity:
    data = {"category": "illustration", "scene": {"id": "NUM-SCN-000001"}}
    data.update(overrides)
    return CanonEntity(
        id="NUM-SCNART-000001",
        type="SceneArtwork",
        source_path=Path("knowledge/scene-artwork/NUM-SCNART-000001/entity.yaml"),
        data=data,
    )


def _style() -> ResolvedStyle:
    return ResolvedStyle(
        style_bible_id="NUM-STYLE-000001",
        name="Numeria Illustration Style",
        style_family="Storybook Illustration",
        color_palette_primary=("#4F7DFF", "#FFD84D", "#41C784"),
        line_style="medium",
        lighting="bright",
        rendering="painterly",
        camera="cinematic",
        humor="expressive",
        target_age_min=6,
        target_age_max=10,
    )


def _appearance() -> ResolvedAppearance:
    return ResolvedAppearance(
        appearance_id="NUM-APPEAR-000001",
        character_id="NUM-CHR-000001",
        name="Detective Derivative -- Appearance Bible",
        hair="Dark Brown",
        eyes="Emerald Green",
        face_shape="Round",
        build="Slim",
        height="child",
        skin_tone="Medium",
        smile="Confident",
        expression_range=("Curious", "Determined", "Joyful"),
        accessories=("Silver Delta Necklace", "Detective Hat", "Detective Coat"),
        forbidden=("No Beard", "No Glasses", "No Mustache"),
    )


def _composition() -> ResolvedCompositionBible:
    return ResolvedCompositionBible(
        composition_bible_id="NUM-COMP-000001",
        name="Numeria Storybook Composition",
        camera_distance="medium",
        camera_angle="eye_level",
        subject_placement="rule_of_thirds_left",
        reading_direction="left_to_right",
        focus_strategy="single_primary_subject",
        background_complexity="moderate",
        foreground_density="light",
        negative_space="balanced",
        visual_emphasis="character_action",
        page_orientation="landscape",
        text_safe_area="upper_right",
        horizon_position="middle",
        depth_layers=("foreground", "subject", "background"),
        target_use=("portrait", "scene_illustration"),
    )


def test_portrait_prompt_style_none_is_byte_identical_to_v1_0() -> None:
    """The v1.1.0 regression contract: every existing call site (every
    call before this release, and every call after it that doesn't
    pass `style=`) gets exactly the v1.0 prompt text and version."""

    character = _character()
    artwork = _artwork()

    prompt = build_portrait_prompt(character=character, artwork=artwork)

    assert prompt.version == PROMPT_BUILDER_VERSION
    assert prompt.style_bible_id is None
    assert prompt.style_version is None
    assert "Rendered in the" not in prompt.text


def test_portrait_prompt_with_style_folds_in_governed_fields() -> None:
    character = _character()
    artwork = _artwork()
    style = _style()

    prompt = build_portrait_prompt(character=character, artwork=artwork, style=style)

    assert prompt.version == PROMPT_BUILDER_VERSION_WITH_STYLE
    assert prompt.style_bible_id == "NUM-STYLE-000001"
    assert prompt.style_version == style.version
    assert "Storybook Illustration" in prompt.text
    assert "painterly rendering" in prompt.text
    assert "bright lighting" in prompt.text
    assert "medium line weight" in prompt.text
    assert "cinematic camera framing" in prompt.text
    assert "#4F7DFF" in prompt.text


def test_scene_prompt_style_none_is_byte_identical_to_v1_0() -> None:
    scene = _scene()
    scene_artwork = _scene_artwork()

    prompt = build_scene_prompt(scene=scene, scene_artwork=scene_artwork)

    assert prompt.version == PROMPT_BUILDER_VERSION
    assert prompt.style_bible_id is None
    assert "Rendered in the" not in prompt.text


def test_scene_prompt_with_style_folds_in_governed_fields() -> None:
    scene = _scene()
    scene_artwork = _scene_artwork()
    style = _style()

    prompt = build_scene_prompt(scene=scene, scene_artwork=scene_artwork, style=style)

    assert prompt.version == PROMPT_BUILDER_VERSION_WITH_STYLE
    assert prompt.style_bible_id == "NUM-STYLE-000001"
    assert "Storybook Illustration" in prompt.text


def test_style_clause_is_deterministic() -> None:
    """Same character/artwork/style in -> byte-identical text out,
    across repeated calls -- prompt construction stays deterministic
    with style folded in, same as without it."""

    character = _character()
    artwork = _artwork()
    style = _style()

    first = build_portrait_prompt(character=character, artwork=artwork, style=style)
    second = build_portrait_prompt(character=character, artwork=artwork, style=style)

    assert first.text == second.text
    assert first.version == second.version


def test_portrait_prompt_appearance_none_is_byte_identical_to_style_only() -> None:
    """The v1.2.0 regression contract: every existing call site (every
    call before this release, and every call after it that doesn't
    pass `appearance=`) gets exactly the same text/version style alone
    would have produced."""

    character = _character()
    artwork = _artwork()
    style = _style()

    without_appearance = build_portrait_prompt(character=character, artwork=artwork, style=style)
    with_appearance_none = build_portrait_prompt(
        character=character, artwork=artwork, style=style, appearance=None
    )

    assert without_appearance.text == with_appearance_none.text
    assert without_appearance.version == with_appearance_none.version == PROMPT_BUILDER_VERSION_WITH_STYLE
    assert with_appearance_none.appearance_id is None
    assert with_appearance_none.appearance_version is None
    assert "Character appearance:" not in with_appearance_none.text


def test_portrait_prompt_with_appearance_folds_in_governed_fields() -> None:
    character = _character()
    artwork = _artwork()
    style = _style()
    appearance = _appearance()

    prompt = build_portrait_prompt(
        character=character, artwork=artwork, style=style, appearance=appearance
    )

    assert prompt.version == PROMPT_BUILDER_VERSION_WITH_APPEARANCE
    assert prompt.appearance_id == "NUM-APPEAR-000001"
    assert prompt.appearance_version == appearance.version
    assert "Character appearance:" in prompt.text
    assert "Dark Brown hair" in prompt.text
    assert "Emerald Green eyes" in prompt.text
    assert "Curious, Determined, Joyful" in prompt.text
    assert "Silver Delta Necklace" in prompt.text
    assert "No Beard" in prompt.text
    # Style clause still present alongside appearance -- the two are
    # additive, never mutually exclusive.
    assert "Storybook Illustration" in prompt.text


def test_portrait_prompt_appearance_without_style_still_versions_1_2() -> None:
    """`appearance` alone (no `style`) still bumps the version to 1.2
    -- appearance is the higher-priority ingredient in the version
    ladder, per this module's own PROMPT_BUILDER_VERSION_WITH_APPEARANCE
    docstring."""

    character = _character()
    artwork = _artwork()
    appearance = _appearance()

    prompt = build_portrait_prompt(character=character, artwork=artwork, appearance=appearance)

    assert prompt.version == PROMPT_BUILDER_VERSION_WITH_APPEARANCE
    assert prompt.style_bible_id is None
    assert prompt.appearance_id == "NUM-APPEAR-000001"


def test_appearance_clause_is_deterministic() -> None:
    """Same character/artwork/style/appearance in -> byte-identical
    text out, across repeated calls."""

    character = _character()
    artwork = _artwork()
    style = _style()
    appearance = _appearance()

    first = build_portrait_prompt(
        character=character, artwork=artwork, style=style, appearance=appearance
    )
    second = build_portrait_prompt(
        character=character, artwork=artwork, style=style, appearance=appearance
    )

    assert first.text == second.text
    assert first.version == second.version


def test_portrait_prompt_composition_none_is_byte_identical_to_appearance_only() -> None:
    """The v1.3.0 regression contract: every existing call site (every
    call before this release, and every call after it that doesn't
    pass `composition=`) gets exactly the same text/version
    style+appearance alone would have produced."""

    character = _character()
    artwork = _artwork()
    style = _style()
    appearance = _appearance()

    without_composition = build_portrait_prompt(
        character=character, artwork=artwork, style=style, appearance=appearance
    )
    with_composition_none = build_portrait_prompt(
        character=character,
        artwork=artwork,
        style=style,
        appearance=appearance,
        composition=None,
    )

    assert without_composition.text == with_composition_none.text
    assert (
        without_composition.version
        == with_composition_none.version
        == PROMPT_BUILDER_VERSION_WITH_APPEARANCE
    )
    assert with_composition_none.composition_bible_id is None
    assert with_composition_none.composition_version is None
    assert "Composition direction:" not in with_composition_none.text


def test_portrait_prompt_with_composition_folds_in_governed_fields() -> None:
    character = _character()
    artwork = _artwork()
    style = _style()
    appearance = _appearance()
    composition = _composition()

    prompt = build_portrait_prompt(
        character=character,
        artwork=artwork,
        style=style,
        appearance=appearance,
        composition=composition,
    )

    assert prompt.version == PROMPT_BUILDER_VERSION_WITH_COMPOSITION
    assert prompt.composition_bible_id == "NUM-COMP-000001"
    assert prompt.composition_version == composition.version
    assert "Composition direction:" in prompt.text
    assert "medium shot" in prompt.text
    assert "eye level" in prompt.text
    assert "rule of thirds left" in prompt.text
    assert "upper right" in prompt.text
    # Style and appearance clauses still present alongside composition
    # -- all three are additive, never mutually exclusive.
    assert "Storybook Illustration" in prompt.text
    assert "Character appearance:" in prompt.text


def test_portrait_prompt_composition_without_style_or_appearance_still_versions_1_3() -> None:
    """`composition` alone (no `style`/`appearance`) still bumps the
    version to 1.3 -- composition is the highest-priority ingredient
    in the version ladder, per this module's own
    PROMPT_BUILDER_VERSION_WITH_COMPOSITION docstring."""

    character = _character()
    artwork = _artwork()
    composition = _composition()

    prompt = build_portrait_prompt(character=character, artwork=artwork, composition=composition)

    assert prompt.version == PROMPT_BUILDER_VERSION_WITH_COMPOSITION
    assert prompt.style_bible_id is None
    assert prompt.appearance_id is None
    assert prompt.composition_bible_id == "NUM-COMP-000001"


def test_scene_prompt_composition_none_is_byte_identical_to_style_only() -> None:
    scene = _scene()
    scene_artwork = _scene_artwork()
    style = _style()

    without_composition = build_scene_prompt(scene=scene, scene_artwork=scene_artwork, style=style)
    with_composition_none = build_scene_prompt(
        scene=scene, scene_artwork=scene_artwork, style=style, composition=None
    )

    assert without_composition.text == with_composition_none.text
    assert (
        without_composition.version
        == with_composition_none.version
        == PROMPT_BUILDER_VERSION_WITH_STYLE
    )


def test_scene_prompt_with_composition_folds_in_governed_fields() -> None:
    scene = _scene()
    scene_artwork = _scene_artwork()
    style = _style()
    composition = _composition()

    prompt = build_scene_prompt(
        scene=scene, scene_artwork=scene_artwork, style=style, composition=composition
    )

    assert prompt.version == PROMPT_BUILDER_VERSION_WITH_COMPOSITION
    assert prompt.composition_bible_id == "NUM-COMP-000001"
    assert "Composition direction:" in prompt.text
    assert "Storybook Illustration" in prompt.text


def test_composition_clause_is_deterministic() -> None:
    """Same character/artwork/style/appearance/composition in ->
    byte-identical text out, across repeated calls."""

    character = _character()
    artwork = _artwork()
    style = _style()
    appearance = _appearance()
    composition = _composition()

    first = build_portrait_prompt(
        character=character,
        artwork=artwork,
        style=style,
        appearance=appearance,
        composition=composition,
    )
    second = build_portrait_prompt(
        character=character,
        artwork=artwork,
        style=style,
        appearance=appearance,
        composition=composition,
    )

    assert first.text == second.text
    assert first.version == second.version
