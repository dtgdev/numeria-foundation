# Real Provider Readiness (v1.6.3)

## What this is

Every release from v0.96.0 (Creative Generation Provider Framework)
through v1.6.2 treated "a provider is registered" and "a provider can
actually generate right now" as the same fact. That was only ever true
by accident: `OpenAIArtworkProvider`'s constructor raised if
`OPENAI_API_KEY` wasn't set, so `default_registry()` guarded its
registration behind an `if os.environ.get("OPENAI_API_KEY")` check --
an unconfigured Foundation simply never saw the provider at all,
anywhere, with no diagnostic explaining why. That's exactly backwards
for a Studio trying to show a producer *why* a provider isn't
available yet: "not registered" (a plugin isn't installed) and
"registered, but missing credentials" (export an environment variable)
call for completely different next actions.

This release makes readiness a first-class, queryable fact, separate
from registration, for every provider in this Foundation -- so Numeria
Studio can truthfully identify whether a real provider is usable right
now, automatically prefer a ready real provider over the offline
placeholder, and clearly diagnose why a provider isn't available,
without ever exposing credentials or changing the existing generation
lifecycle.

## 1. The `ProviderReadiness` model

`numeria_forge.generation.readiness.ProviderReadiness` (frozen
dataclass):

```python
@dataclass(frozen=True)
class ProviderReadiness:
    provider_id: str
    display_name: str
    registered: bool
    enabled: bool
    credentials_available: bool
    configuration_valid: bool
    ready: bool
    default: bool
    provider_kind: str        # "real" or "placeholder"
    capabilities: ProviderCapabilities
    diagnostics: tuple[GenerationDiagnostic, ...] = ()
```

The rule every producer of one upholds:

```
ready == registered and enabled and credentials_available and configuration_valid
```

A provider must never report `ready=True` merely because its class
exists and is importable -- registration alone proves nothing about
whether it can actually generate. `display_name` is never the raw
`provider_id` (Spec requirement, see section 6 below) -- every Studio
surface that renders a provider's name reads this field, never
`provider_id` itself.

`GenerationDiagnostic` is deliberately narrower than the shared
`numeria_forge.diagnostics.Diagnostic` (which carries a `location:
Path` -- there is no file location for "OPENAI_API_KEY is not set"):
`code`, `severity` (reusing the existing `Severity` vocabulary),
`message`, `provider_id`.

## 2. `GenerationProvider.readiness()`

A concrete method on the base class (`numeria_forge.generation.
provider.GenerationProvider`), deliberately **not**
`@abstractmethod` -- adding a required method to this ABC would break
every external `GenerationProvider` implementation built against the
v0.39.0 Plugin API's compatibility lock the moment they upgrade, for a
question a simple local adapter may not even need to answer. The
default implementation reports "always ready" (`display_name` computed
from `provider_id` via a title-cased, dash/underscore-replaced
fallback -- still never the raw id). A provider with real
preconditions overrides it:

```python
def readiness(self, *, config: GenerationConfig | None = None) -> ProviderReadiness:
    ...
```

## 3. `OpenAIArtworkProvider.readiness()`

Checks, in order: registered (always `True` here -- this method only
ever runs on an already-constructed instance); `enabled` (`numeria.
yaml`'s `generation.artwork.providers.openai-artwork.enabled`,
defaulting to `True`); `OPENAI_API_KEY` present in the environment
(`credentials_available`); configured `model` nonempty; configured
`output_format` (if set) is `"png"`; configured `size` (if set)
matches `WIDTHxHEIGHT` with positive integers. `ready` is `True` only
when every one of those holds.

The constructor no longer raises for a missing key (pre-v1.6.3
behavior) -- a Foundation with no key must still be able to construct
and register this provider, so `readiness()` can explain *why* it
isn't ready. `generate()` itself still refuses to attempt a real
network call with no key, via its own early guard -- this relaxation
never lets a request reach OpenAI without credentials.

## 4. Configuration -- `numeria.yaml`

```yaml
generation:
  artwork:
    provider: placeholder-artwork    # explicit default (optional)
    providers:
      openai-artwork:
        enabled: true
        model: gpt-image-1
        size: 1024x1024
        quality: standard
        output_format: png
```

`GenerationConfig.settings_for(domain, provider_id)` returns this
provider's own settings block (`{}` if unconfigured -- never `None`).
Credentials stay environment-only: nothing in `numeria.yaml`, in any
readiness response, or in any Studio surface ever carries
`OPENAI_API_KEY`'s value -- only the boolean `credentials_available`.

## 5. Selection precedence -- `provider_readiness_report()`

The one aggregating function every readiness-aware surface calls
(`numeria_forge.generation.readiness.provider_readiness_report(registry,
domain, *, config=None)`):

1. An explicit `numeria.yaml` preference for this domain, if
   configured -- **authoritative even if that provider turns out not
   to be ready**. Reported, never silently swapped for something
   else.
2. Otherwise, the first registered, *ready*, non-placeholder provider.
3. Otherwise, the first registered, *ready* provider at all (which may
   be the placeholder).
4. Otherwise, no default at all (`default_provider_id=None`) -- every
   registered candidate exists but none can currently generate.

A `numeria.yaml` preference naming a provider id that isn't registered
at all (a typo, a removed plugin) still gets a synthesized
`ProviderReadiness` entry (`registered=False`, `ready=False`, a
`generation.provider-not-registered` diagnostic) appended to the
report, rather than silently vanishing from it.

`GenerationProviderRegistry.get_default()` implements the same rule
for the single-provider-back case every non-Studio caller (production
handlers, the CLI) already uses -- see `CREATIVE_GENERATION_PROVIDER_
FRAMEWORK.md`'s own updated section 2 for its exact resolution order.

## 6. The 8 stable diagnostic codes

```
generation.provider-not-registered
generation.provider-disabled
generation.credentials-missing
generation.configuration-invalid
generation.model-missing
generation.output-format-unsupported
generation.output-size-invalid
generation.provider-not-ready
```

Never raised as exceptions -- they only ever appear inside a
`ProviderReadiness.diagnostics` tuple. `generation.provider-not-ready`
is used by callers gating generation itself (see section 8) rather
than by any `readiness()` implementation shipped in this release,
which all use one of the other 7 more specific codes.

## 7. Backend API -- `GET /api/generation/providers/{domain}`

```json
{
  "default_provider_id": "placeholder-artwork",
  "providers": [
    {
      "provider_id": "placeholder-artwork",
      "display_name": "Placeholder Artwork",
      "registered": true,
      "enabled": true,
      "credentials_available": true,
      "configuration_valid": true,
      "ready": true,
      "default": true,
      "provider_kind": "placeholder",
      "capabilities": {
        "supports_artwork": true,
        "supports_reference_images": false,
        "supports_deterministic_output": true
      },
      "diagnostics": []
    },
    {
      "provider_id": "openai-artwork",
      "display_name": "OpenAI GPT Image",
      "registered": true,
      "enabled": true,
      "credentials_available": false,
      "configuration_valid": true,
      "ready": false,
      "default": false,
      "provider_kind": "real",
      "capabilities": { "...": "..." },
      "diagnostics": [
        {
          "code": "generation.credentials-missing",
          "severity": "error",
          "message": "OPENAI_API_KEY is not set...",
          "provider_id": "openai-artwork"
        }
      ]
    }
  ]
}
```

Read-only, sits alongside the pre-existing `/api/generation-providers`
dashboard -- this endpoint answers a narrower, domain-scoped,
readiness-first question. `404` for an unknown domain. Never returns
credentials -- structurally verified (a response-body walk asserting
no `api_key`/`credentials`/`secret` key appears anywhere).

## 8. Server-side generation gate

`ArtworkAuthoringService._require_ready(provider, generation_config)`
-- called in both `generate_artwork()` and `generate_for_target()`
immediately before `artwork_pipeline.generate_take()` -- raises
`ValueError` (surfaced as HTTP 409) if `provider.readiness(config=
...).ready` is `False`. This is what actually enforces "prevent
generation with a non-ready provider," regardless of how the provider
was resolved: an explicit `request.provider_id`, an explicit `numeria.
yaml` default, or the registry's own readiness-aware fallback. A
UI-level disabled `<option>` alone can't close this gap -- nothing
stops a direct API call from bypassing it.

## 9. Artwork Studio Provider Card

Never uses the raw provider id as the primary label (`display_name`
always). A non-ready provider's `<option>` is disabled (unless it's
the currently-selected value, so a producer can see *why* their
explicit choice isn't ready) and its label gets a `" -- Not Ready"`
suffix; its diagnostics render as a bulleted list under the field.

## 10. Generation Readiness Integration

New rows on the existing readiness card (`ArtworkGenerationPanel`):

**Blocking** (red, disables Generate): no Character selected; no
provider selected; provider not registered; provider disabled;
credentials missing; invalid provider configuration.

**Nonblocking warnings** (yellow, Generate still allowed): Appearance
Bible missing; Reference Set missing; selected provider doesn't
support reference images (only shown when a Reference Set has actually
resolved); optional Scene Plan not linked.

## 11. Generation Providers Studio -- operational dashboard

`/api/generation-providers`'s `RegisteredProviderModel` gained, per
provider: `display_name`, `provider_kind`, `registered`, `enabled`,
`credentials_available`, `configuration_valid`, `ready`, `default`,
`output_config` (model/size/quality/output_format from `numeria.
yaml`, `null` fields when unset), `diagnostics`. Sourced from the same
`provider_readiness_report()` the new endpoint calls, so the dashboard
and the endpoint can never disagree about whether a provider is ready.
Rendered as a card grid (replacing the old plain table, which had no
good place for multi-line diagnostics text). Domain status gained a
fourth value, `"Not Ready"` (a resolved default provider exists but
isn't ready), distinct from `"Ready"`/`"Configured"`/`"Unavailable"`.

## 12. Security requirements (hard constraints)

- Credentials remain server-side; Studio never reads `OPENAI_API_KEY`
  itself.
- Every readiness response exposes only boolean credential
  availability, never the credential value.
- Logs never print secret values.
- Diagnostics sanitize provider configuration -- no diagnostic message
  in this release's shipped providers ever interpolates a credential.
- Canon and build output contain no credentials (unaffected by this
  release -- credentials were never Canon content).
- Browser storage contains no provider credentials (the frontend never
  receives one to store).
- Studio never calls an external provider directly -- generation
  still only ever happens server-side, through the existing pipeline.

Verified structurally in this release's own tests: a response-body
walk over both the new and the enhanced dashboard endpoint's JSON
asserting no `api_key`/`apiKey`/`credentials`/`secret` key is present
anywhere, and direct assertions that a deliberately-constructed
`OpenAIArtworkProvider(api_key="sk-...")`'s `readiness()` output never
contains the literal key string in any field.

## Out of scope (per spec)

Real provider invocation changes, image persistence changes, real
preview rendering, retries, rate-limiting, quality evaluation of real
output, approve/publish workflow changes for a real image, actual
reference-image consumption by `OpenAIArtworkProvider.generate()`,
cost tracking, prompt overrides, batch generation. This release is
readiness detection, display, and selection -- not generation
behavior itself.

## Verification

See `ARTWORK_GENERATION_EXPERIENCE.md`'s own v1.6.3 section for the
full verification list (unit tests, integration tests, the 10-step
proof of concept, and the real-compile determinism check).
