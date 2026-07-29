"""A CanonValidator for `ScenePlan` entities (v1.6.0 -- "Scene Planning
Foundation"). Mirrors `CharacterReferenceSetValidator`'s own split
exactly: `resolve_scene_plan()`/`resolve_story_timeline()` only ever
raise on a *structural* problem (entity missing, wrong status, `book`/
`scene`/`characters`/`location`/`educational_objectives`/`concepts`
pointing at something that doesn't exist, a non-integer `sequence`, an
empty `purpose`, two ScenePlans for the same Book sharing one
`sequence`) because they must be usable mid-authoring and at
generation time; this validator instead flags *semantic* governance
problems in an otherwise-structurally-valid record -- a missing name,
an empty `purpose` that's present-but-blank rather than absent, an
unrecognized `transition`, no declared `required_outputs` at all, a
`required_outputs` entry outside this Foundation's own governed
vocabulary, zero participants even after the linked Scene's own
`participants` are considered, or a `scene` pointer dangling at an id
that no longer resolves -- the same "resolver enforces the floor,
validator warns about quality" split every prior Bible/reference
validator in this codebase follows.

`scene-plan.duplicate-sequence` is scoped *per Book* (like
`CharacterReferenceSetValidator`'s own `reference-set.multiple-active`
is scoped per Character) -- ambiguity among one Book's ScenePlans says
nothing about any other Book's.

All WARNING, not ERROR, opt-in (`default_enabled=False`) -- same
reasoning every other brand-new-type validator in this codebase
follows: today only the Detective Derivative proof-of-concept sequence
exists in the real Foundation, and nothing here should be
build-blocking yet.
"""

from __future__ import annotations

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult
from numeria_forge.scene_plan.resolver import REQUIRED_OUTPUT_KINDS, TRANSITION_KINDS

MISSING_NAME_CODE = "scene-plan.missing-name"
MISSING_PURPOSE_CODE = "scene-plan.missing-purpose"
DUPLICATE_SEQUENCE_CODE = "scene-plan.duplicate-sequence"
INVALID_TRANSITION_CODE = "scene-plan.invalid-transition"
MISSING_REQUIRED_OUTPUTS_CODE = "scene-plan.missing-required-outputs"
UNKNOWN_REQUIRED_OUTPUT_CODE = "scene-plan.unknown-required-output"
MISSING_PARTICIPANTS_CODE = "scene-plan.missing-participants"
ORPHANED_SCENE_LINK_CODE = "scene-plan.orphaned-scene-link"


def _pointer_id(value: object) -> str:
    return str(value.get("id") or "").strip() if isinstance(value, dict) else ""


