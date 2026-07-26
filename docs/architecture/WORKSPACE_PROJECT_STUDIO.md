# Workspace & Project Studio (v0.79.0)

v0.78.0 ("Workspace Foundation") built the `Workspace -> Project ->
Canon` domain layer and a `forge workspace`/`forge project` CLI, but
deliberately shipped no Studio UI -- the real migrated data
(`NUM-WS-000001` "Numeria", `NUM-PROJ-000001` "Numeria Core") only
existed as CLI table output. This release makes that hierarchy
visible and navigable in Numeria Studio for the first time: a
Workspace/Project selector in the shell, a Workspace Studio overview,
and a Project Studio drill-down -- all read-only, resolved through the
real `KnowledgeQuery` primitives v0.78.0 already built.

Per the brief this release was scoped from: Project Studio shows
"all entities returned by `KnowledgeQuery.in_project(project_id)`. No
reference semantics yet. No permissions yet." Both of those are
already-planned, later releases (see "Roadmap renumbering" below).

## What got built

### Backend

Five new read-only endpoints, following `compiler_service.py`'s
established contract: every method reads through
`compiler_service.get_knowledge_model().query` -- the same cached
`KnowledgeQuery` `build_explorer_service.py` and `book_studio`
already reuse -- rather than loading a second, independent copy of
the Canon.

| Endpoint | Returns |
| --- | --- |
| `GET /api/workspaces` | `WorkspaceSummary[]` -- every Workspace, with `project_count`. |
| `GET /api/workspaces/{id}` | `WorkspaceDetail` -- adds its Projects, a union of every entity visible to any of them (`entity_count`, `entity_counts_by_type`), the 10 most recently modified entities (`recent_activity`), and the Foundation's last build. |
| `GET /api/workspaces/{id}/projects` | `ProjectSummary[]` -- the Projects in one Workspace. |
| `GET /api/projects/{id}` | `ProjectSummary` -- a single Project's identity + owning Workspace. |
| `GET /api/projects/{id}/summary` | `ProjectDetail` -- adds `total_entity_count`/`global_entity_count`/`local_entity_count`, `entity_counts_by_type`, resolved Books/Stories/Reels, and the Foundation's last build. |

