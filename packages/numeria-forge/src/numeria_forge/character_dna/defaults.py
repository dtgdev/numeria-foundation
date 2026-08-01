"""Character DNA cross-system default resolution (v2.7.0 --
"Character DNA Studio", Task 3 -- "DNA Integration Across Numeria").
Pure, side-effect-free functions only -- each turns a
`ResolvedCharacterDna` into the plain-dict default shape one
downstream pipeline already accepts as caller-supplied input, so a
caller can merge these in for whatever the caller didn't explicitly
specify rather than re-typing identity information the DNA record
already governs ("Prompt authors never need to repeat identity
information").

`resolve_voice_defaults_from_dna()` is wired for real into
`voice.pipeline.generate_take()` (see that function's own docstring)
-- the smallest, safest integration point, since a `VoiceLine` already
carries the one `character` pointer needed to find its DNA. Artwork's
own DNA integration lives directly in `artwork.prompt`/`artwork.
pipeline` (a richer, prompt-text-producing integration, not a plain
defaults dict) since portrait generation already had a governed-Bible
integration point to extend.

`resolve_animation_identity_defaults_from_dna()` and
`resolve_story_defaults_from_dna()` are real, tested functions but --
unlike the two above -- not yet wired into `animation.resolver`/any
Story pipeline this release: `resolve_animation()` resolves a Reel's
already-compiled manifest, not a single owning Character, and no
Story-facing compiler stage reads Character-level fields at all
today, so both would need real new plumbing (not just a merge point)
to consume this. Declined-for-this-release, documented in
docs/architecture/CHARACTER_DNA.md, kept here ready to wire in.
"""

from __future__ import annotations

from numeria_forge.character_dna.resolver import ResolvedCharacterDna


def resolve_voice_defaults_from_dna(dna: ResolvedCharacterDna) -> dict[str, str]:
    """`{gender, approximate_age, speech_style, energy, personality}`
    -- exactly the five fields Task 3's "Voice Studio" section lists
    (minus the explicitly-optional `accent`, which DNA has no field
    for). Only includes keys DNA actually has a non-empty value for --
    a caller merges this *underneath* any explicit `voice_params` it
    already has, never overwriting them."""

    defaults: dict[str, str] = {}
    if dna.gender:
        defaults["gender"] = dna.gender
    if dna.approximate_age:
        defaults["approximate_age"] = dna.approximate_age
    if dna.speech_style:
        defaults["speech_style"] = dna.speech_style
    if dna.emotional_tone:
        defaults["energy"] = dna.emotional_tone
    if dna.core_personality:
        defaults["personality"] = dna.core_personality
    return defaults


def resolve_animation_identity_defaults_from_dna(dna: ResolvedCharacterDna) -> dict[str, str]:
    """`{height, proportions, clothing_silhouette, movement_style,
    facial_features}` -- Task 3's "Animation Studio" default set.
    `proportions` derives from `body_build` (Animation has no separate
    proportions field of its own to draw from); `clothing_silhouette`
    from `signature_outfit`; `movement_style` from `core_personality`
    (the closest DNA field to "how this character moves" until a
    dedicated field exists)."""

    defaults: dict[str, str] = {}
    if dna.height:
        defaults["height"] = dna.height
    if dna.body_build:
        defaults["proportions"] = dna.body_build
    if dna.signature_outfit:
        defaults["clothing_silhouette"] = dna.signature_outfit
    if dna.core_personality:
        defaults["movement_style"] = dna.core_personality
    facial_bits = [part for part in (dna.eye_color, dna.hair_color, dna.facial_hair) if part]
    if facial_bits:
        defaults["facial_features"] = ", ".join(facial_bits)
    return defaults


def resolve_story_defaults_from_dna(dna: ResolvedCharacterDna) -> dict[str, object]:
    """`{personality, motivations, fears, role}` -- Task 3's "Story
    Forge" default set (relationships are already resolved from the
    existing Canon relationship graph, not from DNA, so they're
    intentionally excluded here)."""

    defaults: dict[str, object] = {"role": dna.role}
    if dna.core_personality:
        defaults["personality"] = dna.core_personality
    if dna.motivation:
        defaults["motivations"] = dna.motivation
    if dna.fear:
        defaults["fears"] = dna.fear
    return defaults
