# Visual Build Explorer (v0.32.0, Phase 4: Visual Build Explorer)

## What this is

The last of the user's four-phase Studio Integration roadmap (Compiler
Integration, Canon Authoring, AI-Assisted Authoring, Visual Build
Explorer), scoped to the six bullets given for this phase: inspect
generated books, preview lessons, compare build outputs across
versions, browse diagnostics, explore generated knowledge graphs, diff
Canon revisions.

Build Studio (v0.29.0) already gave Studio a real connection to the
compiler and a Diagnostics card; this version extends it with a tab
bar and five new tabs -- Books, Lessons, Knowledge Graph, History,
Canon Diff -- rather than a new top-level Studio section, since every
one of these six bullets is fundamentally about *build output*, which
is exactly what Build Studio already exists to surface. ("Overview,"
the pre-existing content, becomes the first tab.) There's a
pre-existing "Explorer" section in Studio's nav (`UniverseExplorer`,
a general Canon browser predating this whole compiler-integration
arc) -- deliberately not reused or renamed, to avoid two
differently-scoped things both being called "Explorer."

Everything in this version is read-only. Nothing here writes to
`knowledge/`, `build/`, or triggers a compile on its own -- Books,
Lessons, and Knowledge Graph read whatever the compiler already
produced (or show an honest "not generated yet" when it hasn't);
History reads Studio's own compile log; Canon Diff reads real git
history. The one piece of new state this version introduces is that
log itself (`build/studio/history.jsonl`) -- see "Compare build
outputs across versions" below for why that had to be built rather
than read.

## The six bullets

### Inspect generated books

`GenerateMissingAssetsStage` (v0.15.0) writes `readme.md` for every
Book and Scene entity to `build/stories/{book,scene}/<id>-<slug>/`
(confirmed from that stage's own source, the authoritative source for
this layout -- see `build_explorer_service.py`'s module docstring for
the exact paths). The Books tab (`BooksTab.tsx`) lists every real Book
entity with its scene count, and a detail view shows the book's own
generated readme alongside every Scene that references it (matched via
each Scene's `book` field, which v0.30.0's `SceneCreatorService`
writes as `{"id": ..., "type": "Book"}` -- but real pre-Studio Scenes
sometimes have a bare string there instead, so `_reference_id()`
accepts either shape), each with its own generated readme in a
collapsible panel.

### Preview lessons

`CompileLessonsStage` (v0.20.0) writes `lesson.md`, `teacher-guide.md`,
and `metadata.yaml` per Lesson entity to
`build/lessons/lesson/<id>-<slug>/`. As of v0.43.0 ("Lesson Content
Generation") it also writes `worksheet.md`, `practice-questions.md`,
`challenge-problems.md`, and `discussion-prompts.md` to the same
folder, and `BuildLessonDetail`/`get_lesson()` (Studio wiring round)
read those four alongside the original three. The Lessons tab lists
every real Lesson entity (grade band, linked Concept) and a seven-way
toggle in the detail view switches between all seven generated files'
raw content.

### Animation Canon

Not surfaced through Build Explorer. `GenerateMissingAssetsStage`'s
v0.44.0 Character-view enrichment (walk cycle, expressions, gestures,
voice timing, signature entrance, transformation, visual effects, plus
catchphrases) writes those fields into the rendered `CHARACTER_CARD.md`
-- but every one of those fields is also a plain, already-authored key
on the Character entity's own Canon YAML, readable straight off
`CanonEntity.data` from the existing `GET /api/graph/entities`
endpoint that Character Studio already calls. Routing Animation Canon
through a new `/api/build/characters` surface would mean it's only
viewable after a real compile has run; reading it directly off
`selectedCharacter.data` in `CharacterStudio.tsx` (a new "Animation
Canon" card grid, frontend-only change, no backend route added) means
it's viewable and immediately current the moment it's written to the
Canon -- consistent with the rest of Character Studio, which already
reads `role`/`personality`/`artwork_prompt`/etc. the same way rather
than through generated build output.

### Scene Explorer (v0.47.0)

The counterpart to Animation Canon's decision, but the opposite
answer -- and deliberately so. Where Character Studio reads Animation
Canon fields straight off live Canon YAML (no compile required, always
current), Scene Production Cards are surfaced the other way: through a
new read-only `/api/build/scenes` + `/api/build/scenes/{id}` pair,
reading whatever the last real compile produced. The distinction this
version establishes and keeps: **Story/Scene Studio is where you
author** the Scene's own fields directly into Canon YAML; **Build
Explorer's new Scenes tab is where you review the compiled result** --
the same graph resolution, hand-authored prose, and rendered Markdown
`GenerateMissingAssetsStage` already produces for
`SCENE_PRODUCTION_CARD.md` (v0.46.0), now visible without opening
`build/` on disk.

The reason this bullet doesn't follow Animation Canon's "read it
straight off Canon YAML" pattern: three of a Scene Production Card's
fields (`characters_present`, `concepts_taught`, `setting`, plus the
resolved `lesson`) aren't plain keys on the Scene's own entity data --
they're relationships (`FEATURES_CHARACTER`, `INTRODUCES_CONCEPT`,
`OCCURS_AT`, `USES_SCENE`) that only `KnowledgeQuery` can resolve.
Character Studio's own `selectedCharacter.data` already had every
Animation Canon field sitting right there; a Scene entity's raw YAML
does not have "which characters are present" sitting in it as a
plain field, so reading it live off `CanonEntity.data` the way
Character Studio does isn't actually available here without
reimplementing graph resolution in the frontend. Reusing
`BuildExplorerService`'s existing `compiler_service.get_knowledge_model()`
access (the same `KnowledgeQuery` `GenerateMissingAssetsStage` itself
uses) was the natural, non-duplicating choice.

`BuildSceneCardDetail` (`app/models/build_explorer.py`) returns:
`book`/`characters_present`/`concepts_taught`/`setting`/`lesson` as a
new lightweight `BuildEntityRef {id, name, type}` (not the full
`CanonEntity` -- the frontend already holds the complete entity graph
via `useStudio()`'s `/api/graph/entities`, so a UI only ever needs
`id`/`type` to call the existing `onOpenEntity` navigation callback);
the seven hand-authored production fields as plain strings/a string
list; `missing_fields` -- names of any of the seven still empty on the
Scene's own Canon data, a completeness indicator computed independent
of whether a compile has run; and `readme`/`scene_production_card` as
`GeneratedAsset`s (path + rendered content, `None` if no compile has
produced them yet), for the "rendered Markdown preview" and "source
artifact path" requirements.

`ScenesTab.tsx` (new, `BuildStudio/tabs/`) renders this as a
two-mode detail view -- an "Overview" mode with the resolved-entity
chips (clickable, wired to the same `onOpenEntity` prop
`UniverseExplorer` already uses, now threaded through
`StudioRouter` -> `BuildStudio` -> `ScenesTab`) and the seven
production fields laid out individually, plus "Rendered Card"/"Readme"
modes showing the raw compiled Markdown -- matching `LessonsTab.tsx`'s
existing view-toggle pattern for the latter, and adding the
structured overview because the user's spec asked for both a
structured view and a raw preview, not one or the other.

### Compare build outputs across versions

`numeria_forge` itself has no notion of compile history --
`PublishGeneratedAssetsStage`'s own docstring is explicit that every
`build/` write is unconditionally overwritten, and `build/reports/`
gets the same treatment. There was nothing to read here; this bullet
required new state. `CompilerService._record_history()` appends one
line to `build/studio/history.jsonl` after every real compile
(success or failure -- a failed compile is meaningful history too,
the same reasoning `write_build_reports` already applies to
`diagnostics.md`), built from a trimmed slice of the same
`CompilationReport.to_dict()` every other report view already uses,
plus a git commit hash (`git rev-parse --short HEAD`, best-effort --
`None` rather than a crash if it fails, matching every other
optional-input path already in this pipeline, e.g. `_plan_incremental`).
`GET /api/build/history` reads it back newest-first; `GET
/api/build/history/compare?from_id=...&to_id=...` diffs two entries
field by field (success, timing, error/warning counts, per-type entity
counts, ...), returning only the fields that actually changed.

**Deliberately scoped to report-level comparison, not byte-level
`build/` diffing.** Diffing every generated file between two compiles
is a real possible future feature, but it's a different, heavier
mechanism (snapshotting whole `build/` trees) than "what changed about
the build's *outcome`" -- this version answers the second question,
which is also the one directly answerable from data the compiler
already produces.

### Browse diagnostics

No new backend surface -- `GET /api/compiler/diagnostics` (v0.29.0)
already returns every diagnostic from the last compile, and Build
Studio's existing Overview tab already renders them. "Browse" was
satisfied by v0.29.0 already having exactly the data this needs; this
version didn't duplicate it into a second endpoint. (A richer
client-side filter/search UI over that same data remains a natural,
still-available follow-on -- see "What's deferred.")

### Explore generated knowledge graphs

v0.17.0 already exports the graph to `build/graph/knowledge.{json,
yaml,graphml}` on every compile, and v0.30.0 built a per-entity
dependency-graph endpoint + visualization. Neither is "explore the
whole graph." `CompilerService.get_full_graph()` (new) returns every
non-relationship Canon entity and every edge between them, straight
from the same cached `CanonicalKnowledgeModel` every other Build
Studio tab already uses (not a re-read of the exported files, which
would just be a second, potentially-stale copy of data already in
memory). `FullGraphExplorer.tsx` (new, distinct from v0.30.0's
`DependencyGraph.tsx`) lays out one column per entity type with a
type-filter toggle bar, using `@xyflow/react` the same way
`DependencyGraph`/`RelationshipGraph` already do -- no new graph
library, no force-directed layout dependency.

### Diff Canon revisions

`knowledge/` is a real, git-tracked directory in every Foundation this
app has ever run against, so this is answered by asking git directly
(`canon_history_service.py`) rather than by `numeria_forge` or any
Studio-side bookkeeping -- the one bullet of the six that needed no
compiler involvement at all. `GET /api/build/canon-revisions` runs
`git log --pretty=... -- knowledge` for a revision picker; `GET
/api/build/canon-diff?from_ref=...&to_ref=...` runs `git diff
--name-status` plus a per-file `git diff` for the unified diff body.
Every git call uses `subprocess.run` with an argument list (never
`shell=True`); `_validate_ref()` additionally rejects anything that
isn't plausible ref syntax or that starts with `-` (which git would
otherwise interpret as an option) before any ref reaches a subprocess
call at all.

