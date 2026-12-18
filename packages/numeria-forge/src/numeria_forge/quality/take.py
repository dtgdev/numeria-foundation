"""`evaluate_artwork_take()` -- the one pipeline-facing entry point
that reads a real, already-written `ArtworkTake` from Canon, resolves
an `ArtworkQualityProfile` for it, runs `evaluator.evaluate()` against
its own recorded data, and rewrites the take's `quality:` block with
the fresh report (v1.4.0 -- "Artwork Quality Gate Foundation"). This is
the *standalone re-evaluation* path -- callable any time after a take
exists, independent of when it was generated -- used by `forge artwork
quality evaluate`, the Studio's own "re-evaluate" action, and
`asset_management_service`'s read paths (which simply read whatever
`quality:` block a take already carries, never calling this
themselves).

`artwork.pipeline.generate_take()`/`generate_scene_take()` do **not**
call this function -- they call `evaluator.evaluate()` directly against
the in-memory `entity_data` dict they're about to write, before the
take's own `entity.yaml` exists on disk at all (see those functions'
own docstrings). Both paths share the exact same `evaluate()` core, so
there is only ever one place this Foundation's own quality-gate logic
lives.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from datetime import datetime, timezone

from numeria_forge.integrity import update_record_file
from numeria_forge.appearance import find_appearance_for_character
from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.quality.evaluator import (
    QualityReport,
    build_error_report,
    evaluate,
)
from numeria_forge.quality.resolver import (
    QualityProfileResolutionError,
    default_artwork_quality_profile_id,
    resolve_artwork_quality_profile,
)


class ArtworkQualityEvaluationError(Exception):
    """Raised when a take can't be evaluated at all: an unknown take
    id, no resolvable Quality Profile (neither an explicit id nor a
    Foundation default), or an explicit profile id that fails to
    resolve. Distinct from a *failed evaluation* (a `QualityReport`
    with `status == "FAIL"`, still a normal, successful return value)
    -- this exception means no report could be produced at all."""


def take_kind_for(canon: Canon, take: CanonEntity) -> str:
    """`"portrait"` if this take's own `artwork` pointer resolves to
    an `Artwork` entity (a Character's portrait slot -- what
    `generate_take()` produces), `"scene_illustration"` if it resolves
    to a `SceneArtwork` entity (what `generate_scene_take()` produces).
    Falls back to `"portrait"` for any other/unresolvable pointer,
    matching this Foundation's existing convention of treating
    `Artwork` as the default take-slot type (see `artwork.pipeline`'s
    own generic reuse of the `artwork:` pointer field)."""

    pointer = take.get("artwork") or {}
    target_id = pointer.get("id") if isinstance(pointer, dict) else None
    target = canon.entities.get(target_id) if target_id else None

    if target is not None and target.type == "SceneArtwork":
        return "scene_illustration"
    return "portrait"


def evaluate_artwork_take(
    *,
    knowledge_root: Path,
    take_id: str,
    quality_profile_id: str | None = None,
) -> QualityReport:
    """Re-evaluate one existing `ArtworkTake` against a Quality
    Profile: `quality_profile_id` explicit -> resolve exactly that one
    (raising `ArtworkQualityEvaluationError` if it doesn't resolve).
    `quality_profile_id=None` -> auto-resolve the Foundation's one
    unambiguous default Quality Profile (`default_artwork_quality_profile_id()`),
    raising `ArtworkQualityEvaluationError` if none exists -- unlike
    Style/Appearance/Composition's own "silently skip if no default"
    convention, a quality *evaluation* that has nothing to evaluate
    against is not a quiet no-op; the caller asked for a report and
    none can be produced.

    Rewrites the take's own `quality:` block on disk with the fresh
    report and returns it."""

    canon = CanonLoader().load(knowledge_root)
    take = canon.entities.get(take_id)

    if take is None or take.type != "ArtworkTake":
        raise ArtworkQualityEvaluationError(f"no ArtworkTake found with id '{take_id}'")

    resolved_profile_id = quality_profile_id or default_artwork_quality_profile_id(canon)
    if resolved_profile_id is None:
        raise ArtworkQualityEvaluationError(
            "no quality_profile_id was given and no unambiguous default "
            "ArtworkQualityProfile exists in this Foundation (zero, or more "
            "than one, CANON profile has is_default: true)"
        )

    try:
        profile = resolve_artwork_quality_profile(resolved_profile_id, canon=canon)
    except QualityProfileResolutionError as error:
        raise ArtworkQualityEvaluationError(str(error)) from error

    generation = take.get("generation") or {}
    image = take.get("image") or {}
    validation = take.get("validation") or {}
    take_kind = take_kind_for(canon, take)
    take_dir = take.source_path.parent
    image_path = take_dir / str(image.get("path") or "")

    # v1.16.2 -- "Character Bootstrap Workflow" (replacing v1.16.1's
    # `appearance_governable`). Same best-effort lookup
    # `artwork.pipeline.generate_take()` now does inline at generation
    # time (see `evaluate()`'s own `is_character_bootstrap` docstring),
    # reproduced here for the standalone re-evaluation path so a
    # producer clicking "Retry Evaluation" on an old take gets an
    # identical verdict either way. Only meaningful for
    # `take_kind == "portrait"` (the check itself is scoped there),
    # but resolving unconditionally is harmless and keeps this one
    # lookup simple; defaults conservatively to `False` ("not
    # bootstrap", today's original stricter behavior) on any error or
    # when no character_id is even recorded.
    character_id = str(
        (generation.get("creative_brief") or {}).get("character_id") or ""
    ).strip()
    try:
        is_character_bootstrap = bool(character_id) and (
            find_appearance_for_character(character_id, canon=canon) is None
        )
    except Exception:  # noqa: BLE001 -- see comment above
        is_character_bootstrap = False

    # v1.14.3 -- "Artwork Quality Evaluation Transparency". `evaluate()`
    # is pure/defensive by construction and should never raise for a
    # well-formed profile, but "should never" is not "cannot" -- a
    # malformed resolved profile or an unreadable image path must
    # produce a visible `ERROR`-status report, not an unhandled
    # exception that turns a re-evaluation request into a raw 500.
    try:
        report = evaluate(
            take_id=take.id,
            profile=profile,
            generation=generation,
            image=image,
            validation=validation,
            take_kind=take_kind,
            image_path=image_path,
            is_character_bootstrap=is_character_bootstrap,
        )
    except Exception as error:  # noqa: BLE001 -- deliberately broad, see above
        report = build_error_report(
            take_id=take.id,
            quality_profile_id=profile.quality_profile_id,
            quality_profile_version=profile.version,
            error_code="quality.evaluator-exception",
            error_message=str(error),
        )

    data = dict(take.data)
    data["quality"] = report.to_dict()
    update_record_file(
        take.source_path,
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True),
        canon_id=take.id,
    )

    return report


def record_manual_quality_review(
    *,
    knowledge_root: Path,
    take_id: str,
    reviewed_by: str,
    reason: str,
) -> dict:
    """v1.14.3 -- "Artwork Quality Evaluation Transparency". Records a
    governed manual review on a take's own `quality:` block, for
    exactly the situation the spec calls out: the automated evaluator
    errored (or no Quality Profile could be resolved at all) and a
    producer needs to approve or reject the image by eye instead.
    Writes a `manual_review:` sub-block --

        {"review_type": "manual", "reviewed_by": ..., "reason": ...,
         "timestamp": ...}

    -- alongside whatever the take's own automated `status`/`checks`/
    `error` already say, and never touches those automated fields.
    Manual review is a *recorded fact alongside* the automated
    verdict, never a silent substitute for it -- a take that was
    manually reviewed because evaluation errored still shows
    `status: "ERROR"` afterward, now with a `manual_review` block next
    to it, not `status: "PASSED"`."""

    canon = CanonLoader().load(knowledge_root)
    take = canon.entities.get(take_id)

    if take is None or take.type != "ArtworkTake":
        raise ArtworkQualityEvaluationError(f"no ArtworkTake found with id '{take_id}'")

    data = dict(take.data)
    quality_block = dict(data.get("quality") or {})
    quality_block["manual_review"] = {
        "review_type": "manual",
        "reviewed_by": reviewed_by,
        "reason": reason,
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    data["quality"] = quality_block

    update_record_file(
        take.source_path,
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True),
        canon_id=take.id,
    )

    return quality_block["manual_review"]
