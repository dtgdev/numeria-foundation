"""`OpenAIArtworkProvider` -- the first real cloud `GenerationProvider`
adapter (v0.97.0, "OpenAI Artwork Provider"), plugging into the
domain-neutral seam v0.96.0's "Creative Generation Provider Framework"
built for exactly this. `PlaceholderArtworkProvider` remains the
offline/test default -- this adapter is additive, not a replacement
(see `generation/defaults.py`'s own guard: this provider is only ever
registered when `OPENAI_API_KEY` is actually set).

Built the other way around from `PlaceholderArtworkProvider`: that
class wraps an *existing* legacy `ArtworkProvider`
(`DeterministicRenderProvider`) and implements the new
`GenerationProvider` interface as a thin adapter on top of it. There
is no existing legacy OpenAI adapter to wrap here -- this is the first
real network-backed provider -- so `OpenAIArtworkProvider` implements
`GenerationProvider.generate(request: GenerationRequest) ->
GenerationResult` directly, exactly matching the spec's own diagram
(`Canon -> governed prompt builder -> GenerationRequest ->
OpenAIArtworkProvider`), and exposes a small `legacy_artwork_provider`
bridge (`_OpenAIArtworkLegacyBridge`, below) purely so
`artwork.pipeline.generate_take()`'s existing `provider:` parameter
-- unchanged since v0.67.0, still expecting the legacy `ArtworkProvider`
shape (`generate(prompt: ArtworkPrompt, generation_params: dict) ->
GeneratedImage`) -- keeps working completely unmodified. All of this
adapter's real logic (the network call, credential handling, response
normalization, failure mapping, provenance construction) lives in the
one `generate()` method below; the bridge is a thin, dumb translator.

Reads `OPENAI_API_KEY` from the environment, the same convention
`OpenAITTSProvider` (v0.74.0) already established for voice: nothing
in this codebase ever asks for, sees, or stores the key itself, and
`numeria.yaml` only ever records provider *selection*
(`generation: artwork: provider: openai-artwork`), never credentials
(see `generation/config.py`'s own docstring).

Governed prompt construction: this adapter never touches Canon and
never builds a character description itself -- `request.prompt` is
already the finished, governed prompt text
`artwork.prompt.build_portrait_prompt()`/`build_scene_prompt()` built
upstream. `generate()` reads `request.prompt`/`request.metadata` only.

Deterministic auditability, not deterministic pixels: unlike
`DeterministicRenderProvider` (byte-for-byte reproducible given the
same seed), a real image model's output cannot be reproduced -- two
identical prompts will not render identical bytes. So this adapter
records, in `GenerationResult.metadata` (and, via the legacy bridge,
in `GeneratedImage.metadata` -> `ArtworkTake.generation.
provider_metadata`): the model actually used, an external request id
(best-effort -- see `_external_request_id()`), the request timestamp,
the raw request parameters sent, a normalized-prompt checksum, and an
output checksum -- enough to *explain* a specific generation even
though it can never be *replayed* byte-for-byte. OpenAI's Images API
has no public `seed` parameter (unlike some other providers) --
`capabilities.supports_seed` is honestly `False`; a caller-supplied
seed is recorded in provenance as "requested but not honored" rather
than silently dropped or silently pretended to work.

Failure normalization: `generate()` never raises for an ordinary
generation failure (auth rejected, request timed out, the API itself
failed, the response didn't contain usable image bytes) -- it returns
`GenerationResult(success=False, diagnostics=(...))` instead, exactly
the contract `GenerationProvider.generate()`'s own docstring already
documents. Each diagnostic string is prefixed with one of the 10
stable `generation.*` codes v1.6.4 -- "First Real Image" names
verbatim (`generation.provider-not-ready`, `.authentication-failed`,
`.rate-limited`, `.request-rejected`, `.provider-timeout`,
`.provider-unavailable`, `.invalid-output`, `.output-write-failed`,
`.quality-failed`, `.reference-images-unsupported` -- the last three
are recorded by `artwork.pipeline.generate_take()` itself, never by
this adapter), with the OpenAI SDK's own exception message kept
verbatim after it as diagnostic detail -- never invented or reworded.
`UnsupportedCapabilityError` is still *raised* for a wrong-domain
request, same as `PlaceholderArtworkProvider` -- that's a caller
precondition failure, not an ordinary generation failure. Since
v1.6.3 -- "Real Provider Readiness", a missing `OPENAI_API_KEY` no
longer raises at construction time -- this provider always
constructs and registers, so `readiness()` can explain *why* it isn't
ready; `generate()` itself still refuses to attempt a network call
with no key, via its own early guard (`generation.credentials-
missing`). A missing `openai` package still raises from `generate()`
directly, uncaught -- a deployment/setup problem, not an ordinary
generation attempt failing.

Output boundary: this adapter's own job stops at handing back real
bytes + a real, independently-measured width/height (see
`_png_dimensions()` -- parsed from the actual PNG `IHDR` chunk, never
trusted from the `size` request parameter) inside a `GenerationResult`.
`artwork.pipeline.generate_take()` still runs the existing
`artwork.validation.validate_image()` on every take regardless of
which provider produced it -- unchanged by this release. A response
whose bytes don't even parse as a valid PNG is treated as a failed
generation right here (`generation.invalid-output`) rather than
handed downstream as a fake success.

This sandbox has no outbound network access and the `openai` package
is not installed here (see `OpenAITTSProvider`'s own module docstring
for the same confirmed 403 proxy error) -- so, identically to that
adapter, this one has been verified structurally (interface
conformance) and with a mocked-network integration test, but never
actually run against the real OpenAI Images API from here. A genuine
live smoke test must be run by whoever deploys this, locally, with
their own `OPENAI_API_KEY` set.
"""

