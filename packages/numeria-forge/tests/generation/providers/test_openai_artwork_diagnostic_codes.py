"""v1.6.4 -- "First Real Image". Proves `OpenAIArtworkProvider.generate()`'s
own share of the spec's 10 stable `generation.*` diagnostic codes maps
exactly the way the module's updated docstring says: each `openai` SDK
exception class this adapter catches produces a `GenerationResult`
whose one diagnostic string is prefixed with the correct code, never
the pre-v1.6.4 generic `generation.provider-failed`/`generation.timeout`/
`generation.output-invalid`. Follows the exact mocked-`_client()`
convention `test_openai_artwork_style.py` already established -- never
hits the real network or requires the `openai` package to be
installed. Also proves the new `reference_images_supported` provenance
field `artwork.pipeline.generate_take()`'s own `generation.reference-
images-unsupported` check depends on."""

from __future__ import annotations

import base64
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from numeria_forge.artwork.prompt import ArtworkPrompt
from numeria_forge.generation.provider import DOMAIN_ARTWORK
from numeria_forge.generation.providers.openai_artwork import OpenAIArtworkProvider
from numeria_forge.generation.reference import ReferenceAsset
from numeria_forge.generation.request import GenerationRequest


def _fake_png_bytes(width: int = 4, height: int = 4) -> bytes:
    signature = bytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A])
    length = (13).to_bytes(4, "big")
    ihdr = b"IHDR"
    dims = width.to_bytes(4, "big") + height.to_bytes(4, "big")
    padding = b"\x00" * 5
    return signature + length + ihdr + dims + padding


class _FakeOpenAIError(Exception):
    """One base exception reused, subclassed per code below, so
    `isinstance` checks against `openai.<SpecificError>` behave
    exactly like the real SDK's own exception hierarchy would for the
    one class raised in each test -- never accidentally matching a
    sibling `except` clause earlier in `generate()`'s own chain."""


def _fake_openai_module() -> SimpleNamespace:
    """Every exception class `generate()`'s v1.6.4 mapping now
    catches, each its own distinct subclass -- unlike
    `test_openai_artwork_style.py`'s own fixture (which only needs
    enough shape for a never-raised except chain), this file actually
    raises each one, so `except (openai.BadRequestError, ...)`-style
    tuple clauses must find every named attribute or raise
    `AttributeError` while matching, not just `AuthenticationError`."""

    class AuthenticationError(_FakeOpenAIError):
        pass

    class RateLimitError(_FakeOpenAIError):
        pass

    class BadRequestError(_FakeOpenAIError):
        pass

    class PermissionDeniedError(_FakeOpenAIError):
        pass

    class UnprocessableEntityError(_FakeOpenAIError):
        pass

    class APITimeoutError(_FakeOpenAIError):
        pass

    class APIConnectionError(_FakeOpenAIError):
        pass

    class APIError(_FakeOpenAIError):
        pass

    return SimpleNamespace(
        AuthenticationError=AuthenticationError,
        RateLimitError=RateLimitError,
        BadRequestError=BadRequestError,
        PermissionDeniedError=PermissionDeniedError,
        UnprocessableEntityError=UnprocessableEntityError,
        APITimeoutError=APITimeoutError,
        APIConnectionError=APIConnectionError,
        APIError=APIError,
    )


def _raising_client(exc: Exception):
    # v1.17.0 -- "Visual Reference-Driven Scene Generation" extended
    # `generate()` to call `images.edit()` instead of `images.generate()`
    # whenever a request offers reference images against a model that
    # supports them (the default `gpt-image-1` now does) -- both
    # methods raise through the exact same exception-mapping block, so
    # every fake client here supports both, keeping every existing
    # exception-mapping test in this file exercising that shared path
    # regardless of which entry method ends up called.
    class _Images:
        def generate(self, **kwargs):
            raise exc

        def edit(self, **kwargs):
            raise exc

    return SimpleNamespace(images=_Images())


def _succeeding_client(image_bytes: bytes, *, track_calls: list | None = None):
    b64 = base64.b64encode(image_bytes).decode("ascii")
    response = SimpleNamespace(
        data=[SimpleNamespace(b64_json=b64, revised_prompt=None)],
    )

    class _Images:
        def generate(self, **kwargs):
            if track_calls is not None:
                track_calls.append(("generate", kwargs))
            return response

        def edit(self, **kwargs):
            if track_calls is not None:
                track_calls.append(("edit", kwargs))
            return response

    return SimpleNamespace(images=_Images())


@pytest.fixture
def fake_module() -> SimpleNamespace:
    return _fake_openai_module()


@pytest.fixture
def provider() -> OpenAIArtworkProvider:
    return OpenAIArtworkProvider(api_key="test-key-not-real")


def _request() -> GenerationRequest:
    return GenerationRequest(domain=DOMAIN_ARTWORK, prompt="a governed prompt")


