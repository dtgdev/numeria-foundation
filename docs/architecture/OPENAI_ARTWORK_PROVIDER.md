# OpenAI Artwork Provider (v0.97.0)

## What this is

v0.96.0 built the seam; this release is the first thing plugged into
it:

```
Canon -> governed prompt builder -> GenerationRequest -> OpenAIArtworkProvider
                                                                |
                                                                v
                                                        GenerationResult
                                                                |
                                                                v
                                          artwork.validation.validate_image() (unchanged)
                                                                |
                                                                v
                                                  ArtworkTake (draft, unpublished)
```

`PlaceholderArtworkProvider`/`DeterministicRenderProvider` remain the
offline default -- this adapter is additive, registered only when
`OPENAI_API_KEY` is actually set (see "Offline safety" below). Per
spec, explicitly not attempted here: automatic provider fallback,
prompt editing, multi-provider comparison, AI planning, automatic
approval, asynchronous provider polling, animation or video
generation.

## 1. Built the other way around from `PlaceholderArtworkProvider`

v0.96.0's placeholder wraps an *existing* legacy `ArtworkProvider`
(`DeterministicRenderProvider`) and implements the new
`GenerationProvider` interface as a thin adapter on top of it. There
is no existing legacy OpenAI adapter to wrap -- this is the first real
network-backed provider -- so `OpenAIArtworkProvider`
(`numeria_forge.generation.providers.openai_artwork`) implements
`GenerationProvider.generate(request: GenerationRequest) ->
GenerationResult` **directly**, matching the spec's own diagram
above. All of the adapter's real logic (the network call, credential
handling, response normalization, failure mapping, provenance
construction) lives in that one method.

A small `_OpenAIArtworkLegacyBridge` (private, exposed only via
`.legacy_artwork_provider`) translates in the other direction, purely
so `artwork.pipeline.generate_take()`'s existing `provider:` parameter
-- unchanged since v0.67.0, still expecting `generate(prompt:
ArtworkPrompt, generation_params: dict) -> GeneratedImage` -- keeps
working completely unmodified:

```python
class _OpenAIArtworkLegacyBridge(ArtworkProvider):
    def generate(self, prompt, generation_params):
        request = GenerationRequest(domain="artwork", prompt=prompt.text, ...)
        result = self._outer.generate(request)   # the real method
        if not result.success:
            raise OpenAIArtworkProviderError("; ".join(result.diagnostics))
        output = result.outputs[0]
        return GeneratedImage(image_bytes=output.data, format=output.kind,
                               width=..., height=..., metadata=result.metadata)
```

## 2. Secure configuration

`OpenAIArtworkProvider.__init__` reads `OPENAI_API_KEY` from the
environment and raises `OpenAIArtworkProviderError` immediately if
unset -- the exact fail-fast-at-construction shape `OpenAITTSProvider`
(v0.74.0) already established for voice. Nothing in this codebase ever
asks for, sees, or stores the key itself. `numeria.yaml` only ever
records provider *selection*:

```yaml
generation:
  artwork:
    provider: openai-artwork
```

-- never credentials, unchanged from v0.96.0's `generation/config.py`.

## 3. Governed prompt construction

`generate()` reads only `request.prompt` (already-governed text) and
`request.metadata`. It never imports anything from
`numeria_forge.domain.canon`, never resolves a Character or Scene,
never builds a description itself -- the governed prompt is built
entirely upstream, unchanged, by `artwork.prompt.build_portrait_prompt()`/
`build_scene_prompt()`.

## 4. Provider-neutral output

`generate()` calls `client.images.generate(...)`, decodes the
returned `b64_json` (requested explicitly via `response_format=
"b64_json"` for every model except `gpt-image-1`, which rejects that
parameter outright and always returns base64 data anyway -- one
extraction code path regardless of model), and normalizes everything
into a `GenerationOutput(kind="png", data=..., media_type="image/png",
metadata={"width": ..., "height": ...})` inside a `GenerationResult`.
Width/height are never trusted from the `size` request parameter --
`_png_dimensions()` independently parses the real `IHDR` chunk of the
downloaded bytes.

## 5. Deterministic auditability, not deterministic pixels

Unlike `DeterministicRenderProvider`, two identical prompts will not
render identical bytes here. `generate()` records, in
`GenerationResult.metadata` (which flows through the legacy bridge
into `GeneratedImage.metadata`):

```python
{
    "provider_id": "openai-artwork",
    "provider_version": "1.0",
    "model": "gpt-image-1",
    "external_request_id": "req_...",       # best-effort, may be None
    "requested_at": "2026-07-28T05:55:55Z",
    "seed_requested": 7,                     # recorded even though not honored
    "seed_supported": False,                 # OpenAI Images API has no seed param
    "request_parameters": {"model": ..., "size": ..., "n": 1, ...},
    "revised_prompt": "...",                 # if the API returns one
    "normalized_prompt_checksum": "sha256:...",
    "output_checksum": "sha256:...",
}
```

