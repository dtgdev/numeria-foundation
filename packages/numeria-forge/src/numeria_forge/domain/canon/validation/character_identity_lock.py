"""A CanonValidator enforcing the Character Identity Lock Rule
(v1.6.8 -- "Character Diversity Attributes"): "Once a Character is
published, any change to identity-defining appearance attributes...
requires creating a new Character or a formal Canon revision. Routine
regeneration must reproduce the published identity exactly."

Distinct from `CharacterAppearanceValidator` in the same way
`ArtworkQualityProfileValidator` is distinct from
`CompositionBibleValidator`: that validator checks a
`CharacterAppearance` record's own internal governance quality
(missing field, unrecognized value, duplicate entry); this one checks
a *cross-time* invariant -- whether a locked record's identity-
defining fields still match the checksum recorded the moment it was
first published, per `numeria_forge.appearance.identity_lock`. A
record with no `identity_lock` block at all (nothing has ever been
published from it, or it predates this release) is silently skipped:
this validator has nothing to say about a Character whose identity
was never locked in the first place.

ERROR, not WARNING -- the one deliberate severity difference from
`CharacterAppearanceValidator`'s all-WARNING precedent, matching how
seriously the product feedback that motivated this release treats the
rule ("protects Numeria's IP"). Still opt-in (`default_enabled=False`)
for the same reason every brand-new validator in this codebase starts
opt-in: today only one proof-of-concept Appearance Bible has ever
been locked, and nothing here should unexpectedly block an existing
build before more content exists to prove this check out."""

from __future__ import annotations

from numeria_forge.appearance.identity_lock import compute_identity_checksum
from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

DIAGNOSTIC_CODE = "canon.character-appearance.identity-lock-violation"


class CharacterIdentityLockValidator(CanonValidator):
    """Flag any locked `CharacterAppearance` whose current
    identity-defining fields no longer match the checksum recorded
    when `artwork.pipeline.publish_take()` first locked it."""

    @property
    def name(self) -> str:
        return DIAGNOSTIC_CODE

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        for appearance in canon.by_type("CharacterAppearance"):
            lock = appearance.data.get("identity_lock")
            if not isinstance(lock, dict) or not lock.get("locked"):
                continue

            recorded_checksum = str(lock.get("checksum") or "")
            current_checksum = compute_identity_checksum(appearance.data)

            if not recorded_checksum or recorded_checksum == current_checksum:
                continue

            diagnostics.append(
                Diagnostic(
                    severity=Severity.ERROR,
                    code=DIAGNOSTIC_CODE,
                    message=(
                        f"CharacterAppearance '{appearance.id}' violates the "
                        "Character Identity Lock Rule: its identity-defining "
                        "fields (hair, eyes, face shape, skin tone, height, "
                        "hair texture, body type) no longer match the "
                        f"identity locked by take "
                        f"'{lock.get('locked_by_take_id') or 'unknown'}' at "
                        f"'{lock.get('locked_at') or 'unknown time'}'. Once "
                        "published, an identity-defining change requires "
                        "creating a new Character or a formal Canon "
                        "revision -- routine regeneration must reproduce "
                        "the published identity exactly."
                    ),
                    location=appearance.source_path,
                )
            )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
