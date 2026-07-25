"""Compiler stage: generate default output for every Canon entity.

Closes the gap `FORGE_COMPILER.md` has documented since v0.14.0:
package generation (`LoadManifestStage` / `RenderTemplatesStage`) only
ever produces output for hand-authored `packages/*/manifest.yaml`
files, which use a completely different identity scheme
(`numeria:type:slug`) than the real Canon's `NUM-XXX-000001` entities
under `knowledge/`. This stage renders a default artifact set --
`readme`, plus `character_card` for Characters -- directly from each
Canon entity's own data, so the real Canon produces build output
without requiring every entity to also have a hand-authored manifest.

Deliberately simple: only the two builtin artifact templates that
already exist (`domain.artifacts.create_builtin_registry`) are
rendered; there is no Story/Lesson/Assessment-specific template today.
Entities missing `title`/`slug` (most of the real Canon predates
Canon Law #1's slug requirement) fall back to `name`/`id` so rendering
never fails on `StrictUndefined` -- see `_entity_view` below.

v0.25.0 -- "Graph-Driven Compilation": iterates
`context.knowledge_model.query.non_relationships()` rather than
`context.loaded_canon.non_relationships()` directly -- the same
change `PublishPackagesStage`/`PackageSelector` get in the same
release, so every stage that needs "every canonical entity" goes
through `KnowledgeQuery`, the one stable query surface, instead of
some stages holding a `Canon` reference and others not. `Knowledge
Query.non_relationships()` is a thin passthrough to the same
`Canon.non_relationships()` this stage always called -- nothing about
*which* entities get rendered changes. Requires
`context.knowledge_model` in addition to `context.loaded_canon`, the
same contract `CompileLessonsStage` already follows. See
`docs/architecture/ROADMAP_GAP_ANALYSIS.md`.

v0.27.0 -- "Incremental Compilation": when
`context.incremental_affected_entity_ids` is not None, an entity whose
id isn't in that set is skipped entirely -- no render, nothing queued
into `context.generated_assets`, so `PublishGeneratedAssetsStage`
never rewrites its already-current `build/` output. This stage has no
diagnostic logic of its own, so skipping unaffected entities loses
nothing -- see `numeria_forge.compiler.incremental`.

v0.34.0: every entity actually rendered also has its destinations
recorded into `context.entity_destinations`, regardless of whether
this compile is incremental -- see that field's docstring on
`CompilerContext`.
"""

from __future__ import annotations

from pathlib import Path

from numeria_forge.compiler.context import CompilerContext
from numeria_forge.compiler.stage import CompilerStage
from numeria_forge.domain.artifacts import Artifact, create_builtin_registry
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.rendering import TemplateEnvironment, TemplateRenderer

#: Where each entity type's generated output lands under `build/`.
#: Numeria's Canon has no literal "Story" entity type -- Scene and Book
#: are the closest narrative-adjacent types, so they're routed to
#: `stories/` to match the target `build/` layout. Every other type
#: falls back to `canon/`.
TYPE_DIRECTORY_BY_ENTITY_TYPE: dict[str, str] = {
    "Lesson": "lessons",
    "Assessment": "assessments",
    "Scene": "stories",
    "Book": "stories",
}
DEFAULT_TYPE_DIRECTORY = "canon"

#: Artifact names (from create_builtin_registry()) rendered for every
#: entity, plus extra artifacts rendered only for specific types.
BASE_ARTIFACT_NAMES: tuple[str, ...] = ("readme",)
EXTRA_ARTIFACT_NAMES_BY_TYPE: dict[str, tuple[str, ...]] = {
    "Character": ("character_card",)
}


def _bucket_for(entity_type: str) -> str:
    return TYPE_DIRECTORY_BY_ENTITY_TYPE.get(entity_type, DEFAULT_TYPE_DIRECTORY)


