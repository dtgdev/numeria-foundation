from pathlib import Path

import pytest
import yaml

from numeria_forge.compiler import CompilerContext
from numeria_forge.compiler.stages import (
    BuildKnowledgeModelStage,
    DependencyGraphStage,
    GenerateMissingAssetsStage,
    LoadCanonStage,
)

TEMPLATE_ROOT = Path(__file__).resolve().parents[2] / "templates"


def write_entity(path: Path, **fields) -> None:
    path.mkdir(parents=True, exist_ok=True)
    lines = [f"{key}: {value}" for key, value in fields.items()]
    (path / "entity.yaml").write_text("\n".join(lines), encoding="utf-8")


def test_requires_loaded_canon(tmp_path: Path) -> None:
    context = CompilerContext(project_root=tmp_path)

    with pytest.raises(RuntimeError):
        GenerateMissingAssetsStage(TEMPLATE_ROOT).execute(context)


def test_requires_knowledge_model(tmp_path: Path) -> None:
    # v0.25.0: LoadCanonStage alone is no longer enough --
    # BuildKnowledgeModelStage must also have run.
    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)

    with pytest.raises(RuntimeError):
        GenerateMissingAssetsStage(TEMPLATE_ROOT).execute(context)


def test_renders_readme_for_a_generic_entity(tmp_path: Path) -> None:
    write_entity(
        tmp_path / "concepts" / "NUM-CON-000001-derivative",
        id="NUM-CON-000001",
        type="Concept",
        status="CANON",
        version="1.0.0",
        name="Derivative",
        slug="derivative",
    )

    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    GenerateMissingAssetsStage(TEMPLATE_ROOT).execute(context)

    assert len(context.generated_assets) == 1
    artifact = context.generated_assets[0]
    assert artifact.destination == Path(
        "canon/concept/NUM-CON-000001-derivative/README.md"
    )
    assert "Derivative" in artifact.content
    assert "NUM-CON-000001" in artifact.content


def test_characters_also_get_a_character_card(tmp_path: Path) -> None:
    write_entity(
        tmp_path / "characters" / "NUM-CHR-000001-derivative",
        id="NUM-CHR-000001",
        type="Character",
        status="CANON",
        version="1.0.0",
        name="Derivative",
        slug="derivative",
    )

    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    GenerateMissingAssetsStage(TEMPLATE_ROOT).execute(context)

    destinations = {a.destination.name for a in context.generated_assets}
    assert destinations == {"README.md", "CHARACTER_CARD.md"}


def test_lesson_and_assessment_route_to_dedicated_buckets(tmp_path: Path) -> None:
    write_entity(
        tmp_path / "lessons" / "NUM-LESSON-000001",
        id="NUM-LESSON-000001",
        type="Lesson",
        status="CANON",
        version="1.0.0",
        name="Intro to Derivatives",
    )
    write_entity(
        tmp_path / "assessments" / "NUM-ASMT-000001",
        id="NUM-ASMT-000001",
        type="Assessment",
        status="CANON",
        version="1.0.0",
        name="Derivative Quiz",
    )

    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    GenerateMissingAssetsStage(TEMPLATE_ROOT).execute(context)

    top_level_dirs = {a.destination.parts[0] for a in context.generated_assets}
    assert top_level_dirs == {"lessons", "assessments"}


def test_missing_title_and_slug_fall_back_gracefully(tmp_path: Path) -> None:
    # No `name`, `title`, or `slug` field at all -- must not raise
    # (StrictUndefined would otherwise reject the template render).
    write_entity(
        tmp_path / "concepts" / "NUM-CON-000001",
        id="NUM-CON-000001",
        type="Concept",
        status="CANON",
        version="1.0.0",
    )

    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    GenerateMissingAssetsStage(TEMPLATE_ROOT).execute(context)

    assert len(context.generated_assets) == 1
    assert "NUM-CON-000001" in context.generated_assets[0].content


def test_relationship_entities_are_not_rendered(tmp_path: Path) -> None:
    write_entity(
        tmp_path / "concepts" / "NUM-CON-000001",
        id="NUM-CON-000001",
        type="Concept",
        status="CANON",
        version="1.0.0",
        name="Derivative",
    )
    write_entity(
        tmp_path / "concepts" / "NUM-CON-000002",
        id="NUM-CON-000002",
        type="Concept",
        status="CANON",
        version="1.0.0",
        name="Limit",
    )
    write_entity(
        tmp_path / "relationships" / "NUM-REL-000001",
        id="NUM-REL-000001",
        type="REQUIRES",
        status="CANON",
        version="1.0.0",
    )

    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    GenerateMissingAssetsStage(TEMPLATE_ROOT).execute(context)

    # 2 concepts * 1 readme each == 2, not 3.
    assert len(context.generated_assets) == 2


