"""Validate `PROJECT_REFERENCES` edges for cross-boundary integrity
(v0.80.0 -- "Project References").

Missing/dangling references and wrong-type targets are already caught
generically by `RelationshipValidator` -- it "does not hardcode a
fixed list of relationship type names" (see its own module docstring),
so registering `PROJECT_REFERENCES` in `knowledge/ontology/
relationship-types.yaml` is enough for `SOURCE_NOT_FOUND`/
`TARGET_NOT_FOUND`/`INVALID_TARGET_TYPE` to already apply to it for
free. Writing a second validator that re-checked those would just
re-solve a problem already solved.

What's genuinely new here, specific to `PROJECT_REFERENCES`'
semantics, is cross-boundary integrity: a Project referencing an
entity that's `project`-scoped (v0.78.0 -- "Workspace Foundation") to
a *different* Project is a real defect -- that entity is invisible
outside its own Project's `in_project()` view, so the reference could
never actually resolve to anything a compiler or Studio could show.
Referencing an entity already local to the *same* Project is
harmless but pointless (`in_project()` already grants that Project
visibility) -- flagged as a warning, not an error, since it's not
broken, just redundant.
"""

from __future__ import annotations

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult


def _pointer_id(value: object) -> str | None:
    if isinstance(value, dict):
        pointer_id = value.get("id")
        if isinstance(pointer_id, str):
            return pointer_id

    return None


class ProjectReferenceValidator(CanonValidator):
    """Every `PROJECT_REFERENCES` target must not belong to a
    different Project than the one referencing it."""

    _CROSS_BOUNDARY_REFERENCE = (
        "canon.project-reference.cross-boundary-reference"
    )
    _REDUNDANT_LOCAL_REFERENCE = (
        "canon.project-reference.redundant-local-reference"
    )

    @property
    def name(self) -> str:
        return "canon.project-reference"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        for relationship in canon.relationships():
            if relationship.type != "PROJECT_REFERENCES":
                continue

            source = relationship.get("source") or {}
            target = relationship.get("target") or {}

            source_id = source.get("id")
            target_id = target.get("id")

            target_entity = canon.entities.get(target_id) if target_id else None

            if target_entity is None:
                # Already reported by RelationshipValidator's
                # `TARGET_NOT_FOUND` -- nothing to add here.
                continue

            target_project_id = _pointer_id(target_entity.get("project"))

            if target_project_id is None:
                # Global Canon -- always a valid reference target.
                continue

            if target_project_id != source_id:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.ERROR,
                        code=self._CROSS_BOUNDARY_REFERENCE,
                        message=(
                            f"'{source_id}' references '{target_id}', which "
                            f"is local to a different Project "
                            f"('{target_project_id}') and is not visible "
                            "outside it"
                        ),
                        location=relationship.source_path,
                    )
                )
            else:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=self._REDUNDANT_LOCAL_REFERENCE,
                        message=(
                            f"'{source_id}' references '{target_id}', which "
                            "is already local to it -- in_project() already "
                            "grants visibility, this reference is redundant"
                        ),
                        location=relationship.source_path,
                    )
                )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
