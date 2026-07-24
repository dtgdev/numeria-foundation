"""Unit tests for `PackageDefinition`/`PublisherSpec` (v0.23.0)."""

from __future__ import annotations

import pytest

from numeria_forge.packaging.definition import (
    InvalidPackageDefinitionError,
    PackageDefinition,
    PublisherSpec,
)
from numeria_forge.packaging.selector import PackageSelector, SelectorRule


def _valid_kwargs(**overrides: object) -> dict:
    kwargs = dict(
        name="canon",
        version="1.0.0",
        output="canon",
        selectors=PackageSelector(include=SelectorRule(types=("character",))),
        publishers=(PublisherSpec(type="yaml"),),
    )
    kwargs.update(overrides)
    return kwargs


def test_valid_definition_constructs() -> None:
    definition = PackageDefinition(**_valid_kwargs())

    assert definition.name == "canon"
    assert definition.enabled is True


def test_empty_name_raises() -> None:
    with pytest.raises(InvalidPackageDefinitionError, match="name cannot be empty"):
        PackageDefinition(**_valid_kwargs(name=""))


def test_empty_version_raises() -> None:
    with pytest.raises(InvalidPackageDefinitionError, match="version cannot be empty"):
        PackageDefinition(**_valid_kwargs(version=""))


def test_empty_output_raises() -> None:
    with pytest.raises(InvalidPackageDefinitionError, match="output cannot be empty"):
        PackageDefinition(**_valid_kwargs(output=""))


def test_publisher_spec_requires_a_type() -> None:
    with pytest.raises(InvalidPackageDefinitionError):
        PublisherSpec(type="")


def test_publisher_spec_options_default_to_empty_dict() -> None:
    spec = PublisherSpec(type="yaml")

    assert spec.options == {}