# v0.42.0 -- "Stage Metrics".


def test_reports_considered_and_rendered_counts(tmp_path: Path) -> None:
    write_entity(
        tmp_path / "concepts" / "NUM-CON-000001-derivative",
        id="NUM-CON-000001", type="Concept", status="CANON",
        version="1.0.0", name="Derivative", slug="derivative",
    )
    write_entity(
        tmp_path / "concepts" / "NUM-CON-000002-limit",
        id="NUM-CON-000002", type="Concept", status="CANON",
        version="1.0.0", name="Limit", slug="limit",
    )

    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    GenerateMissingAssetsStage(TEMPLATE_ROOT).execute(context)

    metrics = context.last_stage_metrics
    assert metrics["entities_considered"] == 2
    assert metrics["entities_rendered"] == 2
    assert metrics["entities_reused"] == 0
    assert metrics["bytes_written"] > 0


def test_reports_reused_count_when_incremental_filtering_skips_an_entity(
    tmp_path: Path,
) -> None:
    write_entity(
        tmp_path / "concepts" / "NUM-CON-000001-derivative",
        id="NUM-CON-000001", type="Concept", status="CANON",
        version="1.0.0", name="Derivative", slug="derivative",
    )
    write_entity(
        tmp_path / "concepts" / "NUM-CON-000002-limit",
        id="NUM-CON-000002", type="Concept", status="CANON",
        version="1.0.0", name="Limit", slug="limit",
    )

    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    context.incremental_affected_entity_ids = frozenset({"NUM-CON-000001"})
    GenerateMissingAssetsStage(TEMPLATE_ROOT).execute(context)

    metrics = context.last_stage_metrics
    assert metrics["entities_considered"] == 2
    assert metrics["entities_rendered"] == 1
    assert metrics["entities_reused"] == 1


# v0.44.0 -- "Animation Canon".


def _write_character_with_animation_fields(root: Path) -> None:
    char_dir = root / "characters" / "NUM-CHR-000001-derivative"
    char_dir.mkdir(parents=True, exist_ok=True)
    (char_dir / "entity.yaml").write_text(
        """
id: NUM-CHR-000001
type: Character
status: CANON
version: "1.0.0"
name: Derivative
slug: derivative
role: Detective
summary: Detects change.
personality:
  curious: true
symbol: A magnifying glass.
signature_abilities:
  - Zooming in on a curve.
catchphrases:
  - Case closed.
walk_cycle: Quick, purposeful bursts of movement.
expressions:
  - A satisfied smirk.
gestures:
  - Raising his magnifying glass.
voice_timing: Clipped and quick.
signature_entrance: Strides in mid-sentence.
transformation: A curve straightens into a slope line.
visual_effects:
  - A soft blue glow.
""".strip(),
        encoding="utf-8",
    )


def test_character_card_renders_animation_canon_fields_when_present(
    tmp_path: Path,
) -> None:
    _write_character_with_animation_fields(tmp_path)

    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    GenerateMissingAssetsStage(TEMPLATE_ROOT).execute(context)

    card = next(
        a
        for a in context.generated_assets
        if a.destination.name == "CHARACTER_CARD.md"
    )
    assert "Animation Canon" in card.content
    assert "Quick, purposeful bursts of movement." in card.content
    assert "A satisfied smirk." in card.content
    assert "Raising his magnifying glass." in card.content
    assert "Clipped and quick." in card.content
    assert "Strides in mid-sentence." in card.content
    assert "A curve straightens into a slope line." in card.content
    assert "A soft blue glow." in card.content
    assert "Case closed." in card.content
    assert "Zooming in on a curve." in card.content


def test_character_card_falls_back_gracefully_without_animation_fields(
    tmp_path: Path,
) -> None:
    # No animation-canon fields, no personality/symbol/abilities/
    # catchphrases either -- must not raise (StrictUndefined would
    # otherwise reject accessing .keys() on an empty dict, or
    # iterating an empty list is fine, but the whole "Animation
    # Canon" section must simply not appear).
    write_entity(
        tmp_path / "characters" / "NUM-CHR-000099",
        id="NUM-CHR-000099", type="Character", status="CANON",
        version="1.0.0", name="Bare Character",
    )

    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    GenerateMissingAssetsStage(TEMPLATE_ROOT).execute(context)

    card = next(
        a
        for a in context.generated_assets
        if a.destination.name == "CHARACTER_CARD.md"
    )
    assert "Animation Canon" not in card.content
    assert "Not yet authored in the Canon." in card.content


