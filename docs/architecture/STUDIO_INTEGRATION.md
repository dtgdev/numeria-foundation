# Studio Integration (v0.29.0, Phase 1: Compiler Integration)

## What this is, and what it deliberately is not

Numeria Studio (`apps/studio`) is a FastAPI backend plus a React
frontend that lets a person browse and author Canon objects
(Characters, Regions, relationships) through a UI instead of hand-
editing `entity.yaml` files. Before this version, Studio had never
once called `numeria_forge`: `app/core.load_canon()` is a hand-rolled
`entity.yaml` walker with no schema validation, no ontology awareness,
and no relationship-endpoint type checking, and every "creator" write
flow (`app/services/creator_service.py`, `world_service.py`) built its
own ad hoc ID/slug validation on top of it. The real Forge compiler --
sixteen Canon validators, the semantic graph, the knowledge model, the
whole `FoundationCompiler` pipeline this session spent v0.14-v0.28
building -- was invisible to Studio entirely.

The user's own roadmap for closing that gap is four phases (Compiler
Integration, Canon Authoring, AI-Assisted Authoring, Visual Build
Explorer). This version is Phase 1 only: give Studio a real, working
connection to the compiler -- open a project, browse the Canon tree,
run `forge compile`, see live diagnostics and reports, see installed
extensions -- and stop there. Phases 2-4 (editors, AI drafting,
build/diff explorers) are follow-on versions, not attempted here.

What this deliberately does not do: touch `/api/graph/*`
(`graph_service`, backing the existing Canon Studio / Relationship
Graph views) or `/api/creator/*` (the Character/Region write flows).
Both still use `app/core.load_canon()`. Migrating them onto
`numeria_forge` would give them real Canon Law validation for free,
but it's a separate, larger refactor of already-shipped, already-used
code paths -- out of scope for "add compiler integration alongside
what's there." See "What's deferred" below.

## New backend surface: `/api/compiler/*`

`app/services/compiler_service.py` is a second, independent way for
Studio to see the Canon -- built directly on `numeria_forge`, not on
`app/core`:

- `FoundationLoader().load(root)` -- resolves and describes
  `numeria.yaml` (`GET /api/compiler/project`).
