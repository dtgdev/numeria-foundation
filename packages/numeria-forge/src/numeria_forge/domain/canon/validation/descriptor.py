"""A validator's self-describing metadata (v0.21.0 -- "Canon Validator
Registry"), separate from the `CanonValidator` it describes.

Deliberately kept as a standalone descriptor rather than added as new
properties on `CanonValidator` itself: every validator already has a
`name` property, and that name is not a display label -- it's the
diagnostic *code* every validator stamps onto its `Diagnostic`s (e.g.
`"canon.semantics.dependency-cycle"`), read and asserted on by
dozens of existing tests. Retrofitting `CanonValidator.name` to mean
something else, or bolting `category`/`default_enabled`/`dependencies`
directly onto the ABC, would mean touching all sixteen validator
classes (and every test that constructs one) for a property most of
them would just set once and never think about again. A descriptor
object registered alongside each validator keeps the validator classes
exactly as they are and puts the new, richer metadata in exactly one
place: the registry.

`id` intentionally reuses the validator's existing `name`/diagnostic
code as its registry identifier -- it's already unique, stable, and
stamped on every diagnostic that validator produces, so a `forge
validate --json` consumer can already correlate a diagnostic's `code`
back to the validator that produced it without this registry existing
at all. `descriptor.name` is new: a short, human-readable label
(`"Dependency Graph Validator"`, not `"canon.semantics.dependency-cycle"`)
for anything presenting the validator list to a person -- a future
Studio settings screen, `forge validate --list`, and so on.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from numeria_forge.domain.canon.validation.base import CanonValidator

#: "structural" | "educational" | "creative" -- see
#: `docs/architecture/CANON_VALIDATOR.md` for what each category
#: means. Not an enum: a fourth category is a real possibility (the
#: v0.22 "Canon Intelligence" discussion already gestures at more),
#: and a plain string keeps adding one a one-line change rather than
#: an enum-and-every-`match`-statement change.
Category = str


@dataclass(frozen=True, slots=True)
class ValidatorDescriptor:
    """Everything the registry knows about one validator, independent
    of the validator instance itself (instances are built lazily, on
    demand, via `factory` -- see `CanonValidatorRegistry.active_pipeline`)."""

    #: Matches the validator's own `CanonValidator.name` -- see the
    #: module docstring for why this isn't a separate, newly-invented
    #: identifier.
    id: str

    #: Short, human-readable label. Never used as a diagnostic code.
    name: str

    #: "structural" | "educational" | "creative".
    category: Category

    #: Builds one instance. A callable, not a stored instance, so
    #: constructing a `CanonValidatorRegistry` never eagerly imports
    #: or instantiates every validator -- only `active_pipeline()`
    #: (or `build()`) does, exactly once, matching the previous
    #: `create_default_canon_validators()` factory function's
    #: deferred-import discipline.
    factory: Callable[[], CanonValidator]

    #: Whether `active_pipeline()` includes this validator when the
    #: caller doesn't explicitly `include`/`exclude` it.
    default_enabled: bool = True

    #: Other validators' `id`s this one is conceptually downstream of
    #: -- purely an ordering hint honored by `active_pipeline()`'s
    #: topological sort, not a data dependency: no validator in this
    #: registry actually reads another's `ValidationResult`, and none
    #: is required to. Exists so a future validator that *does* need
    #: something built by an earlier one (a coverage score consuming
    #: `LessonValidator`'s output, say) has a place to declare that
    #: without inventing new registry machinery.
    dependencies: tuple[str, ...] = ()

    def build(self) -> CanonValidator:
        return self.factory()