from __future__ import annotations

import hashlib
import os
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from numeria_forge.generation.config import GenerationConfig
    from numeria_forge.generation.readiness import ProviderReadiness

from numeria_forge.artwork.prompt import ArtworkPrompt
from numeria_forge.artwork.providers.base import ArtworkProvider, GeneratedImage
from numeria_forge.generation.errors import UnsupportedCapabilityError
from numeria_forge.generation.provider import (
    DOMAIN_ARTWORK,
    GenerationProvider,
    ProviderCapabilities,
)
from numeria_forge.generation.reference import ReferenceAsset
from numeria_forge.generation.request import GenerationRequest
from numeria_forge.generation.result import GenerationOutput, GenerationResult

PROVIDER_ID = "openai-artwork"
PROVIDER_VERSION = "1.0"

DEFAULT_MODEL = "gpt-image-1"
DEFAULT_SIZE = "1024x1024"

#: `gpt-image-1` rejects an explicit `response_format` parameter
#: outright (a hard API error) -- it always returns base64 image data.
#: Every other Images-API model (`dall-e-2`/`dall-e-3`) defaults to
#: returning a URL instead, so this adapter explicitly requests
#: `response_format="b64_json"` for those, keeping exactly one
#: bytes-extraction code path regardless of which model is configured.
MODELS_WITHOUT_RESPONSE_FORMAT_PARAM = {"gpt-image-1"}

#: v1.17.0 -- "Visual Reference-Driven Scene Generation". Models known
#: to accept reference images via OpenAI's Images-Edit endpoint
#: (`client.images.edit(image=..., prompt=..., ...)`), verified
#: against this repo's own installed `openai==2.48.0` SDK (`images.edit()`'s
#: `image` parameter accepts `Union[FileTypes, SequenceNotStr[FileTypes]]`
#: -- a single file or a list of up to 16, per that method's own
#: docstring). Deliberately a small, explicit allowlist rather than
#: "every model except a blocklist" -- OpenAI has historically shipped
#: new image models without edit-endpoint support on day one (`dall-e-3`
#: never gained one), so silently assuming a not-yet-verified model
#: supports references would be exactly the kind of unverified claim
#: this module's own docstring already warns against making about the
#: live API from this sandbox.
MODELS_SUPPORTING_REFERENCE_IMAGES = {"gpt-image-1", "gpt-image-1-mini", "dall-e-2"}

PNG_SIGNATURE = bytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A])


