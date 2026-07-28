"""Creative Generation Provider Framework (v0.96.0).

Numeria's Production system never knows whether a job's work is
executed by a local worker or a future distributed one -- workers are
an execution detail behind a stable job/handler contract. This
package gives generative AI the same treatment: the Canon never knows
which engine (a deterministic placeholder today; OpenAI, Flux,
ElevenLabs, Runway, Kling, Veo, or something not yet invented,
tomorrow) actually produced a given `ArtworkTake`/`VoiceTake`/future
take. Only an execution-detail record on the *take itself* says so
(see the module docstring's own "Provider Independence" section
below) -- nothing upstream of generation (an `Artwork`/`VoiceLine`
Canon entity, the Production planner, a job, a handler) ever branches
on, stores, or cares which provider is configured.

    Artwork.generate()
            |
            v
    GenerationProviderRegistry.get_default("artwork")
            |
            v
    a GenerationProvider (today: PlaceholderArtworkProvider,
                           tomorrow: an OpenAI/Flux/... adapter)
            |
            v
    GenerationResult (raw bytes + diagnostics)
            |
            v
    validator (unchanged: `artwork.validation.validate_image()`)
            |
            v
    ArtworkTake (draft) -> approve -> publish (all unchanged)

This release deliberately does not replace
`numeria_forge.artwork.providers.DeterministicRenderProvider` or
`numeria_forge.voice.providers.LocalToneSynthesizerProvider` -- both
keep working exactly as they have since v0.67.0/v0.64.0. What's new
is the domain-neutral seam (`GenerationProvider`/`ProviderCapabilities`/
`GenerationRequest`/`GenerationResult`/`GenerationProviderRegistry`)
that lets a real cloud provider plug in later, for any medium
(artwork, voice, animation, video, music, book rendering, or a domain
that doesn't exist yet), behind the exact same governed lifecycle
(request -> validate -> generate -> validate output -> draft take ->
approve -> publish) every medium already uses -- see
`docs/architecture/CREATIVE_GENERATION_PROVIDER_FRAMEWORK.md` for the
full design, including the one deliberate, documented deviation from
a literal reading of "provider independence": `ArtworkTake`/
`VoiceTake`'s existing `generation.provider_id`/`generation.provider`
field, which records *which provider produced this specific,
already-generated take* as audit provenance -- not a live Canon
dependency any pipeline logic branches on, and unchanged by this
release since removing it would itself be a behavioral difference
this release's own acceptance criteria explicitly rule out.
"""

from __future__ import annotations
