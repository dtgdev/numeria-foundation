"""A CanonValidator for the Numeria Production Pipeline (v5.0.0).

Checks the *integrity* of the Scene-native production graph
`numeria_forge.production.scene_pipeline`/`release` read from, plus
drift in a Production's own `release`/`release_history` fields --
mirrors `ProductionAssetValidator`'s own shape (checks a pipeline's
written-record state, not authoring completeness) one layer up, at
the pipeline-integrity level the PRD's own "Production Validator"
section (#22) asks for: missing required assets, invalid dependency
ordering, unpublished dependencies, broken production chains,
duplicate production assets. This release's scope is the checks that
are genuinely deterministic and cheap to compute directly off `Canon`
(this validator, like every other in this module, only ever sees
`context.canon` -- never a full `KnowledgeQuery`/resolver -- so its
"is this Scene written" check below is deliberately a shallow,
self-contained re-derivation of `scene_pipeline.resolve_scene_
production()`'s own Story signal, not a call into that resolver).

1. `canon.production-pipeline.orphaned-scene-artwork` -- a
   `SceneArtwork.scene.id` that doesn't resolve to a real `Scene`.
2. `canon.production-pipeline.orphaned-narration` -- a
   `Narration.scene.id` that doesn't resolve to a real `Scene`.
3. `canon.production-pipeline.duplicate-scene-artwork` -- more than
   one `SceneArtwork` record for the same `(scene, category)` pair --
   ambiguous which one is "the" illustration for that Scene in that
   category, the same "at most one current record" reasoning
   `ProductionAssetValidator` already applies to `ProductionAsset`.
4. `canon.production-pipeline.duplicate-release-version` -- a
   Production's own `release_history` contains the same `version`
   twice -- `release.release_book()` itself refuses this at write
   time, so a duplicate here can only mean a hand-edited record.
5. `canon.production-pipeline.release-broken-chain` -- a Production
   has a `release` recorded, but at least one Scene belonging to its
   Book has neither `draft` text nor any Narration text -- i.e. the
   Book was released, then a Scene's story content was subsequently
   cleared (or the release was recorded against an incomplete Book by
   a hand-edit that bypassed `release_book()`'s own gate).

All WARNING, not ERROR, opt-in (`default_enabled=False`) -- the same
reasoning every other brand-new-pipeline validator in this module
follows: `record_asset()`/`release_book()`'s own hard gates already
prevent most of these states through normal use, so nothing here
should be build-blocking yet.
"""

from __future__ import annotations

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

ORPHANED_SCENE_ARTWORK_CODE = "canon.production-pipeline.orphaned-scene-artwork"
ORPHANED_NARRATION_CODE = "canon.production-pipeline.orphaned-narration"
DUPLICATE_SCENE_ARTWORK_CODE = "canon.production-pipeline.duplicate-scene-artwork"
DUPLICATE_RELEASE_VERSION_CODE = "canon.production-pipeline.duplicate-release-version"
RELEASE_BROKEN_CHAIN_CODE = "canon.production-pipeline.release-broken-chain"


def _pointer_id(value: object) -> str | None:
    if isinstance(value, dict):
        pointer_id = value.get("id")
        return str(pointer_id) if pointer_id else None
    return None


class ProductionPipelineValidator(CanonValidator):
    """Flag inconsistent Scene-native production state: orphaned
    SceneArtwork/Narration scene pointers, ambiguous duplicate
    SceneArtwork per (scene, category), a Production's own
    release_history repeating a version, and a Production released
    against a Book that has since lost written content on a Scene."""

    @property
    def name(self) -> str:
        return "canon.production-pipeline"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        scene_ids = {entity.id for entity in canon.by_type("Scene")}

        for scene_artwork in canon.by_type("SceneArtwork"):
            scene_id = _pointer_id(scene_artwork.get("scene"))
            if scene_id and scene_id not in scene_ids:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=ORPHANED_SCENE_ARTWORK_CODE,
                        message=(
                            f"SceneArtwork '{scene_artwork.id}' points at scene "
                            f"'{scene_id}', which does not resolve to any Canon "
                            "Scene."
                        ),
                        location=scene_artwork.source_path,
                    )
                )

        for narration in canon.by_type("Narration"):
            scene_id = _pointer_id(narration.get("scene"))
            if scene_id and scene_id not in scene_ids:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=ORPHANED_NARRATION_CODE,
                        message=(
                            f"Narration '{narration.id}' points at scene "
                            f"'{scene_id}', which does not resolve to any Canon "
                            "Scene."
                        ),
                        location=narration.source_path,
                    )
                )

        by_scene_category: dict[tuple[str, str], list[str]] = {}
        for scene_artwork in canon.by_type("SceneArtwork"):
            scene_id = _pointer_id(scene_artwork.get("scene"))
            category = str(scene_artwork.get("category") or "")
            if not scene_id:
                continue
            by_scene_category.setdefault((scene_id, category), []).append(
                scene_artwork.id
            )
        for (scene_id, category), artwork_ids in sorted(by_scene_category.items()):
            if len(artwork_ids) > 1:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=DUPLICATE_SCENE_ARTWORK_CODE,
                        message=(
                            f"Scene '{scene_id}' has {len(artwork_ids)} "
                            f"SceneArtwork records in category '{category}' "
                            f"({', '.join(sorted(artwork_ids))}) -- ambiguous "
                            "which is authoritative."
                        ),
                    )
                )

        scenes_by_id = {entity.id: entity for entity in canon.by_type("Scene")}
        narrations_by_scene: dict[str, list[str]] = {}
        for narration in canon.by_type("Narration"):
            scene_id = _pointer_id(narration.get("scene"))
            if scene_id:
                narrations_by_scene.setdefault(scene_id, []).append(
                    str(narration.get("text") or "")
                )

        for production in canon.by_type("Production"):
            release = production.get("release")
            history = production.get("release_history") or []

            versions_seen: dict[str, int] = {}
            for entry in history:
                version = str((entry or {}).get("version") or "")
                if not version:
                    continue
                versions_seen[version] = versions_seen.get(version, 0) + 1
            for version, count in sorted(versions_seen.items()):
                if count > 1:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=DUPLICATE_RELEASE_VERSION_CODE,
                            message=(
                                f"Production '{production.id}' has version "
                                f"'{version}' recorded {count} times in its own "
                                "release_history -- release_book() itself "
                                "refuses this, so this can only be a hand-edit."
                            ),
                            location=production.source_path,
                        )
                    )

            if not release:
                continue

            book_id = _pointer_id(production.get("book"))
            if not book_id:
                continue

            unwritten: list[str] = []
            for scene in sorted(
                (s for s in scenes_by_id.values() if _pointer_id(s.get("book")) == book_id),
                key=lambda s: s.id,
            ):
                draft = str(scene.get("draft") or "").strip()
                narration_text = "".join(narrations_by_scene.get(scene.id, [])).strip()
                if not draft and not narration_text:
                    unwritten.append(scene.id)

            if unwritten:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=RELEASE_BROKEN_CHAIN_CODE,
                        message=(
                            f"Production '{production.id}' has a release "
                            f"recorded (version {release.get('version')!r}) but "
                            f"{len(unwritten)} Scene(s) belonging to its Book "
                            f"have no story content: {', '.join(unwritten)}."
                        ),
                        location=production.source_path,
                    )
                )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
