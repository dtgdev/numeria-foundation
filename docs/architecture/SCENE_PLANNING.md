# Scene Planning Foundation (v1.6.0)

Every release from v1.1.0 through v1.5.0 taught Numeria how to
generate one governed asset well -- Style, Character Appearance,
Composition, a Quality gate, reference-guided provider input. This
release is a pivot, not another Bible: it moves the platform from
*asset production* to *story production*. A `ScenePlan` orchestrates
an already-authored Book's Scenes into an ordered, governed Story
Timeline, giving production a plannable sequence -- "here is scene 1,
here is what it needs, here is what comes next" -- above the
individually-generated Artwork/Voice/Reel/Animation assets every prior
release already knows how to produce.

```
A Book already has richly-authored Scenes (summary, participants, location, ...).
A ScenePlan optionally points at one Scene, reusing its narrative content.
A ScenePlan adds production-orchestration fields a Scene has no equivalent for:
  sequence, purpose, required_outputs, transition, estimated_duration_seconds.
resolve_story_timeline() orders every CANON ScenePlan for a Book by sequence.
generate_take() (artwork and voice) accepts an explicit scene_plan_id and
  records it as provenance -- never auto-discovered.
```

## What "governed" means here

`ScenePlan` is a new Canon entity type (`NUM-SCPLAN-######`,
`packages/numeria-forge/src/numeria_forge/domain/canon/prefixes.py`).
Its one required pointer is `book` (see "Deviation from spec: `book`,
not `story`" below); `sequence` (a plain int, not a pointer) and
`purpose` are the only other required fields. Everything else --
`scene`, `summary`, `characters`, `location`,
`educational_objectives`, `concepts`, `required_outputs`,
`transition`, `estimated_duration_seconds`, `notes` -- is optional,
because a ScenePlan may optionally link one already-existing `Scene`
(`scene: {id: ...}`) and fall back to that Scene's own equivalent
field wherever its own is absent (see "Resolver" below). This is the
same "governed in exactly one place, never duplicated" rule
`BookPage`'s own Scene/Narration/PageLayout pointers already
established -- a ScenePlan never re-authors narrative content a Scene
already carries; it only adds the production-orchestration layer on
top.

### Deviation from spec: `book`, not `story`

The original spec for this release described a `ScenePlan` pointing
at a `story`. There is no `Story` Canon entity type registered
anywhere in this Foundation -- `StoryService.ts`'s own v0.63.0 code
comment is explicit that real book-length adventures live entirely
under the pre-existing `Book` type, and "Story" in this codebase has
always meant a *view* over a Book's Scenes (the Story Studio, Story
Visualization), never a distinct governed entity with its own id
space. `ScenePlan.book` is the required pointer instead. This is a
deliberate, documented deviation from the spec's own illustrative
`NUM-STORY-...` id, not an oversight -- introducing a parallel `Story`
type solely to satisfy a field name would have duplicated `Book`'s own
identity for no governance benefit.

### The Scene-fallback resolution rule

Rather than duplicating a linked Scene's own already-authored
narrative content, `resolve_scene_plan()` treats a ScenePlan's own
`summary`/`characters`/`location`/`educational_objectives`/`concepts`/
`narrative_beat` fields as optional: whenever the ScenePlan's own
field is absent *and* a `scene:` link is present, the resolver folds
in the linked Scene's own equivalent field (`Scene.participants` for
`characters`, `Scene.learning_objectives` for
`educational_objectives`, and so on). A ScenePlan's own field, when
present, always wins over the Scene's -- the fallback only fires on
absence, never as a merge. `purpose` is the one field with no
Scene-side fallback (Scene has no equivalent concept) and is exactly
why it, alone among ScenePlan's narrative fields, is required at the
schema level rather than resolver-optional.

## Resolver

