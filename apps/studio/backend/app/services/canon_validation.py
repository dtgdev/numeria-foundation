"""Real-time Canon validation for Studio's authoring flows (v0.30.0 --
"Studio Integration", Phase 2: Canon Authoring).

Every "creator" flow (Character, Concept, Scene, Relationship) needs to
answer "is this draft actually valid Canon?" before publishing it. Before
this version that question was answered by hand-rolled, per-service ad
hoc checks (duplicate display names, "does this ID exist") -- real,
useful, but nowhere near what the real Forge compiler enforces: ID
format (`IdentityValidator`), required fields per type
(`EntitySchemaValidator`), Canon Law #1 (id/slug/directory agreement --
`CanonLawValidator`), Canon Law #3 (ID-only references --
`IdOnlyReferenceValidator`), relationship endpoint/type checking
(`RelationshipValidator`), and more -- the same sixteen validators
`forge validate`/`ValidateCanonStage` already run against every real
compile.

`validate_draft()` runs those same validators against a draft that
doesn't exist on disk yet: it loads the real, current Canon, merges in
one phantom `CanonEntity` for the draft (a real `CanonEntity`, with a
`source_path` that doesn't exist on disk -- validators only ever read
`.data`/`.source_path`/`.type`, never touch the filesystem themselves),
and returns only the diagnostics whose `location` is that phantom path
-- i.e. only what the validators found wrong with *this* draft, not
every pre-existing diagnostic elsewhere in the Canon.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from numeria_forge.diagnostics import Diagnostic
from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.entity import CanonEntity as ForgeCanonEntity
from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.domain.canon.validation import (
    ValidationContext,
    create_default_canon_validators,
)
from numeria_forge.infrastructure.foundation_loader import FoundationLoader

from app.core import repository_root


def diagnostic_to_dict(diagnostic: Diagnostic, root: Path) -> dict[str, Any]:
    location = diagnostic.location

    return {
        "severity": diagnostic.severity.value,
        "code": diagnostic.code,
        "message": diagnostic.message,
        "location": (
            str(location.relative_to(root))
            if location is not None and location.is_relative_to(root)
            else (str(location) if location is not None else None)
        ),
    }


def validate_draft(
    *,
    entity_type: str,
    entity_id: str,
    data: dict[str, Any],
    proposed_path: Path,
) -> list[dict[str, Any]]:
    """Run the real Canon Validation Engine's default validator set
    against `data` as if it were already published at `proposed_path`
    (a path relative to the repository root, not yet written to disk).

    A fresh `CanonLoader().load()` every call -- deliberately not
    reusing `CompilerService`'s cached knowledge model, since that
    cache can be stale relative to whatever the person is looking at
    right now (the whole point of "real-time" validation is that it
    reflects the Canon's *current* on-disk state, including anything
    published moments ago by a different draft).
    """

    root = repository_root()
    manifest = FoundationLoader().load(root)
    canon = CanonLoader().load(manifest.knowledge_root)

    draft_source_path = root / proposed_path

    draft_entity = ForgeCanonEntity(
        id=entity_id,
        type=entity_type,
        source_path=draft_source_path,
        data=data,
    )

    merged_entities = dict(canon.entities)
    merged_entities[entity_id] = draft_entity

    merged_canon = Canon(
        root=canon.root,
        entities=merged_entities,
        load_errors=canon.load_errors,
    )

    context = ValidationContext(canon=merged_canon)

    all_diagnostics: list[Diagnostic] = [
        diagnostic
        for validator in create_default_canon_validators()
        for diagnostic in validator.validate(context).diagnostics
    ]

    draft_diagnostics = [
        diagnostic
        for diagnostic in all_diagnostics
        if diagnostic.location == draft_source_path
    ]

    return [diagnostic_to_dict(d, root) for d in draft_diagnostics]
