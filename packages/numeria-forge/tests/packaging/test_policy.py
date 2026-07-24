"""Unit tests for `PackagePolicy` (v0.23.0 -- MP-008)."""

from __future__ import annotations

import pytest

from numeria_forge.packaging.policy import InvalidPackagePolicyError, PackagePolicy


def test_default_is_fail_fast() -> None:
    policy = PackagePolicy()

    assert policy.on_error == "fail-fast"
    assert policy.stops_on_first_failure is True


def test_continue_policy() -> None:
    policy = PackagePolicy(on_error="continue")

    assert policy.stops_on_first_failure is False


def test_invalid_policy_raises() -> None:
    with pytest.raises(InvalidPackagePolicyError):
        PackagePolicy(on_error="retry-forever")