`numeria_forge.scene_plan.resolve_scene_plan(scene_plan_id, *, canon)`
and `numeria_forge.scene_plan.resolve_story_timeline(book_id, *,
canon)` (`packages/numeria-forge/src/numeria_forge/scene_plan/
resolver.py`) follow the same "resolver enforces the structural floor,
validator warns about quality" split as every prior Bible/reference
resolver in this codebase. `resolve_scene_plan()` raises
`ScenePlanResolutionError` only for structural problems: the entity
doesn't exist or isn't a `ScenePlan`; its `status` isn't `CANON`;
`book.id` is missing or doesn't resolve to a real `Book`; `sequence`
isn't an integer (a bare `bool` is explicitly rejected too, since
`bool` is an `int` subclass in Python); `purpose` is empty; or any
directly-given `scene`/`characters`/`location`/
`educational_objectives`/`concepts` pointer doesn't resolve to a real
entity of the expected type. It never enforces vocabulary or semantic
rules -- an unrecognized `transition`, an unrecognized
`required_outputs` entry, or zero `characters` even after the Scene
fallback are all `ScenePlanValidator`'s job, opt-in and
WARNING-severity, not the resolver's.

`resolve_story_timeline(book_id, ...)` resolves every CANON ScenePlan
whose `book.id` matches, in `sequence` ascending order -- a Book's
Story Timeline. It additionally raises `ScenePlanResolutionError` if
two ScenePlans for the same Book share one `sequence` value, an
ambiguous ordering the Timeline view can't render.
`REQUIRED_OUTPUT_KINDS = ("artwork", "voice", "reel", "animation")`
and `TRANSITION_KINDS = ("cut", "fade", "match_cut", "dissolve",
"hold")` are this module's two closed vocabularies, shared with
`ScenePlanValidator` and hardcoded client-side in the Scene Planning
Studio (there is no dedicated vocabulary endpoint for ScenePlan, since
unlike Composition Bible's larger vocabulary these two lists are small
and stable).

## Pipeline integration

`artwork.pipeline.generate_take()` and `voice.pipeline.generate_take()`
both gained an optional `scene_plan_id: str | None = None` keyword
argument. When supplied, the pipeline resolves it via
`resolve_scene_plan()` and records `generation.scene_plan_id` (plus
`scene_plan_version`) on the newly-created ArtworkTake/VoiceTake.
Following the same rule `CharacterReferenceSet` provenance already
established for `reference_set_id`, **`scene_plan_id` is never
auto-discovered** -- a caller (the CLI, a Studio action, or a
Production Job handler already producing an asset *for* a specific
ScenePlan) must supply it explicitly. Omitted, a take's `generation:`
block gains no `scene_plan_*` keys at all -- byte-for-byte the same
shape every take produced before this release already had. This was
verified functionally against real repo data (see "Proof of concept,"
below): a take generated with `scene_plan_id="NUM-SCPLAN-000001"`
records it; a take generated with no `scene_plan_id` argument records
nothing at all under that key.

## Validator

`ScenePlanValidator` (`packages/numeria-forge/src/numeria_forge/
domain/canon/validation/scene_plan.py`, validator name
`canon.scene-plan.governance`) is WARNING-only, opt-in
(`default_enabled=False` -- only the Detective Derivative
proof-of-concept sequence exists in the real Foundation today, and
nothing here should be build-blocking yet). Eight diagnostic codes:
missing `name` (`scene-plan.missing-name`); a present-but-blank
`purpose` (`scene-plan.missing-purpose` -- distinct from the
resolver's own empty-purpose rejection, since this one also catches
whitespace-only values on an otherwise-structurally-valid record);
two or more ScenePlans for the same Book sharing one `sequence`
(`scene-plan.duplicate-sequence`, scoped *per Book* -- ambiguity in
one Book's sequence says nothing about any other Book's, mirroring
`CharacterReferenceSetValidator`'s own per-Character scoping of
`reference-set.multiple-active`); an unrecognized `transition`
(`scene-plan.invalid-transition`); no `required_outputs` declared at
all (`scene-plan.missing-required-outputs`); a `required_outputs`
entry outside the closed vocabulary
(`scene-plan.unknown-required-output`); zero participants even after
the linked Scene's own `participants` are considered
(`scene-plan.missing-participants`); and a `scene` pointer that
doesn't resolve to a real Scene (`scene-plan.orphaned-scene-link`).
Duplicate-sequence scanning only considers CANON ScenePlans -- a
DRAFT sequence collision is expected mid-authoring and not worth
flagging.