Both detail endpoints resolve through `KnowledgeQuery.in_project()`
(v0.78.0's global-vs-local rule) -- not a database-backed model of
their own. There are no writes: creating a Workspace/Project from
Studio still means `forge workspace create`/`forge project create` on
the command line, unchanged from v0.78.0.

**Honesty conventions carried over from elsewhere in this codebase:**

- **Recent activity is real filesystem data, not fabricated
  timestamps.** No Canon entity type has `created_at`/`updated_at`
  fields, so `recent_activity` is `Path.stat().st_mtime` on each
  entity's real `entity.yaml`, the same source `WorkspaceDetail`'s
  own docstring documents.
- **"Referenced/local Canon counts" is honestly reframed as
  global-vs-local**, not a fabricated reference count. There's no
  real Project References mechanism yet (that's v0.80.0) -- every
  entity visible to a Project is either local to it (`project: {id:
  ...}`) or global Canon shared by every Project.
- **`last_build` is `compiler_service.get_report()`, verbatim** --
  the same `has_compiled` honesty convention `BuildStudio` already
  follows. It reflects the Foundation's last compile in this backend
  session, not a real per-Workspace/per-Project build history (there
  isn't one yet).

Verified against the real repository (bypassing FastAPI/pydantic,
neither installed in this sandbox, by calling `WorkspaceStudioService`'s
underlying `numeria_forge` calls directly): 1 Workspace, 1 Project,
398 entities visible to it (398 global / 0 local -- nothing has been
project-scoped since the v0.78.0 migration), 4 Books, 18 Scenes, 1
Reel, 19 Characters -- matching the real migrated Canon exactly.

### Frontend

**Workspace/Project selector** (`WorkspaceProjectSelector`, two
dropdowns) -- rendered permanently in `StudioShell`'s header via a new
`contextSelector` slot, the same "always visible regardless of
`activeSection`" contract `refreshAction` ("Refresh Canon") already
has. Drives `StudioContext`'s new `activeWorkspaceId`/
`activeProjectId` state: persisted to `localStorage` so a refresh
restores the last selection, and for the Workspace section
specifically also mirrored into `location.hash`
(`#workspace/<projectId>`) so a Project can be deep-linked directly.
On mount, if a Project was already active (restored or deep-linked),
the selector aligns the active Workspace *to that Project* rather
than defaulting to the first Workspace and clobbering the restored
selection; only once nothing was restored does it fall back to
`workspaces[0]`.

**"Workspace" nav item** -- added to `StudioRegistry.ts` right after
Dashboard, ahead of Explorer, per the brief's placement. Routes to
the new `WorkspaceStudio` component (`app/StudioRouter.tsx`).

**`WorkspaceStudio`** -- chooses between two views based on
`StudioContext`'s active-context state:

- No active Project -> **`WorkspaceOverview`**: the active
  Workspace's details, its Projects (each a doorway into Project
  Studio), recent Canon activity, entity counts by type (with
  Character/Scene/Book/Reel called out as highlight badges per the
  brief), and the Foundation's last build.
- An active Project -> **`ProjectOverview`**: that Project's details,
  global-vs-local Canon counts, Books/Stories/Reels, and the
  Foundation's last build, with a "Back to Workspace" action.

Both fetch through `api/workspaceStudio.ts` (a typed client mirroring
`api/bookStudio.ts`'s fetch-wrapper convention) rather than deriving
anything from the client-side Canon graph `useStudio()` already
loads -- the real global-vs-local resolution only exists in
`numeria_forge`.

**Existing screens are unchanged.** Characters/Stories/Books/Art/Reel
continue reading from `entities` exactly as before -- scoping is
opt-in, per the brief's "avoids another large migration." The one
small, deliberate exception: `BuildStudio`'s "Workspaces" stat label
was renamed to "Package Workspaces" (see the backend regression note
below) to avoid colliding with the new, real "Workspace" concept this
release surfaces.

## A regression, found and fixed along the way

Research for this release found that v0.78.0's rename of
`FoundationManifest.workspaces` -> `package_workspaces` (done to free
up the name for the new multi-tenant `Workspace` Canon type) had
missed one call site: `compiler_service.py`'s `get_project_info()`
still read `manifest.workspaces`, which no longer existed --
`GET /api/compiler/project` would have raised `AttributeError` on the
next call. v0.78.0's grep sweep was scoped to `packages/numeria-forge`
only, a separate codebase from `apps/studio/backend`, so it never saw
this. Fixed by updating the call site, and renamed the field it feeds
end-to-end (`ProjectInfo.workspace_count` -> `package_workspace_count`,
`api/compiler.ts`, and `BuildStudio.tsx`'s displayed label) so the
pre-existing "build workspace" concept and the new real Workspace
never share a UI label.

## Roadmap renumbering

v0.78.0 planned v0.79 "Project References" -> v0.80 "Permissions."
Once the domain layer and CLI were real and verified against actual
data, the natural next step turned out to be making Workspace/Project
*visible* in Studio before deepening the domain model further, so
this release took the v0.79 slot instead and pushed the other two up
by one:

v0.78 Workspace Foundation (domain + CLI) -> **v0.79 Workspace &
Project Studio** (this release) -> v0.80 Project References
(intentional dependencies) -> v0.81 Permissions (access control).

See `docs/architecture/WORKSPACE_FOUNDATION.md`'s "Roadmap
renumbering" section for the same note from the other side.

## Acceptance proof

Checked against the real migrated data (Workspace "Numeria",
Project "Numeria Core"):

- Both appear in Studio: `WorkspaceOverview` lists the Project;
  the selector's dropdowns populate from the same Canon entities.
- Selecting a Project (from the selector or "Open Project Studio")
  calls `setActiveProjectId`, Studio's shared active-context state.
- The Project summary resolves through `KnowledgeQuery.in_project()`
  -- confirmed directly against `numeria_forge` (398 entities, 398
  global / 0 local, matching the real Canon).
- Existing Characters/Stories/Books/Art/Reel screens are untouched --
  no other Studio component's data source changed.
- Refresh preserves the selected context via `localStorage`; a fresh
  session with nothing persisted falls back to the first
  Workspace/Project.
- Direct URLs can include the Project ID (`#workspace/<projectId>`);
  the selector aligns the active Workspace to match on load.
- No Canon duplication: every read goes through the existing
  `KnowledgeQuery`/`CanonicalKnowledgeModel`; no new writes exist.

`tsc -b` passes clean across the frontend with no additional errors
introduced. Backend verification used a standalone script calling
`numeria_forge` directly (mirroring `compiler_service.py`'s own
`FoundationLoader`/`CanonicalKnowledgeModel.build_from_root` call
path) rather than a running FastAPI server -- this sandbox has no
network access to install `fastapi`/`pydantic`, and the checked-in
`.venv` has broken Mac symlinks. Starting the real backend and
clicking through Studio is deferred to the user's own machine, per
this project's established verification pattern for anything
requiring a live server.
