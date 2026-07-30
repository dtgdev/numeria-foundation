"""Backend for the Universe Dashboard's "Universe Health" section
(v1.10.0 -- "Universe Dashboard Experience Redesign").

The old dashboard (`engine/NumeriaEngine.ts`'s client-side
`directorService.validateUniverse()`) computed a crude, ad-hoc score
from two hand-picked field checks and "does this entity have graph
neighbors" -- completely disconnected from the real 22-validator
registry `forge validate`/`ValidateCanonStage` actually run. This
module replaces that with a live, read-only sweep of the *same*,
unchanged validator registry `canon_validation.py`'s `validate_draft()`
already uses for creator-flow drafts -- run here against the whole
current Canon rather than one phantom draft entity, so the dashboard
reflects live state without requiring a manual compile first (unlike
`GET /api/.../diagnostics`, which only reflects the last compile).

Per the spec's Backward Compatibility section: no validator behavior
changes here. Every diagnostic below is exactly what
`create_default_canon_validators()` already produces -- this module
only aggregates: by owning entity type (for "Character Appearance --
10 issues" style group cards) and by a coarse six-dimension label
(for the score breakdown), both derived from which validator module
produced the diagnostic and which entity's file the diagnostic points
at -- never from re-interpreting the diagnostic's own meaning.
"""

from __future__ import annotations

from pathlib import Path

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.domain.canon.validation import ValidationContext, create_default_canon_validators
from numeria_forge.infrastructure.foundation_loader import FoundationLoader

from app.core import repository_root
from app.models.dashboard import (
    DashboardDiagnostic,
    DashboardDimensionScore,
    DashboardFindingGroup,
    DashboardHealthResponse,
)

# v1.10.1 -- "Dashboard Accuracy and Visual Polish". The original
# v1.10.0 formula (`max(0, 100 - (critical*8 + warning*3 + info*1))`)
# mirrored the legacy client-side scorer's *per-finding* weights, but
# never capped their *total* contribution -- so a Canon with zero
# critical findings and 80 real (but non-blocking) warnings collapsed
# straight to a 0/100 score, which the dashboard's own health-count
# row (still correctly reading "0 Critical") then visibly
# contradicted. A single finding-heavy validator (e.g. `Concept`
# naming warnings) could zero out the score for a universe that has
# no actual blocking problems.
#
# The fix: cap how much each *severity band* can deduct in total,
# independent of how many findings land in it. Critical findings are
# still the most damaging (a single one matters), but warnings and
# suggestions now have diminishing headroom -- more of them signals
# "needs attention", never "critical", and never zeroes the score on
# their own. Critical still weighs 8/finding (unchanged) since a
# handful of real errors should visibly hurt; its cap (60) still
# leaves room for warnings/suggestions to matter independently rather
# than being swallowed once critical findings exist.
_CRITICAL_WEIGHT = 8
_WARNING_WEIGHT = 0.35
_INFO_WEIGHT = 0.2

_CRITICAL_DEDUCTION_CAP = 60
_WARNING_DEDUCTION_CAP = 30
_INFO_DEDUCTION_CAP = 10

# Which dimension (spec section 4's "Breakdown") each validator module
# belongs to. Purely a presentation grouping -- the validators
# themselves are untouched and know nothing about this mapping.
_MODULE_DIMENSIONS: dict[str, str] = {
    "canon_rules": "Canon",
    "canon_law": "Canon",
    "duplicate_id": "Canon",
    "duplicate_slug": "Canon",
    "naming": "Canon",
    "load_integrity": "Canon",
    "knowledge_integrity": "Canon",
    "slug": "Canon",
    "entity_schema": "Canon",
    "identity": "Canon",
    "id_only_reference": "Canon",
    "permissions": "Canon",
    "project_reference": "Canon",
    "relationships": "Relationships",
    "cross_reference_integrity": "Relationships",
    "cross_book_consistency": "Relationships",
    "semantic": "Educational Integrity",
    "duplicate_concept": "Educational Integrity",
    "production_planning": "Production Readiness",
    "production_assets": "Production Readiness",
    "scene_plan": "Production Readiness",
    "book_composition": "Production Readiness",
    "character_lifecycle": "Production Readiness",
    "story_character_participation": "Coverage",
    "illustration": "Coverage",
    "artwork": "Generation Readiness",
    "artwork_generation": "Generation Readiness",
    "artwork_quality_profile": "Generation Readiness",
    "voice": "Generation Readiness",
    "voice_generation": "Generation Readiness",
    "style_bible": "Generation Readiness",
    "composition_bible": "Generation Readiness",
    "character_appearance": "Generation Readiness",
    "character_reference_set": "Generation Readiness",
    "character_identity_lock": "Generation Readiness",
    # semantics/ package validators (dependency graph, orphan
    # detection, story/learning-path quality) predate the Canon
    # Validator Framework but are still wired into
    # `create_default_canon_validators()` -- same classification
    # reasoning, by what the validator actually checks.
    "validator": "Canon",
    "orphan_validator": "Canon",
    "story_validator": "Educational Integrity",
    "learning_path_validator": "Educational Integrity",
}
_DIMENSION_ORDER = [
    "Canon",
    "Relationships",
    "Educational Integrity",
    "Production Readiness",
    "Coverage",
    "Generation Readiness",
]

