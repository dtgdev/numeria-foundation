"""A CanonValidator for the v0.94.0 ("Governed Production Assets")
production step: checks the *integrity* of recorded `ProductionAsset`
records, mirroring `ArtworkGenerationValidator`/`VoiceGenerationValidator`
in shape -- both validate a generation pipeline's own written-record
state rather than authoring completeness.

1. `sha256`/`path` integrity -- the file at `path` (resolved relative
   to the repository root, the parent of the Canon's `knowledge/`
   directory) must exist and its real sha256 must match the recorded
   one. `record_asset()` computes both at write time from a file it
   just verified existed; a mismatch here means the file was moved,
   regenerated in place without going through `record_asset()` again,
   or deleted after the fact -- exactly the drift this type exists to
   catch, since a `ProductionAsset` that no longer matches its own
   file is worse than no record at all (it actively lies).
2. At most one `state.current: true` asset per `(production, asset_kind)`
   pair -- `record_asset()` already enforces this at write time
   (auto-superseding any prior current asset of the same kind for the
   same Production), so this check exists to catch the record ever
   being hand-edited into an inconsistent state, the same reasoning
   `ArtworkGenerationValidator`'s "at most one published take" check
   already established for ArtworkTake.
3. `production`/`derived_from` pointers resolve to a real Canon entity
   of the expected type -- `CrossReferenceIntegrityValidator` already
   checks bare-id pointer fields generically for types registered in
   `PREFIX_BY_TYPE`, but `derived_from` is a nested `{id, type}` block
   (its `type` varies per asset_kind), not a bare pointer, so it needs
   its own check here rather than relying on the generic one.

4. `state.lifecycle` is one of the five real values
   (`generated`/`verified`/`approved`/`superseded`/`archived`) --
   catches a hand-edited or pre-v0.95.0 record with a stray value.
5. An `approved` asset must carry a `verified_at` timestamp --
   `approve_asset()` itself already refuses to approve anything that
   isn't `verified` first, so a record that's `approved` without ever
   having been verified could only exist via a hand-edit that
   bypassed the governed transition, exactly the "approval
   transitions are governed" invariant this release's spec calls out.
6. An `archived` asset must not also be `state.current: true` --
   `archive_asset()` itself already refuses a still-current asset, so
   this, too, only catches a hand-edited inconsistency.

All WARNING, not ERROR, opt-in (`default_enabled=False`) -- the same
reasoning every other brand-new-type validator in this codebase
follows: today only a handful of proof-of-concept assets exist, and
`record_asset()`'s own hard gates (file-must-exist-first, automatic
supersession) already prevent most of these states from occurring
through normal use, so nothing here should be build-blocking for the
real Foundation yet.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

DIAGNOSTIC_CODE = "canon.production-assets.ambiguous-current-asset"
MISSING_FILE_CODE = "canon.production-assets.missing-file"
CHECKSUM_MISMATCH_CODE = "canon.production-assets.checksum-mismatch"
DANGLING_PRODUCTION_CODE = "canon.production-assets.dangling-production"
DANGLING_DERIVED_FROM_CODE = "canon.production-assets.dangling-derived-from"
INVALID_LIFECYCLE_CODE = "canon.production-assets.invalid-lifecycle"
UNGOVERNED_APPROVAL_CODE = "canon.production-assets.ungoverned-approval"
ARCHIVED_BUT_CURRENT_CODE = "canon.production-assets.archived-but-current"

#: v0.95.0's own five real lifecycle values -- kept here, not imported
#: from `production.assets`, to avoid a validation-package -> domain-
#: package import direction this codebase's other validators don't
#: take either (they check shape, not reimplement the writer's own
#: constants module).
_VALID_LIFECYCLE_VALUES = frozenset(
    {"generated", "verified", "approved", "superseded", "archived"}
)


def _sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class ProductionAssetValidator(CanonValidator):
    """Flag inconsistent ProductionAsset state: a missing or
    checksum-mismatched file, more than one current asset per
    (production, asset_kind), and dangling production/derived_from
    pointers."""

    @property
    def name(self) -> str:
        return DIAGNOSTIC_CODE

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        # `knowledge_root` isn't directly on `Canon` -- every
        # ProductionAsset's own `source_path` already lives under it
        # (`<knowledge_root>/production-assets/<id>-<slug>/entity.yaml`),
        # so its own great-grandparent is the repository root every
        # recorded `path` is relative to. Computed once, from the
        # first ProductionAsset found, rather than requiring a new
        # ValidationContext field this validator alone would need.
        repo_root: Path | None = None

        current_by_key: dict[tuple[str, str], list[str]] = {}

        for asset in canon.by_type("ProductionAsset"):
            if repo_root is None:
                # <knowledge_root>/production-assets/<dir>/entity.yaml
                repo_root = asset.source_path.parent.parent.parent.parent

            production_pointer = asset.get("production") or {}
            production_id = production_pointer.get("id")
            asset_kind = asset.get("asset_kind")
            state = asset.get("state") or {}
            lifecycle = state.get("lifecycle")

            if lifecycle is not None and lifecycle not in _VALID_LIFECYCLE_VALUES:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=INVALID_LIFECYCLE_CODE,
                        message=(
                            f"ProductionAsset '{asset.id}' has "
                            f"state.lifecycle={lifecycle!r}, not one of "
                            f"{sorted(_VALID_LIFECYCLE_VALUES)}."
                        ),
                        location=asset.source_path,
                    )
                )

            if lifecycle == "approved" and not state.get("verified_at"):
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=UNGOVERNED_APPROVAL_CODE,
                        message=(
                            f"ProductionAsset '{asset.id}' is 'approved' but "
                            "has no verified_at -- approve_asset() itself "
                            "requires a prior mark_verified(), so this "
                            "record was likely hand-edited into this state."
                        ),
                        location=asset.source_path,
                    )
                )

            if lifecycle == "archived" and state.get("current"):
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=ARCHIVED_BUT_CURRENT_CODE,
                        message=(
                            f"ProductionAsset '{asset.id}' is 'archived' but "
                            "state.current is still true -- archive_asset() "
                            "itself refuses a still-current asset, so this "
                            "record was likely hand-edited."
                        ),
                        location=asset.source_path,
                    )
                )

            if production_id and canon.entities.get(production_id) is None:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=DANGLING_PRODUCTION_CODE,
                        message=(
                            f"ProductionAsset '{asset.id}' points at "
                            f"production '{production_id}', which does not "
                            "resolve to any Canon entity."
                        ),
                        location=asset.source_path,
                    )
                )

            derived_from = asset.get("derived_from") or {}
            derived_from_id = derived_from.get("id")
            if derived_from_id:
                derived_entity = canon.entities.get(derived_from_id)
                if derived_entity is None:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=DANGLING_DERIVED_FROM_CODE,
                            message=(
                                f"ProductionAsset '{asset.id}' is derived_from "
                                f"'{derived_from_id}', which does not resolve "
                                "to any Canon entity."
                            ),
                            location=asset.source_path,
                        )
                    )
                elif derived_from.get("type") and derived_entity.type != derived_from.get("type"):
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=DANGLING_DERIVED_FROM_CODE,
                            message=(
                                f"ProductionAsset '{asset.id}' records "
                                f"derived_from.type={derived_from.get('type')!r} "
                                f"but '{derived_from_id}' is actually a "
                                f"{derived_entity.type}."
                            ),
                            location=asset.source_path,
                        )
                    )

            relative_path = str(asset.get("path") or "").strip()
            recorded_sha256 = asset.get("sha256")

            if not relative_path:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MISSING_FILE_CODE,
                        message=f"ProductionAsset '{asset.id}' records no `path`.",
                        location=asset.source_path,
                    )
                )
            elif repo_root is not None:
                absolute_path = repo_root / relative_path
                if not absolute_path.is_file():
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=MISSING_FILE_CODE,
                            message=(
                                f"ProductionAsset '{asset.id}' records path "
                                f"'{relative_path}', which does not exist on "
                                "disk."
                            ),
                            location=asset.source_path,
                        )
                    )
                elif recorded_sha256 and _sha256_of(absolute_path) != recorded_sha256:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=CHECKSUM_MISMATCH_CODE,
                            message=(
                                f"ProductionAsset '{asset.id}''s recorded sha256 "
                                f"does not match the real file at "
                                f"'{relative_path}' -- the file was changed "
                                "after this asset was recorded."
                            ),
                            location=asset.source_path,
                        )
                    )

            if production_id and asset_kind and state.get("current"):
                current_by_key.setdefault((production_id, asset_kind), []).append(asset.id)

        for (production_id, asset_kind), asset_ids in current_by_key.items():
            if len(asset_ids) > 1:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=self.name,
                        message=(
                            f"Production '{production_id}' has "
                            f"{len(asset_ids)} current ProductionAsset "
                            f"records of kind '{asset_kind}' "
                            f"({', '.join(sorted(asset_ids))}) -- exactly one "
                            "should be current per (production, asset_kind)."
                        ),
                        location=None,
                    )
                )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
