from pathlib import Path

import pytest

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
