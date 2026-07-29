"""`ReferenceAsset` -- the one domain-neutral reference-image shape a
`GenerationRequest` can carry alongside its prompt text (v1.5.0 --
"Character Reference Set Foundation"). Mirrors `GenerationOutput`'s
own shape and reasoning: a short, structured description of one
artifact (`role`/`asset_id`/`checksum`/`media_type`/`path`), never a
vendor-specific field. Lives in `numeria_forge.generation` (not
`numeria_forge.reference`, which is artwork/Character-specific)
because the domain-neutral generation framework must not import
anything domain-specific -- exactly the same reasoning
`GenerationRequest`'s own docstring already gives for keeping vendor
fields out of that dataclass.

A provider that doesn't support reference-guided generation (every
provider shipped before this release) simply never reads
`GenerationRequest.reference_assets` -- it stays an inert, always-
optional field, the same "ignore what you don't recognize" contract
`GenerationRequest.metadata` already has.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ReferenceAsset:
    """One reference image a caller is offering to a reference-capable
    provider. `role` is a short label (e.g. `"front_portrait"`) --
    this package never validates it against any controlled vocabulary
    (that stays `numeria_forge.reference`'s own, domain-specific job);
    here it's just a string a provider can use to decide how to weight
    or apply the reference. `path` is a filesystem path to the actual
    image bytes, resolved by whichever caller built this
    `ReferenceAsset` (never embedded as raw bytes here, so building a
    `GenerationRequest` never has to read every referenced file into
    memory whether or not the selected provider will ever use them)."""

    role: str
    asset_id: str
    checksum: str
    media_type: str
    path: str
