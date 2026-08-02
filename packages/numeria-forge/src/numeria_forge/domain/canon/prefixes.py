"""Single source of truth for canonical entity naming conventions.

Previously these tables were duplicated (and had drifted) across
``scripts/validate_knowledge.py`` and ``scripts/validate_naming.py``: one
had a duplicate dict key that silently dropped the ``Lesson`` prefix rule,
and the two tables disagreed with each other and were both missing
``Region`` and ``World`` (both present in the real knowledge base).
"""

from __future__ import annotations

# Non-relationship entity types, keyed to their required ID prefix.
PREFIX_BY_TYPE: dict[str, str] = {
    "Character": "NUM-CHR",
    "Artifact": "NUM-ART",
    "Location": "NUM-LOC",
    "Organization": "NUM-ORG",
    "Book": "NUM-BOOK",
    "Event": "NUM-EVT",
    "Concept": "NUM-CON",
    "LearningObjective": "NUM-LO",
    "Scene": "NUM-SCN",
    "Lesson": "NUM-LESSON",
    "Assessment": "NUM-ASMT",
    "Activity": "NUM-ACT",
    "LearningJourney": "NUM-LJ",
    "Region": "NUM-REG",
    "World": "NUM-WLD",
    # Realm: an entire world/domain of mathematical ideas (e.g. "Realm
    # of Change", "Realm of Numbers", "Realm of Geometry") that CONTAINS
    # many Regions -- Region is one level down, a geographic/spatial
    # subdivision within a Realm (e.g. "Forest of Limits", "Sigma
    # Mountains"). Canon hierarchy: Universe -> Realm -> Region ->
    # {Location, Landmark}, with Characters/Stories/Concepts also
    # belonging to a Realm. Registered on request; no Realm content
    # exists yet -- this only makes `forge validate` recognize the type
    # once someone authors one.
    "Realm": "NUM-RLM",
    # v0.48.0 -- "Production Planning Canon": Shot/Page/Asset/Sequence
    # are the medium-specific production plan that sits below Scene
    # (Scene remains the one shared canonical unit -- see
    # docs/architecture/PRODUCTION_PLANNING_CANON.md). All four are
    # brand-new types with no legacy entities, so -- same as Realm --
    # they require `slug` from day one in REQUIRED_FIELDS_BY_TYPE below.
    "Shot": "NUM-SHOT",
    "Page": "NUM-PAGE",
    "Asset": "NUM-ASSET",
    "Sequence": "NUM-SEQ",
    # v0.52.0 -- "Artwork Pipeline Foundation": the canonical artwork
    # asset type, one record per generated/authored piece of character
    # art (turnaround, expression, pose, palette, costume, or prop).
    # Distinct from "Artifact" (NUM-ART, a narrative in-world object
    # like a magic sword) -- Artwork is a production/visual-identity
    # record, not a story object, so it needs its own prefix rather
    # than colliding with the existing one.
    "Artwork": "NUM-ARTWORK",
    # v0.61.0 -- "Character Voice Canon": one record per spoken audio
    # line for a character (prerecorded or generated), the audio-asset
    # counterpart to Artwork -- same production/approval-tracking shape,
    # distinct from Artwork because a voice line is heard, not seen, and
    # will eventually carry its own provenance (recorded-by/generated-by)
    # rather than an image generator's metadata.
    "VoiceLine": "NUM-VOICE",
    # v0.64.0 -- "Voice Generation Pipeline": one record per generation
    # attempt (a "take") for a VoiceLine's audio -- the actual
    # production step v0.61.0 deliberately left as schema-only
    # (`audio_path` always empty). Distinct from VoiceLine itself:
    # a VoiceLine is "the character's canonical line slot" (one per
    # character); a VoiceTake is one attempt at producing real audio
    # for that line, several of which can exist over time (draft,
    # rejected, regenerated, eventually approved) before exactly one
    # is promoted -- the same one-canonical-record-among-many shape
    # Artwork already established for images, applied to audio takes.
    "VoiceTake": "NUM-TAKE",
    # v0.67.0 -- "Artwork Generation Pipeline": the image-asset
    # counterpart to VoiceTake -- one record per generation attempt
    # (a "take") for an Artwork slot's image, the actual production
    # step v0.52.0 deliberately left as schema-only (`image_path`
    # always empty for anything not manually uploaded). Distinct from
    # Artwork itself: an Artwork is "the character's canonical
    # category slot" (turnaround/expression/pose/palette/costume/
    # prop, one portrait_slot at a time); an ArtworkTake is one
    # attempt at producing a real image for that slot, several of
    # which can exist over time (draft, rejected, regenerated,
    # eventually approved) before exactly one is published -- the
    # same one-canonical-record-among-many shape VoiceTake already
    # established for audio, applied to images.
    "ArtworkTake": "NUM-ARTTAKE",
    # v0.70.0 -- "Book Composition Pipeline": a book page is
    # composition, not duplicated content -- BookPage references the
    # Scene/PageLayout/Narration entities that already exist rather
    # than copying their prose/images/HTML. SceneArtwork bridges a
    # Scene to a specific *published* ArtworkTake (distinct from a
    # Character's own portrait Artwork -- a scene's illustration and
    # a character's canonical portrait are different concerns that
    # happen to share the same underlying generation pipeline).
    # Narration is the approved reading text for a Scene, kept
    # separate from Scene itself so its own approval/reading-level/
    # word-count lifecycle doesn't entangle with Scene's narrative
    # metadata. PageLayout is a reusable visual-composition template
    # (regions only -- the renderer owns actual HTML/CSS/PDF, so a
    # layout record never becomes frontend code). See
    # docs/architecture/BOOK_COMPOSITION_PIPELINE.md.
    "BookPage": "NUM-BOOKPAGE",
    "SceneArtwork": "NUM-SCNART",
    "Narration": "NUM-NARR",
    "PageLayout": "NUM-LAYOUT",
    # v0.75.0 -- "Reel Composition Pipeline": a Reel is a thin,
    # authored declaration ("this Book has a narrated reel") -- one
    # `book: {id: ...}` pointer, nothing else content-bearing. The
    # actual timeline (per-scene duration, caption text, voice/artwork
    # references, cumulative start times) is never authored: it is
    # computed fresh on every compile from exactly the same Canon
    # graph CompileBooksStage already resolves (BookPage ->
    # Scene/SceneArtwork/ArtworkTake/Narration, plus Narration's
    # optional MAY_HAVE_VOICE_LINE -> VoiceLine -> published
    # VoiceTake), the same "governed in exactly one place, never
    # copied" rule Narrated Reel (v0.73.0) established for narration
    # text. See docs/architecture/REEL_COMPOSITION_PIPELINE.md.
    "Reel": "NUM-REEL",
    # v0.78.0 -- "Workspace Foundation": the platform/organizational
    # tenancy layer that everything else in this Canon (Characters,
    # Books, Lessons, Reels, ...) will eventually live inside --
    # `Workspace -> Project -> Canon`, replacing today's flat
    # `Studio -> Canon`. Deliberately NOT the same concept as the
    # pre-existing, unrelated `numeria_forge.domain.build_workspaces.
    # BuildWorkspace` (a monorepo directory of `manifest.yaml`
    # packages for the Multi-Package Publishing system, v0.23.0,
    # renamed from the bare `Workspace` in this same v0.78.0 release
    # specifically to free up this name) -- see
    # docs/architecture/WORKSPACE_FOUNDATION.md. A Workspace owns zero
    # or more Projects (`Project.workspace` below); it does not itself
    # point at any Canon content.
    "Workspace": "NUM-WS",
    # v0.78.0 -- "Workspace Foundation": a Project lives inside exactly
    # one Workspace (`workspace: {id: ...}`, required below) and is the
    # unit every other entity can optionally scope itself to via an
    # opt-in `project: {id: ...}` field (see WORKSPACE_FOUNDATION.md's
    # "global vs. project-local Canon" resolution rule implemented by
    # `KnowledgeQuery.in_project()`). An entity with no `project` field
    # is global Canon, visible to every Project -- the default, and the
    # state of every entity that existed before v0.78.0, unchanged.
    "Project": "NUM-PROJ",
    # v0.81.0 -- "Permission Foundation": who can act on a Workspace,
    # and as what role. Deliberately a plain field-carrying entity
    # (`user`/`workspace` bare-id pointers + a `role` string), not a
    # governed ontology relationship like PROJECT_REFERENCES -- a
    # membership is closer to Artwork/VoiceTake (a record with its own
    # lifecycle: role can change, membership can be revoked) than to a
    # structural graph edge. The bare-id `user`/`workspace` fields are
    # automatically checked for existence and correct type by
    # `CrossReferenceIntegrityValidator` (v0.33.0) once `User` and
    # `WorkspaceMembership` are registered here -- no new validator
    # code needed for that part. See docs/architecture/PERMISSIONS.md.
    "User": "NUM-USR",
    "WorkspaceMembership": "NUM-MEM",
    # v0.84.0 -- "Animation Studio Foundation": a governed *direction*
    # layered on top of an existing Reel -- per-scene camera, per-join
    # transitions, caption/music/title-card settings -- never the
    # story/artwork/voice content itself (that stays exactly where
    # v0.75.0's Reel/BookPage/Scene chain already puts it). One Reel
    # may have several AnimationDirections (different cuts/editions),
    # the same "one source, several derived directions" shape a film's
    # theatrical vs. director's cut share. Brand-new type, so (same
    # convention as every other brand-new type in this table) it
    # requires `slug` from day one below. See
    # docs/architecture/ANIMATION_STUDIO.md.
    "AnimationDirection": "NUM-ANIMDIR",
    # v0.85.0 -- "Production Foundation": the root object a creator
    # actually thinks in terms of ("I'm making Book 3", not "I'm
    # editing fourteen separate Canon entities"). A Production owns
    # nothing -- it only *references* an already-existing Book (the
    # "Story") plus, once they exist, a Reel and an AnimationDirection
    # -- and rolls up their existing readiness signals (resolve_book()'s
    # own Story/Artwork diagnostics, a narration VoiceLine's published
    # VoiceTake, resolve_animation()'s own readiness) into one
    # Story/Artwork/Voice/Animation status board. Deliberately
    # generates nothing new and calls no AI provider itself -- pure
    # orchestration/visibility over pipelines that already exist (Book
    # Composition v0.70.0, Voice Generation v0.64.0/Narrated Reel
    # v0.73.0, Animation Studio v0.84.0). Brand-new type, so (same
    # convention as every other brand-new type in this table) it
    # requires `slug` from day one below. See
    # docs/architecture/PRODUCTION_FOUNDATION.md.
    "Production": "NUM-PROD",
    # v0.94.0 -- "Governed Production Assets": a first-class record of
    # one concrete, already-on-disk production output (a reel export
    # MP4, an animation readiness report, a generated ArtworkTake/
    # VoiceTake output) -- what previously existed only as a
    # `HandlerResult.artifact_paths` string that vanished into job
    # history the moment the job record aged out. A `ProductionAsset`
    # never contains the artifact's own bytes (`path`/`sha256`/
    # `size_bytes` describe an already-verified file on disk, nothing
    # here is generated by this type existing); the file itself is
    # still written exactly where it always was
    # (`build/reels/<reel>/animations/...`, `knowledge/artwork-takes/
    # <id>/image.png`, ...) -- this type is purely the governance
    # layer on top: which Production it belongs to, which action/job
    # produced it, and whether it's still the current one for its
    # `asset_kind`. Brand-new type, so (same convention as every prior
    # brand-new type in this table) it requires `slug` from day one.
    # See docs/architecture/GOVERNED_PRODUCTION_ASSETS.md.
    "ProductionAsset": "NUM-PRODASSET",
    # v1.1.0 -- "Artwork Style Bible Foundation": the governed visual
    # authority every Artwork provider's prompt is built against --
    # the visual-language counterpart to a Character Bible. Brand-new
    # type, requires `slug` from day one, same convention as every
    # prior brand-new type in this table. Deliberately Foundation-wide
    # (no `book`/`production` pointer) -- see this table's own
    # REQUIRED_FIELDS_BY_TYPE entry and
    # docs/architecture/ARTWORK_STYLE_BIBLE.md for why one shared
    # visual language, not a per-book one, is the whole point of this
    # release.
    "StyleBible": "NUM-STYLE",
    # v1.2.0 -- "Character Appearance Bible": the per-Character visual
    # identity governed record -- what a Character's face/build/
    # coloring/signature accessories actually are, Canon, not a prompt
    # fragment. Distinct from StyleBible (which governs the shared
    # illustration *technique* every character is drawn with) --
    # CharacterAppearance governs *what this one Character looks like*,
    # feeding `build_portrait_prompt()` alongside (not instead of) a
    # resolved StyleBible. Brand-new type, requires `slug` from day
    # one, same convention as every prior brand-new type in this
    # table. Per-Character rather than Foundation-wide (unlike
    # StyleBible): the `character` field below is the pointer back to
    # the one Character this Appearance Bible describes -- see
    # docs/architecture/CHARACTER_APPEARANCE_BIBLE.md.
    "CharacterAppearance": "NUM-APPEAR",
    # v1.3.0 -- "Composition Bible Foundation": the governed scene-
    # framing authority every portrait/scene artwork prompt now reads
    # from -- how an illustration is *composed* (camera distance/
    # angle, subject placement, reading direction, focus, background/
    # foreground density, negative space, visual emphasis, page
    # orientation, text-safe area, horizon position, depth layering),
    # as distinct from StyleBible (shared rendering *technique*) and
    # CharacterAppearance (what one Character *looks like*).
    # Foundation-wide, like StyleBible (no per-Character/per-Book
    # pointer) -- multiple CompositionBibles may exist, with at most
    # one flagged `is_default: true` at a time (see
    # `CompositionBibleValidator`'s own `composition.multiple-
    # defaults` check). Brand-new type, requires `slug` from day one,
    # same convention as every prior brand-new type in this table.
    # See docs/architecture/COMPOSITION_BIBLE.md.
    "CompositionBible": "NUM-COMP",
    # v1.4.0 -- "Artwork Quality Gate Foundation": the governed
    # production-contract authority every generated `ArtworkTake` is
    # checked against *after* generation -- minimum resolution,
    # allowed output formats, and which provenance fields (Style/
    # Appearance/Composition Bible ids, prompt checksum, output
    # checksum) must be present. This is deliberately NOT a creative
    # brief ingredient like StyleBible/CharacterAppearance/
    # CompositionBible above (it contributes nothing to prompt text --
    # `numeria_forge.artwork.prompt` never imports this package) --
    # it governs whether a *generated artifact* satisfies the
    # Foundation's own technical/provenance contract, checked by
    # `numeria_forge.quality.evaluate_artwork_take()` and recorded
    # onto the take's own `quality:` block, never a judgment of
    # aesthetic quality. Foundation-wide, like StyleBible/
    # CompositionBible (no per-Character/per-Book pointer) -- multiple
    # profiles may exist (e.g. a stricter "print" profile alongside a
    # looser "draft" one), with at most one flagged `is_default: true`
    # at a time (see `ArtworkQualityProfileValidator`'s own
    # `quality-profile.multiple-defaults` check). Brand-new type,
    # requires `slug` from day one, same convention as every prior
    # brand-new type in this table. See
    # docs/architecture/ARTWORK_QUALITY_GATE.md.
    "ArtworkQualityProfile": "NUM-ARTQ",
    # v1.5.0 -- "Character Reference Set Foundation": the governed
    # bridge between Canon and production-quality image generation --
    # "use these already-published Artwork Takes as the authoritative
    # visual references" for one Character, Canon, not an ad hoc
    # upload. Distinct from CharacterAppearance (which governs *what a
    # Character looks like*, in words) -- CharacterReferenceSet
    # governs *which already-generated images* a provider should
    # treat as ground truth when it supports reference-guided
    # generation. Per-Character, like CharacterAppearance (the
    # `character` field below is the pointer back to the one Character
    # this reference set describes) -- a Character may have several
    # CharacterReferenceSet records over time (draft ones being
    # assembled, superseded ones kept for history), with at most one
    # flagged `is_active: true` at a time (see
    # `CharacterReferenceSetValidator`'s own
    # `reference-set.multiple-active` check). Brand-new type, requires
    # `slug` from day one, same convention as every prior brand-new
    # type in this table. See
    # docs/architecture/CHARACTER_REFERENCE_SET.md.
    "CharacterReferenceSet": "NUM-CHARREF",
    # v1.6.0 -- "Scene Planning Foundation": the production-orchestration
    # layer above a Book -- an ordered, governed sequence of "scene
    # plans" that turns a Book from a pile of separately-produced
    # assets into a plannable Story Timeline. Deliberately NOT a
    # replacement for the pre-existing `Scene` type (NUM-SCN, 19 real
    # records carrying rich narrative content -- summary/
    # emotional_beat/dialogue_objective/visual_action/narrative_beat/
    # atmosphere/learning_objectives/participants/location, authored
    # across v0.46.0 "Story Experience Expansion" and v0.63.0 "Story
    # Cinematics"): a ScenePlan optionally *points at* an existing
    # Scene (`scene: {id: ...}`) to reuse its narrative content rather
    # than duplicating it (the same "governed in exactly one place"
    # rule BookPage's own Scene/Narration/PageLayout pointers already
    # established), and carries its own production-orchestration
    # fields on top -- `sequence` (this scene's position in its Book's
    # timeline), `purpose` (why this scene exists in the production,
    # always authored even when no Scene is linked), `required_outputs`
    # (which pipelines -- artwork/voice/reel/animation -- this scene
    # still needs), `transition` (how it connects to the next scene),
    # and `estimated_duration_seconds`. `book` (not `story`) is the
    # required pointer: there is no `Story` Canon entity type
    # registered anywhere in this table (`StoryService.ts`'s own
    # v0.63.0 code comment is explicit that real book-length
    # adventures live entirely under the `Book` type) -- a deliberate,
    # documented deviation from an early illustrative spec that
    # imagined a `NUM-STORY-...` id. Brand-new type, requires `slug`
    # from day one, same convention as every prior brand-new type in
    # this table. See docs/architecture/SCENE_PLANNING.md.
    "ScenePlan": "NUM-SCPLAN",
    # v1.16.0 -- "Character Identity Consistency for Production": the
    # governed, versioned policy `numeria_forge.continuity.
    # resolve_character_continuity_profile()` normalizes -- pass/review
    # score thresholds, `require_reference_set`/
    # `block_reel_publish_on_failure`/`allow_manual_override` policy
    # flags, and the closed `locked_traits` vocabulary a Character
    # Identity Continuity evaluation compares. Deliberately NOT a new
    # Character-governance concept of its own: `locked_traits` may only
    # draw from the existing Character Identity Lock Rule's own
    # `IDENTITY_DEFINING_FIELDS`/`IDENTITY_DEFINING_DIVERSITY_FIELDS`
    # vocabulary (v1.6.8/v1.9.0) -- this type governs *how strictly and
    # under what policy* that pre-existing vocabulary is checked at
    # evaluation time, never a second, competing definition of "what
    # makes a Character look like themselves." Foundation-wide, like
    # ArtworkQualityProfile (no per-Character/per-Book pointer), with
    # at most one flagged `is_default: true` at a time. Brand-new type,
    # requires `slug` from day one, same convention as every prior
    # brand-new type in this table. See docs/architecture/
    # CHARACTER_IDENTITY_CONSISTENCY.md.
    "CharacterContinuityProfile": "NUM-CHARCONT",
    # v2.7.0 -- "Character DNA Studio": the single authoritative
    # per-Character identity record every downstream creative system
    # (Artwork/Animation/Voice/Story/Cosmos) now reads from, ending
    # per-system prompt duplication of the same identity facts.
    # Deliberately NOT a replacement for CharacterAppearance (which
    # stays exactly as it was, untouched) -- CharacterDna is a
    # genuinely new, separate Canon entity, so CharacterAppearance's
    # own eight governed visual fields and Identity Lock vocabulary
    # are never forked or duplicated. Governed content lives under
    # nested `identity`/`biology`/`appearance`/`clothing`/
    # `personality`/`governance` blocks (Canon Identity, Biological
    # Identity, Clothing Identity, Personality DNA per the PRD's own
    # four sections) -- see this table's own REQUIRED_FIELDS_BY_TYPE
    # entry for why only flat top-level keys are listed there.
    # Per-Character, like CharacterAppearance (the `character` field
    # is the pointer back to the one Character this DNA record
    # describes) -- a Character may have several CharacterDna
    # records over time (draft ones being assembled, superseded
    # revisions kept for history per Task 2's Revision workflow),
    # with at most one flagged `is_default: true` at a time (see
    # `CharacterDnaValidator`'s own `character-dna.multiple-defaults`
    # check). Brand-new type, requires `slug` from day one, same
    # convention as every prior brand-new type in this table. See
    # docs/architecture/CHARACTER_DNA.md.
    "CharacterDna": "NUM-DNA",
    # v3.1.0 -- "Galaxy Canon System": promotes the mathematical
    # galaxies of the Cosmos (Calculus, Algebra, Geometry, ...) from
    # a purely presentational, frontend-only lookup table
    # (`universeProfile.ts`) into governed Canon entities, the same
    # Draft -> Approve -> Publish (-> Revision) lifecycle every other
    # Bible-pattern type in this table already follows. `slug` is
    # the *stable* identity every other system (frontend
    # `UniverseGalaxyKey`, the `galaxy` field now on `Character`) keys
    # off -- the real Canon `id` below is assigned once and never
    # reused for a different galaxy, but `slug` is the one guaranteed
    # never to change, exactly like every other brand-new type's own
    # `slug`. See docs/architecture/GALAXY_CANON_SYSTEM.md.
    "Galaxy": "NUM-GLX",
    # v3.2.0 -- "Constellation Framework": "Separate galaxies from
    # constellations. Galaxies become mathematical worlds.
    # Constellations become mathematical ideas." Each Constellation
    # belongs to exactly one Galaxy via its own `galaxy` field (the
    # parent's `slug`, the same pointer convention `Character.galaxy`
    # established in v3.1.0) -- never a list stored and trusted on
    # the Galaxy record itself; `numeria_forge.constellation.
    # list_constellation_summaries(galaxy=...)` is the live,
    # authoritative reverse lookup. Governed the same three-status
    # Draft -> Approve -> Publish (-> Revision) way its parent Galaxy
    # is. Brand-new type, requires `slug` from day one. This is
    # deliberately a *third*, distinct meaning of "constellation" in
    # this codebase -- see docs/architecture/CONSTELLATION_FRAMEWORK.md
    # for the full disambiguation against the pre-existing per-hero
    # relationship-web sense (`UniverseConstellationEdge`) and the
    # freeform `CharacterDna.identity.constellation` text field,
    # neither of which this type touches or replaces.
    "Constellation": "NUM-CST",
    # v3.4.0 -- "Task 5: Future Civilization Framework". "Although this
    # release does not introduce civilizations, every galaxy should be
    # capable of eventually containing: mathematical cities, academies,
    # observatories, libraries, mentors, quests, books, curricula."
    # Only reserve the architectural capability -- no cities are
    # authored in this release, same restraint precedent as `Realm`
    # (registered on request, zero content, zero resolver/validator,
    # only makes `forge validate` recognize the type once someone
    # authors one) and `Shot`/`Page`/`Asset`/`Sequence` before it. Of
    # the PRD's eight nouns, two need no new reservation at all:
    # "books" already has a fully governed `Book` entity type
    # (NUM-BOOK, since v0.53.0's Book Composition Pipeline), and
    # "mentors" is just a `Character` playing a role -- no new type,
    # no schema change, the same way Task 3's "Hero discovery" needed
    # nothing built for it ("becomes live automatically once a future
    # release has a Character's own Canon record reference one"). The
    # other six are brand-new reservations, one prefix each, requiring
    # `slug` from day one (Canon Law #1, same as every other brand-new
    # type in this table) plus `galaxy` -- each is scoped to exactly
    # one Galaxy via its own `galaxy` field (the parent's `slug`), the
    # identical pointer convention `Constellation.galaxy` established
    # in v3.2.0. See docs/architecture/FUTURE_CIVILIZATION_FRAMEWORK.md.
    "City": "NUM-CITY",
    "Academy": "NUM-ACAD",
    "Observatory": "NUM-OBSV",
    "Library": "NUM-LIB",
    "Quest": "NUM-QUEST",
    "Curriculum": "NUM-CURR",
}

