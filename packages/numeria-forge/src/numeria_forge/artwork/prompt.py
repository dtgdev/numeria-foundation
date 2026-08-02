"""Governed prompt construction (v0.67.0 -- "Artwork Generation
Pipeline"). "Governed" means exactly one thing here: the prompt text a
provider actually generates against is assembled deterministically
from named, already-reviewed Character Canon fields -- never accepted
as free-typed text from a CLI flag or a Studio text box. There is no
`--prompt` override anywhere in this release's CLI or Studio surface;
if a character's Canon fields don't yet support a good prompt, the fix
is to improve those fields, not to bypass them per-generation.

The gate for "already-reviewed": a Character's own `status` field must
be `CANON` (the same lifecycle flag every Canon entity carries,
distinct from Artwork/VoiceLine's separate per-record
`approval_status`). A Character that's still in some other lifecycle
state hasn't been accepted into the Canon at all, so building a
governed prompt from its fields would be building from content nobody
has signed off on yet.

Primary source is `Character.artwork_prompt` -- a field the Character
Canon schema has carried since v0.44.0 ("Animation Canon") specifically
for this purpose (already used by the manual "attach an externally
generated image" workflow's `source_prompt`, see
`ArtworkAuthoringService.create_artwork`). When it's empty, this falls
back to composing `visual_design` + `symbol`, the next-most-visual
fields on a Character record -- still governed (still named Canon
fields, still gated on `status == CANON`), just a lower-fidelity
composition for the characters that predate `artwork_prompt` being
authored.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.appearance import ResolvedAppearance
from numeria_forge.composition import ResolvedCompositionBible
from numeria_forge.reference import ResolvedCharacterReferenceSet, ResolvedReferenceAsset
from numeria_forge.style import ResolvedStyle
from numeria_forge.character_dna import ResolvedCharacterDna

#: v0.68.0 -- "Artwork Studio Redesign". A version stamp for this
#: module's own prompt-construction *logic*, not the prompt text
#: itself -- recorded onto every generated take's `generation.
#: prompt_version` so that if the governed-composition rules here ever
#: change shape (a new fallback field, a different category-framing
#: phrase, ...), already-generated takes stay honestly labeled with
#: which rules actually produced them, the same "provenance over
#: silent drift" reasoning `provider_id`/`provider_version` already
#: apply to the *provider*, applied here to the *prompt builder*.
PROMPT_BUILDER_VERSION = "1.0"

#: v1.1.0 -- "Artwork Style Bible Foundation" adds an optional,
#: deterministic style clause (see `_style_clause()` below) to both
#: prompt builders below. Bumped because the builders' own
#: *composition rules* changed shape (a new, opt-in fourth ingredient
#: alongside Character/Story/Scene) -- not because any existing
#: no-style call's output text changed: passing `style=None` (every
#: call site's default, and every call site that predates this
#: release) produces byte-for-byte identical `.text` to
#: `PROMPT_BUILDER_VERSION == "1.0"`. See this module's own
#: regression test (`test_prompt.py::test_style_none_is_byte_identical
#: _to_v1_0`).
PROMPT_BUILDER_VERSION_WITH_STYLE = "1.1"

#: v1.2.0 -- "Character Appearance Bible" adds a second optional,
#: deterministic clause (see `_appearance_clause()` below) to
#: `build_portrait_prompt()` only -- `build_scene_prompt()` has no
#: single-Character concept (a Scene can involve several characters at
#: once), so appearance folding is deliberately scoped to portraits.
#: Bumped, same reasoning as `PROMPT_BUILDER_VERSION_WITH_STYLE`,
#: because the builder's own *composition rules* changed shape;
#: passing `appearance=None` (every call site's default, and every
#: call site that predates this release) produces byte-for-byte
#: identical `.text` to whatever version style alone would have
#: produced.
PROMPT_BUILDER_VERSION_WITH_APPEARANCE = "1.2"

#: v1.3.0 -- "Composition Bible Foundation" adds a third optional,
#: deterministic clause (see `_composition_clause()` below) to both
#: `build_portrait_prompt()` AND `build_scene_prompt()` -- unlike
#: appearance (portrait-only, since a Scene can involve several
#: characters), a Composition Bible's own governed `target_use` can
#: cover `portrait`, `book_page`, and `scene_illustration` alike, so
#: composition folding is not scoped to one builder the way appearance
#: is. Bumped, same reasoning as the two version constants above,
#: because the builders' own *composition rules* changed shape;
#: passing `composition=None` (every call site's default, and every
#: call site that predates this release) produces byte-for-byte
#: identical `.text` to whatever version style/appearance alone would
#: have produced. Takes priority over appearance/style in the version
#: ladder below: `composition` given -> "1.3" regardless of whether
#: `style`/`appearance` are also given.
PROMPT_BUILDER_VERSION_WITH_COMPOSITION = "1.3"

#: v1.16.0 -- "Character Identity Consistency for Production" adds a
#: fourth optional, deterministic clause (see `_identity_lock_clause()`
#: below) to `build_portrait_prompt()` only -- the same portrait-only
#: scoping `_appearance_clause()` already has, since a
#: `CharacterContinuityProfile`'s own `locked_traits` describe what one
#: Character must keep stable, and (like Appearance) a Scene can
#: involve several Characters at once. Only takes effect when BOTH
#: `appearance` and `identity_lock_traits` are given -- the clause has
#: nothing to say about "what must stay stable" without an actual
#: Appearance Bible to read stable values from. Bumped, same reasoning
#: as the three version constants above, because the builder's own
#: *composition rules* changed shape; passing `identity_lock_traits=None`
#: (every call site's default, and every call site that predates this
#: release) produces byte-for-byte identical `.text` to whatever
#: version style/appearance/composition alone would have produced.
#: Takes priority over composition/appearance/style in the version
#: ladder below.
PROMPT_BUILDER_VERSION_WITH_IDENTITY_LOCK = "1.4"

#: v1.17.0 -- "Visual Reference-Driven Scene Generation" adds a fifth
#: optional, deterministic clause (see `_visual_reference_clause()`
#: below) to `build_scene_prompt()` only -- the Scene-illustration
#: counterpart to `reference_set` on `build_portrait_prompt()`
#: (v1.5.0), extended here to *multiple* characters at once, since a
#: Scene routinely stages more than one Character in the same
#: illustration. Only takes effect when at least one participant's
#: `character_references` entry actually resolves a
#: `ResolvedCharacterReferenceSet` -- passing no `character_references`
#: (every call site's default, and every call site that predates this
#: release) produces byte-for-byte identical `.text` to whatever
#: version composition/style alone would have produced. Takes priority
#: over composition/style in the scene version ladder below, the same
#: "most specific clause wins" ordering `PROMPT_BUILDER_VERSION_WITH_IDENTITY_LOCK`
#: already established for the portrait ladder.
PROMPT_BUILDER_VERSION_WITH_VISUAL_REFERENCE = "1.5"

#: v2.7.0 -- "Character DNA Studio" adds a sixth optional,
#: deterministic clause (see `_dna_clause()` below) to
#: `build_portrait_prompt()` only -- the same portrait-only scoping
#: `_appearance_clause()`/`_identity_lock_clause()` already have.
#: Deliberately layered ALONGSIDE (never replacing) Appearance's
#: own contribution: `ResolvedCharacterDna` governs species/
#: gender/ethnicity/age-category/distinctive-features and the
#: full Clothing Identity section (signature outfit, colors,
#: accessories, symbols, weapons, ...) -- fields Appearance never
#: had -- while Appearance keeps governing hair/eyes/face shape/
#: build/height/skin tone/smile/expression range exactly as
#: before. Passing `dna=None` (every call site's default, and
#: every call site that predates this release) produces
#: byte-for-byte identical `.text` to whatever version identity-
#: lock/composition/appearance/style alone would have produced.
#: Takes priority over identity-lock/composition/appearance/style
#: in the version ladder below, the same "most specific clause
#: wins" ordering already established.
PROMPT_BUILDER_VERSION_WITH_DNA = "1.6"


class ArtworkPromptError(Exception):
    """Raised when a governed prompt cannot be built: the Character
    isn't CANON status, or none of the governed source fields have
    any content to draw from."""


@dataclass(frozen=True)
class SceneCharacterReferenceProvenance:
    """v1.17.0 -- one participant's contribution to a Scene
    illustration's `ArtworkPrompt.scene_reference_sets`. Deliberately a
    small, named-fields-only audit record (never the resolved image
    bytes themselves, which stay on `ArtworkPrompt.references`) -- the
    same "structured passthrough, never a prompt-text hack" split
    `reference_set_id`/`references` already keep on the portrait side,
    applied here per-character so a multi-character scene's `generation:`
    block can say exactly which published artwork backed each
    participant, not just an aggregate count."""

    character_id: str
    character_name: str
    reference_set_id: str
    version: str
    asset_count: int


@dataclass(frozen=True)
class ArtworkPrompt:
    text: str
    character_id: str
    category: str
    source_fields: tuple[str, ...] = field(default_factory=tuple)
    version: str = PROMPT_BUILDER_VERSION
    #: v1.1.0 -- non-`None` iff a `ResolvedStyle` was folded into
    #: `text` (see `_style_clause()`). Carried onto every take's own
    #: `generation:` block by `artwork.pipeline.generate_take()`, and
    #: threaded into `GenerationRequest.metadata` by the legacy
    #: provider bridges, purely for audit provenance -- never read by
    #: a provider to reconstruct or alter prompt text itself (that
    #: would be exactly the "provider-specific prompt hack" the spec's
    #: Out of Scope section forbids).
    style_bible_id: str | None = None
    style_version: str | None = None
    #: v1.2.0 -- non-`None` iff a `ResolvedAppearance` was folded into
    #: `text` (see `_appearance_clause()`). Carried onto every take's
    #: own `generation:` block by `artwork.pipeline.generate_take()`,
    #: purely for audit provenance -- same "never read by a provider
    #: to reconstruct prompt text" discipline `style_bible_id`/
    #: `style_version` already established.
    appearance_id: str | None = None
    appearance_version: str | None = None
    #: v1.3.0 -- non-`None` iff a `ResolvedCompositionBible` was
    #: folded into `text` (see `_composition_clause()`). Carried onto
    #: every take's own `generation:` block by
    #: `artwork.pipeline.generate_take()`/`generate_scene_take()`,
    #: purely for audit provenance -- same "never read by a provider
    #: to reconstruct prompt text" discipline `style_bible_id`/
    #: `appearance_id` already established.
    composition_bible_id: str | None = None
    composition_version: str | None = None
    #: v1.5.0 -- non-`None`/non-empty iff a `ResolvedCharacterReferenceSet`
    #: was resolved for this generation (`build_portrait_prompt()`
    #: only -- a CharacterReferenceSet is per-Character, the same
    #: "no single-Character concept" scoping `appearance_id` already
    #: has). Deliberately NEVER folded into `.text` -- unlike
    #: style/appearance/composition, reference images are structured
    #: data a reference-capable provider reads directly off
    #: `references` below, never a sentence the prompt builder writes;
    #: the prompt builder remains the one place a governed
    #: specification becomes *text*, and reference images are never
    #: that. Carried onto every take's own `generation:` block by
    #: `artwork.pipeline.generate_take()`, purely for audit
    #: provenance and provider consumption -- same "structural
    #: passthrough, never a prompt-text hack" discipline
    #: `style_bible_id`/`appearance_id`/`composition_bible_id` already
    #: established.
    reference_set_id: str | None = None
    reference_version: str | None = None
    references: tuple[ResolvedReferenceAsset, ...] = ()
    #: v1.16.0 -- non-empty iff a Character Continuity Profile's own
    #: `locked_traits` were folded into `text` (see
    #: `_identity_lock_clause()`) -- always empty when `appearance` was
    #: not also resolved, since the clause has nothing to describe
    #: without one. Carried onto every take's own `generation:` block
    #: by `artwork.pipeline.generate_take()`, purely for audit
    #: provenance -- same "never read by a provider to reconstruct
    #: prompt text" discipline `style_bible_id`/`appearance_id`/
    #: `composition_bible_id` already established.
    identity_lock_traits: tuple[str, ...] = ()
    #: v2.7.0 -- non-`None` iff a `ResolvedCharacterDna` was
    #: folded into `text` (see `_dna_clause()`). Carried onto
    #: every take's own `generation:` block by
    #: `artwork.pipeline.generate_take()`, purely for audit
    #: provenance -- same "never read by a provider to
    #: reconstruct prompt text" discipline `style_bible_id`/
    #: `appearance_id`/`composition_bible_id` already established.
    dna_id: str | None = None
    dna_version: str | None = None
    #: v1.17.0 -- non-empty iff `build_scene_prompt()` resolved at
    #: least one participant's `CharacterReferenceSet` (see
    #: `_visual_reference_clause()`). Always empty for a portrait
    #: prompt -- a portrait's own single-Character reference set is
    #: already carried on `reference_set_id`/`reference_version`
    #: above; this field exists specifically because a Scene can name
    #: several Characters at once, and each needs its own provenance
    #: record, not one aggregate id. The underlying resolved image
    #: assets for every participant listed here are folded into
    #: `references` below (role-prefixed with the owning Character's
    #: id, e.g. `"derivative:front_portrait"`, so a reference-capable
    #: provider bridge can still tell them apart) -- reusing the exact
    #: same field `build_portrait_prompt()` already populates means the
    #: legacy provider bridge that converts `references` into a
    #: `GenerationRequest` needed zero changes for Scene mode.
    scene_reference_sets: tuple[SceneCharacterReferenceProvenance, ...] = ()


def _style_clause(style: ResolvedStyle) -> str:
    """The one deterministic sentence a `ResolvedStyle` ever
    contributes to a governed prompt's text -- built from named
    `ResolvedStyle` fields only, the same "named Canon fields, never
    free text" discipline `build_portrait_prompt()`/
    `build_scene_prompt()` already apply to Character/Scene fields.
    Identical for a portrait prompt and a scene prompt (the whole
    point of a *shared* Style Bible is that it reads the same
    regardless of which prompt it's folded into)."""

    palette = ", ".join(style.color_palette_primary)
    return (
        f"Rendered in the {style.style_family} visual style: "
        f"{style.rendering} rendering, {style.lighting} lighting, "
        f"{style.line_style} line weight, {style.camera} camera framing, "
        f"palette {palette}."
    )


def _appearance_clause(appearance: ResolvedAppearance) -> str:
    """The one deterministic passage a `ResolvedAppearance` ever
    contributes to a governed portrait prompt's text -- built from
    named `ResolvedAppearance` fields only, the same "named Canon
    fields, never free text" discipline `_style_clause()` already
    applies to `ResolvedStyle`. Unlike a Style Bible (shared,
    Foundation-wide technique), this clause describes what *this one
    Character* actually looks like -- Canon, not a prompt fragment, as
    the product feedback that motivated this release put it."""

    expressions = ", ".join(appearance.expression_range)
    sentence = (
        f"{appearance.hair} hair, {appearance.eyes} eyes, "
        f"{appearance.face_shape} face shape, {appearance.build} build, "
        f"{appearance.height} height, {appearance.skin_tone} skin tone, "
        f"{appearance.smile} smile. Expression range: {expressions}."
    )
    if appearance.accessories:
        sentence += (
            f" Signature accessories: {', '.join(appearance.accessories)}."
        )
    if appearance.forbidden:
        sentence += f" Never depict: {', '.join(appearance.forbidden)}."

    # v1.6.8 -- "Character Diversity Attributes". Folded in as a
    # separate trailing sentence, not merged into the sentence above,
    # so a Character with no `diversity_attributes` block at all (the
    # overwhelming majority of pre-v1.6.8 Appearance Bibles) produces
    # byte-identical prompt text to before this release -- this clause
    # contributes nothing unless `appearance.diversity` is present.
    if appearance.diversity is not None:
        diversity_parts: list[str] = []
        #  v1.9.0 -- "Character Diversity Attributes" (extension).
        #  Hair descriptors grouped together (texture + style + length)
        #  the same way the user's own before/after example reads --
        #  "Black, Curly, Shoulder Length" -- rather than scattered
        #  across separate clauses.
        hair_bits: list[str] = []
        if appearance.diversity.hair_texture:
            hair_bits.append(f"{appearance.diversity.hair_texture} texture")
        if appearance.diversity.hair_style:
            hair_bits.append(appearance.diversity.hair_style)
        if appearance.diversity.hair_length:
            hair_bits.append(appearance.diversity.hair_length)
        if hair_bits:
            diversity_parts.append(f"{', '.join(hair_bits)} hair")
        if appearance.diversity.eye_shape:
            diversity_parts.append(f"{appearance.diversity.eye_shape} eye shape")
        if appearance.diversity.body_type:
            diversity_parts.append(f"{appearance.diversity.body_type} body type")
        if appearance.diversity.age_range:
            diversity_parts.append(f"{appearance.diversity.age_range} age range")
        facial_bits: list[str] = []
        if appearance.diversity.nose_profile:
            facial_bits.append(f"{appearance.diversity.nose_profile} nose profile")
        if appearance.diversity.lips:
            facial_bits.append(f"{appearance.diversity.lips} lips")
        if appearance.diversity.jaw_shape:
            facial_bits.append(f"{appearance.diversity.jaw_shape} jaw shape")
        if appearance.diversity.cheekbones:
            facial_bits.append(f"{appearance.diversity.cheekbones} cheekbones")
        if facial_bits:
            diversity_parts.append("; ".join(facial_bits))
        if appearance.diversity.freckles:
            diversity_parts.append(f"freckles: {appearance.diversity.freckles}")
        if appearance.diversity.facial_hair:
            diversity_parts.append(f"facial hair: {appearance.diversity.facial_hair}")
        if appearance.diversity.disability_traits:
            diversity_parts.append(
                "represents "
                + ", ".join(appearance.diversity.disability_traits)
            )
        if appearance.diversity.cultural_signifiers:
            diversity_parts.append(
                "wears "
                + ", ".join(appearance.diversity.cultural_signifiers)
            )
        if diversity_parts:
            sentence += f" {'; '.join(diversity_parts).capitalize()}."

    return f"Character appearance: {sentence}"


def _dna_clause(dna: ResolvedCharacterDna) -> str:
    """The one deterministic passage a `ResolvedCharacterDna` ever
    contributes to a governed portrait prompt's text -- built from
    named `ResolvedCharacterDna` fields only, the same "named Canon
    fields, never free text" discipline `_appearance_clause()` already
    applies. Deliberately covers only the fields Appearance doesn't
    already govern (species/gender/ethnicity/age category/distinctive
    features, and the full Clothing Identity section) -- see this
    module's own `PROMPT_BUILDER_VERSION_WITH_DNA` docstring for why
    the two clauses are additive, not competing."""

    identity_bits: list[str] = []
    if dna.species:
        identity_bits.append(dna.species)
    if dna.ethnicity:
        identity_bits.append(dna.ethnicity)
    if dna.gender:
        identity_bits.append(dna.gender)
    if dna.age_category:
        identity_bits.append(dna.age_category)
    sentence_parts: list[str] = []
    if identity_bits:
        sentence_parts.append(", ".join(identity_bits))
    if dna.distinctive_features:
        sentence_parts.append(
            f"distinctive features: {', '.join(dna.distinctive_features)}"
        )

    # v3.8.0 -- "Living Hero Experience" (Task 1, "Living Hero
    # Portrait"). `ResolvedCharacterDna` has always carried
    # height/body_build/skin_tone/hair_color/hair_style/eye_color/
    # facial_hair (the Biological Identity block's own appearance
    # fields), but this clause never read them -- real Canon data
    # sitting unused. The PRD explicitly names "canonical hairstyle"
    # and asks the portrait's face to be the primary focal point, so
    # this is the honest way to satisfy that: fold in the same real,
    # governed fields every other clause here already uses, never an
    # invented physical description.
    face_bits: list[str] = []
    if dna.height:
        face_bits.append(dna.height)
    if dna.body_build:
        face_bits.append(f"{dna.body_build} build")
    if dna.skin_tone:
        face_bits.append(f"{dna.skin_tone} skin")
    # v3.8.1 -- "Living Hero Browser Validation & Polish". Testing
    # Euler surfaced a real Canon data-quality split: most DNA records
    # keep hair_color/eye_color as short attributes ("Dark Brown"),
    # but a few already write them as complete descriptive phrases
    # ("Long silver-blonde hair with subtle blue highlights that
    # shimmer like starlight."). The old unconditional concatenation
    # produced a broken, self-contradictory clause for those records
    # ("Short Long silver-blonde hair...hair"). A field is treated as
    # already-a-phrase (used verbatim, no hair_style prefix, no
    # generic suffix) when it's long or already names its own noun --
    # otherwise the original short-attribute assembly is unchanged.
    def _is_already_phrase(value: str, noun: str) -> bool:
        lowered = value.lower()
        return len(value) > 40 or noun in lowered or value.rstrip().endswith(".")

    if dna.hair_color and _is_already_phrase(dna.hair_color, "hair"):
        face_bits.append(dna.hair_color.rstrip("."))
    elif dna.hair_color or dna.hair_style:
        hair = " ".join(part for part in (dna.hair_style, dna.hair_color) if part)
        face_bits.append(f"{hair} hair" if hair else "")
    if dna.eye_color:
        if _is_already_phrase(dna.eye_color, "eyes"):
            face_bits.append(dna.eye_color.rstrip("."))
        else:
            face_bits.append(f"{dna.eye_color} eyes")
    if dna.facial_hair and dna.facial_hair.lower() != "none":
        face_bits.append(dna.facial_hair)
    face_bits = [bit for bit in face_bits if bit]
    if face_bits:
        sentence_parts.append(", ".join(face_bits))

    clothing_bits: list[str] = []
    if dna.signature_outfit:
        clothing_bits.append(dna.signature_outfit)
    if dna.primary_colors:
        clothing_bits.append(f"primary colors {', '.join(dna.primary_colors)}")
    if dna.secondary_colors:
        clothing_bits.append(f"secondary colors {', '.join(dna.secondary_colors)}")
    if dna.footwear:
        clothing_bits.append(dna.footwear)
    accessory_bits = list(dna.accessories) + list(dna.symbols) + list(dna.jewelry)
    if dna.cape:
        accessory_bits.append(dna.cape)
    if dna.hat:
        accessory_bits.append(dna.hat)
    accessory_bits += list(dna.weapons)
    if accessory_bits:
        clothing_bits.append(", ".join(accessory_bits))
    if dna.mathematical_artifact:
        clothing_bits.append(f"carrying {dna.mathematical_artifact}")
    if clothing_bits:
        sentence_parts.append(f"wearing {', '.join(clothing_bits)}")

    if not sentence_parts:
        return ""

    return f"Character DNA: {'. '.join(sentence_parts)}."


def _composition_clause(composition: ResolvedCompositionBible) -> str:
    """The one deterministic passage a `ResolvedCompositionBible` ever
    contributes to a governed prompt's text -- built from named
    `ResolvedCompositionBible` fields only, the same "named Canon
    fields, never free text" discipline `_style_clause()`/
    `_appearance_clause()` already apply to `ResolvedStyle`/
    `ResolvedAppearance`. Unlike either of those (a shared rendering
    technique, and what one Character looks like), this clause
    describes how the *shot itself* should be framed and balanced --
    camera, subject placement, reading flow, negative space, depth
    layering -- independent of which character or scene is in it, per
    the v1.3.0 spec's own "how the image communicates the story"
    framing. Identical wording regardless of which builder folds it
    in, the same "one shared clause, many callers" property
    `_style_clause()` already has."""

    depth_layers = ", ".join(composition.depth_layers)
    return (
        "Composition direction: "
        f"Use a {composition.camera_distance.replace('_', ' ')} shot at "
        f"{composition.camera_angle.replace('_', ' ')}. "
        f"Place the primary subject using "
        f"{composition.subject_placement.replace('_', ' ')} placement. "
        f"Preserve {composition.negative_space.replace('_', ' ')} negative "
        f"space, with the text-safe area at "
        f"{composition.text_safe_area.replace('_', ' ')}. "
        f"Keep the background {composition.background_complexity.replace('_', ' ')} "
        f"with {composition.foreground_density.replace('_', ' ')} foreground "
        f"layering across depth layers: {depth_layers}. "
        f"Emphasize {composition.visual_emphasis.replace('_', ' ')} and preserve "
        f"{composition.reading_direction.replace('_', ' ')} reading flow, with "
        f"the horizon at {composition.horizon_position.replace('_', ' ')}."
    )


#: `ResolvedAppearance` value-getter for every trait a
#: `CharacterContinuityProfile`'s own `locked_traits` can draw from
#: (the existing Character Identity Lock Rule's own vocabulary -- see
#: `numeria_forge.appearance.identity_lock`). Kept local to this
#: module rather than imported from `numeria_forge.continuity`, so
#: `artwork.prompt` never depends on the evaluation package -- the
#: trait *keys* themselves are supplied by the caller's own
#: `identity_lock_traits` tuple (ultimately sourced from a
#: `CharacterContinuityProfile`, resolved by `artwork.pipeline` before
#: calling this function), never guessed here.
def _identity_lock_trait_value(appearance: ResolvedAppearance, trait: str) -> str:
    if trait == "hair":
        return appearance.hair
    if trait == "eyes":
        return appearance.eyes
    if trait == "face_shape":
        return appearance.face_shape
    if trait == "skin_tone":
        return appearance.skin_tone
    if trait == "height":
        return appearance.height
    if trait.startswith("diversity_attributes.") and appearance.diversity is not None:
        return str(getattr(appearance.diversity, trait.split(".", 1)[1], "") or "")
    return ""


_IDENTITY_LOCK_TRAIT_LABELS: dict[str, str] = {
    "hair": "Hair",
    "eyes": "Eyes",
    "face_shape": "Face shape",
    "skin_tone": "Skin tone",
    "height": "Height",
    "diversity_attributes.hair_texture": "Hair texture",
    "diversity_attributes.body_type": "Body type",
    "diversity_attributes.eye_shape": "Eye shape",
    "diversity_attributes.age_range": "Age range",
    "diversity_attributes.hair_style": "Hair style",
    "diversity_attributes.nose_profile": "Nose profile",
    "diversity_attributes.jaw_shape": "Jaw shape",
    "diversity_attributes.facial_hair": "Facial hair",
}

#: The spec's own illustrative "may vary" list -- generic scene/shot
#: concepts, never Canon fields, so this is the one hard-coded
#: sentence fragment in this module that isn't built from named Canon
#: data (deliberately: there is no governed "variable traits" vocabulary
#: to draw from -- only the locked side is Canon-governed).
_IDENTITY_LOCK_VARIABLE_TRAITS: tuple[str, ...] = (
    "expression",
    "pose",
    "camera angle",
    "lighting",
    "background",
    "scene composition",
)


def _identity_lock_clause(
    appearance: ResolvedAppearance, locked_traits: tuple[str, ...]
) -> str:
    """The one deterministic "CHARACTER IDENTITY -- LOCKED" passage a
    `CharacterContinuityProfile`'s own `locked_traits` ever contribute
    to a governed portrait prompt's text -- built from named
    `ResolvedAppearance` fields only, restricted to exactly the trait
    keys `locked_traits` names (never more, never guessed), the same
    "named Canon fields, never free text" discipline every other
    clause in this module already follows. Distinguishes "must
    preserve" (this Character's own current locked-trait values) from
    "may vary" (the spec's own illustrative list of scene/shot
    concepts that never affect identity) -- see v1.16.0's own
    "Generation Prompt Integration" section."""

    preserve_parts = [
        f"{_IDENTITY_LOCK_TRAIT_LABELS.get(trait, trait)}: {value}"
        for trait in locked_traits
        if (value := _identity_lock_trait_value(appearance, trait))
    ]

    if not preserve_parts:
        return ""

    return (
        "CHARACTER IDENTITY -- LOCKED. This character must remain "
        "visually recognizable as the same individual. Must preserve: "
        f"{'; '.join(preserve_parts)}. May vary freely: "
        f"{', '.join(_IDENTITY_LOCK_VARIABLE_TRAITS)}."
    )


def build_portrait_prompt(
    *,
    character: CanonEntity,
    artwork: CanonEntity,
    style: ResolvedStyle | None = None,
    appearance: ResolvedAppearance | None = None,
    composition: ResolvedCompositionBible | None = None,
    reference_set: ResolvedCharacterReferenceSet | None = None,
    identity_lock_traits: tuple[str, ...] | None = None,
    dna: ResolvedCharacterDna | None = None,
) -> ArtworkPrompt:
    """Build a governed prompt for one Artwork slot's generation
    attempt, from `character`'s own Canon fields. `artwork.category`
    (turnaround/expression/pose/palette/costume/prop) is folded in as
    a framing instruction, since the same character's prompt should
    read differently for a full turnaround than for a close-up
    expression study."""

    if character.get("status") != "CANON":
        raise ArtworkPromptError(
            f"Character '{character.id}' has status "
            f"{character.get('status')!r}, not 'CANON' -- artwork "
            "generation only builds governed prompts from characters "
            "already accepted into the Canon."
        )

    category = str(artwork.get("category") or "").strip()
    character_name = character.get("name") or character.id

    artwork_prompt = str(character.get("artwork_prompt") or "").strip()

    if artwork_prompt:
        source_fields = ("artwork_prompt",)
        base_description = artwork_prompt
    else:
        visual_design = str(character.get("visual_design") or "").strip()
        symbol = str(character.get("symbol") or "").strip()

        parts = [part for part in (visual_design, symbol) if part]

        if not parts:
            raise ArtworkPromptError(
                f"Character '{character.id}' has no `artwork_prompt`, "
                "`visual_design`, or `symbol` field to build a governed "
                "prompt from -- author at least one before generating "
                "artwork for this character."
            )

        source_fields = tuple(
            name
            for name, value in (("visual_design", visual_design), ("symbol", symbol))
            if value
        )
        base_description = " ".join(parts)

    category_framing = {
        "turnaround": "full front-facing turnaround, neutral standing pose, plain background",
        "expression": "close-up portrait study, focus on facial expression",
        "pose": "dynamic action pose, full body, plain background",
        "palette": "color and material study, plain background",
        "costume": "costume/outfit study, full body, plain background",
        "prop": "close-up study of the character's signature prop or object",
        # v3.7.0 -- "Hero Signature Portrait System". Not a scene, not
        # concept art -- the character's one definitive, canonical
        # visual identity. Names every element Task 1 of the spec
        # requires explicitly, so the framing instruction alone (even
        # with an otherwise-thin `artwork_prompt`) still steers a
        # provider toward a real hero portrait rather than a generic
        # bust shot: face, signature expression, canon wardrobe, the
        # character's mathematical artifact, their signature symbol,
        # canon color palette, character-appropriate lighting, a
        # confident pose, and an atmospheric (not plain) background
        # that visually teaches the underlying mathematical idea.
        "signature_portrait": (
            "cinematic hero signature portrait -- the character's one definitive, "
            "iconic visual identity, the single image every other book, animation, "
            "and promotional asset for this hero will be drawn from. Clear view of "
            "the character's face and signature expression, wearing their canon "
            "wardrobe, holding or accompanied by their mathematical artifact, their "
            "signature symbol visible in the frame and echoed in a faint "
            "mathematical aura of light tracing that symbol's form around them, "
            "rendered in their canon color palette under dramatic hero lighting "
            "with fine drifting ambient particles catching that light, a confident "
            "pose that reads their role at a glance, set within a fully realized "
            "background environment -- a real place this hero would actually be "
            "found, not a plain backdrop -- that dramatizes their mathematical "
            "domain at a glance. No readable text, letters, numerals, labels, "
            "or UI chrome rendered anywhere in the image -- the portrait "
            "communicates personality, mathematical identity, and role through "
            "pure visual storytelling alone"
        ),
    }.get(category, "character portrait, plain background")

    text = (
        f"{character_name}. {base_description} {category_framing}."
    ).strip()

    if style is not None:
        text = f"{text} {_style_clause(style)}".strip()

    if appearance is not None:
        text = f"{text} {_appearance_clause(appearance)}".strip()

    if dna is not None:
        dna_clause = _dna_clause(dna)
        if dna_clause:
            text = f"{text} {dna_clause}".strip()

    if composition is not None:
        text = f"{text} {_composition_clause(composition)}".strip()

    # v1.16.0 -- "Character Identity Consistency for Production". Only
    # contributes text when BOTH `appearance` and `identity_lock_traits`
    # resolve to something real -- see `_identity_lock_clause()`'s own
    # docstring for why (nothing to describe as "must preserve" without
    # an Appearance Bible to read stable values from).
    resolved_identity_lock_traits: tuple[str, ...] = ()
    if appearance is not None and identity_lock_traits:
        identity_lock_clause = _identity_lock_clause(appearance, tuple(identity_lock_traits))
        if identity_lock_clause:
            text = f"{text} {identity_lock_clause}".strip()
            resolved_identity_lock_traits = tuple(identity_lock_traits)

    if dna is not None and _dna_clause(dna):
        version = PROMPT_BUILDER_VERSION_WITH_DNA
    elif resolved_identity_lock_traits:
        version = PROMPT_BUILDER_VERSION_WITH_IDENTITY_LOCK
    elif composition is not None:
        version = PROMPT_BUILDER_VERSION_WITH_COMPOSITION
    elif appearance is not None:
        version = PROMPT_BUILDER_VERSION_WITH_APPEARANCE
    elif style is not None:
        version = PROMPT_BUILDER_VERSION_WITH_STYLE
    else:
        version = PROMPT_BUILDER_VERSION

    return ArtworkPrompt(
        text=text,
        character_id=character.id,
        category=category,
        source_fields=source_fields,
        version=version,
        style_bible_id=style.style_bible_id if style is not None else None,
        style_version=style.version if style is not None else None,
        appearance_id=appearance.appearance_id if appearance is not None else None,
        appearance_version=appearance.version if appearance is not None else None,
        composition_bible_id=(
            composition.composition_bible_id if composition is not None else None
        ),
        composition_version=composition.version if composition is not None else None,
        reference_set_id=(
            reference_set.reference_set_id if reference_set is not None else None
        ),
        reference_version=reference_set.version if reference_set is not None else None,
        references=reference_set.references if reference_set is not None else (),
        identity_lock_traits=resolved_identity_lock_traits,
        dna_id=dna.dna_id if dna is not None else None,
        dna_version=dna.version if dna is not None else None,
    )


def _visual_reference_clause(
    entries: tuple[tuple[CanonEntity, ResolvedCharacterReferenceSet], ...],
) -> str:
    """The one deterministic "VISUAL REFERENCE" passage a Scene's
    resolved participant `CharacterReferenceSet`s ever contribute to a
    governed scene prompt's text -- built from named
    `ResolvedCharacterReferenceSet` fields only (character name, role
    labels), the same "named Canon fields, never free text" discipline
    `_identity_lock_clause()` already follows. Labels each participant
    as its own "REFERENCE IMAGE SET" so a multi-character scene reads
    unambiguously (mirrors the user-facing "REFERENCE IMAGE 1 --
    Derivative" labeling scheme this release was proposed around),
    then states the same KEEP/vary split `_identity_lock_clause()`
    already established -- identity stays anchored to the published
    artwork, staging is free to differ per scene."""

    if not entries:
        return ""

    labeled_sets = [
        f"REFERENCE IMAGE SET for {character.get('name') or character.id}: "
        f"{len(reference_set.references)} published reference "
        f"image(s) ({', '.join(asset.role for asset in reference_set.references)})"
        for character, reference_set in entries
    ]

    return (
        "VISUAL REFERENCE -- ANCHORED. The published Character Artwork "
        "referenced below is the visual baseline for every named "
        "character in this scene. "
        f"{'; '.join(labeled_sets)}. Must preserve per character: face, "
        "eyes, hair, skin tone, age, body proportions, signature "
        "accessories, default clothing silhouette. May vary freely: "
        "pose, expression, camera angle, lighting, background, object "
        "interaction."
    )


def build_scene_prompt(
    *,
    scene: CanonEntity,
    scene_artwork: CanonEntity,
    style: ResolvedStyle | None = None,
    composition: ResolvedCompositionBible | None = None,
    character_references: tuple[
        tuple[CanonEntity, ResolvedCharacterReferenceSet | None], ...
    ] = (),
) -> ArtworkPrompt:
    """Build a governed prompt for one SceneArtwork illustration
    requirement (v0.70.0 -- "Book Composition Pipeline"), from
    `scene`'s own Canon fields -- the scene-composition counterpart to
    `build_portrait_prompt()` above. Deliberately draws from different
    fields and frames a different kind of image: a portrait prompt
    describes one character in isolation; this composes `summary` +
    `visual_action` (the Scene Production Card's own staging
    description, v0.46.0) plus the scene's `atmosphere` block (v0.63.0
    -- time of day, weather, mood) into a wide, full-scene illustration
    prompt -- never a free-typed override, same governed-fields-only
    discipline as the portrait path. Gated on `scene.status == CANON`,
    mirroring the Character-status gate above."""

    if scene.get("status") != "CANON":
        raise ArtworkPromptError(
            f"Scene '{scene.id}' has status {scene.get('status')!r}, "
            "not 'CANON' -- scene artwork generation only builds "
            "governed prompts from scenes already accepted into the "
            "Canon."
        )

    scene_name = scene.get("name") or scene.id
    summary = str(scene.get("summary") or "").strip()
    visual_action = str(scene.get("visual_action") or "").strip()

    parts = [part for part in (summary, visual_action) if part]

    if not parts:
        raise ArtworkPromptError(
            f"Scene '{scene.id}' has no `summary` or `visual_action` "
            "field to build a governed prompt from -- author at least "
            "one before generating artwork for this scene."
        )

    source_fields = tuple(
        name
        for name, value in (("summary", summary), ("visual_action", visual_action))
        if value
    )
    base_description = " ".join(parts)

    atmosphere = scene.get("atmosphere") or {}
    mood = atmosphere.get("mood") or []
    atmosphere_bits = [
        bit
        for bit in (
            atmosphere.get("time_of_day"),
            atmosphere.get("weather"),
            ", ".join(mood) if mood else None,
        )
        if bit
    ]
    atmosphere_framing = ", ".join(atmosphere_bits)

    category = str(scene_artwork.get("category") or "").strip()
    framing = "wide storybook illustration, full scene, plain composition"
    if atmosphere_framing:
        framing = f"{framing}, {atmosphere_framing}"

    text = f"{scene_name}. {base_description} {framing}.".strip()

    if style is not None:
        text = f"{text} {_style_clause(style)}".strip()

    if composition is not None:
        text = f"{text} {_composition_clause(composition)}".strip()

    resolved_references = tuple(
        (character, reference_set)
        for character, reference_set in character_references
        if reference_set is not None
    )

    references: tuple[ResolvedReferenceAsset, ...] = ()
    scene_reference_sets: tuple[SceneCharacterReferenceProvenance, ...] = ()

    if resolved_references:
        visual_reference_text = _visual_reference_clause(resolved_references)
        if visual_reference_text:
            text = f"{text} {visual_reference_text}".strip()

        references = tuple(
            ResolvedReferenceAsset(
                role=f"{character.id}:{asset.role}",
                artwork_take_id=asset.artwork_take_id,
                checksum=asset.checksum,
                image_path=asset.image_path,
            )
            for character, reference_set in resolved_references
            for asset in reference_set.references
        )
        scene_reference_sets = tuple(
            SceneCharacterReferenceProvenance(
                character_id=character.id,
                character_name=str(character.get("name") or character.id),
                reference_set_id=reference_set.reference_set_id,
                version=reference_set.version,
                asset_count=len(reference_set.references),
            )
            for character, reference_set in resolved_references
        )

    if resolved_references:
        version = PROMPT_BUILDER_VERSION_WITH_VISUAL_REFERENCE
    elif composition is not None:
        version = PROMPT_BUILDER_VERSION_WITH_COMPOSITION
    elif style is not None:
        version = PROMPT_BUILDER_VERSION_WITH_STYLE
    else:
        version = PROMPT_BUILDER_VERSION

    return ArtworkPrompt(
        text=text,
        character_id=scene.id,
        category=category,
        source_fields=source_fields,
        version=version,
        style_bible_id=style.style_bible_id if style is not None else None,
        style_version=style.version if style is not None else None,
        composition_bible_id=(
            composition.composition_bible_id if composition is not None else None
        ),
        composition_version=composition.version if composition is not None else None,
        references=references,
        scene_reference_sets=scene_reference_sets,
    )
