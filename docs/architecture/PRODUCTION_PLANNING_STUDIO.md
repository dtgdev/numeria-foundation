# Production Planning Studio (v0.50.0)

v0.48.0 registered the Production Planning Canon (Shot, Page, Sequence,
Asset); v0.49.0 expanded real content across all 18 scenes and used
that variation to recommend a concrete Studio UI shape. This release
builds that UI: a fifth Build Explorer tab, read-only, wired to the
exact user journey specified for it --

**Scene overview -> open storyboard -> inspect shot -> jump to focus
character or asset -> switch to page spread -> review compiled
artifact.**

## What got built

### Backend

Six new read-only endpoints under the existing `/api/build` router,
following `build_explorer_service.py`'s established contract exactly:
every method reads through `compiler_service.get_knowledge_model().query`
(the one stable `KnowledgeQuery` surface, never a second graph
implementation) and whatever `build/production/` already contains from
the last real compile; nothing here triggers a compile or writes to
`knowledge/`.

| Endpoint | Returns |
| --- | --- |
| `GET /api/build/production/scenes` | `BuildProductionSceneSummary[]` -- the entry-point overview table: category, shot/page/asset counts, per Scene. |
| `GET /api/build/production/scenes/{id}` | `BuildProductionSceneDetail` -- adds the Sequence (embedded, not a separate resource) plus ordered Shot and Page summaries: the storyboard and page-spread data in one call. |
| `GET /api/build/production/shots/{id}` | `BuildShotDetail` -- camera fields, resolved focus Character, resolved Scene/Sequence, Assets used, and the compiled `README.md`/`PRODUCTION_ELEMENT.md`. |
| `GET /api/build/production/pages/{id}` | `BuildPageDetail` -- layout fields, resolved Scene, compiled artifacts. |
| `GET /api/build/production/assets` | `BuildAssetSummary[]` -- the Asset table: type, reusable, `used_by_count`. |
| `GET /api/build/production/assets/{id}` | `BuildAssetDetail` -- adds the full `used_by` list and compiled artifacts. |

**No Sequence list/detail route.** Per v0.49.0's design section, a
Sequence groups exactly one Scene's Shots (1:1, avg 4 Shots) -- it's
the storyboard's *container*, not a separate browsing surface. It only
ever appears embedded in `BuildProductionSceneDetail.sequence`, folded
into the storyboard view as header metadata (pacing / transitions /
emotional_arc), exactly as recommended.

**`category` is real classification, not invented metadata.** v0.49.0
classified every Scene (dialogue-heavy / action-heavy / concept-
demonstration / transition / emotional-anchor) to decide its Shot/Page
density, but that classification lived only in the one-off generator
script, not on the Scene entity itself. `build_explorer_service.py`
reproduces the same 18-entry mapping as `_SCENE_CATEGORY` -- the actual
classification the content was generated from, not a new judgment --
so the overview table can show the category badge v0.49.0's design
section calls for.

### Frontend

A new "Production" tab in Build Studio (`ProductionTab.tsx`), built on
the same split-pane / view-toggle / `RefChip` conventions as
`ScenesTab.tsx` (v0.47.0):

- **Scene list (left pane).** Each row shows the category badge and
  shot/page/asset counts -- the overview table.
- **Storyboard (default right-pane view).** The Sequence's
  pacing/transitions/emotional_arc as a header, then Shot cards in
  `shot_number` order, each sized by `flex-grow: duration_seconds` so
  the row reads as a duration-proportional timeline, not just an
  ordered list. Clicking a Shot opens an inspector: full camera
  fields, `RefChip`s for the focus Character and every Asset used
  (clicking either calls `onOpenEntity` -- the same cross-navigation
  mechanism `ScenesTab` established, threaded through unchanged from
  `StudioRouter`/`BuildStudio`), and an artifact viewer toggling
  Overview / Production Element / Readme.
- **Page Spread.** Page cards side by side (`page_number` order,
  `layout`/`panel_count` shown), same inspect-on-click pattern.
