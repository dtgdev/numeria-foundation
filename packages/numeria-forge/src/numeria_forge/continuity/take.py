"""`evaluate_take_identity()` -- the one pipeline-facing entry point
that reads a real, already-written `ArtworkTake` from Canon, resolves
a `CharacterContinuityProfile`, determines which Character(s)
participate in it, resolves each one's governing identity reference,
runs `evaluator.evaluate_character_identity()` per Character, rolls
the results up via `model.rollup_take_status()`, and rewrites the
take's own `identity_evaluation:` block with the fresh
`ContinuityReport` (v1.16.0 -- "Character Identity Consistency for
Production"). Mirrors `numeria_forge.quality.take.evaluate_artwork_take()`
field-for-field and block-for-block -- see that module's own docstring
for why this is the *standalone re-evaluation* path, callable any time
after a take exists, distinct from the automated evaluation
`artwork.pipeline.generate_take()`/`generate_scene_take()` run inline
right after generation (see this package's own `__init__.py` for the
pipeline-wiring pointer).

Also home to `record_manual_identity_override()`, the sibling of
`quality.take.record_manual_quality_review()` -- both write a
provenance sub-block *alongside* an already-recorded automated result,
never replacing it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import yaml

from numeria_forge.integrity import update_record_file
from numeria_forge.continuity.evaluator import evaluate_character_identity
from numeria_forge.continuity.model import (
    CONTINUITY_EVALUATOR_VERSION,
    CharacterIdentityResult,
    ContinuityReport,
    build_error_report,
    rollup_take_status,
)
from numeria_forge.continuity.reference import resolve_identity_reference
from numeria_forge.continuity.resolver import (
    ContinuityProfileResolutionError,
    default_continuity_profile_id,
    resolve_character_continuity_profile,
)
from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.domain.canon.loader import CanonLoader


class ArtworkIdentityEvaluationError(Exception):
    """Raised when a take can't be evaluated at all: an unknown take
    id, or an explicit `continuity_profile_id` that fails to resolve.
    Distinct from a take with zero participating Characters or with
    Characters that individually resolve to `SKIPPED` -- both of those
    are normal, successful `ContinuityReport` return values (rolling
    up to take-level `SKIPPED`, never an exception) -- this exception
    means no report could be produced at all, mirroring
    `ArtworkQualityEvaluationError`'s own distinction.

    Unlike `evaluate_artwork_take()`, a missing/ambiguous *default*
    Continuity Profile is NOT raised as an error here -- it is instead
    reported as a take-level `SKIPPED` `ContinuityReport` (no profile
    to evaluate against is exactly the same shape of "nothing to
    evaluate" as no identity reference existing for a Character, per
    the spec's own "This must not be reported as a failed identity
    score" principle, extended consistently to the profile-resolution
    case too)."""


@dataclass(frozen=True)
class ParticipatingCharacter:
    """One Character participating in a take, with the
    `CharacterAppearance` id it was actually generated from (if any)
    -- the two inputs `evaluate_character_identity()` needs per
    Character, resolved once here so both `evaluate_take_identity()`
    and any future caller (Studio's own per-character detail view)
    share one lookup."""

    character_id: str
    character_name: str
    candidate_appearance_id: str | None


def _character_name(canon: Canon, character_id: str) -> str:
    character = canon.entities.get(character_id)
    if character is not None and character.type == "Character":
        return str(character.get("name") or character_id)
    return character_id


def participating_characters_for_take(
    canon: Canon, take: CanonEntity
) -> tuple[ParticipatingCharacter, ...]:
    """Which Character(s) this take's own recorded `generation:` block
    names as participants, and which `CharacterAppearance` each was
    actually generated from.

    Portrait takes (`generate_take()`) always involve exactly one
    Character -- `generation.creative_brief.character_id` -- generated
    from `generation.appearance_id` (absent when no Appearance Bible
    was resolved for that Character at generation time).

    Scene-illustration takes (`generate_scene_take()`) involve however
    many Characters `generation.participant_appearance_ids` names --
    a list of `{character_id, appearance_id}` entries this package's
    own pipeline wiring adds (see docs/architecture/
    CHARACTER_IDENTITY_CONSISTENCY.md's "Generation Prompt Integration"
    section for why scene takes carry no such provenance before that
    wiring exists). A scene take generated before that wiring, or with
    an empty/absent participant list, resolves to zero participating
    Characters here -- not an error, just nothing to evaluate, the
    same as a take generated for a Character with no identity
    reference at all."""

    generation = take.get("generation") or {}

    participant_appearance_ids = generation.get("participant_appearance_ids")
    if isinstance(participant_appearance_ids, list) and participant_appearance_ids:
        participants: list[ParticipatingCharacter] = []
        for entry in participant_appearance_ids:
            if not isinstance(entry, dict):
                continue
            character_id = str(entry.get("character_id") or "").strip()
            if not character_id:
                continue
            appearance_id = entry.get("appearance_id")
            participants.append(
                ParticipatingCharacter(
                    character_id=character_id,
                    character_name=_character_name(canon, character_id),
                    candidate_appearance_id=(
                        str(appearance_id).strip() if appearance_id else None
                    ),
                )
            )
        return tuple(participants)

    creative_brief = generation.get("creative_brief") or {}
    character_id = creative_brief.get("character_id") or None
    if not character_id:
        return ()

    character_id = str(character_id).strip()
    appearance_id = generation.get("appearance_id")

    return (
        ParticipatingCharacter(
            character_id=character_id,
            character_name=_character_name(canon, character_id),
            candidate_appearance_id=(
                str(appearance_id).strip() if appearance_id else None
            ),
        ),
    )


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def evaluate_take_identity(
    *,
    knowledge_root: Path,
    take_id: str,
    continuity_profile_id: str | None = None,
    override_appearance_ids: dict[str, str] | None = None,
) -> ContinuityReport:
    """Re-evaluate one existing `ArtworkTake`'s Character Identity
    Continuity: `continuity_profile_id` explicit -> resolve exactly
    that one (raising `ArtworkIdentityEvaluationError` if it doesn't
    resolve). `continuity_profile_id=None` -> auto-resolve the
    Foundation's one unambiguous default `CharacterContinuityProfile`
    -- if none exists, this is reported as a `SKIPPED` `ContinuityReport`
    (never an exception; see this function's own docstring above for
    why this differs from `evaluate_artwork_take()`'s own stricter
    convention).

    `override_appearance_ids` is an optional `{character_id:
    appearance_id}` map -- the spec's own Identity Reference Resolution
    tier 4 ("existing published take selected by a producer"), passed
    straight through to `resolve_identity_reference()` per Character.

    Rewrites the take's own `identity_evaluation:` block on disk with
    the fresh report and returns it."""

    canon = CanonLoader().load(knowledge_root)
    take = canon.entities.get(take_id)

    if take is None or take.type != "ArtworkTake":
        raise ArtworkIdentityEvaluationError(f"no ArtworkTake found with id '{take_id}'")

    override_appearance_ids = override_appearance_ids or {}

    resolved_profile_id = continuity_profile_id or default_continuity_profile_id(canon)
    if resolved_profile_id is None:
        report = ContinuityReport(
            take_id=take.id,
            continuity_profile_id=None,
            continuity_profile_version=None,
            evaluator_version=CONTINUITY_EVALUATOR_VERSION,
            evaluated_at=_utc_now_iso(),
            status="skipped",
            characters=(),
            error=None,
        )
        _write_identity_evaluation(take, report)
        return report

    try:
        profile = resolve_character_continuity_profile(resolved_profile_id, canon=canon)
    except ContinuityProfileResolutionError as error:
        raise ArtworkIdentityEvaluationError(str(error)) from error

    participants = participating_characters_for_take(canon, take)

    results: list[CharacterIdentityResult] = []
    for participant in participants:
        try:
            reference = resolve_identity_reference(
                participant.character_id,
                canon=canon,
                override_appearance_id=override_appearance_ids.get(
                    participant.character_id
                ),
            )
            result = evaluate_character_identity(
                character_id=participant.character_id,
                character_name=participant.character_name,
                candidate_appearance_id=participant.candidate_appearance_id,
                reference=reference,
                profile=profile,
                canon=canon,
            )
        except Exception as error:  # noqa: BLE001 -- see evaluate_character_identity's own docstring for why this must never propagate
            result = CharacterIdentityResult(
                character_id=participant.character_id,
                character_name=participant.character_name,
                status="evaluation_error",
                candidate_appearance_id=participant.candidate_appearance_id,
                reason=str(error),
            )
        results.append(result)

    report = ContinuityReport(
        take_id=take.id,
        continuity_profile_id=profile.continuity_profile_id,
        continuity_profile_version=profile.version,
        evaluator_version=CONTINUITY_EVALUATOR_VERSION,
        evaluated_at=_utc_now_iso(),
        status=rollup_take_status(tuple(results)),
        characters=tuple(results),
        error=None,
    )

    _write_identity_evaluation(take, report)
    return report


def _write_identity_evaluation(take: CanonEntity, report: ContinuityReport) -> None:
    data = dict(take.data)
    data["identity_evaluation"] = report.to_dict()
    update_record_file(
        take.source_path,
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True),
        canon_id=take.id,
    )


def record_manual_identity_override(
    *,
    knowledge_root: Path,
    take_id: str,
    character_id: str,
    reviewed_by: str,
    reason: str,
) -> dict:
    """Record a governed manual override for one Character's
    identity-continuity result within one take's `identity_evaluation:`
    block -- "a producer submits an override with a reason," per the
    spec's own "Manual Review and Override" section. Writes an
    `override:` sub-block onto that Character's own entry --

        {"review_type": "manual_identity_override", "reviewed_by": ...,
         "reason": ..., "automated_score": ..., "timestamp": ...,
         "continuity_profile_version": ...}

    -- and never touches that entry's own automated `status`/`score`/
    `drift`. "The automated score must remain unchanged." A Character's
    `effective_status` (see `CharacterIdentityResult.effective_status`)
    becomes `overridden` the moment this is called; its own `status`
    stays whatever the automated evaluator last recorded.

    Raises `ArtworkIdentityEvaluationError` if the take doesn't exist,
    carries no `identity_evaluation:` block yet (nothing to override --
    a Character must have an automated result on record before a
    producer can override it), or that block has no entry for
    `character_id`."""

    canon = CanonLoader().load(knowledge_root)
    take = canon.entities.get(take_id)

    if take is None or take.type != "ArtworkTake":
        raise ArtworkIdentityEvaluationError(f"no ArtworkTake found with id '{take_id}'")

    data = dict(take.data)
    identity_evaluation = dict(data.get("identity_evaluation") or {})
    characters = identity_evaluation.get("characters")

    if not isinstance(characters, list) or not characters:
        raise ArtworkIdentityEvaluationError(
            f"ArtworkTake '{take_id}' has no identity_evaluation.characters "
            "on record -- run identity evaluation before recording a "
            "manual override."
        )

    target_index = None
    for index, entry in enumerate(characters):
        if isinstance(entry, dict) and entry.get("character_id") == character_id:
            target_index = index
            break

    if target_index is None:
        raise ArtworkIdentityEvaluationError(
            f"ArtworkTake '{take_id}' has no identity_evaluation result for "
            f"Character '{character_id}'."
        )

    characters = [dict(entry) for entry in characters]
    target = characters[target_index]
    override = {
        "review_type": "manual_identity_override",
        "reviewed_by": reviewed_by,
        "reason": reason,
        "automated_score": target.get("score"),
        "timestamp": _utc_now_iso(),
        "continuity_profile_version": identity_evaluation.get("continuity_profile_version"),
    }
    target["override"] = override
    target["effective_status"] = "overridden"
    characters[target_index] = target
    identity_evaluation["characters"] = characters

    data["identity_evaluation"] = identity_evaluation
    update_record_file(
        take.source_path,
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True),
        canon_id=take.id,
    )

    return override
