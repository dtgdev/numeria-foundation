"""The Canon Validator Registry (v0.21.0 -- completing "Canon Validator").

Replaces a single hardcoded factory function with a real registry:
every validator is registered once, alongside a `ValidatorDescriptor`
describing its category, whether it runs by default, and what it's
conceptually downstream of. `forge validate` and `ValidateCanonStage`
already only ever asked `CanonValidationRunner`/themselves for "the
default validator set" via `create_default_canon_validators()` -- they
never depended on *how* that set was assembled. So this is additive at
every call site: `create_default_canon_validators()` still exists, now
returns sixteen validators (the fifteen from v0.21.0's initial pass
plus `StoryValidator`, promoted from opt-in below) in the same
pipeline-shaped order as before, and is now implemented as
`build_default_registry().active_pipeline()` instead of a literal
tuple.

v0.33.0 ("Validation Hardening") adds four more --
`CrossReferenceIntegrityValidator`, `CrossBookConsistencyValidator`,
`CharacterLifecycleValidator`, `DuplicateConceptValidator` -- bringing
the default set to twenty. See
`docs/architecture/VALIDATION_HARDENING.md` for what each one checks
and why.

v0.80.0 ("Project References") adds one more -- `ProjectReferenceValidator`
-- bringing the default set to twenty-one. See
`docs/architecture/PROJECT_REFERENCES.md`.

v0.81.0 ("Permission Foundation") adds one more -- `MembershipValidator`
-- bringing the default set to twenty-two. See
`docs/architecture/PERMISSIONS.md`.

Not named `ValidatorRegistry`: `numeria_forge.domain.validators.registry`
already defines a class with that exact name, for a completely
unrelated, pre-existing "Forge extensions" concept (plain
string-message validators, not Canon validators). Reusing the name
here would collide with that import surface and confuse the two
systems, which share no code and answer different questions ("is this
Canon valid" vs. "does this Forge extension's own check pass").
"""

from __future__ import annotations

from dataclasses import dataclass

from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.descriptor import ValidatorDescriptor


class DuplicateValidatorIdError(ValueError):
    """Raised when two descriptors are registered under the same `id`."""


@dataclass(frozen=True, slots=True)
class CanonValidatorRegistry:
    """Holds every known `ValidatorDescriptor` and assembles pipelines
    from them. Immutable once built (`register` returns a *new*
    registry rather than mutating in place) -- consistent with every
    other Canon-adjacent value type in this codebase
    (`Canon`/`SemanticGraph`/`RelationshipOntology` are all read-only
    views, not accumulators)."""

    _descriptors: tuple[ValidatorDescriptor, ...] = ()

    def register(self, descriptor: ValidatorDescriptor) -> "CanonValidatorRegistry":
        if any(d.id == descriptor.id for d in self._descriptors):
            raise DuplicateValidatorIdError(
                f"a validator with id '{descriptor.id}' is already registered"
            )

        return CanonValidatorRegistry(self._descriptors + (descriptor,))

    def descriptors(self) -> tuple[ValidatorDescriptor, ...]:
        return self._descriptors

    def get(self, validator_id: str) -> ValidatorDescriptor | None:
        return next((d for d in self._descriptors if d.id == validator_id), None)

    def by_category(self, category: str) -> tuple[ValidatorDescriptor, ...]:
        return tuple(d for d in self._descriptors if d.category == category)

    def active_pipeline(
        self,
        *,
        include: frozenset[str] | None = None,
        exclude: frozenset[str] | None = None,
    ) -> tuple[CanonValidator, ...]:
        """Build the validator instances that should actually run.

        Selection: every `default_enabled` descriptor, plus anything
        named in `include` (letting a caller opt a non-default
        validator into one specific run without making it default for
        everyone), minus anything named in `exclude`.

        Ordering: a stable topological sort over `dependencies` --
        stable in the sense that when two descriptors have no
        ordering constraint between them, they keep their relative
        *registration* order, so `build_default_registry()`'s existing
        pipeline-shaped registration order (structural, then
        educational, then creative) is preserved exactly as before
        this registry existed, for every currently-registered
        validator (none of which declare a real `dependencies` entry
        today -- see `ValidatorDescriptor.dependencies`'s docstring).
        A dependency naming a validator that isn't in the selected set
        (excluded, or never registered) is ignored rather than raising
        -- an ordering hint about a validator that isn't running has
        nothing to order against.
        """

        selected: dict[str, ValidatorDescriptor] = {
            d.id: d
            for d in self._descriptors
            if d.default_enabled or (include is not None and d.id in include)
        }

        if exclude:
            for validator_id in exclude:
                selected.pop(validator_id, None)

        ordered_ids = _stable_topological_order(
            [d.id for d in self._descriptors if d.id in selected],
            {
                d.id: tuple(dep for dep in d.dependencies if dep in selected)
                for d in selected.values()
            },
        )

        return tuple(selected[validator_id].build() for validator_id in ordered_ids)


