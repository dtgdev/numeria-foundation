"""Per-invocation publisher options, threaded through the *existing*
`PublishContext.metadata` field rather than adding a new parameter to
`Publisher.publish(value, context)` (v0.23.0).

The base `Publisher[T]` ABC's abstract method is `publish(self, value:
T, context: PublishContext) -> PublishResult` -- no `options`
parameter. Changing that signature to accept one would ripple onto
every existing implementation (today, just `CharacterYamlPublisher`),
which the spec's Definition of Done requires stay backward compatible
("existing publisher APIs remain backward compatible").

`PublishContext` already carries a free-form `metadata: dict`, so
`PackageExecutor` stashes each `ResolvedPublisher.options` there under
a single reserved key before calling `publish()`, and a package
publisher reads it back with `publisher_options(context)`. Any
caller-supplied `metadata` the executor also wants to pass through
(e.g. package name/version, if a future publisher wants it) is
unaffected, since it lives under different keys.

`CharacterYamlPublisher` and any other pre-v0.23 `Publisher` never
looks at `context.metadata["__publisher_options__"]`, so nothing about
this is a breaking change -- it's purely additive.
"""

from __future__ import annotations

from numeria_forge.publishing.context import PublishContext

_OPTIONS_KEY = "__publisher_options__"


def with_publisher_options(
    context: PublishContext, options: dict[str, object]
) -> PublishContext:
    """Return a `PublishContext` equivalent to `context`, but with
    `options` attached under the reserved metadata key.

    `PublishContext` is immutable-by-convention here (constructed
    fresh per publisher invocation by `PackageExecutor`), so this
    builds a new instance rather than mutating `context.metadata` in
    place.
    """

    merged_metadata = dict(context.metadata)
    merged_metadata[_OPTIONS_KEY] = dict(options)
    return PublishContext(
        output_directory=context.output_directory, metadata=merged_metadata
    )


def publisher_options(context: PublishContext) -> dict[str, object]:
    """The `PublisherSpec.options` this `publish()` call was invoked
    with, or `{}` if none were attached (e.g. when a `Publisher` is
    called directly, outside `PackageExecutor`)."""

    value = context.metadata.get(_OPTIONS_KEY, {})
    return dict(value) if isinstance(value, dict) else {}
