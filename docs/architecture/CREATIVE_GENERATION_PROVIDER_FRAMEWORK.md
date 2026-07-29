# Creative Generation Provider Framework (v0.96.0)

## What this is

Numeria's Production system never knows whether a job's work runs on
a local worker or a future distributed one -- workers are an
execution detail behind a stable job/handler contract. This release
gives generative AI the same treatment:

```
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
validator (unchanged: artwork.validation.validate_image())
        |
        v
ArtworkTake (draft) -> approve -> publish (all unchanged)
```

This release does not replace `DeterministicRenderProvider`
(artwork, v0.67.0) or `LocalToneSynthesizerProvider` (voice, v0.64.0)
-- both keep working exactly as before. What's new is the
domain-neutral seam a real cloud provider plugs into later, for any
medium, behind the same governed lifecycle every medium already uses.
Per spec, explicitly not attempted here: OpenAI/Flux/ComfyUI/
ElevenLabs/Runway/Kling/Veo integration, authentication, billing,
streaming generation, provider failover, multi-provider orchestration.

## 1. The `GenerationProvider` interface

`numeria_forge.generation.provider.GenerationProvider` (ABC):
`provider_id`, `provider_version`, `capabilities`, `generate(request)
-> result`. Every provider implements exactly this one interface,
whatever domain or engine it is.

```python
class GenerationProvider(ABC):
    @property
    def provider_id(self) -> str: ...
    @property
    def provider_version(self) -> str: ...
    @property
    def capabilities(self) -> ProviderCapabilities: ...
    def generate(self, request: GenerationRequest) -> GenerationResult: ...
```

`provider_version` is the one addition beyond the spec's own
illustrative snippet -- required for parity with the existing
`ArtworkProvider`/`VoiceProvider` interfaces this framework wraps
(both already record `provider_id`/`provider_version` onto every
take), and because a provider's behavior can change independent of
this package's own version.

`ProviderCapabilities` (`artwork`/`voice`/`animation`/`video`/`music`/
`book_rendering` booleans, plus `supports_seed`/
`supports_negative_prompt`/`supports_transparency`/`max_resolution`/
`max_duration_seconds`) is what planning/handler code queries instead
of ever comparing a `provider_id` string against a hardcoded list.

`GenerationRequest` (`domain`, `prompt`, `negative_prompt`, `seed`,
`width`, `height`, `duration_seconds`, `metadata`) and
`GenerationResult` (`success`, `outputs: tuple[GenerationOutput,
...]`, `diagnostics`, `metadata`) are both fully provider-neutral --
no OpenAI/Flux/ElevenLabs-specific field on either side. A provider
that needs something else (a model id, a style-strength value) reads
it out of `metadata`, the same "never inspects, only records"
contract `ArtworkProvider.generate()`'s own `generation_params`
already has. `GenerationOutput.kind` is a short format tag (`"png"`,
`"wav"`, `"mp4"`, `"json"`, `"pdf"`, or a future kind) -- the
framework never assumes images.

## 2. `GenerationProviderRegistry`

Register/unregister/get-by-id/list/by-capability/get-default, exactly
the six responsibilities the spec names:

```python
registry.register(PlaceholderArtworkProvider())
registry.register(PlaceholderVoiceProvider())

registry.by_capability("artwork")   # every provider supporting artwork
registry.get_default("artwork", config=generation_config)
```