## What's deferred

- **Byte-level `build/` diffing across compiles** -- see "Compare
  build outputs across versions" above; report-level comparison is
  this version's scoped core.
- **A dedicated diagnostics filter/search UI.** "Browse diagnostics"
  is satisfied by existing data; a richer client-side filter (by
  severity, code, or entity) over that same `/api/compiler/diagnostics`
  response is a natural small follow-on, not attempted here to keep
  this version's surface to what the six bullets literally required.
- **Force-directed or otherwise "smart" graph layout.** The full-graph
  explorer uses the same simple, deterministic column layout
  `DependencyGraph.tsx` established in v0.30.0 -- fine for the tens to
  low hundreds of entities a real Canon has today; a large Canon might
  eventually want an actual layout algorithm, which is a `@xyflow/react`
  or dedicated-library concern, not attempted here.
- **Semantic (not just line-based) Canon diffs.** `canon-diff` returns
  git's own unified text diff per changed `entity.yaml`, not a
  "field X changed from A to B" structured diff aware of YAML
  structure. Real, useful future work; git's own diff is what every
  other tool in this ecosystem (`git log`, GitHub/GitLab PR views)
  already shows for the same files, so it's not a confusing baseline
  to start from.
- **No compile-history retention limit or pruning.**
  `build/studio/history.jsonl` grows by one line per compile
  indefinitely; `GET /api/build/history` caps what it *returns*
  (`limit`, default 50) but nothing prunes the file itself. Fine for a
  single local author's session; a shared/long-lived deployment would
  want rotation.
