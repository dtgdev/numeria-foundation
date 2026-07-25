"""Compatibility lock for `numeria_forge.api` -- the v1 plugin contract
(v0.39.0, `docs/architecture/PLUGIN_API.md`).

This file is not a normal test of *behavior* -- it's a test of *shape*.
Every assertion below fails the instant a signature, an abstract
method set, or a locked dataclass's field list changes, whether or not
the change would actually break a real plugin. That's deliberate: this
is the enforcement mechanism behind the "frozen" claim. A real, correct
reason to change one of these signatures (extending `PublishContext`
with a new field, say) still means changing this file -- but that
change should never be incidental. It should come with a bump to
`PLUGIN_API_VERSION` and a note in `PLUGIN_API.md`'s changelog, the
same discipline `REPORT_SCHEMA`'s additive-changelog table
(`BUILD_REPORTS.md`) already established for `CompilationReport`.

Companion dataclasses fall into two groups, locked differently:

- **Growth-designed contexts** (`ValidationContext`, `PublishContext`)
  were built with a documented escape hatch (`PublishContext.metadata`,
  or -- per `ValidationContext`'s own docstring -- an accepted future
  field addition) specifically so they can grow without becoming a
  breaking change for existing implementations, which only ever *read*
  the fields they know about. Locked here to their current field set
  as of v1.0.0, same as everything else -- "designed to grow later" is
  not the same as "already grown" -- but a future *addition* to one of
  these is the kind of change `PLUGIN_API.md`'s policy treats as a
  minor bump, not a major one.
- **Plain result/value dataclasses** (`ValidationResult`, `PublishResult`,
  `Artifact`, `ArtifactDefinition`) have no such hatch: they're
  constructed positionally-or-by-keyword by Forge itself and read by
  plugin code, so adding a required field would break every existing
  construction site. Any field change here is a major bump.
"""

from __future__ import annotations

import dataclasses
import inspect
from pathlib import Path

from numeria_forge.api import (
    PLUGIN_API_VERSION,
    Artifact,
    ArtifactDefinition,
    ArtifactRegistry,
    CanonValidator,
    CompilerContext,
    CompilerStage,
    Diagnostic,
    Extension,
    ExtensionContext,
    HookPoint,
    PublishContext,
    Publisher,
    PublisherGranularity,
    PublisherTypeRegistry,
    PublishResult,
    Severity,
    ValidationContext,
    ValidationResult,
)


def test_plugin_api_version_is_locked() -> None:
    """A change here IS the deliberate act of freezing a new version --
    never an incidental one. See `PLUGIN_API.md`'s "Change policy"."""

    assert PLUGIN_API_VERSION == "1.0.0"


def test_exported_symbol_set_is_locked() -> None:
    import numeria_forge.api as api

    assert sorted(api.__all__) == [
        "Artifact",
        "ArtifactDefinition",
        "ArtifactRegistry",
        "CanonValidator",
        "CompilerContext",
        "CompilerHook",
        "CompilerStage",
        "Diagnostic",
        "Extension",
        "ExtensionContext",
        "HookPoint",
        "PLUGIN_API_VERSION",
        "PublishContext",
        "PublishResult",
        "Publisher",
        "PublisherGranularity",
        "PublisherTypeRegistry",
        "Severity",
        "ValidationContext",
        "ValidationResult",
    ]


# -- ABC shape locks --------------------------------------------------------


def _method_signature(cls: type, name: str) -> str:
    attr = inspect.getattr_static(cls, name)
    target = attr.fget if isinstance(attr, property) else attr
    return str(inspect.signature(target))


def test_compiler_stage_shape_is_locked() -> None:
    assert sorted(CompilerStage.__abstractmethods__) == ["execute", "name"]
    assert _method_signature(CompilerStage, "name") == "(self) -> 'str'"
    assert (
        _method_signature(CompilerStage, "execute")
        == "(self, context: 'CompilerContext') -> 'None'"
    )


def test_canon_validator_shape_is_locked() -> None:
    assert sorted(CanonValidator.__abstractmethods__) == ["name", "validate"]
    assert _method_signature(CanonValidator, "name") == "(self) -> 'str'"
    assert (
        _method_signature(CanonValidator, "validate")
        == "(self, context: 'ValidationContext') -> 'ValidationResult'"
    )


def test_publisher_shape_is_locked() -> None:
    assert sorted(Publisher.__abstractmethods__) == ["name", "publish"]
    assert _method_signature(Publisher, "name") == "(self) -> 'str'"
    assert (
        _method_signature(Publisher, "publish")
        == "(self, value: 'T', context: 'PublishContext') -> 'PublishResult'"
    )


def test_extension_shape_is_locked() -> None:
    assert sorted(Extension.__abstractmethods__) == ["name", "register"]
    assert _method_signature(Extension, "name") == "(self) -> str"
    assert (
        _method_signature(Extension, "register")
        == "(self, context: numeria_forge.extensions.context.ExtensionContext) -> None"
    )


# -- Dataclass field locks ---------------------------------------------------


def _field_shape(dc: type) -> list[tuple[str, str, bool, bool]]:
    """`(name, type-as-string, has_default, has_default_factory)` for
    every field -- comparing `.type` as a string sidesteps whether the
    defining module uses `from __future__ import annotations`."""

    return [
        (
            f.name,
            f.type if isinstance(f.type, str) else f.type.__name__,
            f.default is not dataclasses.MISSING,
            f.default_factory is not dataclasses.MISSING,
        )
        for f in dataclasses.fields(dc)
    ]


def test_validation_context_fields_are_locked() -> None:
    assert _field_shape(ValidationContext) == [("canon", "Canon", False, False)]