`get_default(domain, config=...)` resolution order (updated by
v1.6.3 -- "Real Provider Readiness", see below -- the order below
supersedes this section's original v0.96.0 description): (1)
`config`'s own preferred `provider_id` for this domain, if configured
and actually registered/capable, returned regardless of its own
readiness; (2) the first-registered, *ready*, non-placeholder provider
supporting this domain; (3) the first-registered provider that is
merely *ready* (which may be the placeholder); (4) the first-
registered provider supporting the domain at all, ready or not (never
raises purely because nothing's ready -- preserves this method's
original "always returns something" contract); (5)
`ProviderNotFoundError` if nothing registered supports the domain at
all.

`numeria_forge.generation.defaults.default_registry()` is the one
process-wide registry every real call site (handlers, CLI, Studio
backend) shares -- built lazily, pre-populated with both placeholder
providers.

## 3. Stable error model

`numeria_forge.generation.errors`, exactly the codes the spec names:
`generation.provider-not-found`, `generation.invalid-request`,
`generation.output-invalid`, `generation.timeout`,
`generation.authentication-failed`, `generation.provider-failed`,
`generation.unsupported-capability`. Each raised only for a *caller*
precondition failure (an unresolvable provider, a malformed request);
an ordinary generation failure (a rejected prompt, a timeout) comes
back as `GenerationResult(success=False, diagnostics=(...))` instead,
mirroring `ValidationResult`'s own shape.

## 4. Placeholder providers: wrap, don't replace

`PlaceholderArtworkProvider`/`PlaceholderVoiceProvider`
(`numeria_forge.generation.providers.*`) each hold one real
`DeterministicRenderProvider`/`LocalToneSynthesizerProvider` instance
internally and:

- **Really implement `GenerationProvider.generate()`** -- a direct
  call genuinely produces real PNG/WAV bytes (exercised in this
  release's own sandbox verification), not a decorative stub.
- **Expose the wrapped instance verbatim** via `legacy_artwork_provider`/
  `legacy_voice_provider`, for the one remaining internal caller that
  still needs the original domain-specific interface:
  `artwork.pipeline.generate_take()`/`voice.pipeline.generate_take()`'s
  own `provider:` parameter, whose signature this release deliberately
  does not change.

## 5. Handler wiring

`production/handlers.py`'s `_artwork_generate_handler`/
`_voice_generate_handler` previously hardcoded
`DeterministicRenderProvider()`/`LocalToneSynthesizerProvider()`
directly. Both now resolve their provider through
`default_registry().get_default(domain, config=load_generation_config(...))`,
then call `.legacy_artwork_provider`/`.legacy_voice_provider` and pass
that into `generate_take()` completely unchanged. The handler no
longer imports either concrete provider class by name -- only the
registry's domain lookup, config-driven via `numeria.yaml`.

`artwork.pipeline.py`/`voice.pipeline.py` themselves are **not
touched** in this release -- both already took an injected `provider`
object (dependency injection existed at that layer since v0.64/67.0);
the registry only changes *what selects* the object handed to them,
not the pipeline logic itself. This is the deliberate, minimal-diff
choice this release makes to guarantee the spec's own "zero
behavioral differences" acceptance criterion -- confirmed by running
the real handlers end-to-end and checking the resulting
`ArtworkTake`/`VoiceTake` records are identical in shape to before
(same `generation.provider_id`/`provider_version` values, same
`image`/`audio` blocks).

## 6. Provider Independence -- one deliberate, documented reading

The spec's own principle: "The Canon must never contain
provider-specific concepts... never store `provider: openai`."
`ArtworkTake`/`VoiceTake` already record `generation.provider_id`/
`generation.provider` (since v0.64/67.0, before this framework
existed) -- this release keeps that field exactly as-is. The
reasoning: that field is *audit provenance on the specific,
already-generated take* ("which engine produced this one artifact"),
not a *live Canon dependency* any pipeline logic branches on -- no
code anywhere reads an `Artwork`/`VoiceLine` Canon entity's own
fields to decide which provider to use. The forbidden thing --
`Artwork.preferred_provider: openai` living on the source entity,
driving future generation decisions -- genuinely doesn't exist
anywhere in this codebase, before or after this release. Removing the
existing per-take provenance field would itself be a behavioral
change, which this release's own acceptance criteria explicitly rule
out ("Existing pipelines behave identically").

## 7. `numeria.yaml`'s `generation:` block

```yaml
generation:
  artwork:
    provider: placeholder-artwork
  voice:
    provider: placeholder-voice
```

Provider ids are `"placeholder-artwork"`/`"placeholder-voice"`, not
the spec's own illustrative bare `"placeholder"` --
`GenerationProviderRegistry` keys providers by one globally-unique
`provider_id` (a single provider can advertise more than one domain),
so a per-domain config value must resolve to one specific registered
provider.

`numeria_forge.generation.config.set_preferred_provider()` (the write
path `forge generation provider set` calls) patches only this
`generation:` block via targeted text editing, never a full
`yaml.safe_load()`/`yaml.safe_dump()` round-trip -- `numeria.yaml` is
a hand-maintained manifest with real inline comments that a full
re-serialization would silently discard. Verified: every original
line of a real `numeria.yaml` survives a `set_preferred_provider()`
call byte-for-byte; re-setting the same domain doesn't duplicate the
block.

## 8. CLI: `forge generation`

```
forge generation providers                        -- list every registered provider
forge generation provider show <domain>             -- the resolved default for one domain
forge generation provider set <domain> <provider_id> -- set numeria.yaml's preference
forge generation provider capabilities [<id>]        -- capability matrix
```

The spec's own illustrative CLI shows a bare `forge generation
provider artwork` (domain as a positional directly under `provider`).
Typer can't cleanly mix a bare positional-argument default with named
subcommands (`set`/`capabilities`) on the same sub-app, so this uses
an explicit `show` verb instead -- the same explicit-subcommand shape
`forge production asset list/inspect/verify/approve/archive/history`
already established.

## 9. Studio: read-only Generation Providers page

New `GET /api/generation-providers` (backend) and a new "Generation"
nav entry (frontend, sits between Animation and Compiler) listing
every known domain's resolved provider/status (`"Ready"` or `"Not
configured"`) plus every registered provider's capability matrix.
Per spec, no provider editing from the Studio yet -- `forge generation
provider set` is the only write path this release ships.

## What stays out

Per spec's own explicit list: OpenAI/Flux/ComfyUI/ElevenLabs/Runway/
Kling/Veo integration, authentication, billing, streaming generation,
provider failover, multi-provider orchestration, and any change to
generation *quality* -- this release is architecture only.

## Verification

Real runtime execution against Detective Derivative's actual
`NUM-PROD-000001`, sandboxed (`/tmp`, never the real repo):

- `GenerationProviderRegistry`: register/unregister/get/by_capability/
  get_default, including both negative paths
  (`ProviderNotFoundError` for an unregistered domain and an unknown
  provider id).
- `PlaceholderArtworkProvider.generate()` called directly: produced a
  real, valid PNG (correct signature bytes), confirmed byte-for-byte
  deterministic across two identical requests, correctly refused a
  wrong-domain request with `UnsupportedCapabilityError`.
- `PlaceholderVoiceProvider.generate()` called directly: produced a
  real, valid WAV (correct `RIFF` header) with a real measured
  duration.
- `numeria.yaml` round-trip: every original line (including comments)
  survived two `set_preferred_provider()` calls; `load_generation_config()`
  correctly read the written preferences back; `get_default()` with
  that config resolved the configured provider; re-setting the same
  domain didn't duplicate the block.
- **The critical zero-behavioral-difference check**: ran the real,
  unmodified `_artwork_generate_handler`/`_voice_generate_handler`
  end-to-end against real eligible Artwork/VoiceLine targets. Both
  succeeded, and the resulting `ArtworkTake`/`VoiceTake` records still
  carry `generation.provider_id: deterministic-render`/
  `generation.provider: local-tone-synthesizer` -- identical shape to
  every take these handlers produced before this release.
- Real repository's own `knowledge/`/`build/`/`numeria.yaml` confirmed
  untouched (`git status --porcelain`) after the run.
- `ast.parse`: every new/edited Python file parses cleanly.
- `tsc -b --noEmit`: the frontend (new API client, new Studio page,
  registry/router wiring) typechecks clean with zero errors.


## v1.6.3 -- Real Provider Readiness

This framework's `GenerationProvider.readiness()` (a concrete method
on the base class, not `@abstractmethod` -- see its own docstring)
turns "is this provider registered?" and "can this provider actually
generate right now?" into two separately answerable questions, the
core gap this release closes: before v1.6.3, a real provider like
`OpenAIArtworkProvider` simply never registered itself at all when
unconfigured, so the two questions collapsed into one boolean with no
diagnostic explaining why. `default_registry()` now registers
`OpenAIArtworkProvider` unconditionally; offline safety is preserved
by `get_default()` reading `.readiness(config=...).ready` (see the
updated resolution order above) rather than by omitting the provider
from the registry.

See `docs/architecture/REAL_PROVIDER_READINESS.md` for the full
`ProviderReadiness` shape, the `provider_readiness_report()`
aggregating function, the 8 stable diagnostic codes, the new `/api/
generation/providers/{domain}` Studio endpoint, and the enhanced
`/api/generation-providers` "operational provider dashboard" (this
doc's own section 9 above describes the pre-v1.6.3 read-only page;
that page's `RegisteredProviderModel` gained `display_name`,
`provider_kind`, `registered`/`enabled`/`credentials_available`/
`configuration_valid`/`ready`/`default` booleans, `output_config`, and
`diagnostics` in v1.6.3, sourced from the same readiness report as the
new endpoint so the two surfaces can never disagree).
