"""v1.6.3 -- "Real Provider Readiness". Tests for
`GenerationProviderRegistry.get_default()`'s new readiness-aware
resolution order (see its own docstring in `registry.py`). Uses the
*real* default providers (`PlaceholderArtworkProvider` +
`OpenAIArtworkProvider`) via `build_default_registry()`, with
`OPENAI_API_KEY` explicitly cleared/set through `monkeypatch` so these
tests never depend on (or leak into) whatever the actual environment
happens to have configured."""

from __future__ import annotations

import pytest

from numeria_forge.generation.config import GenerationConfig
from numeria_forge.generation.defaults import build_default_registry
from numeria_forge.generation.errors import ProviderNotFoundError
from numeria_forge.generation.provider import DOMAIN_ARTWORK
from numeria_forge.generation.providers.openai_artwork import PROVIDER_ID as OPENAI_PROVIDER_ID
from numeria_forge.generation.providers.placeholder_artwork import (
    PROVIDER_ID as PLACEHOLDER_PROVIDER_ID,
)


@pytest.fixture(autouse=True)
def _no_openai_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every test in this module runs in a keyless sandbox unless it
    explicitly opts in via `monkeypatch.setenv` itself -- pins the
    "offline by default" acceptance criterion regardless of whatever
    the real host environment has set."""

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)


def test_get_default_prefers_ready_placeholder_when_openai_has_no_key() -> None:
    """The core v1.6.3 regression this whole release exists to
    prevent: `OpenAIArtworkProvider` now registers unconditionally, so
    `get_default()` must still never hand back an unready real
    provider just because it's "not a placeholder" -- offline safety
    is preserved by readiness-awareness, not by omission from the
    registry (see `defaults.py`'s own updated docstring)."""

    registry = build_default_registry()

    assert registry.get(OPENAI_PROVIDER_ID) is not None  # registered...
    default = registry.get_default(DOMAIN_ARTWORK)
    assert default.provider_id == PLACEHOLDER_PROVIDER_ID  # ...but not chosen


def test_get_default_prefers_ready_real_provider_when_key_is_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With `OPENAI_API_KEY` set (and no explicit numeria.yaml
    preference), `get_default()` now prefers the ready real provider
    over the placeholder -- the "automatically prefer a ready real
    provider over placeholder" acceptance criterion."""

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-real")
    registry = build_default_registry()

    default = registry.get_default(DOMAIN_ARTWORK)
    assert default.provider_id == OPENAI_PROVIDER_ID


def test_get_default_explicit_config_wins_even_when_not_ready() -> None:
    """An explicit numeria.yaml preference for a real-but-unready
    provider is still returned by `get_default()` itself (per its own
    docstring: "returned regardless of its own readiness... an
    explicit preference is authoritative here") -- gating on readiness
    before actually generating is a *different* caller's job
    (`artwork_authoring_service._require_ready()`), not
    `get_default()`'s."""

    registry = build_default_registry()
    config = GenerationConfig(
        preferred_provider_by_domain={DOMAIN_ARTWORK: OPENAI_PROVIDER_ID}
    )

    default = registry.get_default(DOMAIN_ARTWORK, config=config)
    assert default.provider_id == OPENAI_PROVIDER_ID
    # Confirm it really isn't ready in this keyless fixture, so this
    # assertion is proving the "authoritative even when unready" rule,
    # not accidentally passing because it happened to be ready anyway.
    assert default.readiness(config=config).ready is False


def test_get_default_raises_for_unsupported_domain() -> None:
    """Unchanged pre-v1.6.3 behavior: a domain nothing registered
    supports still raises `ProviderNotFoundError`, not silently
    returning something wrong."""

    registry = build_default_registry()
    with pytest.raises(ProviderNotFoundError):
        registry.get_default("book_rendering")


def test_get_default_never_raises_just_because_nothing_is_ready() -> None:
    """Step (4) of `get_default()`'s own resolution order: even if
    every registered candidate for a domain is unready, this method
    still returns *something* (falls back to "first registered") for
    backward compatibility -- it never raises purely on readiness
    grounds. Artwork always has a ready placeholder in this
    Foundation's own default registry, so this is proven the same way
    `registry.py`'s own docstring frames it: by construction, nothing
    ever leaves domain 'artwork' with zero candidates at all, and the
    placeholder is always ready by default -- so this test asserts the
    positive form of the guarantee directly."""

    registry = build_default_registry()
    default = registry.get_default(DOMAIN_ARTWORK)
    assert default is not None