class OpenAIArtworkProviderError(RuntimeError):
    """Raised for adapter-level setup problems (a missing API key, a
    missing `openai` package) -- distinct from an ordinary generation
    failure (auth rejected, timeout, a bad response), which `generate()`
    reports as `GenerationResult(success=False, diagnostics=(...))`
    instead, never as a raised exception. Also raised by
    `_OpenAIArtworkLegacyBridge.generate()` when the wrapped
    `GenerationResult.success` is `False`, since the legacy
    `ArtworkProvider` interface (`generate() -> GeneratedImage`, no
    result wrapper) has no way to represent an unsuccessful attempt
    except by raising -- the stable `generation.*` code stays embedded
    in the message either way, since `pipeline.generate_take()` never
    inspects a raised exception's type, only prints its message."""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256(data: bytes) -> str:
    return f"sha256:{hashlib.sha256(data).hexdigest()}"


def _is_valid_size(size: str) -> bool:
    """`True` iff `size` is a well-formed `WIDTHxHEIGHT` value with two
    positive integers -- what `readiness()` checks a configured
    `generation.artwork.providers.openai-artwork.size` setting against
    (v1.6.3 -- "Real Provider Readiness"). Deliberately permissive
    about which specific sizes OpenAI's own API actually accepts (this
    adapter has no built-in enum of valid Images-API sizes to validate
    against, and hardcoding one would go stale the moment OpenAI adds a
    new model/size combination) -- this only catches a structurally
    malformed value (`"square"`, `"1024"`, `"0x0"`, `"-1x100"`),
    exactly the class of misconfiguration `generation.
    output-size-invalid` exists to diagnose."""

    parts = size.lower().split("x")
    if len(parts) != 2:
        return False
    try:
        width, height = int(parts[0]), int(parts[1])
    except ValueError:
        return False
    return width > 0 and height > 0


def _png_dimensions(data: bytes) -> tuple[int, int] | None:
    """Independently measure a PNG's real width/height from its own
    `IHDR` chunk -- never trusted from the `size` request parameter we
    sent, since a response claiming success with bytes that don't
    actually match (or don't even parse as a PNG at all) is exactly
    the "successful provider response with invalid bytes" failure mode
    `generate()` must catch itself rather than pass downstream as a
    fake success. Returns `None` (not a raise) for anything that isn't
    a well-formed PNG signature + IHDR -- `generate()`'s caller decides
    what a `None` here means."""

    if data[:8] != PNG_SIGNATURE:
        return None
    if len(data) < 24 or data[12:16] != b"IHDR":
        return None

    width = int.from_bytes(data[16:20], "big")
    height = int.from_bytes(data[20:24], "big")
    if width <= 0 or height <= 0:
        return None
    return width, height


