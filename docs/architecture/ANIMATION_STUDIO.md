# Animation Studio Foundation (v0.84.0)

## What this is

A new Canon entity, `AnimationDirection`, and a new top-level Studio
built on top of the Reel Composition Pipeline (v0.75.0) and Reel
Export Pipeline (v0.76.0/v0.77.0 "Reel Polish"). Where a Reel is the
canonical, deterministic *timeline* of a Book (which frames, which
voice takes, which durations, in what order), an `AnimationDirection`
is a *director's take* on how to shoot that timeline: which camera
move plays over which frame, which transition plays between which two
frames, where captions sit and how they behave, what music plays under
it, and what title/credits cards open and close it. One Reel may carry
several `AnimationDirection`s -- a quiet "book trailer" cut and a
louder "social short" cut of the exact same underlying timeline are
both legitimate, simultaneous directions over the same Reel.

The spec this release was built from put it precisely: "Animation
Studio never edits the Canon directly... think of it like a film
director." No story text. No narration. No artwork. No duplication.
Everything an `AnimationDirection` does is *reference* Canon that
already exists (a Reel, and through it a Book's Scenes, VoiceTakes,
and ArtworkTakes) and layer presentation instructions on top of it.
Deleting every `AnimationDirection` in the Canon would not lose a
single fact about the story -- only a way of filming it.

## Is / isn't

**Is:** a governed, resolvable, versioned set of camera/transition/
caption/music/title-card instructions over an existing Reel timeline,
authored through a CLI (`forge animation ...`) or a Studio UI, with a
readiness-diagnostics gate before export and a real MP4 produced by
the exact same `numeria_forge.reel.export.export_reel_mp4()` v0.76.0/
v0.77.0 already ships.

**Isn't**, per the spec's own explicit out-of-scope list, carried
through unchanged into this implementation: skeletal animation, 3D
rigs, AI-generated character movement, automatic lip synchronization,
physics simulation, scene editing, story editing, voice generation,
artwork generation. An `AnimationDirection` cannot create or alter a
Scene, VoiceTake, or ArtworkTake -- only choose how the ones that
already exist get filmed.

## The resolution boundary: Direction + Reel manifest -> ExportConfig, nothing else

```
Canon (AnimationDirection + Reel)
      |
      v
resolve_animation()  -- numeria_forge.animation.resolver
      |
      v
ResolvedAnimationManifest
  (reel manifest dict, assets_root, ExportConfig, readiness diagnostics)
      |
      v
export_reel_mp4()  -- numeria_forge.reel.export (v0.76.0/v0.77.0, unchanged)
      |
      v
MP4
```

