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
    class _Images:
        def generate(self, **kwargs):
            raise exc

    return SimpleNamespace(images=_Images())


def _succeeding_client(image_bytes: bytes):
    b64 = base64.b64encode(image_bytes).decode("ascii")
    response = SimpleNamespace(
        data=[SimpleNamespace(b64_json=b64, revised_prompt=None)],
    )

    class _Images:
        def generate(self, **kwargs):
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


def test_generate_records_reference_images_supported_false_when_offered_references(
    provider: OpenAIArtworkProvider,
    fake_module: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`OpenAIArtworkProvider.capabilities.supports_reference_images`
    is still `False` as of this release -- when a request offers
    reference assets anyway (an upstream Reference Set resolved), the
    returned provenance must say so explicitly, since this is exactly
    what `artwork.pipeline.generate_take()`'s new `generation.
    reference-images-unsupported` check reads to decide whether to
    warn."""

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
                path="/tmp/not-a-real-reference-image.png",
            ),
        ),
    )

    result = provider.generate(request)

    assert result.success is True
    assert result.metadata["reference_images_supported"] is False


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