def test_validation_result_fields_are_locked() -> None:
    assert _field_shape(ValidationResult) == [
        ("validator", "str", False, False),
        ("diagnostics", "tuple[Diagnostic, ...]", False, True),
    ]


def test_publish_context_fields_are_locked() -> None:
    assert _field_shape(PublishContext) == [
        ("output_directory", "Path", False, False),
        ("metadata", "dict[str, Any]", False, True),
    ]


def test_publish_result_fields_are_locked() -> None:
    assert _field_shape(PublishResult) == [
        ("publisher", "str", False, False),
        ("path", "Path", False, False),
        ("media_type", "str", False, False),
    ]


def test_artifact_fields_are_locked() -> None:
    assert _field_shape(Artifact) == [
        ("destination", "Path", False, False),
        ("content", "str", False, False),
        ("media_type", "str", True, False),
    ]


def test_artifact_definition_fields_are_locked() -> None:
    assert _field_shape(ArtifactDefinition) == [
        ("name", "str", False, False),
        ("template", "str", False, False),
        ("media_type", "str", False, False),
        ("default_destination", "str", False, False),
    ]


# -- End-to-end proof: each ABC is actually implementable from just
#    `numeria_forge.api` imports, no reach into internal modules.
#    Mirrors the "proven end to end" discipline `EXTENSION_SYSTEM.md`
#    (v0.28.0) established with `forge-summary-extension`.


class _ThirdPartyStage(CompilerStage):
    @property
    def name(self) -> str:
        return "third-party-stage"

    def execute(self, context: CompilerContext) -> None:
        pass


class _ThirdPartyValidator(CanonValidator):
    @property
    def name(self) -> str:
        return "third-party-validator"

    def validate(self, context: ValidationContext) -> ValidationResult:
        return ValidationResult(validator=self.name)


class _ThirdPartyPublisher(Publisher[str]):
    @property
    def name(self) -> str:
        return "third-party-publisher"

    def publish(self, value: str, context: PublishContext) -> PublishResult:
        return PublishResult(
            publisher=self.name,
            path=context.output_directory / "out.txt",
            media_type="text/plain",
        )


class _ThirdPartyExtension(Extension):
    @property
    def name(self) -> str:
        return "third-party-extension"

    def register(self, context: ExtensionContext) -> None:
        context.register_artifact(
            ArtifactDefinition(
                name="third-party-artifact",
                template="third_party/CUSTOM.md.j2",
                media_type="text/markdown",
                default_destination="custom.md",
            )
        )


def test_compiler_stage_is_implementable_from_api_only() -> None:
    stage = _ThirdPartyStage()
    assert stage.name == "third-party-stage"
    assert stage.execute(CompilerContext(project_root=Path("."))) is None


def test_canon_validator_is_implementable_from_api_only() -> None:
    from numeria_forge.domain.canon.canon import Canon

    validator = _ThirdPartyValidator()
    result = validator.validate(ValidationContext(canon=Canon(root=Path("."))))
    assert result.validator == "third-party-validator"
    assert result.success


def test_publisher_is_implementable_from_api_only(tmp_path: Path) -> None:
    publisher = _ThirdPartyPublisher()
    result = publisher.publish(
        "value", PublishContext(output_directory=tmp_path)
    )
    assert result.publisher == "third-party-publisher"
    assert result.path == tmp_path / "out.txt"


def test_extension_is_implementable_from_api_only() -> None:
    from numeria_forge.extensions.registries import ForgeRegistries

    registries = ForgeRegistries()
    extension = _ThirdPartyExtension()
    extension.register(ExtensionContext(registries=registries))

    assert "third-party-artifact" in registries.artifacts


def test_publisher_type_registry_is_usable_from_api_only() -> None:
    registry = PublisherTypeRegistry()
    registry.register(
        "third-party",
        lambda: _ThirdPartyPublisher(),
        granularity="per-entity",
    )

    registered = registry.lookup("third-party")
    assert registered.granularity == "per-entity"
    assert isinstance(registered.factory(), Publisher)


def test_artifact_registry_is_usable_from_api_only() -> None:
    registry = ArtifactRegistry()
    registry.register(
        ArtifactDefinition(
            name="third-party-artifact",
            template="third_party/CUSTOM.md.j2",
            media_type="text/markdown",
            default_destination="custom.md",
        )
    )

    assert "third-party-artifact" in registry
    assert registry.lookup("third-party-artifact").media_type == "text/markdown"


def test_diagnostic_and_severity_are_the_same_shared_type() -> None:
    """`Diagnostic`/`Severity` re-exported here must be the exact same
    objects `CanonValidator`/`CompilerStage` implementations receive
    and construct elsewhere -- not a parallel copy -- or a plugin's
    `isinstance` checks against diagnostics it didn't create itself
    would silently fail."""

    from numeria_forge.diagnostics import Diagnostic as _Diagnostic
    from numeria_forge.diagnostics import Severity as _Severity

    assert Diagnostic is _Diagnostic
    assert Severity is _Severity


def test_hook_point_is_the_same_shared_type() -> None:
    from numeria_forge.extensions.hooks import HookPoint as _HookPoint

    assert HookPoint is _HookPoint


def test_publisher_granularity_allows_the_two_known_values() -> None:
    """`PublisherGranularity` is a `Literal["per-entity", "per-package"]`
    type alias, not a runtime value -- there's nothing to instance-check
    directly, so this locks the two string values `PublisherTypeRegistry.register`
    accepts via `granularity=`, since those strings are the actual
    contract a plugin author reads and writes."""

    registry = PublisherTypeRegistry()
    for granularity in ("per-entity", "per-package"):
        registry.register(
            f"probe-{granularity}",
            lambda: _ThirdPartyPublisher(),
            granularity=granularity,  # type: ignore[arg-type]
        )
        assert registry.lookup(f"probe-{granularity}").granularity == granularity