class OpenAIArtworkProvider(GenerationProvider):
    """Real cloud artwork generation via OpenAI's Images API
    (`client.images.generate(...)`).

    `model` is this adapter's own default, used whenever a
    `GenerationRequest`'s `metadata["generation_params"]` doesn't
    specify a request-level `model` -- callers can override per take
    without constructing a new provider, the same convention
    `OpenAITTSProvider` already established. `api_key` defaults to
    reading `OPENAI_API_KEY` from the environment; pass it explicitly
    only for testing, never from anything that reads user input."""

    def __init__(self, *, model: str = DEFAULT_MODEL, api_key: str | None = None) -> None:
        self._model = model
        self._api_key = api_key or os.environ.get("OPENAI_API_KEY")

        # v1.6.3 -- "Real Provider Readiness". This constructor no
        # longer raises `OpenAIArtworkProviderError` for a missing
        # `OPENAI_API_KEY` (pre-v1.6.3 behavior). A Foundation with no
        # key configured must still be able to *construct and register*
        # this provider -- so `readiness()` can honestly report
        # `credentials_available=False` with a `generation.
        # credentials-missing` diagnostic, and the Studio can show
        # *why* OpenAI isn't ready, instead of the provider vanishing
        # from the registry entirely with no explanation (see
        # `generation/defaults.py`'s own updated docstring, and this
        # module's own docstring above on why "registered" and "ready"
        # are now two different questions). `generate()` itself still
        # refuses to attempt a real network call with no key -- see its
        # own early guard below -- so this relaxation never lets a
        # request reach OpenAI without credentials.

    @property
    def provider_id(self) -> str:
        return PROVIDER_ID

    @property
    def provider_version(self) -> str:
        return PROVIDER_VERSION

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            artwork=True,
            # OpenAI's Images API has no public `seed` parameter --
            # honestly `False` rather than silently ignoring a
            # caller-supplied seed and pretending it was honored.
            supports_seed=False,
            supports_negative_prompt=False,
            supports_transparency=False,
            max_resolution=(1536, 1536),
            # v1.17.0 -- "Visual Reference-Driven Scene Generation".
            # `True` iff the configured model is one `generate()`
            # itself actually knows how to call the Images-Edit
            # endpoint for (`MODELS_SUPPORTING_REFERENCE_IMAGES` above)
            # -- computed from live adapter state, not hardcoded,
            # exactly the "structural readiness now, live behavior
            # later" flip this property's own v1.5.0 docstring already
            # anticipated: `generate()` below now actually calls
            # `client.images.edit(image=[...], ...)` whenever
            # `request.reference_assets` is non-empty AND the model
            # supports it, falling back to the unchanged
            # `client.images.generate()` text-to-image call otherwise
            # (including for a reference-capable request against a
            # model that isn't in the allowlist -- that case is still
            # honestly `False` here, so `artwork.pipeline.
            # generate_take()`'s existing `generation.reference-images-
            # unsupported` diagnostic still fires for it).
            supports_reference_images=self._model in MODELS_SUPPORTING_REFERENCE_IMAGES,
        )

    def readiness(
        self, *, config: "GenerationConfig | None" = None
    ) -> "ProviderReadiness":
        """v1.6.3 -- "Real Provider Readiness". Checks, in order:
        registered (always `True` -- this method only ever runs on an
        already-constructed, already-registered instance); enabled
        (`numeria.yaml`'s own `generation.artwork.providers.
        openai-artwork.enabled`, defaulting to `True` when unconfigured
        -- an operator must explicitly opt out, not opt in, to match
        "registers unconditionally" below); `OPENAI_API_KEY` available;
        configured model nonempty; configured `output_format` (if set)
        is `"png"` (the only format this adapter's own `generate()`
        ever produces -- see `_extract_image_bytes()`/`_png_dimensions()`
        above); configured `size` (if set) matches `WIDTHxHEIGHT` with
        positive integers. `ready` is `True` only when every one of
        those holds -- never merely because this class exists and is
        importable, per this method's own base-class contract."""

        from numeria_forge.generation.readiness import (
            CODE_CREDENTIALS_MISSING,
            CODE_MODEL_MISSING,
            CODE_OUTPUT_FORMAT_UNSUPPORTED,
            CODE_OUTPUT_SIZE_INVALID,
            CODE_PROVIDER_DISABLED,
            GenerationDiagnostic,
            ProviderReadiness,
        )
        from numeria_forge.diagnostics import Severity

        settings = config.settings_for(DOMAIN_ARTWORK, self.provider_id) if config else {}

        diagnostics: list[GenerationDiagnostic] = []

        enabled = bool(settings.get("enabled", True))
        if not enabled:
            diagnostics.append(
                GenerationDiagnostic(
                    code=CODE_PROVIDER_DISABLED,
                    severity=Severity.ERROR,
                    message=(
                        f"'{self.provider_id}' is disabled in numeria.yaml "
                        "(generation.artwork.providers.openai-artwork.enabled: false)."
                    ),
                    provider_id=self.provider_id,
                )
            )

        credentials_available = bool(self._api_key)
        if not credentials_available:
            diagnostics.append(
                GenerationDiagnostic(
                    code=CODE_CREDENTIALS_MISSING,
                    severity=Severity.ERROR,
                    message=(
                        "OPENAI_API_KEY is not set. Export it in your own "
                        "shell environment to make this provider ready -- "
                        "it is never read from numeria.yaml or from the "
                        "Studio itself."
                    ),
                    provider_id=self.provider_id,
                )
            )

        configured_model = str(settings.get("model", self._model) or "")
        model_missing = not configured_model.strip()
        if model_missing:
            diagnostics.append(
                GenerationDiagnostic(
                    code=CODE_MODEL_MISSING,
                    severity=Severity.ERROR,
                    message=(
                        "No model is configured for "
                        f"'{self.provider_id}' (generation.artwork.providers."
                        "openai-artwork.model is empty)."
                    ),
                    provider_id=self.provider_id,
                )
            )

        output_format = settings.get("output_format")
        output_format_valid = output_format is None or str(output_format).lower() == "png"
        if not output_format_valid:
            diagnostics.append(
                GenerationDiagnostic(
                    code=CODE_OUTPUT_FORMAT_UNSUPPORTED,
                    severity=Severity.ERROR,
                    message=(
                        f"Configured output_format '{output_format}' is not "
                        "supported -- this provider only ever produces png."
                    ),
                    provider_id=self.provider_id,
                )
            )

        size_setting = settings.get("size")
        size_valid = True
        if size_setting is not None:
            size_valid = _is_valid_size(str(size_setting))
            if not size_valid:
                diagnostics.append(
                    GenerationDiagnostic(
                        code=CODE_OUTPUT_SIZE_INVALID,
                        severity=Severity.ERROR,
                        message=(
                            f"Configured size '{size_setting}' is not a valid "
                            "WIDTHxHEIGHT value."
                        ),
                        provider_id=self.provider_id,
                    )
                )

        configuration_valid = not model_missing and output_format_valid and size_valid
        # `generation.configuration-invalid` (CODE_CONFIGURATION_INVALID)
        # itself is reserved for a configuration problem that isn't
        # already covered by one of the more specific codes above
        # (model/output-format/size) -- every configuration problem
        # this provider currently checks for already has its own
        # specific diagnostic, so the generic code is never emitted
        # here today.

        ready = enabled and credentials_available and configuration_valid

        return ProviderReadiness(
            provider_id=self.provider_id,
            # v1.6.4 -- "First Real Image". Renamed from "OpenAI
            # GPT Image" to match every Studio-facing mockup this
            # release specifies -- purely cosmetic, `provider_id`
            # ("openai-artwork") is completely unchanged and remains
            # the one stable identifier anything persists or keys off.
            display_name="OpenAI Image Provider",
            registered=True,
            enabled=enabled,
            credentials_available=credentials_available,
            configuration_valid=configuration_valid,
            ready=ready,
            default=False,
            provider_kind="real",
            capabilities=self.capabilities,
            diagnostics=tuple(diagnostics),
        )

    @property
    def legacy_artwork_provider(self) -> ArtworkProvider:
        """A thin `ArtworkProvider`-shaped bridge onto this adapter's
        own `generate()`, for the one remaining internal caller that
        still needs the original interface:
        `artwork.pipeline.generate_take()`'s own `provider:` parameter,
        whose signature this release does not change. Mirrors
        `PlaceholderArtworkProvider.legacy_artwork_provider`'s role
        exactly, built the other way around (see this module's own
        docstring)."""

        return _OpenAIArtworkLegacyBridge(self)

    def _client(self):
        # Imported lazily, inside the method rather than at module
        # top-level, so `numeria_forge.generation.providers` -- and
        # everything downstream of it -- keeps importing cleanly for
        # anyone who hasn't installed the optional `openai` extra
        # (`pip install numeria-forge[openai]`). Only actually calling
        # `generate()` requires the dependency to be present. Uncaught
        # here deliberately: a missing package is a deployment/setup
        # problem, not an ordinary generation failure -- see this
        # module's own docstring on failure normalization.
        try:
            import openai
        except ImportError as error:
            raise OpenAIArtworkProviderError(
                "The 'openai' package is not installed. Install it "
                "with `pip install numeria-forge[openai]` (or "
                "`pip install openai` directly) to use the "
                "openai-artwork provider."
            ) from error

        return openai, openai.OpenAI(api_key=self._api_key)

    def generate(self, request: GenerationRequest) -> GenerationResult:
        if not self.capabilities.supports_domain(request.domain):
            raise UnsupportedCapabilityError(
                f"'{self.provider_id}' does not support domain "
                f"'{request.domain}' (supports: {DOMAIN_ARTWORK})"
            )

        # v1.6.3 -- "Real Provider Readiness". The constructor no
        # longer refuses to build this provider without a key (so a
        # keyless Foundation can still register it and report *why* it
        # isn't ready -- see __init__'s own updated docstring). This
        # early guard is what actually keeps that relaxation safe: no
        # request reaches `self._client()` -- and therefore no network
        # call is ever attempted -- without a real key present. Every
        # caller of `generate()` should already have checked
        # `readiness().ready` first (the Studio's own pre-flight gate,
        # `GenerationProviderRegistry.get_default()`'s own readiness
        # awareness), so this is a defense-in-depth backstop, not the
        # primary gate.
        if not self._api_key:
            return GenerationResult(
                success=False,
                diagnostics=(
                    "generation.credentials-missing: OPENAI_API_KEY is "
                    "not available.",
                ),
            )

        generation_params: dict[str, Any] = dict(
            request.metadata.get("generation_params") or {}
        )
        model = str(generation_params.get("model", self._model))
        size = str(generation_params.get("size", DEFAULT_SIZE))
        quality = generation_params.get("quality")

        request_kwargs: dict[str, Any] = {
            "model": model,
            "prompt": request.prompt,
            "size": size,
            "n": 1,
        }
        if quality is not None:
            request_kwargs["quality"] = str(quality)
        if model not in MODELS_WITHOUT_RESPONSE_FORMAT_PARAM:
            request_kwargs["response_format"] = "b64_json"

        openai, client = self._client()
        requested_at = _utc_now_iso()

        # v1.17.0 -- "Visual Reference-Driven Scene Generation". When
        # this request carries reference images AND the configured
        # model actually supports the edit endpoint
        # (`capabilities.supports_reference_images`, computed from the
        # same `MODELS_SUPPORTING_REFERENCE_IMAGES` allowlist), this
        # provider now genuinely calls `client.images.edit(image=...)`
        # instead of `client.images.generate()` -- the one piece of
        # this adapter that was, before this release, structurally
        # wired but never actually live (see `capabilities`'s own
        # updated docstring). Reference image files are opened here,
        # immediately before the call, and always closed in the
        # `finally` below regardless of success/failure -- never left
        # open across a network round trip longer than necessary.
        use_reference_images = bool(request.reference_assets) and (
            self.capabilities.supports_reference_images
        )
        reference_files: list[Any] = []
        if use_reference_images:
            try:
                reference_files = [
                    open(asset.path, "rb") for asset in request.reference_assets
                ]
            except OSError as error:
                return GenerationResult(
                    success=False,
                    diagnostics=(
                        "generation.reference-image-read-failed: could not "
                        f"read a reference image file for this request -- {error}",
                    ),
                )
            request_kwargs["image"] = (
                reference_files if len(reference_files) > 1 else reference_files[0]
            )

        api_call = client.images.edit if use_reference_images else client.images.generate

        # v1.6.4 -- "First Real Image". Exception mapping split to the
        # 10 stable `generation.*` diagnostic codes the spec's own
        # "Structured Failure Handling" section names verbatim --
        # before this release everything but authentication/timeout
        # collapsed into one generic `generation.provider-failed`
        # code, which told a caller *that* something went wrong but
        # not which of "retry later" (rate-limited), "fix the prompt"
        # (request-rejected), or "OpenAI is down" (provider-
        # unavailable) applied. `openai`'s own exception hierarchy
        # already distinguishes exactly these cases -- this just
        # surfaces that distinction as a stable code rather than
        # collapsing it. Unchanged by the v1.17.0 edit-endpoint branch
        # above -- `api_call` is either `images.generate` or
        # `images.edit`, but both raise from the same `openai`
        # exception hierarchy, so one mapping still covers both.
        try:
            try:
                response = api_call(**request_kwargs)
            except openai.AuthenticationError as error:
                return GenerationResult(
                    success=False,
                    diagnostics=(f"generation.authentication-failed: {error}",),
                )
            except openai.RateLimitError as error:
                return GenerationResult(
                    success=False,
                    diagnostics=(f"generation.rate-limited: {error}",),
                )
            except (
                openai.BadRequestError,
                openai.PermissionDeniedError,
                openai.UnprocessableEntityError,
            ) as error:
                return GenerationResult(
                    success=False,
                    diagnostics=(f"generation.request-rejected: {error}",),
                )
            except openai.APITimeoutError as error:
                return GenerationResult(
                    success=False,
                    diagnostics=(f"generation.provider-timeout: {error}",),
                )
            except openai.APIConnectionError as error:
                return GenerationResult(
                    success=False,
                    diagnostics=(
                        f"generation.provider-unavailable: connection error -- {error}",
                    ),
                )
            except openai.APIError as error:
                return GenerationResult(
                    success=False,
                    diagnostics=(f"generation.provider-unavailable: {error}",),
                )
            except Exception as error:  # noqa: BLE001 -- ordinary generation failure, not a caller precondition; see GenerationProvider.generate()'s own docstring.
                return GenerationResult(
                    success=False,
                    diagnostics=(
                        f"generation.provider-unavailable: unexpected error -- {error}",
                    ),
                )
        finally:
            for handle in reference_files:
                handle.close()

        image_bytes = _extract_image_bytes(response)
        if image_bytes is None:
            return GenerationResult(
                success=False,
                diagnostics=(
                    "generation.invalid-output: OpenAI's response contained "
                    "neither b64_json image data nor a usable data field.",
                ),
            )

        dimensions = _png_dimensions(image_bytes)
        if dimensions is None:
            return GenerationResult(
                success=False,
                diagnostics=(
                    "generation.invalid-output: OpenAI returned a successful "
                    "response, but the downloaded bytes do not parse as a "
                    "valid PNG image.",
                ),
            )
        width, height = dimensions

        image_entry = response.data[0]
        revised_prompt = getattr(image_entry, "revised_prompt", None)
        external_request_id = _external_request_id(response)

        provenance: dict[str, Any] = {
            "provider_id": self.provider_id,
            "provider_version": self.provider_version,
            "model": model,
            "external_request_id": external_request_id,
            "requested_at": requested_at,
            "seed_requested": request.seed,
            "seed_supported": False,
            # v1.17.2 -- "prompt" was already excluded (recorded
            # separately, verbatim, as `normalized_prompt_checksum`
            # below); "image" must be excluded the same way whenever
            # this was an `images.edit()` call (`use_reference_images`
            # above), since `request_kwargs["image"]` holds the actual
            # open `BufferedReader` handle(s) this method opened just
            # above -- not a JSON/YAML-safe value. Recording *that*
            # object here previously crashed every downstream
            # `yaml.safe_dump()` of the resulting `ArtworkTake` (via
            # `generation.provider_metadata`) with
            # `RepresenterError: cannot represent an object`, the
            # moment a real reference-guided generation actually
            # succeeded. Reference provenance is already recorded
            # properly below via `reference_asset_ids` (asset ids, not
            # raw file objects), so nothing is lost by omitting the
            # handle itself here.
            "request_parameters": {
                k: v for k, v in request_kwargs.items() if k not in ("prompt", "image")
            },
            "revised_prompt": revised_prompt,
            "normalized_prompt_checksum": _sha256(request.prompt.encode("utf-8")),
            "output_checksum": _sha256(image_bytes),
        }
        # v1.1.0 -- "Artwork Style Bible Foundation". Only present when
        # the caller's `GenerationRequest.metadata` actually carried a
        # style (see `_OpenAIArtworkLegacyBridge.generate()` above) --
        # a request generated with no Style Bible resolved gets exactly
        # the provenance shape this adapter always produced.
        if request.metadata.get("style_bible_id") is not None:
            provenance["style_bible_id"] = request.metadata["style_bible_id"]
            provenance["style_version"] = request.metadata.get("style_version")
        # v1.5.0 -- "Character Reference Set Foundation". Same
        # conditional-recording rule as `style_bible_id` above.
        if request.metadata.get("reference_set_id") is not None:
            provenance["reference_set_id"] = request.metadata["reference_set_id"]
            provenance["reference_version"] = request.metadata.get("reference_version")
        if request.reference_assets:
            provenance["reference_asset_ids"] = [
                asset.asset_id for asset in request.reference_assets
            ]
            # v1.6.4 -- "First Real Image". Recorded whenever reference
            # assets were offered to this provider, regardless of
            # whether it actually consumed them -- `False` here (this
            # provider's own `capabilities.supports_reference_images`,
            # still `False` as of this release -- see that property's
            # own docstring) is exactly what lets `artwork.pipeline.
            # generate_take()` raise the `generation.reference-images-
            # unsupported` diagnostic instead of a producer silently
            # assuming a Reference Set actually guided this image.
            provenance["reference_images_supported"] = (
                self.capabilities.supports_reference_images
            )

        output = GenerationOutput(
            kind="png",
            data=image_bytes,
            media_type="image/png",
            metadata={"width": width, "height": height},
        )
        return GenerationResult(success=True, outputs=(output,), metadata=provenance)


