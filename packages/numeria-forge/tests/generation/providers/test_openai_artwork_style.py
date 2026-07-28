"""v1.1.0 -- "Artwork Style Bible Foundation". Proves the one thing
the spec's own Acceptance Criteria asks for by name: "OpenAI provider
receives resolved style information." Never hits the real network or
requires the `openai` package to be installed (mirrors this whole
adapter's own docstring: "verified structurally... with a mocked-
network integration test") -- `OpenAIArtworkProvider._client()` is
monkeypatched to return a fake `(openai_module, client)` pair whose
`images.generate(...)` returns a minimal, loosely-valid PNG response.
"""

from __future__ import annotations

import base64
from types import SimpleNamespace

import pytest

from numeria_forge.artwork.prompt import ArtworkPrompt
from numeria_forge.generation.providers.openai_artwork import OpenAIArtworkProvider
from numeria_forge.generation.providers.placeholder_artwork import PlaceholderArtworkProvider


def _fake_png_bytes(width: int = 4, height: int = 4) -> bytes:
    """Just enough of a PNG for `_png_dimensions()`'s loose structural
    check (signature + `IHDR` at byte 12 + width/height as big-endian
    uint32) -- not a real, renderable PNG, and doesn't need to be for
    this adapter's own bytes-extraction/dimension-reading logic, which
    never renders anything."""

    signature = bytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A])
    length = (13).to_bytes(4, "big")
    ihdr = b"IHDR"
    dims = width.to_bytes(4, "big") + height.to_bytes(4, "big")
    padding = b"\x00" * 5  # IHDR is 13 bytes total; 8 already used by dims
    return signature + length + ihdr + dims + padding


class _FakeOpenAIError(Exception):
    pass


def _fake_openai_module() -> SimpleNamespace:
    return SimpleNamespace(
        AuthenticationError=_FakeOpenAIError,
        APITimeoutError=_FakeOpenAIError,
        RateLimitError=_FakeOpenAIError,
        APIConnectionError=_FakeOpenAIError,
        APIError=_FakeOpenAIError,
    )


def _fake_client(image_bytes: bytes):
    b64 = base64.b64encode(image_bytes).decode("ascii")
    response = SimpleNamespace(
        data=[SimpleNamespace(b64_json=b64, revised_prompt=None)],
    )

    class _Images:
        def generate(self, **kwargs):
            return response

    return SimpleNamespace(images=_Images())


@pytest.fixture
def provider(monkeypatch: pytest.MonkeyPatch) -> OpenAIArtworkProvider:
    instance = OpenAIArtworkProvider(api_key="test-key-not-real")
    fake_module = _fake_openai_module()
    fake_client = _fake_client(_fake_png_bytes())
    monkeypatch.setattr(instance, "_client", lambda: (fake_module, fake_client))
    return instance


def test_legacy_bridge_threads_style_bible_id_into_provenance(
    provider: OpenAIArtworkProvider,
) -> None:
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


def test_legacy_bridge_omits_style_keys_when_no_style_resolved(
    provider: OpenAIArtworkProvider,
) -> None:
    """The other half of the regression contract: a prompt with no
    style (every call before this release) produces provenance with
    no `style_*` keys at all -- not `None`-valued keys, genuinely
    absent, same shape as before v1.1.0."""

    prompt = ArtworkPrompt(
        text="Detective Derivative. A confident detective.",
        character_id="NUM-CHR-000001",
        category="turnaround",
    )

    generated = provider.legacy_artwork_provider.generate(prompt, {"seed": 1})

    assert "style_bible_id" not in generated.metadata
    assert "style_version" not in generated.metadata


def test_placeholder_provider_ignores_style_field_entirely() -> None:
    """`PlaceholderArtworkProvider` needed zero code changes for
    v1.1.0 -- its legacy bridge is the raw `DeterministicRenderProvider`
    instance, which only ever reads `prompt.text`/`generation_params`.
    This test pins that: two prompts differing only in their
    `style_bible_id`/`style_version` fields (but identical `.text`)
    render byte-identical images, proving the placeholder never
    special-cases style metadata."""

    placeholder = PlaceholderArtworkProvider()

    no_style_prompt = ArtworkPrompt(
        text="Detective Derivative. A confident detective.",
        character_id="NUM-CHR-000001",
        category="turnaround",
    )
    styled_metadata_prompt = ArtworkPrompt(
        text="Detective Derivative. A confident detective.",
        character_id="NUM-CHR-000001",
        category="turnaround",
        style_bible_id="NUM-STYLE-000001",
        style_version="1.0",
    )

    image_a = placeholder.legacy_artwork_provider.generate(no_style_prompt, {"seed": 1})
    image_b = placeholder.legacy_artwork_provider.generate(styled_metadata_prompt, {"seed": 1})

    assert image_a.image_bytes == image_b.image_bytes