- **Shot and page planning.** A Scene Production Card is still one
  document per Scene. The natural next creative layer -- compiling a
  card into an illustrated-page plan, an animation shot list, a
  YouTube Short storyboard, a voice-performance sheet, and a lesson
  transition card -- is real future work, not attempted in v0.47.0,
  which only wired up review of the card that already exists. **Update
  (v0.48.0/v0.49.0):** the Canon side of this now exists -- Shot/Page/
  Sequence/Asset are real, registered entity types with content across
  all 18 real scenes (see `docs/architecture/PRODUCTION_PLANNING_CANON.md`
  and `PRODUCTION_PLANNING_EXPANSION.md`, the latter recommending a
  Scene table + per-scene Shot timeline + Page spread reader + Asset
  table as Build Explorer's UI shape for it) -- but no Build Explorer
  surface for any of it has been built yet. That Studio-wiring round is
  still the natural next step, now with a concrete UI recommendation
  behind it instead of an open question.

## Tests and verification

Same sandbox limitation as every version since v0.29.0: this session
has no network access and cannot install `fastapi`/`pydantic`, and
`packages/numeria-forge`'s own `.venv` here is a macOS-compiled
checkout unusable in this Linux sandbox -- so neither the FastAPI layer
nor a real `forge compile` could be executed in-session. What *was*
verified directly:

- **`canon_history_service.py` against this repository's own real git
  history** -- no `numeria_forge`/`pydantic` dependency of its own, so
  this ran genuinely end to end, not just against stubs:
  `list_revisions()` found 10 real commits that touched `knowledge/`;
  `diff()` between the oldest of those and `HEAD` returned 50 real
  changed files, each with a non-empty real unified diff body;
  `_validate_ref()` confirmed to reject both a leading-dash ref and a
  ref containing shell metacharacters, and to accept real ref strings
  including an actual commit SHA from the list above.
- **`build_explorer_service.py`** -- loaded as the real shipped file
  (bypassed around the `pydantic` import chain the same way
  `canon_validation.py`'s tests did in v0.30.0) and exercised against
  the real `numeria_forge.domain.canon.entity.CanonEntity` dataclass
  (genuinely importable standalone in this sandbox -- confirmed to
  have no `pydantic` dependency of its own, unlike the rest of
  `numeria_forge`) plus a fabricated `build/` tree matching the
  documented real layout exactly: `_folder_name()` confirmed to match
  `GenerateMissingAssetsStage`'s own id[-slug] convention;
  `list_books()` confirmed to count only Scenes that actually
  reference a given Book; `get_book()`/`get_lesson()` confirmed to
  return real generated content where a file exists and `None` where
  it doesn't -- including the "no compile has ever run" case (an
  entirely missing `build/` directory), proven to return `None`
  content rather than raise.
- **`compiler_service.py`'s new history methods** -- `_history_path`,
  `_record_history`, `list_history`, `compare_history`,
  `_current_git_commit` -- loaded the same way, against a temporary
  directory: two fabricated compiles recorded and read back
  newest-first with correct fields; `compare_history` confirmed to
  compute the correct before/after delta for every field that changed
  and to omit fields that didn't (per-entity-type counts included);
  a deliberately corrupted history line confirmed not to break the
  rest of the listing; `_current_git_commit` confirmed to return a
  real short hash against this actual repository and `None` against a
  freshly created non-git directory.
- `apps/studio/backend/tests/test_build_explorer_router.py` -- a real
  `fastapi.testclient.TestClient` suite (not executable in-session,
  same as every prior version's FastAPI-dependent tests) covering all
  seven endpoints against this monorepo's real Foundation: the real
  Book and its Scenes; the real Lesson (`NUM-LESSON-000001`, "Noticing
  Change"); 404s for unknown books/lessons/history-comparison ids; the
  full graph's node count matching `/api/compiler/canon-tree`'s
  entity count; history starting empty, recording after a real
  compile, and a real two-compile comparison (one plain, one
  `incremental=true`) asserting the `incremental` delta is present;
  real Canon revisions and a real (empty) `HEAD`-vs-`HEAD` diff; and a
  malicious-looking ref rejected with 400 before reaching git. Run
  `cd apps/studio/backend && .venv/bin/pip install -r requirements.txt
  && .venv/bin/pytest tests/` locally to execute it.
- `get_knowledge_model()`/`get_full_graph()` on `CompilerService`
  could not be executed even via bypass, since they require a real
  `CanonicalKnowledgeModel` built by `numeria_forge`, which needs
  `pydantic` -- confirmed to exist and be correctly defined (read,
  reasoned about, matches `get_dependency_graph()`'s already-verified
  pattern almost exactly) but not run in-session. The router test
  above exercises them for real once `pytest` actually runs.
- `packages/numeria-forge` is completely untouched by this version
  (confirmed via `git status`) -- no regression risk there.
- Frontend: `tsc -b --force` (a full, non-incremental rebuild) passed
  with zero errors across every changed and new file, including the
  five new tab components and `FullGraphExplorer.tsx`. `vite build`/
  `oxlint` remain unrunnable in this sandbox for the same
  `darwin-x64`-native-binary reason documented since v0.29.0.