`artwork.pipeline.generate_take()`/`generate_scene_take()` (v0.97.0,
additive change) fold this into the take's `generation.
provider_metadata` block **only when non-empty** -- `GeneratedImage`
gained a new `metadata: dict = field(default_factory=dict)` field, but
`DeterministicRenderProvider` never sets it, so every placeholder take
generated before and after this release has byte-for-byte the same
`generation:` shape (verified: see below). The Take entity itself
stays immutable once written -- provenance explains a specific
generation, it doesn't make one replayable.

## 6. Failure normalization

`generate()` never raises for an ordinary generation failure -- it
returns `GenerationResult(success=False, diagnostics=(...))`, the
contract `GenerationProvider.generate()`'s own docstring already
documents (unchanged from v0.96.0). Each diagnostic is prefixed with
the stable code it maps to:

| Failure | Diagnostic prefix |
|---|---|
| `openai.AuthenticationError` | `generation.authentication-failed:` |
| `openai.APITimeoutError` | `generation.timeout:` |
| `openai.RateLimitError` / `APIConnectionError` / `APIError` | `generation.provider-failed:` |
| response has no usable `b64_json` | `generation.output-invalid:` |
| downloaded bytes don't parse as a valid PNG | `generation.output-invalid:` |
| wrong `request.domain` | raises `UnsupportedCapabilityError` (caller precondition, not a result) |

The legacy bridge raises `OpenAIArtworkProviderError` (message
containing the code) when `result.success` is `False`, since the
legacy `ArtworkProvider` interface has no result wrapper to return
`False` through -- `pipeline.generate_take()` doesn't catch it, so it
propagates to the CLI/handler exactly like any other provider error
already does. A missing `openai` package raises the same way, from
`_client()`, uncaught -- a deployment problem, not a generation
attempt failing.

## 7. Output boundary

The provider's job stops at real bytes + independently-measured
dimensions in a `GenerationResult`. `artwork.pipeline.generate_take()`
still runs the existing, completely unchanged
`artwork.validation.validate_image()` on every take regardless of
provider. A response that reports success but decodes to bytes that
aren't a valid PNG is caught and turned into `generation.output-invalid`
*inside this adapter*, before it ever reaches the pipeline -- a
successful-looking response with bad bytes never becomes a fake
success.

## 8. Offline safety

`generation/defaults.py`'s `build_default_registry()` only registers
`OpenAIArtworkProvider` when `OPENAI_API_KEY` is set in the
environment, and swallows `OpenAIArtworkProviderError` if construction
fails for any other reason -- the placeholder providers remain the
only registered providers, and `get_default("artwork")` still resolves
to `placeholder-artwork`, exactly as before this release. `commands/
artwork.py`'s `forge artwork generate` now resolves its provider
through the same registry `_artwork_generate_handler()` already used
as of v0.96.0 (previously hardcoded to `DeterministicRenderProvider()`
directly) -- both surfaces now honor `numeria.yaml`'s
`generation.artwork.provider`, and both fall back to the placeholder
with no key and no `openai` package installed.

## Verification

Sandboxed (`/tmp`, never the real repo), with a mocked `openai` module
(this sandbox has no outbound network access and cannot install the
`openai` package -- identical situation to `OpenAITTSProvider`'s own,
documented in its module docstring):

- No `OPENAI_API_KEY`: `build_default_registry()` registers only the
  two placeholders; `OpenAIArtworkProvider()` constructed directly
  raises `OpenAIArtworkProviderError` immediately, no network/package
  needed.
- `OPENAI_API_KEY` set, `openai` package still absent:
  `openai-artwork` *is* registered (construction only checks the env
  var), but calling `.generate()` raises `OpenAIArtworkProviderError`
  from the lazy import, uncaught.
- Mocked success: `generate()` returns a real decoded PNG (64x64,
  measured from `IHDR`, not the requested size string), full
  provenance metadata, correct `request_parameters` (confirmed
  `gpt-image-1` never receives a `response_format` key).
- Mocked failures (`AuthenticationError`/`APITimeoutError`/
  `RateLimitError`/malformed base64/missing `b64_json`): each returns
  `GenerationResult(success=False, ...)` with the correct
  `generation.*`-prefixed diagnostic.
- Wrong domain (`"voice"`): raises `UnsupportedCapabilityError`.
- **End-to-end through the real, unmodified
  `artwork.pipeline.generate_take()`**: ran against a real eligible
  Artwork target in Detective Derivative's own Canon. Produced a real
  draft `ArtworkTake` with `generation.provider_id: openai-artwork`
  and a populated `generation.provider_metadata` block; `validate_image()`
  ran and passed on the mocked bytes.
- **Failure propagation**: a mocked auth failure raised
  `OpenAIArtworkProviderError` out of `generate_take()` uncaught, with
  `generation.authentication-failed` in the message.
- **Zero behavioral difference for the placeholder path**: generated
  another take via `PlaceholderArtworkProvider` in the same sandbox
  run -- its `generation:` block has no `provider_metadata` key at
  all, byte-for-byte the same shape as every take generated before
  this release.
- `ast.parse` + direct import: every new/edited module parses and
  imports cleanly with no `openai` package installed (confirms the
  lazy-import discipline holds).
- Real repository's own source tree confirmed to contain only the
  intended edits (`git status --porcelain`): `artwork/pipeline.py`,
  `artwork/providers/base.py`, `commands/artwork.py`,
  `generation/defaults.py`, `generation/providers/__init__.py`
  modified; `generation/providers/openai_artwork.py` new.

## What stays out

Per spec's own explicit list: automatic provider fallback, prompt
editing, multi-provider comparison, AI planning, automatic approval,
asynchronous provider polling, animation or video generation. Also
unattempted here, deliberately: a live smoke test against the real
OpenAI API (impossible from this sandbox -- must be run by whoever
deploys this, locally, with their own `OPENAI_API_KEY`), and any
change to `forge voice`'s pre-existing, unrelated `--provider` flag.