## Studio

**Scene Planning Studio** (`apps/studio/frontend/src/studios/
ScenePlanningStudio/`) is a new top-level Studio, positioned in the
nav (`StudioRegistry.ts`) directly after Stories and ahead of Worlds
-- immediately next to the Story Forge whose output it plans, upstream
of every Bible/asset Studio that a scene's own generation later reads
from. Unlike every prior Bible Studio, its List panel isn't reused
from `BibleRail` (that component's list is Book-scoped and
sequence-ordered, not flat-alphabetical like every prior Bible); it's
a custom Book-scoped rail with a Book picker instead. The layout is
List (rail) -> Timeline (a horizontal strip of sequence-ordered
entries with transition labels, click-to-select) -> Details (a
governed-fields form: Narrative/Educational/Participants/Environment/
Production sections) -> Inspector, where the Inspector reuses three
of the four shared Bible panels as-is
(`BibleResolvedSpecificationPanel`, `BibleDiagnosticsPanel`,
`BibleUsagePanel`).

Backend: `apps/studio/backend/app/{models,services,routers}/
scene_planning.py`, following the same thin CRUD/preview-over-
resolver-and-validator shape every prior Bible Studio's backend
already follows.

**Production Workspace** gained a fifth "Scenes" section (see
"Production Foundation `STAGE_ORDER` extension," below) -- a card
showing the Book's Story Timeline readiness alongside the pre-existing
Story/Artwork/Voice/Animation cards, with an "Open Scene Planning ->"
button.

## Production Foundation `STAGE_ORDER` extension

`packages/numeria-forge/src/numeria_forge/production/models.py`'s
`STAGE_ORDER` was extended from the pre-existing 4-tuple `("story",
"artwork", "voice", "animation")` to a 5-tuple `("scenes", "story",
"artwork", "voice", "animation")`. A new `_resolve_scenes_stage()`
in `production/resolver.py` computes the "scenes" stage: `NOT_STARTED`
if the Book has zero ScenePlans at all; `IN_PROGRESS` if
`resolve_story_timeline()` itself fails to resolve (a duplicate
sequence or a broken pointer) or any ScenePlan for the Book is still
DRAFT; `READY` once every ScenePlan for the Book is CANON and the
Timeline resolves cleanly.

This deliberately does **not** soften `overall_ready`/`overall_percent`
for a pre-v1.6.0 Production with no ScenePlans at all -- a Book with
zero ScenePlans reports `scenes: NOT_STARTED`, the same as it would
report `voice: NOT_STARTED` if no VoiceLines existed. Every other
stage in this rollup is already unconditionally required; adding
"scenes" as a fifth unconditional stage matches that existing
precedent and matches this release's own "pivot to story production"
framing -- a Production isn't really ready if its story has never been
planned, even if every individual asset it happens to already have is
itself ready. This was confirmed not to introduce a *new* regression
for the one real Detective Derivative Production: `animation` was
already `IN_PROGRESS` (already blocking `overall_ready`) before this
change.

## Proof of concept

