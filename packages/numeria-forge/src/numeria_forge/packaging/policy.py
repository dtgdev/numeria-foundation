"""A package's failure policy (v0.23.0 -- MP-008).

Two modes: `"fail-fast"` (default) stops executing a package's
remaining publishers the moment one fails, matching every other
"safe by default" default in this codebase (`RepositoryWriter`
refuses to overwrite unless told to; `CanonValidatorRegistry.
active_pipeline` requires a validator to be `default_enabled`
explicitly). `"continue"` runs every publisher for every selected
entity regardless of individual failures, collecting every diagnostic
in one pass -- the same "collect everything, then decide" shape
`CanonValidationRunner` and `FoundationCompiler` already use for
whole-Canon validation, just opted into per-package here rather than
being the unconditional default, since writing partial package output
on error is a real, sometimes-undesirable side effect that whole-Canon
validation (which never writes anything on failure) doesn't have.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

OnErrorPolicy = Literal["fail-fast", "continue"]

_VALID_POLICIES: tuple[OnErrorPolicy, ...] = ("fail-fast", "continue")


class InvalidPackagePolicyError(ValueError):
    """Raised when a package declares an `on_error` value that isn't
    `"fail-fast"` or `"continue"`."""


@dataclass(frozen=True, slots=True)
class PackagePolicy:
    on_error: OnErrorPolicy = "fail-fast"

    def __post_init__(self) -> None:
        if self.on_error not in _VALID_POLICIES:
            raise InvalidPackagePolicyError(
                f"on_error must be one of {_VALID_POLICIES!r}, got "
                f"{self.on_error!r}"
            )

    @property
    def stops_on_first_failure(self) -> bool:
        return self.on_error == "fail-fast"