@pytest.mark.parametrize(
    "exception_attr,expected_code",
    [
        ("AuthenticationError", "generation.authentication-failed"),
        ("RateLimitError", "generation.rate-limited"),
        ("BadRequestError", "generation.request-rejected"),
        ("PermissionDeniedError", "generation.request-rejected"),
        ("UnprocessableEntityError", "generation.request-rejected"),
        ("APITimeoutError", "generation.provider-timeout"),
        ("APIConnectionError", "generation.provider-unavailable"),
        ("APIError", "generation.provider-unavailable"),
    ],
)
def test_generate_maps_each_openai_exception_to_its_stable_code(
    provider: OpenAIArtworkProvider,
    fake_module: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    exception_attr: str,
    expected_code: str,
) -> None:
    exc_cls = getattr(fake_module, exception_attr)
    client = _raising_client(exc_cls("boom"))
    monkeypatch.setattr(provider, "_client", lambda: (fake_module, client))

    result = provider.generate(_request())

    assert result.success is False
    assert len(result.diagnostics) == 1
    assert result.diagnostics[0].startswith(f"{expected_code}: ")


def test_generate_maps_unexpected_exception_to_provider_unavailable(
    provider: OpenAIArtworkProvider,
    fake_module: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The final bare `except Exception` fallback -- anything the SDK
    raises that isn't one of the 7 specific classes above still maps
    to a stable code, never an unstructured crash."""

    client = _raising_client(RuntimeError("totally unexpected"))
    monkeypatch.setattr(provider, "_client", lambda: (fake_module, client))

    result = provider.generate(_request())

    assert result.success is False
    assert result.diagnostics[0].startswith("generation.provider-unavailable: ")


def test_generate_uses_invalid_output_code_for_unparseable_bytes(
    provider: OpenAIArtworkProvider,
    fake_module: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Renamed from the pre-v1.6.4 `generation.output-invalid` --
    proves the rename actually took, not just the docstring."""

    b64 = base64.b64encode(b"not a real png").decode("ascii")
    response = SimpleNamespace(data=[SimpleNamespace(b64_json=b64, revised_prompt=None)])

    class _Images:
        def generate(self, **kwargs):
            return response

    client = SimpleNamespace(images=_Images())
    monkeypatch.setattr(provider, "_client", lambda: (fake_module, client))

    result = provider.generate(_request())

    assert result.success is False
    assert result.diagnostics[0].startswith("generation.invalid-output: ")
    assert "generation.output-invalid" not in result.diagnostics[0]


def test_generate_calls_edit_endpoint_and_records_reference_images_supported_true(
    provider: OpenAIArtworkProvider,
    fake_module: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """v1.17.0 -- "Visual Reference-Driven Scene Generation".
    `OpenAIArtworkProvider`'s default model (`gpt-image-1`) is now in
    `MODELS_SUPPORTING_REFERENCE_IMAGES` -- when a request offers
    reference assets, `generate()` must call `client.images.edit()`
    (not `.generate()`), pass the reference file(s) through the
    `image` kwarg, and record `reference_images_supported: True` in
    provenance, the honest flip `capabilities`'s own updated docstring
    describes."""

    reference_path = tmp_path / "derivative-reference.png"
    reference_path.write_bytes(_fake_png_bytes())

    calls: list = []
    client = _succeeding_client(_fake_png_bytes(), track_calls=calls)
    monkeypatch.setattr(provider, "_client", lambda: (fake_module, client))

    assert provider.capabilities.supports_reference_images is True

    request = GenerationRequest(
        domain=DOMAIN_ARTWORK,
        prompt="a governed prompt",
        reference_assets=(
            ReferenceAsset(
                role="front_portrait",
                asset_id="NUM-ARTTAKE-000001",
                checksum="sha256:deadbeef",
                media_type="image/png",
                path=str(reference_path),
            ),
        ),
    )

    result = provider.generate(request)

    assert result.success is True
    assert result.metadata["reference_images_supported"] is True
    assert len(calls) == 1
    method_name, kwargs = calls[0]
    assert method_name == "edit"
    assert "image" in kwargs


def test_generate_omits_open_file_handle_from_request_parameters_provenance(
    provider: OpenAIArtworkProvider,
    fake_module: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """v1.17.2 regression -- a live Studio user hit
    `yaml.representer.RepresenterError: cannot represent an object`
    the first time a reference-guided Scene Illustration generation
    actually succeeded end to end. Root cause: `generate()` builds
    `request_kwargs["image"]` from `open(asset.path, "rb")` (the
    actual reference file handle(s) passed to `client.images.edit()`)
    and then recorded *all* of `request_kwargs` (minus only `prompt`)
    into `provenance["request_parameters"]` -- including that live,
    unclosed-at-record-time `BufferedReader`. That provenance dict
    flows verbatim into `ArtworkTake.generation.provider_metadata`
    (`artwork/pipeline.py`), which `yaml.safe_dump()` cannot ever
    serialize, so the crash landed several stages downstream of this
    provider, on the very first write of the take's `entity.yaml`. The
    fix excludes `"image"` from `request_parameters` the same way
    `"prompt"` was already excluded (the real reference identity is
    already recorded properly via `reference_asset_ids`, an id list,
    not raw file objects). This test proves both that `"image"` is
    absent from `request_parameters` and that the entire returned
    `result.metadata` dict is actually `yaml.safe_dump()`-able --
    the same call this bug crashed."""

    import yaml

    reference_path = tmp_path / "derivative-reference.png"
    reference_path.write_bytes(_fake_png_bytes())

    client = _succeeding_client(_fake_png_bytes())
    monkeypatch.setattr(provider, "_client", lambda: (fake_module, client))

    request = GenerationRequest(
        domain=DOMAIN_ARTWORK,
        prompt="a governed prompt",
        reference_assets=(
            ReferenceAsset(
                role="front_portrait",
                asset_id="NUM-ARTTAKE-000001",
                checksum="sha256:deadbeef",
                media_type="image/png",
                path=str(reference_path),
            ),
        ),
    )

    result = provider.generate(request)

    assert result.success is True
    assert "image" not in result.metadata["request_parameters"]
    # The real regression check: this must not raise `RepresenterError`.
    yaml.safe_dump(result.metadata, sort_keys=False, allow_unicode=True)


def test_generate_uses_generate_endpoint_when_model_lacks_reference_support(
    fake_module: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A model outside `MODELS_SUPPORTING_REFERENCE_IMAGES` (e.g.
    `dall-e-3`, which has no edit endpoint) still calls
    `images.generate()` even when the request offers reference assets
    -- `capabilities.supports_reference_images` stays honestly `False`
    for it, and `artwork.pipeline.generate_take()`'s own `generation.
    reference-images-unsupported` diagnostic still fires for that
    case, unchanged."""

    provider = OpenAIArtworkProvider(model="dall-e-3", api_key="test-key-not-real")
    assert provider.capabilities.supports_reference_images is False

    reference_path = tmp_path / "derivative-reference.png"
    reference_path.write_bytes(_fake_png_bytes())

    calls: list = []
    client = _succeeding_client(_fake_png_bytes(), track_calls=calls)
    monkeypatch.setattr(provider, "_client", lambda: (fake_module, client))

    request = GenerationRequest(
        domain=DOMAIN_ARTWORK,
        prompt="a governed prompt",
        reference_assets=(
            ReferenceAsset(
                role="front_portrait",
                asset_id="NUM-ARTTAKE-000001",
                checksum="sha256:deadbeef",
                media_type="image/png",
                path=str(reference_path),
            ),
        ),
    )

    result = provider.generate(request)

    assert result.success is True
    assert result.metadata["reference_images_supported"] is False
    assert len(calls) == 1
    method_name, _kwargs = calls[0]
    assert method_name == "generate"


def test_generate_reports_stable_code_when_reference_image_file_missing(
    provider: OpenAIArtworkProvider,
    fake_module: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A resolved reference asset whose file no longer exists on disk
    (moved/deleted out from under the take) fails with a stable
    `generation.reference-image-read-failed` diagnostic -- never an
    uncaught `FileNotFoundError` -- and never even reaches the network
    call, since no valid request can be built."""

    calls: list = []
    client = _succeeding_client(_fake_png_bytes(), track_calls=calls)
    monkeypatch.setattr(provider, "_client", lambda: (fake_module, client))

    request = GenerationRequest(
        domain=DOMAIN_ARTWORK,
        prompt="a governed prompt",
        reference_assets=(
            ReferenceAsset(
                role="front_portrait",
                asset_id="NUM-ARTTAKE-000001",
                checksum="sha256:deadbeef",
                media_type="image/png",
                path="/tmp/not-a-real-reference-image.png",
            ),
        ),
    )

    result = provider.generate(request)

    assert result.success is False
    assert result.diagnostics[0].startswith("generation.reference-image-read-failed: ")
    assert calls == []


def test_readiness_display_name_is_producer_facing(
    provider: OpenAIArtworkProvider,
) -> None:
    """v1.6.4 renamed the display name from "OpenAI GPT Image" to
    match every Studio-facing mockup in the spec -- `provider_id`
    itself is untouched."""

    readiness = provider.readiness()

    assert readiness.display_name == "OpenAI Image Provider"
    assert readiness.provider_id == "openai-artwork"


def test_legacy_bridge_still_threads_style_bible_id_into_provenance(
    provider: OpenAIArtworkProvider,
    fake_module: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Regression check: none of this release's exception-mapping or
    provenance changes touched the legacy bridge's own pre-existing
    style-provenance threading (v1.1.0)."""

    client = _succeeding_client(_fake_png_bytes())
    monkeypatch.setattr(provider, "_client", lambda: (fake_module, client))

    prompt = ArtworkPrompt(
        text="Detective Derivative. Rendered in the Storybook Illustration visual style.",
        character_id="NUM-CHR-000001",
        category="turnaround",
        style_bible_id="NUM-STYLE-000001",
        style_version="1.0",
    )

    generated = provider.legacy_artwork_provider.generate(prompt, {"seed": 1})

    assert generated.metadata["style_bible_id"] == "NUM-STYLE-000001"
    assert generated.metadata["style_version"] == "1.0"