def test_readme_is_unaffected_by_character_view_enrichment(tmp_path: Path) -> None:
    """The richer Character view (v0.44.0) is merged into the same
    `view` dict used for every artifact name -- confirm `readme`
    (which only reads the four base keys) still renders cleanly and
    doesn't leak Animation Canon content into a document that never
    asked for it."""

    _write_character_with_animation_fields(tmp_path)

    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    GenerateMissingAssetsStage(TEMPLATE_ROOT).execute(context)

    readme = next(
        a for a in context.generated_assets if a.destination.name == "README.md"
    )
    assert "Derivative" in readme.content
    assert "Animation Canon" not in readme.content
    assert "Quick, purposeful bursts" not in readme.content


# v0.46.0 -- "Story Experience Expansion".


def _write_relationship(
    directory: Path,
    *,
    rel_id: str,
    rel_type: str,
    source_id: str,
    source_type: str,
    target_id: str,
    target_type: str,
) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "entity.yaml").write_text(
        yaml.safe_dump(
            {
                "id": rel_id,
                "type": rel_type,
                "status": "CANON",
                "version": "1.0.0",
                "source": {"id": source_id, "type": source_type},
                "target": {"id": target_id, "type": target_type},
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )


def _write_scene_production_fixture(root: Path) -> None:
    """A Scene with two Characters, a Concept, a Location, and a Lesson
    that USES_SCENE it -- one of every relationship
    `scene_production_card` resolves, plus the Scene's own
    hand-authored production fields."""

    write_entity(
        root / "characters" / "NUM-CHR-000001-derivative",
        id="NUM-CHR-000001", type="Character", status="CANON",
        version="1.0.0", name="Derivative",
    )
    write_entity(
        root / "characters" / "NUM-CHR-000002-delta",
        id="NUM-CHR-000002", type="Character", status="CANON",
        version="1.0.0", name="Delta",
    )
    write_entity(
        root / "concepts" / "NUM-CON-000002-change",
        id="NUM-CON-000002", type="Concept", status="CANON",
        version="1.0.0", name="Change",
    )
    write_entity(
        root / "locations" / "NUM-LOC-000001-observatory",
        id="NUM-LOC-000001", type="Location", status="CANON",
        version="1.0.0", name="Observatory of Change",
    )
    write_entity(
        root / "lessons" / "NUM-LESSON-000001",
        id="NUM-LESSON-000001", type="Lesson", status="CANON",
        version="1.0.0", name="Noticing Change",
    )

    scene_dir = root / "scenes" / "NUM-SCN-000001-derivative-meets-delta"
    scene_dir.mkdir(parents=True, exist_ok=True)
    (scene_dir / "entity.yaml").write_text(
        """
id: NUM-SCN-000001
type: Scene
status: CANON
version: "1.0.0"
name: Derivative Meets Delta
slug: derivative-meets-delta
summary: Derivative first encounters Delta.
emotional_beat: Curiosity meeting invitation.
dialogue_objective: Delta must earn Derivative's trust.
visual_action: Derivative scans the garden as Delta steps forward.
animation_cues:
  - Slow push-in on Derivative's eyes.
misconception_addressed: Noticing is not the same as seeing.
transition_to_lesson: Hooks Lesson 1's worksheet.
video_adaptation: 0:00-0:55 cold open at the Observatory.
""".strip(),
        encoding="utf-8",
    )

    _write_relationship(
        root / "relationships" / "REL-001",
        rel_id="REL-001", rel_type="FEATURES_CHARACTER",
        source_id="NUM-SCN-000001", source_type="Scene",
        target_id="NUM-CHR-000001", target_type="Character",
    )
    _write_relationship(
        root / "relationships" / "REL-002",
        rel_id="REL-002", rel_type="FEATURES_CHARACTER",
        source_id="NUM-SCN-000001", source_type="Scene",
        target_id="NUM-CHR-000002", target_type="Character",
    )
    _write_relationship(
        root / "relationships" / "REL-003",
        rel_id="REL-003", rel_type="INTRODUCES_CONCEPT",
        source_id="NUM-SCN-000001", source_type="Scene",
        target_id="NUM-CON-000002", target_type="Concept",
    )
    _write_relationship(
        root / "relationships" / "REL-004",
        rel_id="REL-004", rel_type="OCCURS_AT",
        source_id="NUM-SCN-000001", source_type="Scene",
        target_id="NUM-LOC-000001", target_type="Location",
    )
    _write_relationship(
        root / "relationships" / "REL-005",
        rel_id="REL-005", rel_type="USES_SCENE",
        source_id="NUM-LESSON-000001", source_type="Lesson",
        target_id="NUM-SCN-000001", target_type="Scene",
    )


def test_scenes_also_get_a_scene_production_card(tmp_path: Path) -> None:
    write_entity(
        tmp_path / "scenes" / "NUM-SCN-000099",
        id="NUM-SCN-000099", type="Scene", status="CANON",
        version="1.0.0", name="A Bare Scene",
    )

    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    GenerateMissingAssetsStage(TEMPLATE_ROOT).execute(context)

    destinations = {a.destination.name for a in context.generated_assets}
    assert destinations == {"README.md", "SCENE_PRODUCTION_CARD.md"}


def test_scene_production_card_resolves_graph_and_hand_authored_fields(
    tmp_path: Path,
) -> None:
    _write_scene_production_fixture(tmp_path)

    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    GenerateMissingAssetsStage(TEMPLATE_ROOT).execute(context)

    card = next(
        a
        for a in context.generated_assets
        if a.destination.name == "SCENE_PRODUCTION_CARD.md"
    )

    # Graph-resolved fields (characters, concepts, setting, lesson).
    assert "Derivative" in card.content
    assert "Delta" in card.content
    assert "Change" in card.content
    assert "Observatory of Change" in card.content
    assert "Noticing Change" in card.content
    assert "NUM-LESSON-000001" in card.content

    # Hand-authored production fields.
    assert "Curiosity meeting invitation." in card.content
    assert "Delta must earn Derivative's trust." in card.content
    assert "Slow push-in on Derivative's eyes." in card.content
    assert "Noticing is not the same as seeing." in card.content
    assert "Hooks Lesson 1's worksheet." in card.content
    assert "cold open at the Observatory." in card.content


def test_scene_production_card_falls_back_gracefully_when_bare(
    tmp_path: Path,
) -> None:
    # No relationships, no hand-authored fields -- must not raise, and
    # must show the "not yet resolved" fallbacks rather than empty
    # sections claiming data that doesn't exist.
    write_entity(
        tmp_path / "scenes" / "NUM-SCN-000099",
        id="NUM-SCN-000099", type="Scene", status="CANON",
        version="1.0.0", name="A Bare Scene",
    )

    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    GenerateMissingAssetsStage(TEMPLATE_ROOT).execute(context)

    card = next(
        a
        for a in context.generated_assets
        if a.destination.name == "SCENE_PRODUCTION_CARD.md"
    )
    assert card.content.count("_Not yet resolved in the Canon graph._") == 3
    assert "Emotional Beat" not in card.content
    assert "Animation Cues" not in card.content
    assert "Transition to Lesson" not in card.content


def test_readme_is_unaffected_by_scene_view_enrichment(tmp_path: Path) -> None:
    _write_scene_production_fixture(tmp_path)

    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    GenerateMissingAssetsStage(TEMPLATE_ROOT).execute(context)

    readme = next(
        a
        for a in context.generated_assets
        if a.destination.name == "README.md" and "scene" in a.destination.parts
    )
    assert "Derivative Meets Delta" in readme.content
    assert "Emotional Beat" not in readme.content
    assert "Curiosity meeting invitation" not in readme.content


def _write_production_planning_fixture(root: Path) -> None:
    """A Scene with a Shot (HAS_SHOT, FOCUSES_ON, USES_ASSET, and
    PART_OF_SEQUENCE all resolved), a Page (HAS_PAGE), a Sequence
    (HAS_SEQUENCE, grouping the one Shot), and an Asset the Shot uses
    -- one of every relationship v0.48.0's `production_element` view
    resolves."""

    write_entity(
        root / "scenes" / "NUM-SCN-000001",
        id="NUM-SCN-000001", type="Scene", status="CANON",
        version="1.0.0", name="Derivative Meets Delta",
    )
    write_entity(
        root / "characters" / "NUM-CHR-000001",
        id="NUM-CHR-000001", type="Character", status="CANON",
        version="1.0.0", name="Detective Derivative",
    )
    write_entity(
        root / "assets" / "NUM-ASSET-000001",
        id="NUM-ASSET-000001", type="Asset", status="CANON",
        version="1.0.0", name="Observatory Garden Backdrop",
        slug="observatory-garden-backdrop", asset_type="background",
    )
    write_entity(
        root / "sequences" / "NUM-SEQ-000001",
        id="NUM-SEQ-000001", type="Sequence", status="CANON",
        version="1.0.0", name="Opening Approach Sequence",
        slug="opening-approach-sequence",
    )
    write_entity(
        root / "shots" / "NUM-SHOT-000001",
        id="NUM-SHOT-000001", type="Shot", status="CANON",
        version="1.0.0", name="Observatory Establishing Shot",
        slug="observatory-establishing-shot", shot_number=1,
        camera_framing="Wide establishing shot",
    )
    write_entity(
        root / "pages" / "NUM-PAGE-000001",
        id="NUM-PAGE-000001", type="Page", status="CANON",
        version="1.0.0", name="The Observatory Garden",
        slug="the-observatory-garden", page_number=1,
        layout="Full-page splash",
    )

    _write_relationship(
        root / "relationships" / "REL-101",
        rel_id="REL-101", rel_type="HAS_SHOT",
        source_id="NUM-SCN-000001", source_type="Scene",
        target_id="NUM-SHOT-000001", target_type="Shot",
    )
    _write_relationship(
        root / "relationships" / "REL-102",
        rel_id="REL-102", rel_type="HAS_PAGE",
        source_id="NUM-SCN-000001", source_type="Scene",
        target_id="NUM-PAGE-000001", target_type="Page",
    )
    _write_relationship(
        root / "relationships" / "REL-103",
        rel_id="REL-103", rel_type="HAS_SEQUENCE",
        source_id="NUM-SCN-000001", source_type="Scene",
        target_id="NUM-SEQ-000001", target_type="Sequence",
    )
    _write_relationship(
        root / "relationships" / "REL-104",
        rel_id="REL-104", rel_type="PART_OF_SEQUENCE",
        source_id="NUM-SHOT-000001", source_type="Shot",
        target_id="NUM-SEQ-000001", target_type="Sequence",
    )
    _write_relationship(
        root / "relationships" / "REL-105",
        rel_id="REL-105", rel_type="FOCUSES_ON",
        source_id="NUM-SHOT-000001", source_type="Shot",
        target_id="NUM-CHR-000001", target_type="Character",
    )
    _write_relationship(
        root / "relationships" / "REL-106",
        rel_id="REL-106", rel_type="USES_ASSET",
        source_id="NUM-SHOT-000001", source_type="Shot",
        target_id="NUM-ASSET-000001", target_type="Asset",
    )


def test_shot_page_asset_sequence_route_to_the_production_bucket(
    tmp_path: Path,
) -> None:
    _write_production_planning_fixture(tmp_path)

    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    GenerateMissingAssetsStage(TEMPLATE_ROOT).execute(context)

    destinations = {str(a.destination) for a in context.generated_assets}
    assert (
        "production/shot/NUM-SHOT-000001-observatory-establishing-shot/"
        "PRODUCTION_ELEMENT.md" in destinations
    )
    assert (
        "production/page/NUM-PAGE-000001-the-observatory-garden/"
        "PRODUCTION_ELEMENT.md" in destinations
    )
    assert (
        "production/asset/NUM-ASSET-000001-observatory-garden-backdrop/"
        "PRODUCTION_ELEMENT.md" in destinations
    )
    assert (
        "production/sequence/NUM-SEQ-000001-opening-approach-sequence/"
        "PRODUCTION_ELEMENT.md" in destinations
    )


def test_shot_production_element_resolves_scene_focus_character_sequence_and_asset(
    tmp_path: Path,
) -> None:
    _write_production_planning_fixture(tmp_path)

    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    GenerateMissingAssetsStage(TEMPLATE_ROOT).execute(context)

    shot_card = next(
        a
        for a in context.generated_assets
        if a.destination.name == "PRODUCTION_ELEMENT.md"
        and "shot" in a.destination.parts
    )
    assert "Derivative Meets Delta" in shot_card.content
    assert "Detective Derivative" in shot_card.content
    assert "Opening Approach Sequence" in shot_card.content
    assert "Wide establishing shot" in shot_card.content


def test_asset_production_element_resolves_used_by(tmp_path: Path) -> None:
    _write_production_planning_fixture(tmp_path)

    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    GenerateMissingAssetsStage(TEMPLATE_ROOT).execute(context)

    asset_card = next(
        a
        for a in context.generated_assets
        if a.destination.name == "PRODUCTION_ELEMENT.md"
        and "asset" in a.destination.parts
    )
    assert "Observatory Establishing Shot" in asset_card.content


def test_sequence_production_element_resolves_its_shots(tmp_path: Path) -> None:
    _write_production_planning_fixture(tmp_path)

    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    GenerateMissingAssetsStage(TEMPLATE_ROOT).execute(context)

    sequence_card = next(
        a
        for a in context.generated_assets
        if a.destination.name == "PRODUCTION_ELEMENT.md"
        and "sequence" in a.destination.parts
    )
    assert "Observatory Establishing Shot" in sequence_card.content
