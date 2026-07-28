"""Stable generation error codes, exactly the set the spec names.
Every subclass here is raised for a *caller* precondition failure
(the registry couldn't resolve a provider, a request was malformed)
-- not for an ordinary generation failure a provider itself
encounters, which should come back as `GenerationResult(success=False,
diagnostics=(...))` instead (see `provider.py`'s own docstring)."""

from __future__ import annotations


class GenerationError(Exception):
    """Base class for every stable generation error. `code` is the
    stable, documented string (`"generation.provider-not-found"`,
    ...) -- checkable by callers/tests without string-matching the
    human-readable message, the same convention this Foundation's
    `Diagnostic.code` values already follow elsewhere."""

    code: str = "generation.provider-failed"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        if code is not None:
            self.code = code


class ProviderNotFoundError(GenerationError):
    code = "generation.provider-not-found"


class InvalidRequestError(GenerationError):
    code = "generation.invalid-request"


class OutputInvalidError(GenerationError):
    code = "generation.output-invalid"


class GenerationTimeoutError(GenerationError):
    code = "generation.timeout"


class AuthenticationFailedError(GenerationError):
    code = "generation.authentication-failed"


class ProviderFailedError(GenerationError):
    code = "generation.provider-failed"


class UnsupportedCapabilityError(GenerationError):
    code = "generation.unsupported-capability"