Built against the real Detective Derivative Canon. Six new `ScenePlan`
records (`NUM-SCPLAN-000001` through `NUM-SCPLAN-000006`) were
authored, one per existing Detective Derivative Scene
(`NUM-SCN-000001` through `NUM-SCN-000006` -- the Book's own real
6-page origin arc, authored in v0.70.0), each pointing `scene:` at its
corresponding Scene rather than inventing new placeholder content.
Each ScenePlan leaves `summary`/`characters`/`location`/
`educational_objectives`/`concepts`/`narrative_beat` unset, so the
Scene-fallback rule surfaces the linked Scene's own already-authored
values; each ScenePlan contributes only what a Scene doesn't already
carry -- `sequence` (1-6), a hand-written `purpose` tying the scene to
its corresponding Lesson worksheet item, `required_outputs: [artwork,
voice]`, `estimated_duration_seconds` (45-55), and a `transition`
(`hold`/`cut`/`dissolve`/`match_cut`/`hold`, with the sixth and final
scene left without one). Six `HAS_SCENE_PLAN` relationship entities
were authored alongside them. All six were written directly at
`CANON` status, matching how every other proof-of-concept Bible record
in this Foundation has been authored (e.g. `NUM-STYLE-000001`), since
a real DRAFT-then-publish HTTP round trip isn't exercisable from this
environment.

`resolve_story_timeline("NUM-BOOK-000001", ...)` was confirmed to
return all six ScenePlans in sequence order with the Scene-fallback
rule populating each one's narrative fields correctly.
`_resolve_scenes_stage()` was confirmed to move the real
`NUM-PROD-000001` Production's "scenes" stage from `NOT_STARTED`
(`overall_percent` 60%) to `READY` (`overall_percent` 80%) once this
content existed.

Pipeline provenance was verified functionally against a scratch copy
of the real `knowledge/` tree (never the real repo, to avoid polluting
Canon with throwaway takes): a fresh ArtworkTake generated with
`scene_plan_id="NUM-SCPLAN-000001"` recorded
`generation.scene_plan_id == "NUM-SCPLAN-000001"`; a fresh VoiceTake
generated the same way recorded the same; a third ArtworkTake
generated with no `scene_plan_id` argument at all recorded no
`scene_plan_id` key whatsoever, confirming the no-auto-discovery rule
holds.

## Compiler and determinism

The real Foundation was compiled twice via `FoundationCompiler().compile()`
after this release's Canon and pipeline changes; both runs reported
`0` errors and byte-identical diagnostics (77 diagnostics both runs) --
the accepted non-determinism in `reports/compile.json`'s own volatile
fields (`duration_seconds`, `compilation_id`, `compiled_at`) is the
same as every prior release's Compiler Law #1 verification already
establishes; see `governance/COMPILER_LAWS.md`. `tsc -b --noEmit` was
re-confirmed clean (exit code 0) against the finished frontend.

## Tests

- `packages/numeria-forge/tests/scene_plan/test_resolver.py` -- 18
  tests covering `resolve_scene_plan()` (own-fields-used-directly,
  falls-back-to-linked-scene, own-fields-override-scene-fallback,
  every structural rejection case including the explicit
  boolean-sequence rejection) and `resolve_story_timeline()`
  (orders-by-sequence, ignores-draft-scene-plans, ignores-other-books,
  duplicate-sequence-raises, empty-when-no-scene-plans).
- `packages/numeria-forge/tests/domain/canon/validation/
  test_scene_plan.py` -- 15 tests covering all eight
  `ScenePlanValidator` diagnostic codes, including the per-Book (not
  Foundation-wide) `duplicate-sequence` scoping and DRAFT-status
  exclusion from duplicate-sequence scanning.

Both suites were run functionally against the real implementation with
a minimal in-process harness (this sandbox has no PyPI network access,
so `pytest` itself isn't installed) -- all 33 tests passed. Pipeline
provenance passthrough was additionally verified with a standalone
functional script (not a permanent test file, matching this
codebase's own established precedent for this kind of pipeline-level
check -- see v1.1.0 through v1.5.0's own equivalent verification
scripts) against real Detective Derivative data.
