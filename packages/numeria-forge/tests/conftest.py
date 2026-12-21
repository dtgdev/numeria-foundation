"""Suite-wide guards for the forge tests (Canon Write Access Hardening C4).

* A run with a real provider key in the environment fails at start-up.
* Every outbound connection or DNS lookup that isn't loopback is blocked,
  and each test asserts that it contacted no external host.
"""

from __future__ import annotations

import pytest

from numeria_forge.testing.no_spend import NetworkGuard, refuse_real_provider_keys

_NETWORK = NetworkGuard()


def pytest_configure(config: pytest.Config) -> None:
    try:
        refuse_real_provider_keys()
    except RuntimeError as error:
        raise pytest.UsageError(str(error)) from error
    _NETWORK.install()


def pytest_unconfigure(config: pytest.Config) -> None:
    _NETWORK.uninstall()


@pytest.fixture(autouse=True)
def _no_external_provider_contacted():
    _NETWORK.take()
    yield
    attempts = _NETWORK.take()
    assert not attempts, f"This test tried to contact external hosts (C4): {attempts}"
