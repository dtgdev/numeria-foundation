"""`numeria_forge.character_dna` -- Character DNA Studio (v2.7.0).
"Every portrait, animation, and story should be generated from the
same Character DNA." See `docs/architecture/CHARACTER_DNA.md`.
"""

from __future__ import annotations

from numeria_forge.character_dna.defaults import (
    resolve_animation_identity_defaults_from_dna,
    resolve_story_defaults_from_dna,
    resolve_voice_defaults_from_dna,
)
from numeria_forge.character_dna.identity_lock import (
    LOCKED_FIELDS,
    compute_identity_checksum,
    identity_snapshot,
    locked_field_changed,
)
from numeria_forge.character_dna.readiness import DnaReadiness, compute_dna_readiness
from numeria_forge.character_dna.resolver import (
    DNA_RESOLVER_VERSION,
    DnaResolutionError,
    ResolvedCharacterDna,
    find_dna_for_character,
    resolve_character_dna,
)
from numeria_forge.character_dna.workflow import (
    ApprovalDiagnostic,
    DefaultConflict,
    DnaWorkflowError,
    approve_dna,
    create_revision,
    existing_default_conflict,
    revision_history,
    validate_for_approval,
)

__all__ = [
    "DNA_RESOLVER_VERSION",
    "LOCKED_FIELDS",
    "ApprovalDiagnostic",
    "DefaultConflict",
    "DnaReadiness",
    "DnaResolutionError",
    "DnaWorkflowError",
    "ResolvedCharacterDna",
    "approve_dna",
    "compute_dna_readiness",
    "compute_identity_checksum",
    "create_revision",
    "existing_default_conflict",
    "find_dna_for_character",
    "identity_snapshot",
    "locked_field_changed",
    "resolve_animation_identity_defaults_from_dna",
    "resolve_character_dna",
    "resolve_story_defaults_from_dna",
    "resolve_voice_defaults_from_dna",
    "revision_history",
    "validate_for_approval",
]