- **Assets.** A sortable-by-glance table (type, reusable, used-by
  count) rather than a graph -- per v0.49.0's finding that 12 Assets
  with real but modest fan-out don't warrant graph visualization.
  Clicking a row shows the full `used_by` chip list and artifacts.

Jumping to a focus Character lands on Character Studio (existing
`onOpenEntity` routing); jumping to an Asset -- a type with no
dedicated Studio section -- falls through to the existing default
("canon") case the same way Concept and other non-dedicated types
already do. No new routing was needed for either.

## Verification

Same sandbox constraint as every round since v0.29.0: no network, and
`apps/studio/backend/.venv` is a macOS-compiled checkout unusable in
this Linux sandbox, so the real FastAPI layer couldn't be started
in-session. What was verified directly:

- **`numeria_forge` has no `pydantic` dependency of its own** (checked
  directly against its source) -- so a real `FoundationCompiler().compile()`
  ran against this actual repository from `PYTHONPATH=src`, genuinely
  compiling all 18 Scenes' worth of Production Planning content, and
  every new service method's *logic* (relationship directions, counts,
  category lookup) was independently checked against the resulting
  `KnowledgeQuery`: 72 Shots / 41 Pages summed across Scenes (matches
  v0.49.0's documented totals exactly), the Observatory backdrop
  Asset's `used_by` count resolved to 13 (matches), and all 18 Scenes
  resolved a category with none falling through to `None`.
- **`build_explorer_service.py` itself, loaded as the real shipped
  file** -- bypassed around the `pydantic` import chain the same way
  v0.47.0's verification did (a minimal `BaseModel`/`Field` stub
  registered in `sys.modules` before import), then exercised end to
  end against the real compiled Canon: `list_production_scenes()`
  returned all 18 Scenes with Scene 1 correctly reported as
  dialogue-heavy / 4 shots / 2 pages / 3 assets; `get_production_scene()`
  returned Shots in correct `shot_number` order with the Sequence
  resolved; `get_shot()` resolved Scene, Sequence, focus Asset list,
  and read real `README.md`/`PRODUCTION_ELEMENT.md` content from
  `build/production/shot/NUM-SHOT-000001-observatory-establishing-shot/`;
  `get_asset()` reproduced the 13-use count with a full `used_by` list;
  `get_shot()` against a nonexistent id returned `None` (the router's
  404 case) rather than raising.
- **Frontend: `tsc -b` (this project's own `build` script's typecheck
  step) passes clean, exit 0** -- the new interfaces in `api/build.ts`,
  `ProductionTab.tsx`, and the `BuildStudio.tsx` wiring all typecheck
  against the real project `tsconfig`. (`vite build`'s bundling step
  and `oxlint` could not run -- both hit a pre-existing, unrelated
  native-binary/platform issue in this sandbox, not something this
  round's code touches.)
- Router additions (`/api/build/production/*`) follow the exact
  `HTTPException(404, ...)` pattern the six existing Build Explorer
  routes already use -- not independently re-verified beyond that
  structural match, consistent with how this router has always been
  covered (a `TestClient` suite exists for the router but, like the
  rest of the FastAPI layer, isn't runnable in this sandbox).

## What's deferred

- **Write access.** This release is deliberately read-only, per the
  brief. Authoring Shots/Pages/Sequences/Assets from Studio (rather
  than by hand-editing Canon YAML) is real future work, same shape as
  the Canon Authoring phase (v0.30.0) did for Characters/Concepts/
  Scenes.
- **The narrow Asset-reuse graph.** v0.49.0 identified one place a
  graph view would genuinely help -- an Asset's reuse *across* Scenes
  -- and correctly scoped it as a later, optional addition rather than
  this round's work. Still deferred; the Asset table's `used_by` chip
  list covers the same information without new graph infrastructure.
- **A real `fastapi.testclient.TestClient` suite for the six new
  routes**, blocked on the same sandbox limitation as every FastAPI
  test in this project since v0.29.0.