- `CanonicalKnowledgeModel.build_from_root(knowledge_root)` -- the
  entry point that package's own docstring names for exactly this
  ("standalone consumers... Numeria Studio") -- builds the Canon tree
  (`GET /api/compiler/canon-tree`), cached (`lru_cache`, matching
  `GraphService.graph()`'s own pattern) and bypassable with
  `?refresh=true`.
- `FoundationCompiler().compile(root, incremental=...)` -- the same
  real pipeline `forge compile` runs (`POST /api/compiler/compile`).
  Always returns 200: a Canon that fails to validate is a normal
  response carrying `"success": false"`, matching how `forge compile`
  itself uses an exit code rather than a crash for that case.
- `ExtensionLoader().discover_entry_points()` -- what's installed
  (`GET /api/compiler/extensions`), cross-referenced against the last
  compile's `context.loaded_extensions` (v0.28.0) to distinguish
  "installed" from "actually registered."

`/api/compiler/report` and the `compile` response body return
`CompilationReport.to_dict()` directly (widened with one extra field,
`loaded_extensions`, which lives on `CompilerContext` rather than the
report) instead of a hand-declared parallel schema -- the same shape
`forge compile --json` and `build/reports/compile.json` already
produce, so Studio's report view and the CLI's are never two
independently-maintained ideas of what a report contains.
`/api/compiler/diagnostics` is a thin projection of the same data,
with a `has_compiled: false` flag distinguishing "no compile has run
yet" from "compiled cleanly with zero diagnostics" -- both endpoints
default to `has_compiled: false` before this process's first
`POST /compile`, rather than a 404 the frontend has to special-case.

`CompilerService` holds the last compile's `FoundationCompilationResult`
in memory (module-level singleton, matching `GraphService`'s own
`graph_service` pattern) -- a compile is a real pipeline run, not
something every dashboard refresh should silently trigger.

Backend dependency: `requirements.txt` gained
`-e ../../../packages/numeria-forge` (this monorepo's own package,
editable-installed, not a published one) and `httpx` (needed by
`fastapi.testclient.TestClient`, which Starlette 0.38 backs with httpx
rather than `requests`).

## New frontend surface: Build Studio

A sixth item in `StudioRegistry.STUDIOS` ("Build" / 🛠️), routed by
`StudioRouter` to a new `src/studios/BuildStudio` component, built
from the same UI primitives (`Card`, `Badge`, `Button`, `StatusMessage`)
every other studio already uses -- no new design system, no new
styling approach.

On mount, it loads the project info, Canon tree, extensions, and any
already-existing report (`GET /report`, so a page refresh doesn't lose
the last compile's results) in parallel. "Run Compile" (with an
"Incremental" checkbox) calls `POST /compile`, then refreshes the
Canon tree (`?refresh=true` -- a compile doesn't write back to
`knowledge/`, but the user may have just hand-edited files out of band
before clicking Compile) and extensions. Five cards: Project, Canon
Tree (entity counts by type), Compilation Report (success/failure,
stage/duration/asset counts, graph stats if a knowledge model was
built), Extensions (installed vs. registered, from v0.28.0's
`loaded_extensions`), and Diagnostics (one `StatusMessage` per
diagnostic, severity mapped to tone: `error` → danger, `warning` →
warning, `info` → info).

`src/api/compiler.ts` is a typed client following the same pattern as
the existing `api.ts`/`api/relationships.ts`/`api/world.ts` (a
`getJson` helper, one function per endpoint) -- no new HTTP layer
introduced.

## What's deferred

- **`/api/graph/*` and `/api/creator/*` still use `app/core`.** Real,
  larger refactor -- see "What this deliberately is not" above. A
  natural v0.30+ candidate, likely bundled with Phase 2 ("Canon
  Authoring") since real editors would want real Canon Law validation
  on every keystroke, not just at compile time.
- **Single-project only.** `repository_root()` always resolves to
  whichever Foundation Studio's backend happens to be running inside
  of -- there's no "open a different `numeria.yaml`" file picker.
  "Open a Forge project" in this version means "the one Studio is
  already checked out inside of," not a general project switcher.
  Matches how Studio has always worked (`graph_service` makes the same
  assumption); a real picker is future work, likely Phase 2 or later.
- **No live/streaming compile progress.** `POST /compile` is a single
  request-response; Build Studio shows a "Compiling…" button state
  while it's in flight, not per-stage progress. `FoundationCompiler`
  doesn't expose incremental progress callbacks today, and adding them
  is a compiler-side change, not a Studio-side one.
- **No `--json`-only CLI parity check.** This version didn't add a
  test asserting `/api/compiler/report`'s JSON is byte-identical to
  `forge compile --json`'s -- both call `CompilationReport.to_dict()`,
  so they're structurally guaranteed to agree, but no test pins that
  guarantee against future drift in either call site.

## Tests and verification

- `apps/studio/backend/tests/test_compiler_router.py` -- a real
  `fastapi.testclient.TestClient` suite against this monorepo's own
  Foundation: project info, Canon tree (with and without
  `?refresh=true`), "before any compile" responses, a real compile's
  success/diagnostics/`loaded_extensions`, `?incremental=true`, and
  extensions reporting (installed vs. loaded, the latter proven
  directly against `CompilerService` with a stand-in result since no
  extension is installed in a hermetic test environment -- real
  end-to-end entry-point discovery is already covered by
  `numeria-forge`'s own v0.28.0 suite). Every test gets a fresh
  `CompilerService` (monkeypatched into the router module) so
  "no compile has run yet" tests don't depend on execution order, and
  `build/` is removed before and after each test.
- This session's own sandbox has no network access and cannot install
  `fastapi`/`pydantic`/`httpx` (confirmed: the real backend `.venv`'s
  `pydantic_core` is a macOS-compiled extension, unusable here
  regardless). The FastAPI/Pydantic layer itself could not be executed
  in-session; what *was* verified directly in-session is the exact
  `numeria_forge` call sequence `CompilerService` makes
  (`FoundationLoader`, `CanonicalKnowledgeModel.build_from_root`,
  `FoundationCompiler`, `ExtensionLoader`) run standalone against the
  real repo, confirming the integration logic itself -- the part with
  real risk of being wrong -- is correct. Run
  `cd apps/studio/backend && .venv/bin/pip install -r requirements.txt
  && .venv/bin/pytest tests/` locally to execute the full suite.
- Frontend: `node_modules` in this session's sandbox was installed for
  `darwin-x64` (the user's machine); native bindings (`vite`'s
  `rolldown`, `oxlint`) don't run cross-platform in this Linux sandbox,
  so a full `npm run build` could not be executed in-session. `tsc -b`
  (the type-checking half of `npm run build`, and the part that would
  catch a real mistake in the new TypeScript) was run directly and
  passed with zero errors across every changed/new file.
- `packages/numeria-forge`'s own test suite (506 tests) is untouched
  by this version and was re-run to confirm zero regressions: this
  version added no changes to `packages/numeria-forge` itself, only
  consumed its existing, stable public API from Studio.
