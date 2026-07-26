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


class ArtworkPromptError(Exception):
    """Raised when a governed prompt cannot be built: the Character
    isn't CANON status, or none of the governed source fields have
    any content to draw from."""


@dataclass(frozen=True)
class ArtworkPrompt:
    text: str
    character_id: str
    category: str
    source_fields: tuple[str, ...] = field(default_factory=tuple)
    version: str = PROMPT_BUILDER_VERSION


def build_portrait_prompt(
    *, character: CanonEntity, artwork: CanonEntity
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
    }.get(category, "character portrait, plain background")

    text = (
        f"{character_name}. {base_description} {category_framing}."
    ).strip()

    return ArtworkPrompt(
        text=text,
        character_id=character.id,
        category=category,
        source_fields=source_fields,
        version=PROMPT_BUILDER_VERSION,
    )