# Human-readable group labels for entity types (spec section 5's
# "Character Appearance -- 10 Issues", "Concepts -- 58 Issues", etc).
_ENTITY_TYPE_LABELS: dict[str, str] = {
    "CharacterAppearance": "Character Appearance",
    "Concept": "Concepts",
    "StyleBible": "Style Guides",
    "CompositionBible": "Composition Bibles",
    "ArtworkQualityProfile": "Quality Profiles",
    "CharacterReferenceSet": "Reference Sets",
    "ScenePlan": "Scene Plans",
    "Production": "Productions",
    "ProductionAsset": "Production Assets",
    "SceneArtwork": "Scene Artwork",
    "ArtworkTake": "Artwork Takes",
    "VoiceTake": "Voice Takes",
    "Book": "Books",
    "BookPage": "Book Pages",
    "Story": "Stories",
    "Scene": "Scenes",
    "Character": "Characters",
    "Relationship": "Relationships",
    "AnimationDirection": "Animation Directions",
}


def _humanize(type_name: str) -> str:
    return _ENTITY_TYPE_LABELS.get(type_name) or "".join(
        f" {c}" if c.isupper() and i else c for i, c in enumerate(type_name)
    ).strip() or type_name


def get_universe_health() -> DashboardHealthResponse:
    """Run the real, unchanged default validator registry against the
    live current Canon and aggregate the results for the dashboard.
    Read-only -- generates nothing, writes nothing, changes no
    validator's behavior."""

    root = repository_root()
    manifest = FoundationLoader().load(root)
    canon = CanonLoader().load(manifest.knowledge_root)
    context = ValidationContext(canon=canon)

    path_to_entity = {
        entity.source_path: entity for entity in canon.entities.values() if entity.source_path is not None
    }

    collected: list[tuple[Diagnostic, str]] = []
    for validator in create_default_canon_validators():
        module_name = type(validator).__module__.rsplit(".", 1)[-1]
        dimension = _MODULE_DIMENSIONS.get(module_name, "Canon")
        for diagnostic in validator.validate(context).diagnostics:
            collected.append((diagnostic, dimension))

    dimension_counts: dict[str, dict[str, int]] = {
        name: {"critical": 0, "warning": 0, "info": 0} for name in _DIMENSION_ORDER
    }
    groups: dict[str, dict] = {}
    diagnostics_out: list[DashboardDiagnostic] = []

    critical_count = warning_count = info_count = 0

    for diagnostic, dimension in collected:
        severity_key = {
            Severity.ERROR: "critical",
            Severity.WARNING: "warning",
            Severity.INFO: "info",
        }[diagnostic.severity]

        dimension_counts.setdefault(dimension, {"critical": 0, "warning": 0, "info": 0})
        dimension_counts[dimension][severity_key] += 1

        if severity_key == "critical":
            critical_count += 1
        elif severity_key == "warning":
            warning_count += 1
        else:
            info_count += 1

        owning_entity = path_to_entity.get(diagnostic.location) if diagnostic.location else None
        entity_type = owning_entity.type if owning_entity else None
        group_key = entity_type or f"__dimension__:{dimension}"
        group_label = _humanize(entity_type) if entity_type else dimension

        group = groups.setdefault(
            group_key,
            {
                "label": group_label,
                "entity_type": entity_type,
                "critical": 0,
                "warning": 0,
                "info": 0,
                "messages": [],
            },
        )
        group[severity_key] += 1
        if len(group["messages"]) < 3:
            group["messages"].append(diagnostic.message)

        location_str: str | None = None
        if diagnostic.location is not None:
            location_str = (
                str(diagnostic.location.relative_to(root))
                if diagnostic.location.is_relative_to(root)
                else str(diagnostic.location)
            )

        diagnostics_out.append(
            DashboardDiagnostic(
                severity=diagnostic.severity.value,
                code=diagnostic.code,
                message=diagnostic.message,
                location=location_str,
                entity_type=entity_type,
                entity_id=owning_entity.id if owning_entity else None,
            )
        )

    critical_deduction = min(_CRITICAL_DEDUCTION_CAP, critical_count * _CRITICAL_WEIGHT)
    warning_deduction = min(_WARNING_DEDUCTION_CAP, warning_count * _WARNING_WEIGHT)
    info_deduction = min(_INFO_DEDUCTION_CAP, info_count * _INFO_WEIGHT)
    score = max(0, round(100 - critical_deduction - warning_deduction - info_deduction))

    dimension_scores = [
        DashboardDimensionScore(
            dimension=name,
            critical_count=counts["critical"],
            warning_count=counts["warning"],
            info_count=counts["info"],
        )
        for name, counts in dimension_counts.items()
        if name in _DIMENSION_ORDER
    ]
    dimension_scores.sort(key=lambda d: _DIMENSION_ORDER.index(d.dimension))

    group_list = [
        DashboardFindingGroup(
            label=g["label"],
            entity_type=g["entity_type"],
            count=g["critical"] + g["warning"] + g["info"],
            critical_count=g["critical"],
            warning_count=g["warning"],
            info_count=g["info"],
            sample_messages=g["messages"],
        )
        for g in groups.values()
    ]
    group_list.sort(key=lambda g: g.count, reverse=True)

    return DashboardHealthResponse(
        score=score,
        critical_count=critical_count,
        warning_count=warning_count,
        suggestion_count=info_count,
        dimensions=dimension_scores,
        groups=group_list,
        diagnostics=diagnostics_out,
    )