# Every relationship entity (regardless of its specific relationship
# `type`, e.g. FEATURES_CHARACTER, REQUIRES, ...) lives under this
# directory name and shares one ID prefix.
RELATIONSHIPS_DIRECTORY_NAME = "relationships"
RELATIONSHIP_PREFIX = "NUM-REL"

# Required fields per entity type, checked by EntitySchemaValidator.
# Region and World were previously undefined in the old validate_*.py
# scripts (a real coverage gap); as of v0.14 ("schema validation for all
# canon objects") they get the same baseline as every other simple entity.
REQUIRED_FIELDS_BY_TYPE: dict[str, tuple[str, ...]] = {
    "Character": ("id", "name", "type", "status", "version"),
    "Artifact": ("id", "name", "type", "status", "version"),
    "Location": ("id", "name", "type", "status", "version"),
    "Organization": ("id", "name", "type", "status", "version"),
    "Book": ("id", "title", "type", "status", "version"),
    "Event": ("id", "name", "type", "status", "version"),
    "Concept": ("id", "name", "type", "status", "version"),
    "LearningObjective": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "objective",
        "grade_band",
    ),
    "Scene": ("id", "name", "type", "status", "version"),
    "Lesson": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "grade_band",
        "primary_concept",
        "primary_learning_objective",
    ),
    "Assessment": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "grade_band",
        "assessment_type",
        "learning_objective",
        "success_criteria",
    ),
    "Activity": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "grade_band",
        "activity_type",
        "learning_objective",
        "instructions",
    ),
    "LearningJourney": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "grade_band",
        "steps",
        "primary_concept",
        "primary_learning_objective",
    ),
    "Region": ("id", "name", "type", "status", "version"),
    "World": ("id", "name", "type", "status", "version"),
    # Realm is a brand-new type with no legacy entities to migrate, so it
    # starts out requiring `slug` from day one (Canon Law #1) rather than
    # falling back to the graduated enforcement the ~90 pre-existing
    # entities still rely on.
    "Realm": ("id", "name", "type", "status", "version", "slug"),
    # v0.48.0 -- "Production Planning Canon". `scene` is the pointer
    # back to the shared canonical unit every production plan hangs
    # off of (`{id: ...}`, the same lightweight shape Scene itself
    # uses for `book`/`location` -- see the entity.yaml files under
    # knowledge/scenes/). Asset has no `scene` requirement: assets are
    # explicitly reusable across scenes (backgrounds, props, sound
    # cues), so nothing about being an Asset implies belonging to one
    # particular Scene.
    "Shot": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "scene",
        "shot_number",
        "camera_framing",
    ),
    "Page": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "scene",
        "page_number",
        "layout",
    ),
    "Asset": ("id", "name", "type", "status", "version", "slug", "asset_type"),
    "Sequence": ("id", "name", "type", "status", "version", "slug", "scene"),
    # v0.52.0 -- "Artwork Pipeline Foundation". Brand-new type, so (same
    # as Realm/Shot/Page/Asset/Sequence) it requires `slug` from day
    # one. `character` is the pointer back to the Character this piece
    # of art belongs to (`{id: ...}`, same lightweight shape as Shot's
    # `scene`). `category` is the required enum (turnaround/expression/
    # pose/palette/costume/prop). `approval_status` (draft/approved) is
    # deliberately a separate field from the Canon-lifecycle `status`
    # every entity already has (which stays CANON) -- approval_status
    # tracks whether this specific piece of art is ready to be shown as
    # the character's live visual identity, not whether the record
    # itself is canon.
    "Artwork": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "character",
        "category",
        "approval_status",
    ),
    # v0.61.0 -- "Character Voice Canon". Brand-new type, so (same as
    # Artwork/Realm/Shot/Page/Asset/Sequence) it requires `slug` from
    # day one. `character` is the pointer back to the Character this
    # line belongs to, same lightweight shape as Artwork's `character`.
    # `approval_status` (draft/approved) mirrors Artwork's field
    # exactly -- whether *this specific line* is ready to be played as
    # the character's voice, not whether the record itself is canon.
    # No `category` requirement (unlike Artwork's six-way enum): v1 of
    # this Canon models one voice-line record per script, not multiple
    # categories of recording.
    "VoiceLine": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "character",
        "approval_status",
    ),
    # v0.64.0 -- "Voice Generation Pipeline". Brand-new type, so (same
    # as VoiceLine/Artwork before it) it requires `slug` from day one.
    # `voice_line` is the pointer back to the VoiceLine this take
    # belongs to, the same lightweight `{id: ...}` shape as Artwork's
    # `character`/VoiceLine's `character`. `approval_status`
    # (draft/approved/rejected -- one more state than
    # Artwork/VoiceLine's draft/approved, since a take can be actively
    # rejected during review, not just left in draft) mirrors the
    # existing convention. `generation` and `audio` are required
    # structured blocks (provider metadata and the actual produced
    # file's format/duration) -- unlike VoiceLine's `provenance`
    # (optional, since most VoiceLines today are still text-only), a
    # VoiceTake only exists *because* generation happened, so both are
    # mandatory from creation.
    "VoiceTake": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "voice_line",
        "approval_status",
        "generation",
        "audio",
    ),
    # v0.67.0 -- "Artwork Generation Pipeline". Brand-new type, so
    # (same as VoiceTake before it) it requires `slug` from day one.
    # `artwork` is the pointer back to the Artwork slot this take
    # belongs to, the same lightweight `{id: ...}` shape as VoiceTake's
    # `voice_line`. `approval_status` (draft/approved/rejected) mirrors
    # VoiceTake's own convention exactly. `generation` and `image` are
    # required structured blocks (provider/prompt metadata and the
    # actual produced file's format/dimensions) -- an ArtworkTake only
    # exists *because* generation happened, so both are mandatory from
    # creation, same reasoning as VoiceTake's `generation`/`audio`.
    "ArtworkTake": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "artwork",
        "approval_status",
        "generation",
        "image",
    ),
    # v0.70.0 -- "Book Composition Pipeline". All four brand-new
    # types, so (same as every production/pipeline type before them)
    # they require `slug` from day one. `book`/`scene`/`layout`/
    # `narration` are `{id: ...}` pointers, the same lightweight shape
    # every other pointer field in this Canon uses -- BookPage is
    # deliberately composition-only (see BookReferenceIntegrityValidator
    # for the fields it must NEVER contain: image_path, narration_text,
    # character_description, scene_description, html, css).
    "BookPage": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "book",
        "page_number",
        "scene",
        "layout",
        "narration",
    ),
    # v0.75.0 -- "Reel Composition Pipeline". Same "brand-new type
    # requires slug from day one" convention as BookPage above.
    # `book` is the one required pointer -- everything else about a
    # Reel's timeline is computed, not authored, so there is nothing
    # else to require here.
    "Reel": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "book",
    ),
    # `scene` is the pointer back to the Scene this illustration
    # requirement belongs to. `published_take` (a `{id: ...}` pointer
    # to an ArtworkTake) is deliberately NOT required -- a
    # SceneArtwork can exist as an unfulfilled requirement before any
    # take has been generated/approved/published for it, the same
    # draft-before-fulfilled shape Artwork's own `portrait_slot`
    # allows. BookMediaValidator (opt-in) is what actually enforces
    # "every scene has a *published* take" at compile-gate time.
    "SceneArtwork": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "scene",
        "category",
        "artwork_slot",
    ),
    # `approval_status` (draft/approved/rejected) mirrors Artwork/
    # VoiceLine's own convention -- whether *this specific narration*
    # is ready to be read on a published page, not whether the record
    # itself is canon.
    "Narration": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "scene",
        "text",
        "reading_level",
        "approval_status",
    ),
    # A layout is a reusable structural template (regions only, no
    # approval workflow of its own -- it's authored directly, not
    # generated, the same simple shape Location/Concept use).
    "PageLayout": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "template",
        "regions",
    ),
    # v0.78.0 -- "Workspace Foundation". Brand-new type, so (same
    # convention as every other brand-new type above) it requires
    # `slug` from day one. `owner_id` is deliberately a plain string,
    # not a `{id: ...}` pointer to some `User`/`Account` entity --
    # there is no user/identity Canon type yet (real multi-user
    # auth/ownership enforcement is explicitly out of scope for
    # v0.78.0 and deferred to the planned v0.81 "Permissions" release
    # (renumbered from v0.80 by v0.79.0's roadmap reorder -- see
    # docs/architecture/WORKSPACE_FOUNDATION.md); this release
    # assumes a single implicit owner and records who that is as
    # plain text.
    "Workspace": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "owner_id",
    ),
    # v0.78.0 -- "Workspace Foundation". Brand-new type, requires
    # `slug` from day one, same convention as Workspace above.
    # `workspace` is the one required pointer -- the same lightweight
    # `{id: ...}` shape Reel's `book` field uses -- since a Project's
    # only structural requirement is "belongs to exactly one
    # Workspace." `CrossReferenceIntegrityValidator` (v0.33.0, fully
    # generic over `PREFIX_BY_TYPE`) automatically enforces that this
    # pointer resolves to a real `Workspace` entity with no new
    # validator code needed -- see WORKSPACE_FOUNDATION.md.
    "Project": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "workspace",
    ),
    # v0.81.0 -- "Permission Foundation". `status` here stays "CANON"
    # like every other entity (`SemanticValidator` enforces that
    # canon-wide, and this release deliberately doesn't carve out an
    # exception) -- the active/inactive/suspended *account* lifecycle
    # this type actually needs lives in the separate `account_status`
    # field instead, so it never collides with the Canon-wide meaning
    # of `status`. No `email`/`display_name` in `name`/`slug` because
    # this is real personal data, not creative content -- `name` still
    # required (baseline convention) and set to `display_name`'s value
    # by the CLI, not duplicated as a second source of truth here.
    "User": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "email",
        "display_name",
        "account_status",
    ),
    # v0.81.0 -- "Permission Foundation". Same `status`-vs-lifecycle
    # split as User above: `status` stays "CANON", the active/revoked
    # membership lifecycle lives in `membership_status`. `user`/
    # `workspace` are bare-id references (not `{id: ...}` pointers) --
    # see this type's own registration comment in PREFIX_BY_TYPE above
    # for why.
    "WorkspaceMembership": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "user",
        "workspace",
        "role",
        "membership_status",
    ),
    # v0.84.0 -- "Animation Studio Foundation". Brand-new type, requires
    # `slug` from day one, same convention as every prior brand-new
    # type. `reel` is the one required pointer (the same lightweight
    # `{id: ...}` shape Reel's own `book` field uses) -- everything
    # else (camera_plan, transition_plan, caption, music, title_cards,
    # export_defaults) is optional, authored gradually in the Studio
    # exactly as the spec's Definition of Done describes ("reopen and
    # continue editing later").
    "AnimationDirection": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "reel",
    ),
    # v0.85.0 -- "Production Foundation". Brand-new type, requires
    # `slug` from day one, same convention as every prior brand-new
    # type. `book` is the one required pointer (the same lightweight
    # `{id: ...}` shape Reel's own `book` field and AnimationDirection's
    # own `reel` field use) -- a Production always roots at a Book, the
    # "Story" everything else is produced from. `reel` and
    # `animation_direction` are deliberately NOT required: most
    # Productions start with only a Story, and gain a Reel/
    # AnimationDirection reference only once those pipelines have
    # actually been run for it -- see resolve_production()'s own
    # NOT_STARTED handling in numeria_forge.production.resolver.
    "Production": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "book",
    ),
    # v0.94.0 -- "Governed Production Assets". Brand-new type, requires
    # `slug` from day one, same convention as every prior brand-new
    # type. `production` is the one required pointer (the same
    # lightweight `{id: ...}` shape Reel's own `book` field and
    # AnimationDirection's own `reel` field use). `asset_kind` is the
    # required closed-vocabulary field `ProductionAssetValidator`
    # checks against `assets.SUPPORTED_ASSET_KINDS`. `path`/`sha256`/
    # `size_bytes` are required together -- a `ProductionAsset` only
    # exists *because* a real file was verified on disk at recording
    # time, the same "only exists because generation happened" rule
    # VoiceTake's `generation`/`audio` and ArtworkTake's `generation`/
    # `image` blocks already established, applied here to a checksum
    # instead of a generation-provider block (a `ProductionAsset` has
    # no provider of its own -- the take/export that produced the
    # underlying file already recorded its own provenance; this type
    # only records *that a file exists and is verified*).
    # `source_action` is required (which governed handler produced
    # it); `source_job_id` is deliberately NOT required here even
    # though every real caller supplies it -- a `ProductionJob` is an
    # operational record (`var/`), never Canon, so this type must be
    # able to describe an asset even if the originating job record has
    # since been pruned. `state` is required (`lifecycle`/`current`) --
    # the whole point of this type is knowing which asset of a given
    # `asset_kind` is current, so that block is never optional.
    "ProductionAsset": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "production",
        "asset_kind",
        "path",
        "sha256",
        "size_bytes",
        "source_action",
        "state",
    ),
    # v1.1.0 -- "Artwork Style Bible Foundation". Brand-new type,
    # requires `slug` from day one, same convention as every prior
    # brand-new type. `style_family`/`color_palette`/`line_style`/
    # `lighting`/`rendering`/`camera` are the six governed visual
    # fields `resolve_style_bible()` reads and `StyleBibleValidator`
    # checks against closed vocabularies -- required from day one
    # since a Style Bible with any of these missing can't actually
    # govern anything. `target_age`/`humor`/`description` stay
    # optional enrichment, not structurally required to resolve a
    # style.
    "StyleBible": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "style_family",
        "color_palette",
        "line_style",
        "lighting",
        "rendering",
        "camera",
    ),
    # v1.2.0 -- "Character Appearance Bible". Brand-new type, requires
    # `slug` from day one, same convention as every prior brand-new
    # type. `character` is the one required pointer (the same
    # lightweight `{id: ...}` shape Artwork/VoiceLine's own `character`
    # field uses) -- a CharacterAppearance always belongs to exactly
    # one Character. `hair`/`eyes`/`face_shape`/`build`/`height`/
    # `skin_tone`/`smile`/`expression_range` are the eight governed
    # visual fields `resolve_character_appearance()` reads and
    # `CharacterAppearanceValidator` checks -- required from day one
    # since an Appearance Bible with any of these missing can't
    # actually govern a portrait yet. `accessories`/`forbidden`/
    # `description` stay optional enrichment, not structurally
    # required to resolve an appearance.
    "CharacterAppearance": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "character",
        "hair",
        "eyes",
        "face_shape",
        "build",
        "height",
        "skin_tone",
        "smile",
        "expression_range",
    ),
    # v1.3.0 -- "Composition Bible Foundation". Brand-new type,
    # requires `slug` from day one, same convention as every prior
    # brand-new type. `is_default` is required (not merely optional
    # enrichment) since it's the field the Foundation-wide default-
    # resolution precedence tier reads (`default_composition_bible_id()`)
    # -- a CompositionBible that hasn't declared whether it's the
    # default can't participate in that precedence at all. The twelve
    # `camera_distance` .. `horizon_position` fields plus
    # `depth_layers`/`target_use` are the governed composition fields
    # `resolve_composition_bible()` reads and `CompositionBibleValidator`
    # checks against the shared controlled vocabulary -- required from
    # day one since a Composition Bible with any of these missing
    # can't actually govern a composition yet. `description` stays
    # optional enrichment.
    "CompositionBible": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "is_default",
        "camera_distance",
        "camera_angle",
        "subject_placement",
        "reading_direction",
        "focus_strategy",
        "background_complexity",
        "foreground_density",
        "negative_space",
        "visual_emphasis",
        "page_orientation",
        "text_safe_area",
        "horizon_position",
        "depth_layers",
        "target_use",
    ),
    # v1.4.0 -- "Artwork Quality Gate Foundation". Brand-new type,
    # requires `slug` from day one, same convention as every prior
    # brand-new type. `is_default` is required for the same reason as
    # CompositionBible's own `is_default` above -- it's what
    # `default_artwork_quality_profile_id()` reads. `minimum_width`/
    # `minimum_height`/`allowed_formats` are the governed technical
    # floor `evaluate_artwork_take()` checks every take's own `image:`
    # block against; `require_style_bible`/`require_appearance_bible`/
    # `require_composition_bible`/`require_prompt_checksum`/
    # `require_output_checksum` are the governed provenance-
    # completeness flags it checks the take's own `generation:`/
    # `image:` blocks against. All ten are required from day one since
    # a quality profile with any of them missing can't actually gate
    # anything yet -- there is no optional enrichment field on this
    # type (unlike CompositionBible's `description`).
    "ArtworkQualityProfile": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "is_default",
        "minimum_width",
        "minimum_height",
        "allowed_formats",
        "require_style_bible",
        "require_appearance_bible",
        "require_composition_bible",
        "require_prompt_checksum",
        "require_output_checksum",
    ),
    # v1.5.0 -- "Character Reference Set Foundation". Brand-new type,
    # requires `slug` from day one, same convention as every prior
    # brand-new type. `character` is the one required pointer (the
    # same lightweight `{id: ...}` shape CharacterAppearance's own
    # `character` field uses) -- a CharacterReferenceSet always
    # belongs to exactly one Character. `is_active` is required (not
    # merely optional enrichment) since it's the field
    # `find_active_reference_set_for_character()` reads -- a reference
    # set that hasn't declared whether it's the active one can't
    # participate in that per-Character precedence at all. `references`
    # is the one governed list `resolve_character_reference_set()`
    # reads -- each entry a `{role, artwork_take_id}` pair -- required
    # from day one since a reference set with no references can't
    # govern anything yet. `description` stays optional enrichment.
    "CharacterReferenceSet": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "character",
        "is_active",
        "references",
    ),
    # v1.6.0 -- "Scene Planning Foundation". Brand-new type, requires
    # `slug` from day one, same convention as every prior brand-new
    # type. `book` is the one required pointer (the same lightweight
    # `{id: ...}` shape Reel/Production's own `book` field uses) --
    # every ScenePlan roots at exactly one Book. `sequence` (a plain
    # int, not a pointer) is required since it is the one field
    # `resolve_story_timeline()` sorts by -- a ScenePlan that hasn't
    # declared its position can't participate in a Story Timeline at
    # all. `purpose` is required for the same reason CompositionBible's
    # governed fields are required from day one: it is the one
    # narrative field guaranteed present even when no `scene` link
    # exists to fall back to (everything else -- `scene`, `summary`,
    # `characters`, `location`, `educational_objectives`, `concepts`,
    # `environment`, `required_outputs`, `transition`,
    # `estimated_duration_seconds`, `notes` -- stays optional
    # enrichment, resolved with a fallback to a linked Scene's own
    # fields by `resolve_scene_plan()` where one exists; see
    # docs/architecture/SCENE_PLANNING.md for the full fallback rule).
    "ScenePlan": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "book",
        "sequence",
        "purpose",
    ),
    # v1.16.0 -- "Character Identity Consistency for Production".
    # Brand-new type, requires `slug` from day one, same convention as
    # every prior brand-new type. `is_default` is required (not merely
    # optional enrichment) since it's the field
    # `default_continuity_profile_id()` reads. `thresholds` and
    # `policy` are required nested governed blocks -- `thresholds.pass`/
    # `thresholds.review` are the score cutoffs
    # `evaluate_character_identity()` rolls a result up against;
    # `policy.require_reference_set`/`policy.block_reel_publish_on_failure`/
    # `policy.allow_manual_override` are the governed flags Reel/
    # Production publication gating reads. `locked_traits` is the one
    # governed list `resolve_character_continuity_profile()` validates
    # against the existing Character Identity Lock Rule's own closed
    # vocabulary (`IDENTITY_DEFINING_FIELDS`/
    # `IDENTITY_DEFINING_DIVERSITY_FIELDS`) -- required from day one
    # since a continuity profile with no locked traits can't actually
    # evaluate anything yet, the same "all governed fields required
    # since day one" convention `ArtworkQualityProfile` already set.
    "CharacterContinuityProfile": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "is_default",
        "thresholds",
        "policy",
        "locked_traits",
    ),
    # v2.7.0 -- "Character DNA Studio". Brand-new type, requires
    # `slug` from day one, same convention as every prior brand-new
    # type. `character` is the one required pointer (the same
    # lightweight `{id: ...}` shape CharacterAppearance's own
    # `character` field uses) -- a CharacterDna record always
    # belongs to exactly one Character. Deliberately only flat
    # top-level keys are listed here, not the nested `identity.*`/
    # `biology.*`/`appearance.*`/`clothing.*`/`personality.*`
    # governed fields the PRD's own four DNA sections define --
    # `EntitySchemaValidator` (the consumer of this dict) only ever
    # checks flat top-level keys at entity-load time, so completeness
    # of the *nested* governed fields is deferred entirely to
    # `resolve_character_dna()` (structural gate) and
    # `character_dna.workflow.validate_for_approval()` /
    # `CharacterDnaValidator` (semantic/governance diagnostics) --
    # the same "governed floor required at load-time, everything
    # else optional enrichment" split every Bible-pattern type in
    # this table already follows, just drawn at a different layer
    # because CharacterDna's own governed content is nested rather
    # than flat.
    "CharacterDna": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "character",
    ),
    # v3.1.0 -- "Galaxy Canon System". Brand-new type, requires
    # `slug` from day one, same convention as every prior brand-new
    # type -- `slug` here is the galaxy's frontend-facing identity
    # (`UniverseGalaxyKey`, e.g. "calculus"), guaranteed stable
    # forever per the PRD's own "IDs remain stable" acceptance
    # criterion. `display_name`/`description`/`branch` are the
    # PRD's own governed identity fields; `visual_identity`/
    # `camera_anchor`/`default_zoom` are nested blocks (only the
    # flat top-level key is checked here -- nested completeness is
    # `resolve_galaxy()`'s/`GalaxyValidator`'s job, the same split
    # `CharacterDna` above already follows for its own nested
    # blocks). `constellations`/`future_expansion` are lists,
    # required-present (may be empty) so every Galaxy record has a
    # place to grow into rather than needing a schema change later.
    "Galaxy": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "display_name",
        "description",
        "branch",
        "visual_identity",
        "camera_anchor",
        "default_zoom",
        "created",
        # NOTE: "constellations" and "future_expansion" are deliberately
        # excluded here even though the PRD lists them as Canon Fields.
        # EntitySchemaValidator (canon.schema) treats an empty list `[]`
        # the same as a missing field -- but both of these are legitimately
        # empty for most galaxies (no constellations discovered yet, no
        # planned expansion for the 7 pre-existing galaxies). Both keys
        # are still always present on every real Galaxy entity.yaml (see
        # knowledge/galaxies/), just not enforced as "required" in the
        # non-empty sense this validator applies to every other field.
    ),
    # v3.2.0 -- "Constellation Framework". Brand-new type, requires
    # `slug` from day one, same convention as every prior brand-new
    # type. `galaxy` is the pointer back to the parent Galaxy's own
    # `slug` -- required-present here (structural floor); whether it
    # actually matches a real Galaxy is `ConstellationValidator`'s
    # `constellation.orphaned-galaxy` check, not this schema gate.
    # `camera_anchor` is a nested block (only the flat top-level key
    # is checked here, same split every nested-block field in this
    # table already follows). `themes` is deliberately excluded here
    # for the same `EntitySchemaValidator` empty-list reason
    # `Galaxy`'s own `constellations`/`future_expansion` are excluded
    # above -- it is legitimately empty for a freshly-authored
    # Constellation and is still always present on every real
    # Constellation entity.yaml.
    "Constellation": (
        "id",
        "name",
        "type",
        "status",
        "version",
        "slug",
        "galaxy",
        "display_name",
        "description",
        "camera_anchor",
        "created",
    ),
    # v3.4.0 -- "Task 5: Future Civilization Framework". Six brand-new
    # reservations (see PREFIX_BY_TYPE's own comment above for the
    # full rationale and the two nouns -- Book, Mentor -- that need no
    # reservation at all). Each requires only the same minimal shape
    # every brand-new type starts with: `slug` (Canon Law #1) plus
    # `galaxy`, the pointer back to the one Galaxy this record will
    # belong to, identical to `Constellation.galaxy` immediately
    # above. No other field is required -- deliberately, so this
    # stays a pure reservation and not a schema guess at content no
    # one has authored yet.
    "City": ("id", "name", "type", "status", "version", "slug", "galaxy"),
    "Academy": ("id", "name", "type", "status", "version", "slug", "galaxy"),
    "Observatory": ("id", "name", "type", "status", "version", "slug", "galaxy"),
    "Library": ("id", "name", "type", "status", "version", "slug", "galaxy"),
    "Quest": ("id", "name", "type", "status", "version", "slug", "galaxy"),
    "Curriculum": ("id", "name", "type", "status", "version", "slug", "galaxy"),
}

# Fields required of every non-relationship entity, regardless of type.
# `EntitySchemaValidator` falls back to this for any entity type not
# listed in `REQUIRED_FIELDS_BY_TYPE` above, so schema validation covers
# every canon object rather than silently skipping unmodeled types.
BASELINE_REQUIRED_FIELDS: tuple[str, ...] = ("id", "type", "status", "version")