def _stable_topological_order(
    ids_in_registration_order: list[str], dependencies: dict[str, tuple[str, ...]]
) -> tuple[str, ...]:
    """Kahn's algorithm, breaking ties by registration order (the
    order `ids_in_registration_order` is already in) rather than an
    arbitrary one -- so a set of descriptors with no dependencies
    between them (true of every validator registered today) comes out
    in exactly the order they were registered in, matching this
    module's pipeline-shaped registration order and every existing
    test/doc that was written assuming that order.
    """

    remaining_dependencies = {
        validator_id: set(dependencies.get(validator_id, ()))
        for validator_id in ids_in_registration_order
    }
    ordered: list[str] = []

    while remaining_dependencies:
        ready = [
            validator_id
            for validator_id in ids_in_registration_order
            if validator_id in remaining_dependencies
            and not remaining_dependencies[validator_id]
        ]

        if not ready:
            # A real cycle in `dependencies` -- fall back to whatever
            # registration order is left rather than raising, so one
            # malformed descriptor can't take down the entire
            # validation engine. (No shipped descriptor triggers this
            # today.)
            ready = list(remaining_dependencies)

        for validator_id in ready:
            ordered.append(validator_id)
            del remaining_dependencies[validator_id]

        for remaining in remaining_dependencies.values():
            remaining.difference_update(ready)

    return tuple(ordered)