`resolve_animation()` is the only place that ever reads an
`AnimationDirection` entity or walks the `HAS_ANIMATION_DIRECTION`
relationship. Everything downstream of it -- `export_reel_mp4()`
itself, and any future live-preview renderer -- takes only a
`ResolvedAnimationManifest`, never a Canon id and never a
`KnowledgeQuery`. This mirrors the exact rule `REEL_EXPORT_PIPELINE.md`
already established for the Reel exporter one layer down ("the
exporter never re-resolves the Book graph"): here, the *animation*
exporter never re-resolves the Reel graph either. `forge animation
export` and `POST /api/animation-studio/directions/{id}/export` both
call `resolve_animation()` then hand its `export_config` straight to
`export_reel_mp4()` -- neither ever builds an ffmpeg command itself.

`resolve_animation(direction_id, *, query, compiled_root, music_root=None)`
(`numeria_forge/animation/resolver.py`):

1. Resolves the `AnimationDirection` entity and validates its `reel`
   pointer resolves to a real `Reel`.
2. Confirms the formal `HAS_ANIMATION_DIRECTION` edge exists (not just
   the embedded `reel` pointer) -- an ERROR-severity
   `animation.reel-direction-mismatch` diagnostic if the graph and the
   pointer disagree.
3. Loads `<compiled_root>/<reel_id>/manifest.json` -- raises
   `AnimationResolutionError` if the Reel has never been compiled
   (`forge reel compile <reel_id>` must run first; this release never
   compiles a Reel on a caller's behalf).
4. Builds the readiness diagnostics (below).
5. Translates the direction's `camera_plan`, `transition_plan`,
   `caption`, `music`, `title_cards`, and `export_defaults` blocks into
   one `ExportConfig` -- the v0.84.0 additions to that dataclass are
   `frame_camera`, `frame_camera_zoom`, `transition_overrides`, and
   `caption_position` (see below).

## Readiness diagnostics: "exactly like compile diagnostics"

Every resolution produces a `tuple[Diagnostic, ...]` on
`ResolvedAnimationManifest.readiness`, matching the spec's own worked
example ("Story, Artwork, Voice ready; missing Music; missing
Credits"):

| Code | Severity | Meaning |
|---|---|---|
| `animation.no-frames` | ERROR | The Reel's manifest has zero frames. |
| `animation.reel-direction-mismatch` | ERROR | `HAS_ANIMATION_DIRECTION` edge missing even though the `reel` pointer resolves. |
| `animation.missing-artwork` | ERROR | A referenced artwork asset file is missing on disk. |
| `animation.missing-voice-asset` | ERROR | A referenced voice asset file is missing on disk. |
| `animation.story-ready` / `animation.artwork-ready` / `animation.voice-ready` | INFO | The corresponding check passed. |
| `animation.missing-voice` | WARNING | No frames are voiced at all (a Reel may legitimately have fallback-timed silent frames by design -- not an error). |
| `animation.missing-music` | WARNING | No music configured, or the configured path didn't resolve to a real file. |
| `animation.missing-credits` | WARNING | No credits lines configured. |
| `animation.music-ready` / `animation.credits-ready` | INFO | The corresponding block is configured and resolves. |

`ResolvedAnimationManifest.ready` is `True` iff nothing in `readiness`
is ERROR-severity -- WARNING entries (missing music, missing credits)
never block export, matching the spec's own example where those two
warnings are shown alongside three ready checkmarks and export is
still implied to proceed. `forge animation export` and the export
endpoint both refuse to render (raising, respectively, a CLI error and
a 422 with the diagnostics attached) only when `ready` is `False`.

## Per-scene camera and per-join transitions, without touching `reel/export.py`'s existing contract

`reel/effects.py` and `reel/export.py` (v0.76.0/v0.77.0) were extended
additively, not replaced:

- `effects.build_ken_burns_filter()` gained a `camera_mode` parameter
  (`zoom_in` [default, byte-identical to the pre-v0.84.0 formula],
  `zoom_out`, `pan_left`, `pan_right`, `pan_up`, `pan_down`). `Custom`
  camera from the spec is deferred -- not implemented this release.
- `effects.build_caption_filter()` gained a `position` parameter
  (`bottom` [default, unchanged], `top`, `middle`). `hidden` is
  handled one layer up, by simply never calling the caption filter for
  that frame -- not as a branch inside `effects.py`. `Typewriter`
  caption animation from the spec is deferred -- not implemented this
  release.
- `export.ExportConfig` gained `frame_camera: dict[int, str]`
  (frame_number -> camera mode), `frame_camera_zoom: dict[int, float]`,
  and `transition_overrides: dict[int, tuple[str, float]]` (keyed by
  the same 1-based join index `_stitch_clips()`'s own loop already
  iterates over). All three default to an empty dict, which falls back
  exactly to the pre-existing global `ken_burns`/`transition_type`
  behavior -- confirmed by a 36-scenario regression comparing the new
  code path against a reconstruction of the old formula (0 failures)
  before this release shipped.

Caption position, music, and title cards remain **global per
Direction** in this release -- only camera and transitions go
per-scene/per-join. Narrowed deliberately to keep the v1 surface
small; a per-scene caption position or a per-scene music cue is future
work, not something this release's schema forecloses.

## Canon registration

- `AnimationDirection` -- prefix `NUM-ANIMDIR`, required fields `id,
  name, type, status, version, slug, reel` (`domain/canon/prefixes.py`).
- `HAS_ANIMATION_DIRECTION` -- `Reel -> AnimationDirection`, category
  `publishing` (`knowledge/ontology/relationship-types.yaml`).
  Deliberately does **not** enforce "at most one direction per reel"
  the way `HAS_REEL`'s convention (documented, unenforced) does for
  Books -- multiple directions per Reel is an intended v1 use case,
  not an accident to guard against.

## CLI

`forge animation create|edit|preview|export`
(`numeria_forge/commands/animation.py`):

- `create` -- authors a new `AnimationDirection` entity plus its
  `HAS_ANIMATION_DIRECTION` edge, reusing the exact same
  `numeria_forge.commands._workspace_shared` helpers (`next_entity_id`,
  `next_relationship_id`, `slugify`, `write_entity`) every other
  `forge <domain> create` command already calls.
- `edit` -- per-flag upsert: repeatable `--camera FRAME:MODE[:ZOOM]`
  and `--transition-after FRAME:TYPE[:DURATION]`, plus
  `--caption-position`, `--caption-fade`, `--intro-title`,
  `--outro-title`, repeatable `--credits`, `--music`,
  `--music-volume`, and global `--transition-type`/`--transition`
  defaults.
- `preview` -- calls `resolve_animation()` and prints readiness plus
  the per-frame camera plan. No render. "No export required," per the
  spec.
- `export` -- Export -> Resolve Reel -> Resolve Direction -> Render
  MP4, as described above.

## Backend and frontend

`apps/studio/backend/app/{models,services,routers}/animation_studio.py`
expose: create a direction, PATCH-update it (each block --
`camera_plan`, `transition_plan`, `caption`, `music`, `title_cards`,
`export_defaults` -- replaces wholesale if provided, is left untouched
if omitted), compile the owning Reel, preview (resolve without
rendering), export (resolve + render, 422 with structured diagnostics
if not ready), and serve rendered artifacts
(`GET /reels/{reel_id}/artifacts/{artifact_path}`, path-traversal
guarded the same way `book_studio_service.resolve_artifact` already
is). No GET endpoint for a direction's own authored fields: every
field is already visible client-side through the same Canon entity
graph `useStudio()` loads once for the whole app -- the same "no new
read endpoint, the graph already has it" convention `BookStudio`/
`ArtworkStudio` established in prior releases.

`apps/studio/frontend/src/studios/AnimationStudio/` adds Animation as
a new top-level nav section (ordered "author -> visualize -> direct ->
compile," right before Build): a Reel selector, a Directions list with
create/compile actions, and -- once a direction is selected -- an
Inspector with a per-frame camera table, a per-join transitions table,
caption/music form fields, title-card form fields, and an Actions card
(Save / Preview / Export, a readiness-diagnostics list, and on
successful export a `<video controls>` player pointed at the rendered
artifact).

## Verification

- **Canon load + cross-reference**: `CanonLoader().load()` loads the
  real `NUM-ANIMDIR-000001` entity without error; its id prefix and
  required fields match the registration above; `CanonicalKnowledgeModel
  .build_from_root(...).query.related("NUM-ANIMDIR-000001",
  "HAS_ANIMATION_DIRECTION", direction="incoming")` correctly resolves
  back to `["NUM-REEL-000001"]` -- the graph-query layer, not just raw
  YAML loading, recognizes the new relationship type end-to-end.
- **Full validator sweep**: the real `create_default_canon_validators()`
  pipeline (all 22 default-enabled Canon validators, run via
  `ValidationContext`) against the whole Canon including the new
  entity and relationship: **0 errors**, 65 warnings, none referencing
  the new entity or relationship (all pre-existing).
- **Ken Burns / caption regression**: 36-scenario direct comparison
  (`frame_number` 0-8 x four durations) proving `camera_mode="zoom_in"`
  (the new default) produces byte-identical filter strings to a
  hand-reconstructed pre-v0.84.0 formula -- 0 differences.
- **Real pipeline, twice**: `resolve_animation()` +
  `export_reel_mp4()` run end-to-end against the real
  `NUM-REEL-000001` manifest and a real `NUM-ANIMDIR-000001` direction
  exercising every new code path (zoom_in/zoom_out/pan_left/pan_right/
  static camera modes across different frames, dissolve/circleopen
  transition overrides, top-position fading captions, intro/outro/
  credits title cards, missing-music warning) -- both runs produced a
  6-frame, 104.5-second MP4, and the two output files are **byte-for-
  byte identical** (matching SHA-256).
- **`ast.parse`**: every new/edited Python file (12 files across
  `numeria_forge.animation`, `commands/animation.py`, and the backend
  `animation_studio` module) parses cleanly. `typer`/`fastapi`/
  `pydantic` remain uninstallable in this sandbox (no network access),
  so this is the established verification ceiling for CLI/backend
  files in this codebase, same as every prior release.
- **`npx tsc -b`**: zero errors across the full `apps/studio/frontend`
  project, confirmed twice.

## What's deliberately deferred, not missing

Custom camera moves, typewriter captions, per-scene caption position/
music, and skeletal/AI-generated motion are all named in the spec and
all deliberately out of this release's scope -- either explicitly
out-of-scope per the spec, or a v1 narrowing documented above. Nothing
in the schema or resolver forecloses adding them later; `camera_mode`
and `transition_type` are both plain strings, not closed enums, at the
Canon layer.