class ScenePlanValidator(CanonValidator):
    """Flag semantic governance problems in `ScenePlan` records:
    missing name, blank purpose, a duplicated `sequence` within one
    Book, an unrecognized `transition`, no `required_outputs`
    declared (or one outside this Foundation's own vocabulary), zero
    participants even after the linked Scene's own `participants` are
    considered, or a `scene` pointer that doesn't resolve."""

    @property
    def name(self) -> str:
        return "canon.scene-plan.governance"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        scene_plans = canon.by_type("ScenePlan")

        # Group CANON candidates per Book, so duplicate-sequence is
        # only ever flagged among ScenePlans that actually belong to
        # the same Book -- never Foundation-wide.
        by_book: dict[str, list] = {}
        for entity in scene_plans:
            if entity.data.get("status") != "CANON":
                continue
            book_id = _pointer_id(entity.data.get("book"))
            if book_id:
                by_book.setdefault(book_id, []).append(entity)

        for book_id, siblings in by_book.items():
            sequence_owners: dict[object, list] = {}
            for entity in siblings:
                sequence_owners.setdefault(entity.data.get("sequence"), []).append(
                    entity
                )
            for sequence, owners in sequence_owners.items():
                if len(owners) > 1:
                    owner_ids = ", ".join(sorted(owner.id for owner in owners))
                    for entity in owners:
                        diagnostics.append(
                            Diagnostic(
                                severity=Severity.WARNING,
                                code=DUPLICATE_SEQUENCE_CODE,
                                message=(
                                    f"ScenePlan '{entity.id}' shares "
                                    f"sequence {sequence!r} for book "
                                    f"'{book_id}' with: {owner_ids} -- a "
                                    "Story Timeline can't order these "
                                    "unambiguously until each ScenePlan "
                                    "for a Book has a unique sequence."
                                ),
                                location=entity.source_path,
                            )
                        )

        for entity in scene_plans:
            data = entity.data

            if not str(data.get("name") or "").strip():
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MISSING_NAME_CODE,
                        message=(
                            f"ScenePlan '{entity.id}' has no `name` -- "
                            "every scene plan should be named before it "
                            "appears in a Story Timeline."
                        ),
                        location=entity.source_path,
                    )
                )

            if not str(data.get("purpose") or "").strip():
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MISSING_PURPOSE_CODE,
                        message=(
                            f"ScenePlan '{entity.id}' has a blank "
                            "`purpose` -- production can't tell why this "
                            "scene exists in the story without one."
                        ),
                        location=entity.source_path,
                    )
                )

            transition = data.get("transition")
            if transition and str(transition).strip() not in TRANSITION_KINDS:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=INVALID_TRANSITION_CODE,
                        message=(
                            f"ScenePlan '{entity.id}' has `transition: "
                            f"{transition!r}`, which isn't among "
                            f"{list(TRANSITION_KINDS)} (this Foundation's "
                            "own governed transition vocabulary)."
                        ),
                        location=entity.source_path,
                    )
                )

            required_outputs = data.get("required_outputs")
            if not isinstance(required_outputs, list) or not required_outputs:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MISSING_REQUIRED_OUTPUTS_CODE,
                        message=(
                            f"ScenePlan '{entity.id}' has no "
                            "`required_outputs` -- production has no "
                            "signal for which pipelines (artwork/voice/"
                            "reel/animation) still need to run for this "
                            "scene."
                        ),
                        location=entity.source_path,
                    )
                )
            else:
                for output in required_outputs:
                    if str(output).strip() not in REQUIRED_OUTPUT_KINDS:
                        diagnostics.append(
                            Diagnostic(
                                severity=Severity.WARNING,
                                code=UNKNOWN_REQUIRED_OUTPUT_CODE,
                                message=(
                                    f"ScenePlan '{entity.id}' declares "
                                    f"required output {output!r}, which "
                                    f"isn't among {list(REQUIRED_OUTPUT_KINDS)} "
                                    "(this Foundation's own governed "
                                    "output-kind vocabulary)."
                                ),
                                location=entity.source_path,
                            )
                        )

            scene_pointer_id = _pointer_id(data.get("scene"))
            scene_entity = canon.entities.get(scene_pointer_id) if scene_pointer_id else None
            if scene_pointer_id and (
                scene_entity is None or scene_entity.type != "Scene"
            ):
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=ORPHANED_SCENE_LINK_CODE,
                        message=(
                            f"ScenePlan '{entity.id}' points at scene "
                            f"'{scene_pointer_id}', but no such Scene "
                            "exists in the Canon."
                        ),
                        location=entity.source_path,
                    )
                )

            own_characters = data.get("characters")
            has_own_characters = (
                isinstance(own_characters, list) and len(own_characters) > 0
            )
            scene_participants = (
                scene_entity.data.get("participants")
                if scene_entity is not None
                else None
            )
            has_scene_participants = (
                isinstance(scene_participants, list) and len(scene_participants) > 0
            )
            if not has_own_characters and not has_scene_participants:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MISSING_PARTICIPANTS_CODE,
                        message=(
                            f"ScenePlan '{entity.id}' has no `characters` "
                            "of its own, and either has no linked `scene` "
                            "or that Scene has no `participants` either -- "
                            "production has no signal for who appears in "
                            "this scene."
                        ),
                        location=entity.source_path,
                    )
                )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
