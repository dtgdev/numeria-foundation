"""`numeria_forge.production.handlers` -- Governed Production Handlers
(v0.89.0).

v0.88.0 proved the claim -> revalidate -> run lifecycle was sound
using one deterministic placeholder for every action. This release
wires the first *real* handlers in behind that same call site --
`worker.revalidate_and_run()` now looks up a registered handler for
`job.action_id` before falling back to the v0.88.0 placeholder, so a
job that used to always "succeed" with a synthetic message can now
genuinely execute an already-governed pipeline.

## Which actions got a real handler, and which didn't

The spec's own illustrative names -- `animation.generate`,
`animation.review`, `animation.publish` -- don't exist as action ids
in `planner.ACTION_CATALOG` (v0.86.0's real fixed catalog is
`resolve_story` / `resolve_artwork` / `run_voice_workflow` /
`attach_animation_direction` / `resolve_animation_errors` /
`review_animation` / `export_reel` / `mark_production_ready`, plus the
dynamic `resolve_warning:<code>` family). Rather than invent new
action ids the planner doesn't recommend or the registry doesn't
register -- which would mean either duplicating planner rules inside
this module or leaving the new ids permanently unreachable -- this
release wires real handlers onto the two *existing* actions that map
cleanly onto an already-governed, parameter-light pipeline with no
execution-specific shortcuts required:

- `review_animation` -> `animation.resolve_animation()` (v0.84.0):
  re-resolves the attached `AnimationDirection` against its compiled
  Reel and reports the same readiness diagnostics `forge animation
  preview`/the Inspector already show. Purely informational -- no
  Canon write, no artifact.
- `export_reel` -> `reel.export.export_reel_mp4()` (v0.76.0/v0.77.0),
  fed by `resolve_animation()`'s own `export_config` -- the identical
  two-call sequence `forge animation export` already runs. Produces a
  real MP4 at the same default path the CLI command uses. No Canon
  write either -- `export_reel_mp4()` is a pure function of its
  manifest/assets/config arguments, writing only the MP4 file.

Every other action in `ACTION_CATALOG` stays on the v0.88.0
placeholder this release, on purpose:

- `attach_animation_direction`, `resolve_story`, `resolve_artwork`,
  `run_voice_workflow`, `resolve_animation_errors` all require
  open-ended *creative authoring input* (a camera plan, which specific
  fix to apply, what an artist should draw) that no headless worker
  can synthesize without inventing content on the Production's behalf
  -- exactly the "execution-specific shortcut" the spec's own scoping
  guidance warns against.
- `artwork.generate`/`voice.generate` (the spec's own "potentially
  add" list) were investigated and deliberately deferred:
  `artwork.pipeline.generate_take()` and `voice.pipeline.
  generate_take()` both require a specific `artwork_id`/`voice_line_id`
  target -- one Character's one Artwork slot, one Scene's one
  VoiceLine -- and no such id exists anywhere in `ProductionJob` or
  the Production-level `resolve_artwork`/`run_voice_workflow` actions,
  which are stage-level remediations, not single-entity actions.
  Wiring either up today would mean guessing which slot to regenerate
  (an execution-specific shortcut) or extending `ProductionJob`'s
  schema with arbitrary per-action parameters (a real schema change,
  out of this release's own scope). Both stay real candidates for a
  future release once jobs can carry a target entity id.
- `mark_production_ready` has no underlying write operation to call at
  all -- there is no mutable "ready" field on the `Production` entity
  anywhere in the Canon schema; `resolved.overall_ready` is entirely
  derived. A handler for it would have to invent a new Canon field,
  which is new schema design, not "reuse an existing governed
  pipeline."

## The handler contract

A handler is `Callable[[ProductionJob, HandlerContext], HandlerResult]`.
It receives the job that already passed `revalidate_and_run()`'s own
fresh-plan check (the action is confirmed available *right now*) and a
`HandlerContext` carrying exactly the same `query`/`compiled_root`/
`music_root` the caller already had -- no separate resolution, no
second Canon load. A handler:

- Reads whatever it needs from `context.query` (the same
  `KnowledgeQuery` `revalidate_and_run()` built fresh this instant --
  never a stale one), typically the Production's own pointer fields.
- Calls exactly one existing domain pipeline function -- never invents
  new business logic, never re-implements what `resolve_animation()`/
  `export_reel_mp4()`/a future `generate_take()` caller already does.
- Returns a `HandlerResult` (`outcome` is `"succeeded"` or `"failed"`
  only -- `"blocked"`/`"superseded"` remain `revalidate_and_run()`'s
  own exclusive vocabulary, decided *before* any handler ever runs),
  carrying whatever changed/created entity ids and artifact paths the
  underlying pipeline actually produced.
- Raises `ProductionActionHandlerError` for a genuine execution
  failure (a resolution error, an `ffmpeg` failure) -- caught by
  `worker.revalidate_and_run()` the same way it already catches
  `execute_placeholder()`'s own (currently unreachable) exception
  path, producing a `FAILED` job with `ErrorCode.EXECUTION_ERROR`.

No handler ever decides `available`/`blocked`/`superseded` -- that
decision is made once, by `plan_production()`, before a handler is
even looked up. This is the "never duplicate planner rules inside the
handler" rule the spec asks for, structurally enforced: a handler
literally cannot see the plan, only the one job it was asked to run.

## v0.92.0 -- `artwork.generate` and `voice.generate`

The two actions v0.89.0's own docstring (above) named as "deliberately
deferred" pending a job schema that "can carry a target entity id" now
have that schema (`ProductionJob.parameters`, `production.parameters`)
and get real handlers here. Both follow the identical shape the
classic handlers above already established -- read from `context`,
call exactly one existing governed pipeline function, wrap its own
exception type, return a `HandlerResult` -- with one addition: each
receives a small *typed* execution context (`ArtworkGenerationContext`
/ `VoiceGenerationContext`) built from the already-validated
`job.parameters`, rather than reading `job.parameters` as a bare
`dict[str, Any]` inline. This is a direct implementation of the
spec's own "the worker should receive a typed execution context
instead of `dict[str, Any]`" requirement -- a typo'd parameter key or
a missing entry becomes an `AttributeError` at construction time
(caught, wrapped as `ProductionActionHandlerError`, same as any other
handler-body exception) rather than a silent `None` read three lines
into the handler body.

Both handlers call `generate_take()` -- `numeria_forge.artwork.
pipeline.generate_take()` / `numeria_forge.voice.pipeline.
generate_take()` -- the exact same function `forge artwork generate`/
`forge voice generate` already call. As of v0.96.0 ("Creative
Generation Provider Framework"), the `provider:` object each call
receives comes from `numeria_forge.generation.defaults.
default_registry().get_default("artwork"/"voice")` rather than a
hardcoded `DeterministicRenderProvider()`/`LocalToneSynthesizerProvider()`
constructor call -- this handler no longer references either concrete
class by name, only the registry's own domain lookup (config-driven
via `numeria.yaml`'s `generation:` block, defaulting to each domain's
one registered placeholder when unconfigured). A headless worker still
never exposes a per-job `--provider` choice: picking a cloud TTS/image
provider remains an operational/configuration decision, now made once
in `numeria.yaml` rather than hardcoded per call site. `generate_take()`
always creates a
brand-new Take with `approval_status: "draft"`/`published: False` --
immutable take history is satisfied for free, by construction, the
same way every CLI-triggered generation already works; nothing here
auto-approves or auto-publishes, so `resolve_production()`/
`plan_production()`'s own output is unaffected by a parameterized job
succeeding (Published Canon truth hasn't changed, only a new
candidate take exists) -- exactly the "confirm `ProductionPlan`
changes only when Canon state changes" acceptance criterion, met
because generation was never a Canon-approving operation to begin
with.

## v0.94.0 -- Governed Production Assets

Every handler below that writes a real file now also calls
`production.assets.record_asset()` immediately after that file is
verified to exist, turning what used to be only a transient
`HandlerResult.artifact_paths` string into a durable `ProductionAsset`
Canon record -- linked to this Production (`HAS_PRODUCTION_ASSET`),
the specific entity the handler acted on (`DERIVED_FROM`), and this
job (`source_job_id`, a plain field -- see `assets.py`'s own docstring
for why that's not a graph edge). `_review_animation_handler` gained a
small new behavior to support this: it now writes its readiness
diagnostics to a real JSON file
(`<compiled_root>/<reel_id>/animations/<direction_id>-readiness.json`)
before recording it as an `animation-readiness-report` asset --
previously this handler was purely read-only with no artifact at all;
recording *a report about readiness* as a governed asset requires that
report to actually exist on disk first, the same "must describe an
existing verified artifact" rule every other asset_kind already
follows. Asset recording happens *after* the underlying pipeline call
already succeeded and *never* affects `HandlerResult.outcome` -- a
recording failure (an unexpected `ProductionAssetError`) is treated as
part of the same execution failure the pipeline call itself would
have been, not a silent no-op, since an unrecorded artifact is exactly
the gap this release exists to close."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from numeria_forge.diagnostics import Severity
from numeria_forge.knowledge.query import KnowledgeQuery
from numeria_forge.production.jobs import ProductionJob


class ProductionActionHandlerError(Exception):
    """Raised by a handler for a genuine execution failure -- an
    underlying pipeline's own exception, translated into one flat
    type here the same way `ProductionJobError`/`AnimationResolution
    Error`/`ReelExportError` each already do one layer down. Caught
    by `worker.revalidate_and_run()`, which records it as a `FAILED`
    job with `ErrorCode.EXECUTION_ERROR` -- the same path already
    reserved (but unreachable) for `execute_placeholder()`'s own
    exceptions in v0.88.0."""


@dataclass(frozen=True, slots=True)
class HandlerResult:
    """What a handler hands back to `revalidate_and_run()`. `outcome`
    is deliberately a closed two-value vocabulary
    (`"succeeded"`/`"failed"`) -- a handler that can't complete raises
    `ProductionActionHandlerError` instead of returning a `"failed"`
    result, so this type only ever describes a completed execution's
    own shape, not an in-band error channel."""

    outcome: str
    message: str
    changed_entity_ids: tuple[str, ...] = ()
    created_entity_ids: tuple[str, ...] = ()
    artifact_paths: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "placeholder": False,
            "outcome": self.outcome,
            "message": self.message,
            "changed_entity_ids": list(self.changed_entity_ids),
            "created_entity_ids": list(self.created_entity_ids),
            "artifact_paths": list(self.artifact_paths),
        }


@dataclass(frozen=True, slots=True)
class HandlerContext:
    """Exactly the inputs `revalidate_and_run()` already has in hand
    at the moment it's about to run a job -- a handler never re-loads
    the Canon or re-resolves the Production itself; `query` is the
    identical fresh `KnowledgeQuery` the caller built this instant.

    `knowledge_root` (v0.92.0) is `None` for every caller that only
    ever runs classic handlers (`review_animation`/`export_reel`,
    which read exclusively through `query`/`compiled_root` -- neither
    touches raw Canon files). Only `_artwork_generate_handler`/
    `_voice_generate_handler` require it: `artwork.pipeline.
    generate_take()`/`voice.pipeline.generate_take()` both take a
    `knowledge_root: Path` directly (they load and rewrite Canon YAML
    themselves, the same as every other CLI-triggered pipeline call),
    which is a different path than `compiled_root` (the *reels*
    output directory `resolve_animation()`/`export_reel_mp4()` read
    from) -- the two were never interchangeable, this release just
    needed to plumb the one no classic handler had needed yet."""

    query: KnowledgeQuery
    compiled_root: Path
    music_root: Path | None
    knowledge_root: Path | None = None


ActionHandler = Callable[[ProductionJob, HandlerContext], HandlerResult]

_HANDLERS: dict[str, ActionHandler] = {}


def register_handler(action_id: str, handler: ActionHandler) -> None:
    """Registers `handler` for `action_id`, overwriting any prior
    registration -- used at module import time below, and available
    to a future release/extension that wants to register more without
    editing this file."""

    _HANDLERS[action_id] = handler


def get_handler(action_id: str) -> ActionHandler | None:
    """`None` if `action_id` has no real handler yet -- the caller
    (`worker.revalidate_and_run()`) falls back to
    `execute_placeholder()` in that case, unchanged from v0.88.0."""

    return _HANDLERS.get(action_id)


def registered_handler_action_ids() -> tuple[str, ...]:
    return tuple(sorted(_HANDLERS))


def _pointer_id(value: object) -> str | None:
    """Identical in shape to `production.resolver._pointer_id()` --
    reimplemented here (rather than importing a private name across
    modules) since it's a one-line, dependency-free helper; both
    read the same `{"id": "..."}` pointer shape every Canon
    relationship field in this codebase already uses."""

    if isinstance(value, dict):
        pointer_id = value.get("id")
        return str(pointer_id) if pointer_id else None
    return None


def _require_animation_direction_id(job: ProductionJob, context: HandlerContext) -> str:
    production = context.query.get(job.production_id)
    direction_id = _pointer_id(production.get("animation_direction")) if production else None
    if not direction_id:
        raise ProductionActionHandlerError(
            f"Production '{job.production_id}' has no 'animation_direction' pointer -- "
            "nothing to review or export"
        )
    return direction_id


def _record_asset_or_raise(
    *,
    context: HandlerContext,
    job: ProductionJob,
    asset_kind: str,
    name: str,
    media_type: str,
    absolute_path: Path,
    source_action: str,
    derived_from_id: str,
    derived_from_type: str,
    duration_seconds: float | None = None,
):
    """Shared `record_asset()` call site for every handler below --
    wraps `ProductionAssetError` the same way every other
    pipeline-specific error type in this module already gets wrapped
    into `ProductionActionHandlerError`, so a recording failure
    surfaces as this job's own execution failure rather than a
    silently-dropped side effect."""

    from numeria_forge.production.assets import ProductionAssetError, record_asset

    if context.knowledge_root is None:
        raise ProductionActionHandlerError(
            f"'{source_action}' requires a knowledge_root to record its ProductionAsset -- "
            "none was provided to this worker run (see 'forge production worker run --knowledge-root')."
        )

    try:
        return record_asset(
            context.knowledge_root,
            production_id=job.production_id,
            asset_kind=asset_kind,
            name=name,
            media_type=media_type,
            absolute_path=absolute_path,
            source_action=source_action,
            source_job_id=job.job_id,
            created_by=job.approval.approved_by,
            derived_from_id=derived_from_id,
            derived_from_type=derived_from_type,
            duration_seconds=duration_seconds,
        )
    except ProductionAssetError as error:
        raise ProductionActionHandlerError(str(error)) from error


def _review_animation_handler(job: ProductionJob, context: HandlerContext) -> HandlerResult:
    """Real handler for `review_animation`. Calls the exact same
    `resolve_animation()` `forge animation preview` already uses,
    then (v0.94.0) writes its readiness diagnostics to a real JSON
    file and records that file as a governed `animation-readiness-
    report` `ProductionAsset` -- the one asset_kind this release
    requires that has no pre-existing pipeline output to point at, so
    this handler now creates that output itself rather than recording
    an asset for a file nothing wrote. Never treats "not ready yet" as
    a handler failure -- that's information a review is supposed to
    surface, not an execution error, and the report is written either
    way. Only an actual resolution failure (a broken pointer, an
    uncompiled Reel) raises."""

    import json

    from numeria_forge.animation import AnimationResolutionError, resolve_animation

    direction_id = _require_animation_direction_id(job, context)

    try:
        resolved = resolve_animation(
            direction_id,
            query=context.query,
            compiled_root=context.compiled_root,
            music_root=context.music_root,
        )
    except AnimationResolutionError as error:
        raise ProductionActionHandlerError(str(error)) from error

    error_count = sum(1 for d in resolved.readiness if d.severity == Severity.ERROR)
    warning_count = sum(1 for d in resolved.readiness if d.severity == Severity.WARNING)
    status = "ready" if resolved.ready else f"not ready ({error_count} error(s))"
    message = (
        f"Reviewed '{direction_id}' -- {status}, {len(resolved.readiness)} readiness "
        f"diagnostic(s) ({error_count} error, {warning_count} warning)."
    )

    report_path = (
        context.compiled_root / resolved.reel_id / "animations" / f"{direction_id}-readiness.json"
    )
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "direction_id": direction_id,
        "reel_id": resolved.reel_id,
        "ready": resolved.ready,
        "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "diagnostics": [
            {"severity": d.severity.value, "code": d.code, "message": d.message}
            for d in resolved.readiness
        ],
    }
    report_path.write_text(json.dumps(report, indent=2, sort_keys=False), encoding="utf-8")

    recorded = _record_asset_or_raise(
        context=context,
        job=job,
        asset_kind="animation-readiness-report",
        name=f"{direction_id} -- Animation Readiness Report",
        media_type="application/json",
        absolute_path=report_path,
        source_action="review_animation",
        derived_from_id=direction_id,
        derived_from_type="AnimationDirection",
    )

    return HandlerResult(
        outcome="succeeded",
        message=message,
        created_entity_ids=(recorded.asset_id,),
        artifact_paths=(str(report_path),),
    )


def _export_reel_handler(job: ProductionJob, context: HandlerContext) -> HandlerResult:
    """Real handler for `export_reel`. Runs the identical two-call
    sequence `forge animation export` already runs:
    `resolve_animation()` then `reel.export.export_reel_mp4()`, using
    the exact same default output path
    (`<compiled_root>/<reel_id>/animations/<direction_id>.mp4`) the
    CLI command uses, so a job-triggered export and a CLI-triggered
    export of the same direction land at the same path and overwrite
    each other -- one governed export location per direction, not two
    parallel ones. No Canon write; the MP4 is the only artifact."""

    from numeria_forge.animation import AnimationResolutionError, resolve_animation
    from numeria_forge.reel.export import ReelExportError, export_reel_mp4

    direction_id = _require_animation_direction_id(job, context)

    try:
        resolved = resolve_animation(
            direction_id,
            query=context.query,
            compiled_root=context.compiled_root,
            music_root=context.music_root,
        )
    except AnimationResolutionError as error:
        raise ProductionActionHandlerError(str(error)) from error

    if not resolved.ready:
        error_messages = "; ".join(
            d.message for d in resolved.readiness if d.severity == Severity.ERROR
        )
        raise ProductionActionHandlerError(
            f"'{direction_id}' is not ready to export: {error_messages}"
        )

    output_path = context.compiled_root / resolved.reel_id / "animations" / f"{direction_id}.mp4"

    try:
        result = export_reel_mp4(
            resolved.manifest,
            assets_root=resolved.assets_root,
            output_path=output_path,
            config=resolved.export_config,
        )
    except ReelExportError as error:
        raise ProductionActionHandlerError(str(error)) from error

    message = (
        f"Exported '{direction_id}' -- {result.frame_count} frame(s), "
        f"{result.duration_seconds:.1f}s, {result.file_size_bytes / 1_000_000:.1f} MB "
        f"-> {output_path}"
    )

    recorded = _record_asset_or_raise(
        context=context,
        job=job,
        asset_kind="reel-export",
        name=f"{direction_id} -- Reel Export",
        media_type="video/mp4",
        absolute_path=output_path,
        source_action="export_reel",
        derived_from_id=direction_id,
        derived_from_type="AnimationDirection",
        duration_seconds=result.duration_seconds,
    )

    return HandlerResult(
        outcome="succeeded",
        message=message,
        created_entity_ids=(recorded.asset_id,),
        artifact_paths=(str(output_path),),
    )


register_handler("review_animation", _review_animation_handler)
register_handler("export_reel", _export_reel_handler)


@dataclass(frozen=True, slots=True)
class ArtworkGenerationContext:
    """The typed execution context `_artwork_generate_handler()`
    builds from `job.parameters["artwork_id"]` before calling
    `artwork.pipeline.generate_take()` -- the spec's own
    `ArtworkGenerationContext(production, artwork, request)` example,
    adapted to what this handler actually has on hand: the
    `ProductionJob` itself already *is* "the request" (it carries
    `production_id`, `parameters`, `approval`), so this type carries
    the two ids the handler needs to act, resolved and validated
    already by `production.parameters.validate_parameters()` before
    the job was ever queued -- never re-derived here."""

    production_id: str
    artwork_id: str


@dataclass(frozen=True, slots=True)
class VoiceGenerationContext:
    """`VoiceGenerationContext`'s own equivalent for `voice.generate`
    -- see `ArtworkGenerationContext` above for the shape rationale."""

    production_id: str
    voice_line_id: str


def _artwork_generation_context(job: ProductionJob) -> ArtworkGenerationContext:
    parameters = job.parameters or {}
    try:
        artwork_id = parameters["artwork_id"]
    except KeyError as error:
        # Unreachable in practice -- `jobs.create_job()` never queues
        # an `artwork.generate` job without a validated `artwork_id`
        # -- but a handler must still fail loudly rather than silently
        # if a job record is ever malformed, the same defensive
        # posture `_require_animation_direction_id()` already takes
        # for `animation_direction`.
        raise ProductionActionHandlerError(
            f"job '{job.job_id}' is missing required parameter 'artwork_id'"
        ) from error
    return ArtworkGenerationContext(production_id=job.production_id, artwork_id=artwork_id)


def _voice_generation_context(job: ProductionJob) -> VoiceGenerationContext:
    parameters = job.parameters or {}
    try:
        voice_line_id = parameters["voice_line_id"]
    except KeyError as error:
        raise ProductionActionHandlerError(
            f"job '{job.job_id}' is missing required parameter 'voice_line_id'"
        ) from error
    return VoiceGenerationContext(production_id=job.production_id, voice_line_id=voice_line_id)


def _artwork_generate_handler(job: ProductionJob, context: HandlerContext) -> HandlerResult:
    """Real handler for `artwork.generate` (v0.92.0; provider selection
    routed through the Generation Provider Registry as of v0.96.0).
    Calls the exact same `artwork.pipeline.generate_take()` `forge
    artwork generate` already calls, against the one `Artwork` id
    `production.parameters.validate_parameters()` already confirmed
    belongs to this Production's own Book. The `provider:` object comes
    from `default_registry().get_default("artwork", config=...)`'s own
    `legacy_artwork_provider` -- this handler doesn't know or care
    whether that resolves to the placeholder or a future real adapter;
    see the module docstring's own v0.96.0 section. Always creates a
    brand-new draft, unpublished `ArtworkTake` -- no Canon write beyond
    that, no approval, no publish; those remain separate, human-reviewed
    steps exactly as they already are for every CLI-triggered
    generation."""

    from numeria_forge.artwork import pipeline as artwork_pipeline
    from numeria_forge.generation.config import load_generation_config
    from numeria_forge.generation.defaults import default_registry
    from numeria_forge.generation.provider import DOMAIN_ARTWORK

    if context.knowledge_root is None:
        raise ProductionActionHandlerError(
            "artwork.generate requires a knowledge_root -- none was provided "
            "to this worker run (see 'forge production worker run --knowledge-root')."
        )

    generation_context = _artwork_generation_context(job)

    generation_config = load_generation_config(context.knowledge_root.parent)
    artwork_provider = default_registry().get_default(
        DOMAIN_ARTWORK, config=generation_config
    )

    try:
        result = artwork_pipeline.generate_take(
            knowledge_root=context.knowledge_root,
            artwork_id=generation_context.artwork_id,
            provider=artwork_provider.legacy_artwork_provider,
        )
    except artwork_pipeline.ArtworkPipelineError as error:
        raise ProductionActionHandlerError(str(error)) from error

    message = (
        f"Generated take '{result.take_id}' for Artwork "
        f"'{generation_context.artwork_id}' -- {result.width}x{result.height}px, "
        f"validation {'passed' if result.validation.passed else 'failed'}."
    )

    recorded = _record_asset_or_raise(
        context=context,
        job=job,
        asset_kind="artwork-take-output",
        name=f"{result.take_id} -- Artwork Take Output",
        media_type="image/png",
        absolute_path=result.image_path,
        source_action="artwork.generate",
        derived_from_id=result.take_id,
        derived_from_type="ArtworkTake",
    )

    return HandlerResult(
        outcome="succeeded",
        message=message,
        created_entity_ids=(result.take_id, recorded.asset_id),
        artifact_paths=(str(result.image_path),),
    )


def _voice_generate_handler(job: ProductionJob, context: HandlerContext) -> HandlerResult:
    """Real handler for `voice.generate` (v0.92.0; provider selection
    routed through the Generation Provider Registry as of v0.96.0).
    Mirrors `_artwork_generate_handler()` exactly, one media type over:
    calls `voice.pipeline.generate_take()` against the one `VoiceLine`
    id already confirmed eligible, using
    `default_registry().get_default("voice", config=...)`'s own
    `legacy_voice_provider` in place of a hardcoded
    `LocalToneSynthesizerProvider()`. Always creates a brand-new draft,
    unpublished `VoiceTake`."""

    from numeria_forge.generation.config import load_generation_config
    from numeria_forge.generation.defaults import default_registry
    from numeria_forge.generation.provider import DOMAIN_VOICE
    from numeria_forge.voice import pipeline as voice_pipeline

    if context.knowledge_root is None:
        raise ProductionActionHandlerError(
            "voice.generate requires a knowledge_root -- none was provided "
            "to this worker run (see 'forge production worker run --knowledge-root')."
        )

    generation_context = _voice_generation_context(job)

    generation_config = load_generation_config(context.knowledge_root.parent)
    voice_provider = default_registry().get_default(
        DOMAIN_VOICE, config=generation_config
    )

    try:
        result = voice_pipeline.generate_take(
            knowledge_root=context.knowledge_root,
            voice_line_id=generation_context.voice_line_id,
            provider=voice_provider.legacy_voice_provider,
        )
    except voice_pipeline.VoicePipelineError as error:
        raise ProductionActionHandlerError(str(error)) from error

    message = f"Generated take '{result.take_id}' for VoiceLine '{generation_context.voice_line_id}'."

    recorded = _record_asset_or_raise(
        context=context,
        job=job,
        asset_kind="voice-take-output",
        name=f"{result.take_id} -- Voice Take Output",
        media_type="audio/wav",
        absolute_path=result.audio_path,
        source_action="voice.generate",
        derived_from_id=result.take_id,
        derived_from_type="VoiceTake",
        duration_seconds=result.duration_seconds,
    )

    return HandlerResult(
        outcome="succeeded",
        message=message,
        created_entity_ids=(result.take_id, recorded.asset_id),
        artifact_paths=(str(result.audio_path),),
    )


register_handler("artwork.generate", _artwork_generate_handler)
register_handler("voice.generate", _voice_generate_handler)