def _extract_image_bytes(response) -> bytes | None:
    """Pull raw PNG bytes out of an Images API response. This adapter
    always requests base64 data (either implicitly, for `gpt-image-1`,
    which never returns anything else, or explicitly via
    `response_format="b64_json"` for every other model) specifically
    so exactly one extraction path is ever needed -- no separate
    "download from a URL" branch to get wrong in a sandbox that can
    never actually exercise it."""

    import base64

    data = getattr(response, "data", None)
    if not data:
        return None

    entry = data[0]
    b64 = getattr(entry, "b64_json", None)
    if not b64:
        return None

    try:
        return base64.b64decode(b64)
    except Exception:  # noqa: BLE001 -- malformed base64 is an output-invalid case, not a crash.
        return None


def _external_request_id(response) -> str | None:
    """Best-effort request id for audit provenance -- recent
    `openai-python` versions (1.x) attach a private `_request_id`
    attribute to response objects, sourced from the API's own
    `x-request-id` response header. Never fabricated: `None` when the
    installed SDK version doesn't expose it, rather than guessing."""

    return getattr(response, "_request_id", None)


class _OpenAIArtworkLegacyBridge(ArtworkProvider):
    """The `ArtworkProvider`-shaped view of one `OpenAIArtworkProvider`
    -- exists only so `artwork.pipeline.generate_take()`'s unchanged
    `provider:` parameter can keep calling `generate(prompt,
    generation_params) -> GeneratedImage`, translating to and from the
    real, domain-neutral `GenerationRequest`/`GenerationResult` this
    provider's own `generate()` actually speaks. Holds no state or
    logic of its own beyond that translation."""

    def __init__(self, outer: OpenAIArtworkProvider) -> None:
        self._outer = outer

    @property
    def provider_id(self) -> str:
        return self._outer.provider_id

    @property
    def provider_version(self) -> str:
        return self._outer.provider_version

    def generate(self, prompt: ArtworkPrompt, generation_params: dict) -> GeneratedImage:
        metadata: dict = {
            "generation_params": generation_params,
            "character_id": prompt.character_id,
            "category": prompt.category,
        }
        # v1.1.0 -- "Artwork Style Bible Foundation". `prompt.text`
        # already contains the style clause (folded in upstream by
        # `artwork.prompt`'s own `_style_clause()`, if a style was
        # resolved) -- this provider never reconstructs or alters
        # prompt text from style fields itself (that would be exactly
        # the "provider-specific prompt hack" the spec's Out of Scope
        # section forbids). `style_bible_id` is threaded through
        # purely so `OpenAIArtworkProvider.generate()` can record it
        # into its own returned provenance below, proving (for the
        # integration test, and for any real take's audit trail) that
        # this adapter genuinely received the resolved style, not just
        # that the text happened to look right.
        if prompt.style_bible_id is not None:
            metadata["style_bible_id"] = prompt.style_bible_id
            metadata["style_version"] = prompt.style_version

        # v1.5.0 -- "Character Reference Set Foundation". Same
        # "thread it through purely for provenance/future readiness"
        # reasoning as `style_bible_id` above -- `prompt.references`
        # already carries each `ResolvedReferenceAsset` this take's
        # own `CharacterReferenceSet` resolved to (if any); this
        # bridge translates each one into the domain-neutral
        # `ReferenceAsset` shape `GenerationRequest.reference_assets`
        # expects, so a real reference-capable provider (or this one,
        # once it calls a reference-guided endpoint -- see
        # `capabilities.supports_reference_images`'s own docstring)
        # receives them structurally, never as invented prompt text.
        if prompt.reference_set_id is not None:
            metadata["reference_set_id"] = prompt.reference_set_id
            metadata["reference_version"] = prompt.reference_version

        reference_assets = tuple(
            ReferenceAsset(
                role=reference.role,
                asset_id=reference.artwork_take_id,
                checksum=reference.checksum,
                media_type="image/png",
                path=reference.image_path,
            )
            for reference in prompt.references
        )

        request = GenerationRequest(
            domain=DOMAIN_ARTWORK,
            prompt=prompt.text,
            seed=generation_params.get("seed"),
            metadata=metadata,
            reference_assets=reference_assets,
        )

        result = self._outer.generate(request)

        if not result.success:
            raise OpenAIArtworkProviderError(
                "; ".join(result.diagnostics)
                or "OpenAI artwork generation failed with no diagnostic detail."
            )

        output = result.outputs[0]
        return GeneratedImage(
            image_bytes=output.data,
            format=output.kind,
            width=output.metadata["width"],
            height=output.metadata["height"],
            metadata=result.metadata,
        )
