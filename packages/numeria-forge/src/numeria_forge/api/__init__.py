"""Numeria Forge Plugin API -- v1 (frozen, v0.39.0).

Every symbol re-exported here already existed elsewhere in
`numeria_forge` before this version; nothing about *how* Forge works
changed. What this module adds is a single, deliberate promise: import
from `numeria_forge.api`, and Forge commits to not breaking your code
across a minor/patch release. See `docs/architecture/PLUGIN_API.md`
for the full contract -- what "frozen" covers for each interface
(method signatures always; the plain dataclasses below have narrower
guarantees than the ABCs, since some can't grow a field without
becoming a breaking change), the deprecation policy for the day this
does need to change, and the one known, still-open gap this version
deliberately did not resolve (two competing validator interfaces --
`CanonValidator` here, the real one `ValidateCanonStage` runs, versus
`numeria_forge.domain.validators.Validator`, a disconnected generic
one predating this module; only `CanonValidator` is part of v1).

Before this version, a third party building against Forge had to
import from wherever an interface happened to live --
`numeria_forge.domain.canon.validation.base.CanonValidator`,
`numeria_forge.publishing.publisher.Publisher`, and so on -- with no
signal about which of those module paths were safe to depend on versus
incidental to today's internal package layout. Every import below is
now that signal.

Four extension points are covered, matching the four the user asked
this version to freeze:

- **Stages** -- `CompilerStage`, run once per compile as part of the
  pipeline `FoundationCompiler(extra_stages=[...])` accepts.
- **Validators** -- `CanonValidator`, run once per compile against the
  whole loaded `Canon`.
- **Publishers** -- `Publisher`, turns one domain object into an
  on-disk artifact; registered into a `PublisherTypeRegistry` by a
  manifest `publishers: - type: ...` entry.
- **Artifact generation** -- `Artifact`/`ArtifactDefinition`/
  `ArtifactRegistry`, the data-driven (not subclass-based) mechanism
  `GenerateMissingAssetsStage` uses to render default output per
  Canon entity.

Plus the mechanism a real, distributable plugin actually uses to reach
all four without forking Forge itself: `Extension`, registered via a
`numeria_forge.extensions` entry point (see
`docs/architecture/EXTENSION_SYSTEM.md`), and the shared
`Diagnostic`/`Severity` type every validator and stage reports
findings through.
"""

from __future__ import annotations

#: The frozen contract's own version, independent of
#: `numeria_forge.__version__` (the package's overall version, which
#: has not tracked this project's per-feature roadmap numbering).
#: Bumping the *major* component is a deliberate, documented breaking
#: change to one of the signatures or dataclass shapes below -- see
#: docs/architecture/PLUGIN_API.md's "Change policy" section. Adding a
#: new symbol, or a new optional/dict-backed field to one of the
#: growth-designed context objects, is a minor bump; neither requires
#: a major bump.
PLUGIN_API_VERSION = "1.0.0"

# -- Stages -------------------------------------------------------------
from numeria_forge.compiler.context import CompilerContext
from numeria_forge.compiler.stage import CompilerStage

# -- Validators (Canon) ---------------------------------------------------
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

# -- Publishers -----------------------------------------------------------
from numeria_forge.packaging.registry import (
    PublisherGranularity,
    PublisherTypeRegistry,
)
from numeria_forge.publishing.context import PublishContext
from numeria_forge.publishing.publisher import Publisher
from numeria_forge.publishing.result import PublishResult

# -- Artifact generation ---------------------------------------------------
from numeria_forge.domain.artifacts import (
    Artifact,
    ArtifactDefinition,
    ArtifactRegistry,
)

# -- Shared diagnostic type, used by both CanonValidator and CompilerStage
from numeria_forge.diagnostics import Diagnostic, Severity

# -- Distribution mechanism: how a real, installable plugin reaches all
#    four extension points above without forking Forge itself.
from numeria_forge.extensions import (
    CompilerHook,
    Extension,
    ExtensionContext,
    HookPoint,
)

__all__ = [
    "PLUGIN_API_VERSION",
    # Stages
    "CompilerContext",
    "CompilerStage",
    # Validators
    "CanonValidator",
    "ValidationContext",
    "ValidationResult",
    # Publishers
    "Publisher",
    "PublishContext",
    "PublishResult",
    "PublisherGranularity",
    "PublisherTypeRegistry",
    # Artifact generation
    "Artifact",
    "ArtifactDefinition",
    "ArtifactRegistry",
    # Shared
    "Diagnostic",
    "Severity",
    # Extension distribution mechanism
    "CompilerHook",
    "Extension",
    "ExtensionContext",
    "HookPoint",
]