def _entity_view(entity: CanonEntity) -> dict:
    """A template-friendly dict for `entity` -- Jinja2's dot syntax
    (`entity.title`) works against dict keys just as well as
    attributes, so no dedicated adapter class is needed. Falls back
    `title` -> name -> id and `slug` -> id so rendering never raises
    on `StrictUndefined` for the ~90 real entities that predate Canon
    Law #1's slug requirement.

    v0.44.0 -- "Animation Canon": for Character entities, merges in
    the full Character Canon field set (personality, symbol,
    visual_design, signature_abilities, weaknesses, catchphrases,
    teaching_objectives, artwork_prompt, voice_and_dialogue_style, and
    the seven animation dimensions -- walk_cycle, expressions,
    gestures, voice_timing, signature_entrance, transformation,
    visual_effects) so `character_card` can render real Canon data
    instead of the static placeholder prose it shipped with at
    v0.15.0. `readme` still only reads the four base keys above, so
    this is additive and harmless for it -- Jinja templates only read
    the keys they reference. Every merged-in field defaults to an
    empty string/list/dict rather than being omitted, so rendering
    never raises on `StrictUndefined` for a Character that predates
    this version's fields (see WORKSHEET.md.j2's same "not yet
    authored" convention for the equivalent Lesson-side gap).
    """

    view = {
        "id": entity.id,
        "type": entity.type,
        "title": entity.get("title") or entity.get("name") or entity.id,
        "slug": entity.get("slug") or entity.id,
    }

    if entity.type == "Character":
        view.update(
            {
                "role": entity.get("role") or "",
                "summary": (entity.get("summary") or "").strip(),
                "mathematical_domain": entity.get("mathematical_domain") or [],
                "personality": entity.get("personality") or {},
                "symbol": entity.get("symbol") or "",
                "visual_design": (entity.get("visual_design") or "").strip(),
                "signature_abilities": entity.get("signature_abilities") or [],
                "weaknesses": entity.get("weaknesses") or [],
                "catchphrases": entity.get("catchphrases") or [],
                "teaching_objectives": entity.get("teaching_objectives") or [],
                "artwork_prompt": (entity.get("artwork_prompt") or "").strip(),
                "voice_and_dialogue_style": (
                    entity.get("voice_and_dialogue_style") or ""
                ).strip(),
                # v0.44.0 -- "Animation Canon" dimensions.
                "walk_cycle": (entity.get("walk_cycle") or "").strip(),
                "expressions": entity.get("expressions") or [],
                "gestures": entity.get("gestures") or [],
                "voice_timing": (entity.get("voice_timing") or "").strip(),
                "signature_entrance": (
                    entity.get("signature_entrance") or ""
                ).strip(),
                "transformation": (entity.get("transformation") or "").strip(),
                "visual_effects": entity.get("visual_effects") or [],
            }
        )

    return view


def _folder_name(entity: CanonEntity) -> str:
    slug = entity.get("slug")
    return f"{entity.id}-{slug}" if slug else entity.id


class GenerateMissingAssetsStage(CompilerStage):
    """Render default artifacts for every Canon entity into
    `context.generated_assets`."""

    def __init__(self, template_root: Path) -> None:
        self._renderer = TemplateRenderer(TemplateEnvironment(template_root))
        self._registry = create_builtin_registry()

    @property
    def name(self) -> str:
        return "generate-missing-assets"

    def execute(self, context: CompilerContext) -> CompilerContext:
        if context.loaded_canon is None:
            raise RuntimeError(
                "GenerateMissingAssetsStage requires LoadCanonStage to run first."
            )

        if context.knowledge_model is None:
            raise RuntimeError(
                "GenerateMissingAssetsStage requires BuildKnowledgeModelStage "
                "to run first."
            )

        affected_ids = context.incremental_affected_entity_ids

        # v0.42.0 -- "Stage Metrics".
        entities_considered = 0
        entities_rendered = 0
        entities_reused = 0
        bytes_written = 0

        for entity in context.knowledge_model.query.non_relationships():
            entities_considered += 1

            if affected_ids is not None and entity.id not in affected_ids:
                entities_reused += 1
                continue

            entities_rendered += 1

            artifact_names = BASE_ARTIFACT_NAMES + EXTRA_ARTIFACT_NAMES_BY_TYPE.get(
                entity.type, ()
            )
            bucket = _bucket_for(entity.type)
            folder_name = _folder_name(entity)
            view = _entity_view(entity)

            for artifact_name in artifact_names:
                definition = self._registry.lookup(artifact_name)

                content = self._renderer.render(
                    definition.template, {"entity": view}
                )
                bytes_written += len(content.encode("utf-8"))

                destination = (
                    Path(bucket)
                    / entity.type.lower()
                    / folder_name
                    / definition.default_destination
                )

                context.generated_assets.append(
                    Artifact(destination=destination, content=content)
                )

                # v0.34.0 -- "Incremental Compilation Completion":
                # record this entity's own destinations so a future
                # compile can find and delete them if this entity is
                # later removed. See
                # `numeria_forge.compiler.incremental.finalize_incremental_state`.
                context.entity_destinations.setdefault(entity.id, []).append(
                    str(destination)
                )

        context.last_stage_metrics.update(
            {
                "entities_considered": entities_considered,
                "entities_rendered": entities_rendered,
                # v0.27.0's incremental filtering: an entity "reused"
                # here means its prior build/ output is left exactly
                # as-is (unaffected, so never rendered this run) --
                # not that anything was literally copied.
                "entities_reused": entities_reused,
                "bytes_written": bytes_written,
            }
        )

        return context