def build_default_registry() -> CanonValidatorRegistry:
    """The registry Forge ships with: twenty-two validators (the
    sixteen from v0.21.0/v0.32.0 -- fifteen from v0.21.0's initial
    "Canon Validator" pass, plus `StoryValidator`, previously opt-in,
    promoted to `default_enabled` -- plus four more added in v0.33.0's
    "Validation Hardening" pass, plus `ProjectReferenceValidator` from
    v0.80.0's "Project References"). See
    `docs/architecture/CANON_VALIDATOR.md` for the category reasoning,
    `docs/architecture/VALIDATION_HARDENING.md` for the v0.33.0
    additions, and `docs/architecture/PROJECT_REFERENCES.md` for the
    v0.80.0 addition.
    """

    from numeria_forge.domain.canon.validation.canon_law import CanonLawValidator
    from numeria_forge.domain.canon.validation.canon_rules import CanonRulesValidator
    from numeria_forge.domain.canon.validation.character_lifecycle import (
        CharacterLifecycleValidator,
    )
    from numeria_forge.domain.canon.validation.cross_book_consistency import (
        CrossBookConsistencyValidator,
    )
    from numeria_forge.domain.canon.validation.cross_reference_integrity import (
        CrossReferenceIntegrityValidator,
    )
    from numeria_forge.domain.canon.validation.duplicate_concept import (
        DuplicateConceptValidator,
    )
    from numeria_forge.domain.canon.validation.duplicate_id import DuplicateIdValidator
    from numeria_forge.domain.canon.validation.duplicate_slug import (
        DuplicateSlugValidator,
    )
    from numeria_forge.domain.canon.validation.entity_schema import (
        EntitySchemaValidator,
    )
    from numeria_forge.domain.canon.validation.id_only_reference import (
        IdOnlyReferenceValidator,
    )
    from numeria_forge.domain.canon.validation.identity import IdentityValidator
    from numeria_forge.domain.canon.validation.illustration import IllustrationValidator
    from numeria_forge.domain.canon.validation.load_integrity import (
        LoadIntegrityValidator,
    )
    from numeria_forge.domain.canon.validation.artwork import ArtworkValidator
    from numeria_forge.domain.canon.validation.voice import VoiceValidator
    from numeria_forge.domain.canon.validation.voice_generation import (
        VoiceGenerationValidator,
    )
    from numeria_forge.domain.canon.validation.artwork_generation import (
        ArtworkGenerationValidator,
    )
    from numeria_forge.domain.canon.validation.style_bible import (
        StyleBibleValidator,
    )
    from numeria_forge.domain.canon.validation.character_appearance import (
        CharacterAppearanceValidator,
    )
    from numeria_forge.domain.canon.validation.character_dna import (
        CharacterDnaValidator,
    )
    from numeria_forge.domain.canon.validation.galaxy import GalaxyValidator
    from numeria_forge.domain.canon.validation.constellation import (
        ConstellationValidator,
    )
    from numeria_forge.domain.canon.validation.character_identity_lock import (
        CharacterIdentityLockValidator,
    )
    from numeria_forge.domain.canon.validation.story_character_participation import (
        StoryCharacterParticipationValidator,
    )
    from numeria_forge.domain.canon.validation.composition_bible import (
        CompositionBibleValidator,
    )
    from numeria_forge.domain.canon.validation.artwork_quality_profile import (
        ArtworkQualityProfileValidator,
    )
    from numeria_forge.domain.canon.validation.character_reference_set import (
        CharacterReferenceSetValidator,
    )
    from numeria_forge.domain.canon.validation.scene_plan import (
        ScenePlanValidator,
    )
    from numeria_forge.domain.canon.validation.education import (
        EducationalCompletenessValidator,
    )
    from numeria_forge.domain.canon.validation.discovery import (
        StoryDiscoveryValidator,
    )
    from numeria_forge.domain.canon.validation.world import (
        LivingPlaceValidator,
    )
    from numeria_forge.domain.canon.validation.hero_identity import (
        HeroIdentityValidator,
    )
    from numeria_forge.domain.canon.validation.presence import (
        CharacterPresenceValidator,
    )
    from numeria_forge.domain.canon.validation.character_continuity_profile import (
        CharacterContinuityProfileValidator,
    )
    from numeria_forge.domain.canon.validation.book_composition import (
        BookCompositionValidator,
        BookLayoutValidator,
        BookMediaValidator,
        BookNarrationValidator,
        BookNarrationVoiceValidator,
        BookReferenceIntegrityValidator,
    )
    from numeria_forge.domain.canon.validation.production_planning import (
        ProductionPlanningValidator,
    )
    from numeria_forge.domain.canon.validation.production_assets import (
        ProductionAssetValidator,
    )
    from numeria_forge.domain.canon.validation.production_pipeline import (
        ProductionPipelineValidator,
    )
    from numeria_forge.domain.canon.validation.permissions import (
        MembershipValidator,
    )
    from numeria_forge.domain.canon.validation.project_reference import (
        ProjectReferenceValidator,
    )
    from numeria_forge.domain.canon.validation.relationships import (
        RelationshipValidator,
    )
    from numeria_forge.domain.canon.validation.semantic import SemanticValidator
    from numeria_forge.lessons.validator import LessonValidator
    from numeria_forge.semantics.learning_path_validator import LearningPathValidator
    from numeria_forge.semantics.orphan_validator import OrphanedEntityValidator
    from numeria_forge.semantics.story_validator import StoryValidator
    from numeria_forge.semantics.validator import DependencyGraphValidator

    registry = CanonValidatorRegistry()

    structural = (
        ("canon.load-integrity", "Load Integrity", LoadIntegrityValidator),
        ("canon.duplicate-id", "Duplicate ID", DuplicateIdValidator),
        ("canon.schema", "Entity Schema", EntitySchemaValidator),
        ("canon.identity", "Identity", IdentityValidator),
        ("canon.law-1-identity-agreement", "Canon Law #1 Agreement", CanonLawValidator),
        ("canon.duplicate-slug", "Duplicate Slug", DuplicateSlugValidator),
        (
            "canon.law-3-id-only-references",
            "Canon Law #3 References",
            IdOnlyReferenceValidator,
        ),
        ("canon.relationships", "Relationship Integrity", RelationshipValidator),
        ("canon.business-rules", "Business Rules", CanonRulesValidator),
        ("canon.semantic", "Semantic Rules", SemanticValidator),
        (
            "canon.cross-reference-integrity",
            "Cross-Reference Integrity",
            CrossReferenceIntegrityValidator,
        ),
        (
            "canon.cross-book-consistency",
            "Cross-Book Consistency",
            CrossBookConsistencyValidator,
        ),
    )

    for validator_id, name, validator_class in structural:
        registry = registry.register(
            ValidatorDescriptor(
                id=validator_id,
                name=name,
                category="structural",
                factory=validator_class,
            )
        )

    # v0.80.0 -- "Project References": registered separately from the
    # `structural` tuple above (rather than folded into it) so it can
    # declare `dependencies=("canon.relationships",)` -- it inspects
    # PROJECT_REFERENCES relationship entities and only makes sense to
    # run once basic relationship shape/existence has already been
    # confirmed. The plain 3-tuple loop above has no per-entry way to
    # express that.
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.project-reference",
            name="Project Reference Integrity",
            category="structural",
            factory=ProjectReferenceValidator,
            dependencies=("canon.relationships",),
        )
    )

    # v0.81.0 -- "Permission Foundation": same reasoning as
    # canon.project-reference above -- depends on
    # canon.cross-reference-integrity since that validator already
    # confirms every `user`/`workspace` bare-id field resolves to a
    # real, correctly-typed entity; this one only adds the
    # authorization-specific checks on top (recognized role, no
    # duplicate active memberships, no orphaned-inactive-user
    # memberships, every membership-enabled Workspace keeps an active
    # Owner).
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.permissions",
            name="Membership Integrity",
            category="structural",
            factory=MembershipValidator,
            dependencies=("canon.cross-reference-integrity",),
        )
    )

    educational = (
        (
            "canon.semantics.dependency-cycle",
            "Dependency Graph",
            DependencyGraphValidator,
        ),
        (
            "canon.semantics.orphaned-entity",
            "Orphaned Entity",
            OrphanedEntityValidator,
        ),
        (
            "canon.semantics.invalid-learning-path",
            "Learning Path",
            LearningPathValidator,
        ),
        ("canon.lessons.orphan", "Lesson Dependency", LessonValidator),
    )

    for validator_id, name, validator_class in educational:
        registry = registry.register(
            ValidatorDescriptor(
                id=validator_id,
                name=name,
                category="educational",
                factory=validator_class,
            )
        )

    creative = (
        ("canon.illustration.missing", "Illustration", IllustrationValidator),
        ("canon.semantics.story-structure", "Story Structure", StoryValidator),
        (
            "canon.character-lifecycle",
            "Character Lifecycle",
            CharacterLifecycleValidator,
        ),
        (
            "canon.duplicate-concept",
            "Duplicate Concept",
            DuplicateConceptValidator,
        ),
    )

    for validator_id, name, validator_class in creative:
        registry = registry.register(
            ValidatorDescriptor(
                id=validator_id,
                name=name,
                category="creative",
                factory=validator_class,
            )
        )

    # v0.48.0 -- "Production Planning Canon". Opt-in (`default_enabled=
    # False`), not part of the twenty-validator default set: today only
    # Scene 1's proof-of-concept content exists, and every other Scene
    # has zero Shots/Pages/Sequences, which this validator has nothing
    # to say about either way (it only flags Shots/Pages/Sequences that
    # *exist* and are missing their graph edge -- it never requires a
    # Scene to have any). Promote to `default_enabled=True` once
    # Production Planning content covers more than one scene, the same
    # promotion `StoryValidator` itself got in v0.21.0's follow-up pass.
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.production-planning.orphaned",
            name="Production Planning",
            category="creative",
            factory=ProductionPlanningValidator,
            default_enabled=False,
        )
    )

    # v0.52.0 -- "Artwork Pipeline Foundation". Same opt-in reasoning
    # as Production Planning above: only a handful of proof-of-concept
    # characters have any Artwork yet, so a missing edge or an
    # unapproved portrait can't be build-blocking today. Promote once
    # Artwork content covers more than a handful of characters.
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.artwork.orphaned",
            name="Artwork",
            category="creative",
            factory=ArtworkValidator,
            default_enabled=False,
        )
    )

    # v0.61.0 -- "Character Voice Canon". Same opt-in reasoning as
    # Artwork above -- today only Detective Derivative has any Voice
    # Canon content at all, so a missing edge or an unapproved line
    # slot can't be build-blocking. Promote once Voice content covers
    # more than a handful of characters.
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.voice.orphaned",
            name="Voice",
            category="creative",
            factory=VoiceValidator,
            default_enabled=False,
        )
    )

    # v0.64.0 -- "Voice Generation Pipeline". Same opt-in reasoning as
    # Voice above, one layer down: checks the generate/review/approve/
    # publish *state* of VoiceTake records (ambiguous published take,
    # unapproved publish, missing audio file, failed-validation
    # publish) rather than VoiceLine orphan/slot/completeness, which
    # `VoiceValidator` already covers. Promote once take generation
    # covers more than a handful of proof-of-concept lines.
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.voice-generation.ambiguous-published-take",
            name="Voice Generation",
            category="creative",
            factory=VoiceGenerationValidator,
            default_enabled=False,
        )
    )

    # v0.67.0 -- "Artwork Generation Pipeline". Same opt-in reasoning
    # as Voice Generation above, applied to ArtworkTake: checks the
    # generate/review/approve/publish *state* of ArtworkTake records
    # (ambiguous published take, unapproved publish, missing image
    # file, failed-validation publish) rather than Artwork orphan/
    # slot/completeness, which `ArtworkValidator` already covers.
    # Promote once take generation covers more than a handful of
    # proof-of-concept slots.
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.artwork-generation.ambiguous-published-take",
            name="Artwork Generation",
            category="creative",
            factory=ArtworkGenerationValidator,
            default_enabled=False,
        )
    )

    # v1.1.0 -- "Artwork Style Bible Foundation". Checks the semantic
    # governance quality of `StyleBible` records (missing governed
    # field, unrecognized vocabulary, invalid/duplicated palette
    # color) -- independent of `resolve_style_bible()`'s own, stricter
    # structural gate (see that module's own docstring for the split).
    # Opt-in, same reasoning as Artwork/Voice Generation above:
    # promote once more than the one proof-of-concept Style Bible
    # exists.
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.style-bible.unrecognized-vocabulary",
            name="Style Bible",
            category="creative",
            factory=StyleBibleValidator,
            default_enabled=False,
        )
    )

    # v1.2.0 -- "Character Appearance Bible". Checks the semantic
    # governance quality of `CharacterAppearance` records (missing
    # governed field, unrecognized `height` category, duplicated
    # accessories/forbidden-trait entry) -- independent of
    # `resolve_character_appearance()`'s own, stricter structural gate
    # (see that module's own docstring for the split). Opt-in, same
    # reasoning as StyleBible above: promote once more than the one
    # proof-of-concept Appearance Bible exists.
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.character-appearance.unrecognized-height",
            name="Character Appearance",
            category="creative",
            factory=CharacterAppearanceValidator,
            default_enabled=False,
        )
    )

    # v1.6.8 -- "Character Diversity Attributes". Enforces the
    # Character Identity Lock Rule: once a `publish_take()` call has
    # locked a `CharacterAppearance`'s identity-defining fields (see
    # `numeria_forge.appearance.identity_lock`), any later edit to
    # those fields that changes their checksum is an ERROR, not a
    # WARNING -- the one deliberate severity difference from every
    # other CharacterAppearance/Bible validator in this registry.
    # Still opt-in for the same reason every brand-new validator
    # starts opt-in: today only one proof-of-concept identity has ever
    # been locked.
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.character-appearance.identity-lock-violation",
            name="Character Identity Lock",
            category="creative",
            factory=CharacterIdentityLockValidator,
            default_enabled=False,
        )
    )

    # v1.7.0 -- "Canon-Governed Character-Scene Selection". Flags any
    # Scene with zero incoming `FEATURES_CHARACTER` relationships --
    # the exact relationship `KnowledgeQuery.scenes_for_character()`
    # walks to resolve the Artwork Studio's Character-scoped Scene
    # picker and `artwork.pipeline.generate_take()`'s own
    # character/scene-plan enforcement. A Scene with no participation
    # data isn't invalid Canon, just incomplete -- no Character can be
    # filtered to it yet -- so this is WARNING severity, not ERROR,
    # per the requirement spec's own compatibility guidance. Opt-in,
    # same as every brand-new validator here, though it produces zero
    # diagnostics against the real Foundation today: all 18 real
    # Scenes already carry complete `FEATURES_CHARACTER` data.
    registry = registry.register(
        ValidatorDescriptor(
            id="story.character-participation-missing",
            name="Story Character Participation",
            category="narrative",
            factory=StoryCharacterParticipationValidator,
            default_enabled=False,
        )
    )

    # v1.3.0 -- "Composition Bible Foundation". Checks the semantic
    # governance quality of `CompositionBible` records (unrecognized
    # controlled-vocabulary value, invalid/ambiguous default
    # configuration, invalid depth-layer ordering, empty/unsupported
    # `target_use`, incompatible text-safe-area/page-orientation
    # pairing) plus cross-entity `ArtworkTake` provenance checks
    # (dangling `composition_bible_id` reference, a Composition Bible
    # used by a take kind it doesn't declare support for) --
    # independent of `resolve_composition_bible()`'s own, stricter
    # structural gate (see that module's own docstring for the
    # split). Opt-in, same reasoning as StyleBible/CharacterAppearance
    # above: promote once more than the one proof-of-concept
    # Composition Bible exists.
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.composition-bible.governance",
            name="Composition Bible",
            category="creative",
            factory=CompositionBibleValidator,
            default_enabled=False,
        )
    )

    # v1.4.0 -- "Artwork Quality Gate Foundation". Checks the semantic
    # governance quality of `ArtworkQualityProfile` records (missing
    # name, invalid/ambiguous default configuration, a non-positive
    # governed minimum dimension, an empty/unrecognized
    # `allowed_formats` entry, a non-boolean `require_*` flag) plus a
    # cross-entity `ArtworkTake` provenance check (dangling
    # `quality.quality_profile_id` reference) -- independent of
    # `resolve_artwork_quality_profile()`'s own, stricter structural
    # gate (see that module's own docstring for the split). Opt-in,
    # same reasoning as every other brand-new-type validator above:
    # promote once more than the one proof-of-concept Quality Profile
    # exists.
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.quality-profile.governance",
            name="Artwork Quality Profile",
            category="production",
            factory=ArtworkQualityProfileValidator,
            default_enabled=False,
        )
    )

    # v1.5.0 -- "Character Reference Set Foundation". Checks the
    # semantic governance quality of `CharacterReferenceSet` records
    # (missing name, invalid/ambiguous per-Character `is_active`
    # configuration, a duplicated or unrecognized `role`, a missing
    # recommended role) plus two cross-entity checks (a reference
    # pointing at an unpublished ArtworkTake, a reference pointing at
    # an ArtworkTake that doesn't exist at all) -- independent of
    # `resolve_character_reference_set()`'s own, stricter structural
    # gate (see that module's own docstring for the split). Opt-in,
    # same reasoning as every other brand-new-type validator above:
    # promote once more than the one proof-of-concept reference set
    # exists.
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.reference-set.governance",
            name="Character Reference Set",
            category="creative",
            factory=CharacterReferenceSetValidator,
            default_enabled=False,
        )
    )

    # v1.6.0 -- "Scene Planning Foundation". Checks the semantic
    # governance quality of `ScenePlan` records (missing name, blank
    # purpose, an unrecognized `transition`, no `required_outputs`
    # declared or one outside this Foundation's own vocabulary, zero
    # participants even after the linked Scene's own `participants`
    # are considered, a `scene` pointer that doesn't resolve) plus one
    # cross-entity, per-Book check (two ScenePlans sharing one
    # `sequence`) -- independent of `resolve_scene_plan()`'s/
    # `resolve_story_timeline()`'s own, stricter structural gate (see
    # that module's own docstring for the split). Opt-in, same
    # reasoning as every other brand-new-type validator above: promote
    # once more than the one proof-of-concept Story Timeline exists.
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.scene-plan.governance",
            name="Scene Plan",
            category="creative",
            factory=ScenePlanValidator,
            default_enabled=False,
        )
    )

    # v4.31.0 -- "Story Intelligence & Educational Authoring". Checks
    # Chapter Learning Model completeness across every CANON Book's
    # Scenes (learning block: mathematical_focus / learning_objective /
    # misconception / vocabulary; atmosphere; resolvable location) plus
    # Book-level educational_concepts and target_age. Deterministic
    # completeness, never critique: every finding names exactly the
    # missing Canon field and file. Opt-in, same reasoning as every
    # other brand-new-model validator above: promote once the existing
    # back-catalogue (Books 1-4's Scenes) has been authored up to the
    # model the Vector book now demonstrates.
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.education.completeness",
            name="Educational Completeness",
            category="creative",
            factory=EducationalCompletenessValidator,
            default_enabled=False,
        )
    )

    # v4.32.0 -- "Story Discovery & Emotional Engagement". Every
    # published Book must carry its narrative identity (story_hook,
    # genre, governed mood, primary hero, concepts) for discovery
    # surfaces to lead with the mystery instead of the metadata.
    # Opt-in like its siblings; unlike most, it already reports 0
    # findings against today's fully-authored shelf.
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.story-discovery",
            name="Story Discovery",
            category="creative",
            factory=StoryDiscoveryValidator,
            default_enabled=False,
        )
    )

    # v4.33.0 -- "Character Presence & Living Universe". Every
    # published Character carries a governed presence block (greeting,
    # signature_phrase, motto, core_belief) plus the existing voice
    # block -- authored Canon the Living Universe surfaces resolve
    # from, never generated. Opt-in; ships green (19/19 voiced heroes
    # authored this release).
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.character-presence",
            name="Character Presence",
            category="creative",
            factory=CharacterPresenceValidator,
            default_enabled=False,
        )
    )

    # v4.34.0 -- "The Living Mathematical World". Published Locations
    # must carry the governed Living Place identity (story hook,
    # educational meaning, landmark, atmosphere, history, presence
    # greeting, resident hero, primary concepts) that the world
    # surfaces resolve from. World knowledge belongs in Canon, not
    # prompts. Opt-in; ships green (all 5 Locations authored this
    # release).
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.living-place",
            name="Living Place",
            category="creative",
            factory=LivingPlaceValidator,
            default_enabled=False,
        )
    )

    # v4.39.0 -- "Hero Identity Studio". Published Characters must
    # carry the governed identity (title, role, age_range within the
    # vocabulary, REPRESENTED_BY concept, Location home). Opt-in; does
    # NOT ship green -- age_range is new and unauthored, so the
    # findings are the honest authoring backlog (PRD migration rule:
    # no guessed values).
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.hero-identity",
            name="Hero Identity",
            category="creative",
            factory=HeroIdentityValidator,
            default_enabled=False,
        )
    )

    # v1.16.0 -- "Character Identity Consistency for Production". Checks
    # the semantic governance quality of `CharacterContinuityProfile`
    # records (missing name, invalid/ambiguous default configuration,
    # a non-numeric/out-of-range/inverted score threshold, an
    # implausibly narrow needs_review band, a locked_traits entry
    # outside the existing Character Identity Lock Rule's own
    # vocabulary, a non-boolean policy flag) plus one cross-entity
    # `ArtworkTake` provenance check (dangling
    # `identity_evaluation.continuity_profile_id` reference) --
    # independent of `resolve_character_continuity_profile()`'s own,
    # stricter structural gate (see that module's own docstring for
    # the split). Opt-in, same reasoning as every other brand-new-type
    # validator above: promote once more than the one proof-of-concept
    # Continuity Profile exists.
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.continuity-profile.governance",
            name="Character Continuity Profile",
            category="production",
            factory=CharacterContinuityProfileValidator,
            default_enabled=False,
        )
    )

    # v0.70.0 -- "Book Composition Pipeline". Same opt-in, WARNING-
    # severity reasoning as Voice/Artwork Generation above: these five
    # check the composition-time *state* of BookPage/SceneArtwork/
    # Narration/PageLayout records (dangling page_ids, non-contiguous
    # page numbers, unpublished/unapproved illustrations, incomplete
    # narration text, unregistered layout templates, embedded content
    # that should have been a reference) independently of whether any
    # given Book has actually been compiled yet. Promote once book
    # authoring covers more than the proof-of-concept title.
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.book-composition.integrity",
            name="Book Composition",
            category="structural",
            factory=BookCompositionValidator,
            default_enabled=False,
        )
    )
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.book-media.unpublished-artwork",
            name="Book Media",
            category="creative",
            factory=BookMediaValidator,
            default_enabled=False,
        )
    )
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.book-narration.incomplete",
            name="Book Narration",
            category="creative",
            factory=BookNarrationValidator,
            default_enabled=False,
        )
    )
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.book-layout.invalid-template",
            name="Book Layout",
            category="structural",
            factory=BookLayoutValidator,
            default_enabled=False,
        )
    )
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.book-reference-integrity.embedded-content",
            name="Book Reference Integrity",
            category="structural",
            factory=BookReferenceIntegrityValidator,
            default_enabled=False,
        )
    )

    # v0.73.0 -- "Narrated Reel". Same opt-in, WARNING-severity,
    # advisory reasoning as the five Book Composition validators
    # above, one media type over: checks narration-purposed VoiceLine
    # -> VoiceTake completeness (unpublished/unapproved/missing audio
    # file) independently of whether any given Book has been compiled
    # yet. `MAY_HAVE_VOICE_LINE` is optional by design (a printed book
    # doesn't need read-along audio), so this never blocks a compile
    # -- it only flags what's missing when audio *was* attempted.
    # Promote once narration voice content covers more than the
    # proof-of-concept book.
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.book-narration-voice.unpublished-audio",
            name="Book Narration Voice",
            category="creative",
            factory=BookNarrationVoiceValidator,
            default_enabled=False,
        )
    )

    # v0.94.0 -- "Governed Production Assets". Same opt-in, WARNING-
    # severity reasoning as every other production-pipeline-state
    # validator above: checks recorded-ProductionAsset integrity
    # (missing/mismatched file, ambiguous current asset, dangling
    # production/derived_from pointers) rather than authoring
    # completeness. Promote once asset recording covers more than a
    # handful of proof-of-concept assets.
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.production-assets.ambiguous-current-asset",
            name="Production Assets",
            category="creative",
            factory=ProductionAssetValidator,
            default_enabled=False,
        )
    )

    # v2.7.0 -- "Character DNA Studio". Checks the semantic
    # governance quality of `CharacterDna` records (missing
    # governed field, unrecognized species/gender/ethnicity/
    # age-category value, multiple CANON defaults for the same
    # Character, orphaned revision pointer, duplicated Clothing
    # list entry) -- independent of `resolve_character_dna()`'s own,
    # stricter structural gate (see that module's own docstring for
    # the split). Opt-in, same reasoning as every brand-new Bible-
    # pattern validator above: promote once more than the one
    # proof-of-concept DNA record exists.
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.character-dna.unrecognized-biology-value",
            name="Character DNA",
            category="creative",
            factory=CharacterDnaValidator,
            default_enabled=False,
        )
    )

    # v3.1.0 -- "Task 2: Galaxy Canon System". Checks the semantic
    # governance quality of `Galaxy` records (duplicate slug,
    # incomplete non-DRAFT record, unrecognized status value,
    # dangling `previous_revision_id` pointer) -- independent of
    # `resolve_galaxy()`'s own, stricter structural (published-only)
    # gate. Opt-in, same reasoning as every brand-new Bible-pattern
    # validator above: promote once more than the twelve
    # proof-of-concept Galaxy records exist.
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.galaxy.governance",
            name="Galaxy",
            category="creative",
            factory=GalaxyValidator,
            default_enabled=False,
        )
    )

    # v3.2.0 -- "Task 3: Constellation Framework". Checks the semantic
    # governance quality of `Constellation` records (duplicate slug,
    # incomplete non-DRAFT record, unrecognized status value, dangling
    # `previous_revision_id` pointer, `galaxy` pointer naming no real
    # Galaxy) -- independent of `resolve_constellation()`'s own,
    # stricter structural (published-only) gate. Opt-in, same
    # reasoning as `GalaxyValidator` above: promote once more than the
    # three proof-of-concept Constellation records exist.
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.constellation.governance",
            name="Constellation",
            category="creative",
            factory=ConstellationValidator,
            default_enabled=False,
        )
    )

    # v5.0.0 -- "Numeria Production Pipeline". Checks the integrity of
    # the Scene-native production graph (orphaned SceneArtwork/
    # Narration scene pointers, ambiguous duplicate SceneArtwork per
    # scene+category) plus drift in a Production's own release/
    # release_history fields (duplicate recorded version, a release
    # whose Book has since lost written content on a Scene). Opt-in,
    # same reasoning as every other brand-new-pipeline validator
    # above: release_book()/record_asset()'s own hard gates already
    # prevent most of these states through normal use.
    registry = registry.register(
        ValidatorDescriptor(
            id="canon.production-pipeline.integrity",
            name="Production Pipeline",
            category="production",
            factory=ProductionPipelineValidator,
            default_enabled=False,
        )
    )

    return registry


def create_default_canon_validators() -> tuple[CanonValidator, ...]:
    """Backward-compatible entry point -- every existing caller
    (`CanonValidationRunner`, `ValidateCanonStage`, and any code
    outside this package) keeps working unchanged. New code that wants
    the descriptors themselves (category, default-enabled status, ...)
    should call `build_default_registry()` directly instead.
    """

    return build_default_registry().active_pipeline()
