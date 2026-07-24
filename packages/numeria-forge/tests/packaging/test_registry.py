"""Unit tests for `PublisherTypeRegistry` (v0.23.0)."""

from __future__ import annotations

import pytest

from numeria_forge.packaging.registry import (
    DuplicatePublisherTypeError,
    PublisherTypeRegistry,
    UnknownPublisherTypeError,
)
from numeria_forge.publishing.context import PublishContext
from numeria_forge.publishing.publisher import Publisher
from numeria_forge.publishing.result import PublishResult


class _StubPublisher(Publisher):
    @property
    def name(self) -> str:
        return "stub"

    def publish(self, value, context: PublishContext) -> PublishResult:
        return PublishResult(publisher=self.name, path=context.output_directory, media_type="text/plain")


def test_register_and_lookup() -> None:
    registry = PublisherTypeRegistry()
    registry.register("stub", _StubPublisher, granularity="per-entity")

    assert "stub" in registry
    assert len(registry) == 1
    registered = registry.lookup("stub")
    assert registered.granularity == "per-entity"
    assert isinstance(registered.factory(), _StubPublisher)


def test_duplicate_registration_raises() -> None:
    registry = PublisherTypeRegistry()
    registry.register("stub", _StubPublisher)

    with pytest.raises(DuplicatePublisherTypeError):
        registry.register("stub", _StubPublisher)


def test_unknown_type_lookup_raises() -> None:
    registry = PublisherTypeRegistry()

    with pytest.raises(UnknownPublisherTypeError):
        registry.lookup("does-not-exist")


def test_default_granularity_is_per_entity() -> None:
    registry = PublisherTypeRegistry()
    registry.register("stub", _StubPublisher)

    assert registry.lookup("stub").granularity == "per-entity"
