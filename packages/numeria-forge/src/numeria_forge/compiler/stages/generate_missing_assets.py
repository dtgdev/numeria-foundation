"""Compiler stage: generate default output for every Canon entity.

Closes the gap `FORGE_COMPILER.md` has documented since v0.14.0:
package generation (`LoadManifestStage` / `RenderTemplatesStage`) only
ever produces output for hand-authored `packages/*/manifest.yaml`
files, which use a completely different identity scheme
(`numeria:type:slug`) than the real Canon's `NUM-XXX-000001` entities
under `knowledge/`. This stage renders a default artifact set --
`readme`, plus `character_card` for Characters,
`scene_production_card` for Scenes, and `production_element` for
Shot/Page/Asset/Sequence (v0.48.0 -- "Production Planning Canon") --
directly from each Canon entity's own data, so the real Canon produces
build output without requiring every entity to also have a
hand-authored manifest.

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
from numeria_forge.knowledge.query import KnowledgeQuery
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
    # v0.48.0 -- "Production Planning Canon": Shot/Page/Asset/Sequence
    # are the medium-specific production plan below Scene, routed to
    # their own bucket rather than "stories" so `build/production/`
    # reads as a distinct, downstream stage of the pipeline (Scene
    # -> production plan), matching how "lessons"/"assessments" are
    # already split out from "stories" rather than folded into
    # "canon".
    "Shot": "production",
    "Page": "production",
    "Asset": "production",
    "Sequence": "production",
    # v0.70.0 -- "Book Composition Pipeline": the compiled-book-facing
    # types route to their own bucket, matching "lessons"/
    # "assessments"/"production" already being split out from the
    # generic "canon" fallback.
    "BookPage": "publishing",
    "SceneArtwork": "publishing",
    "Narration": "publishing",
    "PageLayout": "publishing",
}
DEFAULT_TYPE_DIRECTORY = "canon"

#: Artifact names (from create_builtin_registry()) rendered for every
#: entity, plus extra artifacts rendered only for specific types.
BASE_ARTIFACT_NAMES: tuple[str, ...] = ("readme",)
EXTRA_ARTIFACT_NAMES_BY_TYPE: dict[str, tuple[str, ...]] = {
    "Character": ("character_card",),
    # v0.46.0 -- "Story Experience Expansion".
    "Scene": ("scene_production_card",),
    # v0.48.0 -- "Production Planning Canon".
    "Shot": ("production_element",),
    "Page": ("production_element",),
    "Asset": ("production_element",),
    "Sequence": ("production_element",),
    # v0.52.0 -- "Artwork Pipeline Foundation".
    "Artwork": ("artwork_record",),
    # v0.61.0 -- "Character Voice Canon".
    "VoiceLine": ("voice_line_record",),
    # v0.64.0 -- "Voice Generation Pipeline".
    "VoiceTake": ("voice_take_record",),
    # v0.67.0 -- "Artwork Generation Pipeline".
    "ArtworkTake": ("artwork_take_record",),
    # v0.70.0 -- "Book Composition Pipeline".
    "BookPage": ("book_composition_element",),
    "SceneArtwork": ("book_composition_element",),
    "Narration": ("book_composition_element",),
    "PageLayout": ("book_composition_element",),
}


def _bucket_for(entity_type: str) -> str:
    return TYPE_DIRECTORY_BY_ENTITY_TYPE.get(entity_type, DEFAULT_TYPE_DIRECTORY)


def _entity_view(entity: CanonEntity, query: KnowledgeQuery | None = None) -> dict:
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

    v0.46.0 -- "Story Experience Expansion": for Scene entities, merges
    in the seven hand-authored production fields (emotional_beat,
    dialogue_objective, visual_action, animation_cues,
    misconception_addressed, transition_to_lesson, video_adaptation)
    plus three graph-resolved fields -- characters_present,
    concepts_taught, and setting -- read via `query.related()` off the
    same FEATURES_CHARACTER/INTRODUCES_CONCEPT/OCCURS_AT relationships
    `KnowledgeQuery` already exposes for every other consumer (see
    `lessons/resolver.py`'s identical reasoning: reuse the existing
    graph query surface rather than re-walk `participants`/`concepts`/
    `location` id lists by hand). Also resolves the Lesson that uses
    this Scene (`USES_SCENE`, incoming direction) as `lesson`, for the
    "transition to lesson" section to point at a real entity as well
    as its own hand-authored prose. `query` is optional (defaults to
    `None`) only so this function stays easy to call from a test or
    script without a full `KnowledgeQuery` in hand; the real compiler
    stage always passes one -- see `execute()` below. When `query` is
    `None` for a Scene, the three resolved fields come back empty
    rather than raising.
    """

    view = {
        "id": entity.id,
        "type": entity.type,
        "title": entity.get("title") or entity.get("name") or entity.id,
        "slug": entity.get("slug") or entity.id,
    }

    if entity.type == "Character":
        artworks: tuple = ()
        voice_lines: tuple = ()

        if query is not None:
            artworks = tuple(
                sorted(
                    (
                        {
                            "id": artwork.id,
                            "name": artwork.get("name") or artwork.id,
                            "category": artwork.get("category") or "",
                            "approval_status": artwork.get("approval_status") or "",
                            "portrait_slot": bool(artwork.get("portrait_slot")),
                        }
                        for artwork in query.related(entity.id, "HAS_ARTWORK")
                    ),
                    key=lambda a: a["id"],
                )
            )
            # v0.61.0 -- "Character Voice Canon": this character's
            # voice-line gallery, resolved via HAS_VOICE_LINE the same
            # way `artworks` resolves via HAS_ARTWORK just above --
            # same 1-hop, same sort-by-id determinism (Compiler Law
            # #1).
            voice_lines = tuple(
                sorted(
                    (
                        {
                            "id": voice_line.id,
                            "name": voice_line.get("name") or voice_line.id,
                            "approval_status": voice_line.get("approval_status")
                            or "",
                            "line_slot": bool(voice_line.get("line_slot")),
                        }
                        for voice_line in query.related(
                            entity.id, "HAS_VOICE_LINE"
                        )
                    ),
                    key=lambda v: v["id"],
                )
            )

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
                # v0.52.0 -- "Artwork Pipeline Foundation": this
                # character's Artwork gallery, resolved via HAS_ARTWORK
                # (outgoing, Character -> Artwork) -- sorted by id for
                # deterministic rendering (Compiler Law #1), the same
                # convention Sequence's `shots` resolution already
                # follows for its own graph-resolved list.
                "artworks": artworks,
                # v0.61.0 -- "Character Voice Canon": the structured
                # `voice:` identity block (archetype/age_impression/
                # energy/pace/warmth/signature_line/
                # pronunciation_notes/sample_script), same
                # merge-in-as-is convention `personality` already
                # follows -- an empty dict for the 18 characters that
                # don't have one yet, never omitted, so template
                # rendering never raises on `StrictUndefined`.
                "voice": entity.get("voice") or {},
                "voice_lines": voice_lines,
            }
        )

    if entity.type == "Scene":
        characters_present: tuple = ()
        concepts_taught: tuple = ()
        setting = None
        lesson = None

        # v0.63.0 -- "Story Cinematics": narrative_beat/atmosphere are
        # plain optional fields on the Scene entity itself (no graph
        # traversal needed, same as emotional_beat/visual_action
        # below) -- normalized into a fixed-shape dict so the record
        # template can address entity.atmosphere.time_of_day etc.
        # without raising on StrictUndefined even when a scene hasn't
        # authored one yet.
        raw_atmosphere = entity.get("atmosphere") or {}
        atmosphere = {
            "time_of_day": raw_atmosphere.get("time_of_day") or "",
            "weather": raw_atmosphere.get("weather") or "",
            "mood": raw_atmosphere.get("mood") or [],
        }

        if query is not None:
            characters_present = tuple(
                {
                    "id": character.id,
                    "name": character.get("name") or character.id,
                }
                for character in query.related(entity.id, "FEATURES_CHARACTER")
            )
            concepts_taught = tuple(
                {
                    "id": concept.id,
                    "name": concept.get("title")
                    or concept.get("name")
                    or concept.id,
                }
                for concept in query.related(entity.id, "INTRODUCES_CONCEPT")
            )
            locations = query.related(entity.id, "OCCURS_AT")
            if locations:
                setting = {
                    "id": locations[0].id,
                    "name": locations[0].get("name") or locations[0].id,
                }
            lessons_using_scene = query.related(
                entity.id, "USES_SCENE", direction="incoming"
            )
            if lessons_using_scene:
                found_lesson = lessons_using_scene[0]
                lesson = {
                    "id": found_lesson.id,
                    "name": found_lesson.get("name") or found_lesson.id,
                }

        view.update(
            {
                "summary": (entity.get("summary") or "").strip(),
                "characters_present": characters_present,
                "concepts_taught": concepts_taught,
                "setting": setting,
                "lesson": lesson,
                "emotional_beat": (entity.get("emotional_beat") or "").strip(),
                "dialogue_objective": (entity.get("dialogue_objective") or "").strip(),
                "visual_action": (entity.get("visual_action") or "").strip(),
                "animation_cues": entity.get("animation_cues") or [],
                "misconception_addressed": (
                    entity.get("misconception_addressed") or ""
                ).strip(),
                "transition_to_lesson": (
                    entity.get("transition_to_lesson") or ""
                ).strip(),
                "video_adaptation": (entity.get("video_adaptation") or "").strip(),
                # v0.63.0 -- "Story Cinematics": one of the 8 Pixar-
                # style dramatic beats (origin/call/first_failure/
                # mentor/discovery/victory/lesson/next_adventure), or
                # "" for a scene that hasn't been placed on the Story
                # Timeline yet -- an honest gap, not every scene in a
                # 4-6 scene book maps to all 8 beats.
                "narrative_beat": (entity.get("narrative_beat") or "").strip(),
                "atmosphere": atmosphere,
            }
        )

    if entity.type == "Shot":
        scene_ref = None
        focus_character = None
        sequence_ref = None

        if query is not None:
            scenes = query.related(entity.id, "HAS_SHOT", direction="incoming")
            if scenes:
                scene_ref = {"id": scenes[0].id, "name": scenes[0].get("name") or scenes[0].id}

            focus_characters = query.related(entity.id, "FOCUSES_ON")
            if focus_characters:
                focus_character = {
                    "id": focus_characters[0].id,
                    "name": focus_characters[0].get("name") or focus_characters[0].id,
                }

            sequences = query.related(entity.id, "PART_OF_SEQUENCE")
            if sequences:
                sequence_ref = {
                    "id": sequences[0].id,
                    "name": sequences[0].get("name") or sequences[0].id,
                }

        view.update(
            {
                "scene": scene_ref,
                "shot_number": entity.get("shot_number"),
                "camera_framing": (entity.get("camera_framing") or "").strip(),
                "duration_seconds": entity.get("duration_seconds"),
                "focus_character": focus_character,
                "transition": (entity.get("transition") or "").strip(),
                "motion": (entity.get("motion") or "").strip(),
                "dialogue_reference": (entity.get("dialogue_reference") or "").strip(),
                "sequence": sequence_ref,
            }
        )

    if entity.type == "Page":
        scene_ref = None

        if query is not None:
            scenes = query.related(entity.id, "HAS_PAGE", direction="incoming")
            if scenes:
                scene_ref = {"id": scenes[0].id, "name": scenes[0].get("name") or scenes[0].id}

        view.update(
            {
                "scene": scene_ref,
                "page_number": entity.get("page_number"),
                "layout": (entity.get("layout") or "").strip(),
                "illustration_prompt": (entity.get("illustration_prompt") or "").strip(),
                "reading_flow": (entity.get("reading_flow") or "").strip(),
                "page_turn": (entity.get("page_turn") or "").strip(),
                "panel_count": entity.get("panel_count"),
            }
        )

    if entity.type == "Asset":
        used_by: tuple = ()

        if query is not None:
            used_by = tuple(
                {
                    "id": user.id,
                    "name": user.get("name") or user.id,
                    "type": user.type,
                }
                for user in query.related(entity.id, "USES_ASSET", direction="incoming")
            )

        view.update(
            {
                "asset_type": entity.get("asset_type") or "",
                "description": (entity.get("description") or "").strip(),
                "reusable": bool(entity.get("reusable")),
                "sound_cue": (entity.get("sound_cue") or "").strip(),
                "used_by": used_by,
            }
        )

    if entity.type == "Sequence":
        scene_ref = None
        shots: tuple = ()

        if query is not None:
            scenes = query.related(entity.id, "HAS_SEQUENCE", direction="incoming")
            if scenes:
                scene_ref = {"id": scenes[0].id, "name": scenes[0].get("name") or scenes[0].id}

            shots = tuple(
                sorted(
                    (
                        {
                            "id": shot.id,
                            "name": shot.get("name") or shot.id,
                            "shot_number": shot.get("shot_number") or 0,
                        }
                        for shot in query.related(
                            entity.id, "PART_OF_SEQUENCE", direction="incoming"
                        )
                    ),
                    key=lambda s: s["shot_number"],
                )
            )

        view.update(
            {
                "scene": scene_ref,
                "shots": shots,
                "pacing": (entity.get("pacing") or "").strip(),
                "transitions": (entity.get("transitions") or "").strip(),
                "emotional_arc": (entity.get("emotional_arc") or "").strip(),
            }
        )

    if entity.type == "Artwork":
        character_ref = None

        if query is not None:
            characters = query.related(
                entity.id, "HAS_ARTWORK", direction="incoming"
            )
            if characters:
                character_ref = {
                    "id": characters[0].id,
                    "name": characters[0].get("name") or characters[0].id,
                }

        # v0.67.0 -- "Artwork Generation Pipeline": every generated
        # ArtworkTake for this slot (any approval_status, newest last
        # by id -- a full audit trail for the rendered record's
        # "Generated Takes" section), plus whichever single take (if
        # any) has `published: true` -- the one take actually treated
        # as this Artwork slot's live image. Resolved the same
        # `query.related` outgoing-edge shape VoiceLine's own
        # `takes`/`published_take` resolution already uses, applied to
        # images. `image_path` above stays the legacy manually-
        # attached-asset field, untouched -- this is purely additive,
        # so the 25 real Artwork records with no takes render exactly
        # as they did before this release.
        takes: tuple = ()
        published_take = None

        if query is not None:
            takes = tuple(
                sorted(
                    (
                        {
                            "id": take.id,
                            "name": take.get("name") or take.id,
                            "approval_status": take.get("approval_status")
                            or "draft",
                            "published": bool(take.get("published")),
                            "image": take.get("image") or {},
                            "validation": take.get("validation") or {},
                            "generation": take.get("generation") or {},
                        }
                        for take in query.related(
                            entity.id, "HAS_ARTWORK_TAKE", direction="outgoing"
                        )
                    ),
                    key=lambda take_view: take_view["id"],
                )
            )
            published_take = next(
                (take for take in takes if take["published"]), None
            )

        view.update(
            {
                "character": character_ref,
                "category": entity.get("category") or "",
                "approval_status": entity.get("approval_status") or "draft",
                "portrait_slot": bool(entity.get("portrait_slot")),
                "source_prompt": (entity.get("source_prompt") or "").strip(),
                "generation_metadata": entity.get("generation_metadata") or {},
                "supersedes": entity.get("supersedes"),
                "image_path": (entity.get("image_path") or "").strip(),
                "notes": (entity.get("notes") or "").strip(),
                "takes": takes,
                "published_take": published_take,
            }
        )

    # v0.67.0 -- "Artwork Generation Pipeline": the per-record view a
    # rendered `artwork_take_record` artifact needs. `artwork` is
    # resolved via the incoming `HAS_ARTWORK_TAKE` edge (Artwork ->
    # ArtworkTake), mirroring VoiceTake's own incoming-edge-to-parent
    # resolution one level further down the chain.
    if entity.type == "ArtworkTake":
        artwork_ref = None

        if query is not None:
            artworks = query.related(
                entity.id, "HAS_ARTWORK_TAKE", direction="incoming"
            )
            if artworks:
                artwork_ref = {
                    "id": artworks[0].id,
                    "name": artworks[0].get("name") or artworks[0].id,
                }

        view.update(
            {
                "artwork": artwork_ref,
                "approval_status": entity.get("approval_status") or "draft",
                "published": bool(entity.get("published")),
                "generation": entity.get("generation") or {},
                "image": entity.get("image") or {},
                "validation": entity.get("validation") or {},
                "notes": (entity.get("notes") or "").strip(),
            }
        )

    # v0.70.0 -- "Book Composition Pipeline": resolves every one of
    # a BookPage's composition references via the formal graph edges
    # (COMPOSES_SCENE/USES_LAYOUT/USES_NARRATION outgoing,
    # HAS_BOOK_PAGE incoming) rather than the embedded pointer fields
    # directly -- same dual-modeled resolution style Shot/Page/
    # Sequence already use one level up.
    if entity.type == "BookPage":
        book_ref = None
        scene_ref = None
        layout_ref = None
        narration_ref = None

        if query is not None:
            books = query.related(entity.id, "HAS_BOOK_PAGE", direction="incoming")
            if books:
                book_ref = {"id": books[0].id, "name": books[0].get("title") or books[0].get("name") or books[0].id}

            scenes = query.related(entity.id, "COMPOSES_SCENE")
            if scenes:
                scene_ref = {"id": scenes[0].id, "name": scenes[0].get("name") or scenes[0].id}

            layouts = query.related(entity.id, "USES_LAYOUT")
            if layouts:
                layout_ref = {"id": layouts[0].id, "name": layouts[0].get("name") or layouts[0].id}

            narrations = query.related(entity.id, "USES_NARRATION")
            if narrations:
                narration_ref = {"id": narrations[0].id, "name": narrations[0].get("name") or narrations[0].id}

        view.update(
            {
                "book": book_ref,
                "page_number": entity.get("page_number"),
                "scene": scene_ref,
                "layout": layout_ref,
                "narration": narration_ref,
            }
        )

    # `published_take` merges in width/height directly (not just
    # id/name) so the rendered record and BookMediaValidator's checks
    # read from the same resolved shape.
    if entity.type == "SceneArtwork":
        scene_ref = None
        published_take_ref = None

        if query is not None:
            scenes = query.related(entity.id, "HAS_SCENE_ARTWORK", direction="incoming")
            if scenes:
                scene_ref = {"id": scenes[0].id, "name": scenes[0].get("name") or scenes[0].id}

            takes = query.related(entity.id, "USES_ARTWORK_TAKE")
            if takes:
                take = takes[0]
                image = take.get("image") or {}
                published_take_ref = {
                    "id": take.id,
                    "published": bool(take.get("published")),
                    "width": image.get("width"),
                    "height": image.get("height"),
                }

        view.update(
            {
                "scene": scene_ref,
                "category": entity.get("category") or "",
                "orientation": (entity.get("orientation") or "").strip(),
                "artwork_slot": entity.get("artwork_slot") or "",
                "published_take": published_take_ref,
            }
        )

    if entity.type == "Narration":
        scene_ref = None
        voice_line_ref = None

        if query is not None:
            scenes = query.related(entity.id, "HAS_NARRATION", direction="incoming")
            if scenes:
                scene_ref = {"id": scenes[0].id, "name": scenes[0].get("name") or scenes[0].id}

            voice_lines = query.related(entity.id, "MAY_HAVE_VOICE_LINE")
            if voice_lines:
                voice_line_ref = {"id": voice_lines[0].id, "name": voice_lines[0].get("name") or voice_lines[0].id}

        view.update(
            {
                "scene": scene_ref,
                "text": (entity.get("text") or "").strip(),
                "reading_level": entity.get("reading_level") or "",
                "word_count": entity.get("word_count"),
                "approval_status": entity.get("approval_status") or "draft",
                "voice_line": voice_line_ref,
            }
        )

    if entity.type == "PageLayout":
        view.update(
            {
                "template": entity.get("template") or "",
                "regions": entity.get("regions") or {},
            }
        )

    # v0.61.0 -- "Character Voice Canon": the per-record view a
    # rendered `voice_line_record` artifact needs -- mirrors the
    # `Artwork` branch immediately above field-for-field (same
    # incoming-edge character resolution, same "default to empty/
    # draft rather than omit" convention), since `VoiceLine` is the
    # audio-asset counterpart to `Artwork` and gets its own record
    # template the same way.
    if entity.type == "VoiceLine":
        character_ref = None

        if query is not None:
            characters = query.related(
                entity.id, "HAS_VOICE_LINE", direction="incoming"
            )
            if characters:
                character_ref = {
                    "id": characters[0].id,
                    "name": characters[0].get("name") or characters[0].id,
                }

        # v0.64.0 -- "Voice Generation Pipeline": every generated
        # VoiceTake for this line (any approval_status, newest last by
        # id -- a full audit trail for the rendered record's
        # "Generated Takes" section), plus whichever single take (if
        # any) has `published: true` -- the one take actually treated
        # as this VoiceLine's live audio. Resolved the same
        # `query.related` outgoing-edge shape the Artwork gallery
        # already uses on Character, applied one level down.
        takes: tuple = ()
        published_take = None

        if query is not None:
            takes = tuple(
                sorted(
                    (
                        {
                            "id": take.id,
                            "name": take.get("name") or take.id,
                            "approval_status": take.get("approval_status")
                            or "draft",
                            "published": bool(take.get("published")),
                            "audio": take.get("audio") or {},
                            "validation": take.get("validation") or {},
                            "generation": take.get("generation") or {},
                        }
                        for take in query.related(
                            entity.id, "HAS_VOICE_TAKE", direction="outgoing"
                        )
                    ),
                    key=lambda take_view: take_view["id"],
                )
            )
            published_take = next(
                (take for take in takes if take["published"]), None
            )

        view.update(
            {
                "character": character_ref,
                "approval_status": entity.get("approval_status") or "draft",
                "line_slot": bool(entity.get("line_slot")),
                "script": (entity.get("script") or "").strip(),
                "fallback_text": (entity.get("fallback_text") or "").strip(),
                "provenance": entity.get("provenance") or {},
                "supersedes": entity.get("supersedes"),
                "audio_path": (entity.get("audio_path") or "").strip(),
                "notes": (entity.get("notes") or "").strip(),
                "takes": takes,
                "published_take": published_take,
            }
        )

    # v0.64.0 -- "Voice Generation Pipeline": the per-record view a
    # rendered `voice_take_record` artifact needs. `voice_line` is
    # resolved via the incoming `HAS_VOICE_TAKE` edge (VoiceLine ->
    # VoiceTake), the same incoming-edge-to-parent shape the Artwork
    # and VoiceLine branches above use for their own `character`
    # pointer, one level further down the chain.
    if entity.type == "VoiceTake":
        voice_line_ref = None

        if query is not None:
            voice_lines = query.related(
                entity.id, "HAS_VOICE_TAKE", direction="incoming"
            )
            if voice_lines:
                voice_line_ref = {
                    "id": voice_lines[0].id,
                    "name": voice_lines[0].get("name") or voice_lines[0].id,
                }

        view.update(
            {
                "voice_line": voice_line_ref,
                "approval_status": entity.get("approval_status") or "draft",
                "published": bool(entity.get("published")),
                "generation": entity.get("generation") or {},
                "audio": entity.get("audio") or {},
                "validation": entity.get("validation") or {},
                "notes": (entity.get("notes") or "").strip(),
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
            view = _entity_view(entity, context.knowledge_model.query)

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
