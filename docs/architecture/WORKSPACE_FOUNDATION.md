# Workspace Foundation (v0.78.0)

## Why

Through v0.77.0, Numeria had one flat Canon: every Character, Book,
Lesson, Reel, and everything else lived in a single shared knowledge
base with no notion of ownership or tenancy above it. That was the
right shape while Numeria was one creative work being built by one
team. v0.78.0 is the first step toward a different shape: Numeria as
a platform other workspaces and projects can build on top of, without
every one of them needing its own private copy of the Canon.

This release adds the domain layer that shape requires --
`Workspace -> Project -> Canon` -- and the one resolution rule that
makes it useful: a Project can see the shared, global Canon
automatically, and can additionally hold content nothing else can
see. It deliberately does **not** build a Studio UI, an authentication
system, or a formal Project References mechanism. Those are real,
separate pieces of work (the next two are already named below), and
bundling them into one release would have made this one much harder
to get right and to verify.

## What this release is, and isn't

**Is:**
- Two new Canon entity types, `Workspace` and `Project`, registered
  the same way every other type in this Canon is (`prefixes.py`).
- One resolution rule -- `KnowledgeQuery.in_project()` -- that
  defines what "global vs. project-local Canon" means, and is
  provably a no-op against everything that existed before this
  release.
- `forge workspace` / `forge project` CLI commands to author and list
  these entities.
- A real migration: one default Workspace and one default Project,
  created as actual Canon entities, so there's something real to
  point `forge project list` and `KnowledgeQuery.in_project()` at.

**Isn't (explicitly deferred):**
- **Studio UI.** No workspace/project selector, no dashboards. Same
  answer as when this was asked about the Reel Export Pipeline (v0.76/
  v0.77): none of this is visible in Numeria Studio today. A UI is a
  reasonable next step once this domain layer has had some real use.
- **Real multi-user authentication/ownership enforcement.** `Workspace.
  owner_id` is a plain string (this release assumes a single implicit
  owner), not a pointer to a `User`/`Account` Canon type -- there is no
  such type. Real permissions are the planned **v0.81 "Permissions"**
  release. (Renumbered from v0.80 -- see the "Roadmap renumbering"
  note added below.)
- **A formal Project References mechanism.** This release's `project:
  {id: ...}` field is a simple, opt-in *scoping* tag ("this entity
  belongs to this Project, and only this Project"), not a reference/
  import system with its own resolution or versioning semantics. That
  richer mechanism is the planned **v0.80 "Project References"**
  release. (Renumbered from v0.79 -- see the "Roadmap renumbering"
  note added below.)
- **Any change to the default compile pipeline.** `FoundationCompiler`
  still compiles the full, unscoped Canon exactly as it did before
  this release. `KnowledgeQuery.in_project()` is a query primitive
  for callers to opt into, not a behavior change applied to anything
  automatically.

## A naming collision, found and resolved

Research for this release turned up a real naming collision:
`numeria.yaml` already had a `workspaces:` key, and
`numeria_forge.domain.workspaces.Workspace` already existed --
but as a completely different concept. That `Workspace` was (and,
under its new name, still is) a monorepo directory declared via
`workspace.yaml` that groups multiple `manifest.yaml` packages for the
Multi-Package Publishing system (v0.23.0) -- an npm/yarn-workspaces-
style build concept, unrelated to multi-tenancy.

Rather than overload one name with two unrelated meanings in the same
codebase, that pre-existing concept was renamed ahead of this release:

| Before v0.78.0 | After v0.78.0 |
|---|---|
| `numeria_forge.domain.workspaces.Workspace` | `numeria_forge.domain.build_workspaces.BuildWorkspace` |
| `WorkspaceMetadata` / `WorkspacePackage` | `BuildWorkspaceMetadata` / `BuildWorkspacePackage` |
| `numeria_forge.infrastructure.workspace_loader.WorkspaceLoader` | `numeria_forge.infrastructure.build_workspace_loader.BuildWorkspaceLoader` |
| `numeria_forge.workspace.WorkspaceCompiler` / `WorkspaceBuildResult` | `numeria_forge.build_workspace.BuildWorkspaceCompiler` / `BuildWorkspaceResult` |
| `numeria.yaml`'s `workspaces:` key / `FoundationManifest.workspaces` | `package_workspaces:` / `FoundationManifest.package_workspaces` |

The `workspace.yaml` file format itself (the `workspace: {id, name,
version}` block plus a `packages:` glob list) is unchanged -- only the
Python identifiers and the `numeria.yaml` manifest key moved. This
is a purely mechanical rename: every call site, every test, and the
two doc mentions that described the real code path (`FORGE_COMPILER.
md`, `EXTENSION_SYSTEM.md`) were updated, verified via `ast.parse` on
every touched file and a grep sweep for any leftover old symbol name.
Worth noting for scope: `BuildWorkspace`/`BuildWorkspaceLoader`/
`BuildWorkspaceCompiler` are not wired into `FoundationCompiler`'s
real compile path even before this rename -- that stage walks
`manifest.package_workspaces` directly via `Path.rglob("manifest.
yaml")` -- so this type exists for direct programmatic use and its
own tests only, both before and after the rename.

## The domain model

### Workspace (`NUM-WS`)

```yaml
id: NUM-WS-000001
name: Numeria
type: Workspace
status: CANON
version: 1.0.0
slug: numeria
owner_id: dtgdev@gmail.com
description: >
  ...
```

Required fields: `id`, `name`, `type`, `status`, `version`, `slug`,
`owner_id` -- `slug` required from day one, the same convention every
brand-new type in this Canon has followed since Realm (v0.14.0).

### Project (`NUM-PROJ`)

```yaml
id: NUM-PROJ-000001
name: Numeria Core
type: Project
status: CANON
version: 1.0.0
slug: numeria-core
workspace:
  id: NUM-WS-000001
description: >
  ...
```

Required fields: `id`, `name`, `type`, `status`, `version`, `slug`,
`workspace` -- a Project belongs to exactly one Workspace, expressed
as the same lightweight `{id: ...}` pointer shape Reel's `book` field
already uses. `CrossReferenceIntegrityValidator` (v0.33.0, fully
generic over `PREFIX_BY_TYPE`) automatically enforces that this
pointer resolves to a real `Workspace` entity -- no new validator code
was needed for that.

Neither type points at any Canon content itself. The connection to
content runs the other way: any entity can *optionally* declare which
Project it belongs to.

### Global vs. project-local Canon

Any non-relationship entity may carry an optional `project: {id:
...}` field:

- **No `project` field at all** -- global Canon, visible to every
  Project. This is the state of every entity that existed before
  v0.78.0, and the default for anything authored after it. Nothing
  needs to change for existing content to keep working exactly as
  before.
- **`project: {id: NUM-PROJ-000001}`** -- local to that Project only.

`KnowledgeQuery.in_project(project_id)` implements this rule: it
returns every global entity plus every entity scoped to `project_id`,
sorted deterministically by id. Two other new methods support it:
`KnowledgeQuery.workspaces()` / `.projects()` (thin passthroughs to
`entities_of_type`) and `.projects_in_workspace(workspace_id)`.

This is deliberately scoped to non-relationship entities only.
Whether a project-local *relationship* between two global entities
makes sense, and what it would mean, is left to the planned v0.80
Project References work rather than guessed at here.

## Migration

One default Workspace (`NUM-WS-000001`, "Numeria", owned by
`dtgdev@gmail.com`) and one default Project inside it
(`NUM-PROJ-000001`, "Numeria Core") were created as real Canon
entities under `knowledge/workspaces/` and `knowledge/projects/`.
No existing entity file was touched -- every one of the Canon's other
1,091 entities remains global Canon, automatically visible to every
Project, exactly as it was before this release existed.

## Roadmap renumbering (v0.79.0)

When this release shipped, the plan was v0.78 Workspace Foundation ->
v0.79 Project References -> v0.80 Permissions. Once the domain layer
and CLI were real and verified against actual data, the natural next
step turned out to be making Workspace/Project *visible* in Numeria
Studio before deepening the domain model further -- a UI is what lets
the next two releases be verified against something a person can
actually look at, not just CLI output. That reordering pushed Project
References and Permissions each up one version:

v0.78 Workspace Foundation (domain + CLI, this release) -> **v0.79
Workspace & Project Studio** (visible/selectable in Studio -- see
`docs/architecture/WORKSPACE_PROJECT_STUDIO.md`) -> v0.80 Project
References (intentional dependencies) -> v0.81 Permissions (access
control).

## CLI

```
forge workspace create "Numeria" --owner-id dtgdev@gmail.com
forge workspace list

forge project create "Numeria Core" --workspace NUM-WS-000001
forge project list [--workspace NUM-WS-000001]
```

Both `create` commands assign the next sequential id automatically
(scanning the real, currently-loaded Canon, not just directory names,
so a stale or hand-renamed directory can never produce a duplicate),
default `--slug` to a slugified name, and write a standard `<id>-
<slug>/entity.yaml` directory (Canon Law #1). `forge project create`
fails fast (exit code 1) if `--workspace` doesn't resolve to a real
Workspace, rather than writing a Project that `forge validate` would
only catch afterward.

## Verification

This sandbox has no network access, so `pip install` for a fresh
virtualenv (and therefore `pytest`, and the `typer`-based CLI itself)
couldn't be exercised here -- the same constraint every ffmpeg-
dependent step of v0.76.0/v0.77.0 hit, worked around the same way: by
verifying the underlying logic directly and leaving CLI-level
smoke-testing for your machine.

What was verified here, against the real repository:

- **Every touched and new `.py` file** parses cleanly
  (`ast.parse`), including the full rename's ~20 touched files.
- **A grep sweep** for every old symbol name (`Workspace`,
  `WorkspaceLoader`, `WorkspaceCompiler`, `WorkspaceBuildResult`,
  `WorkspaceMetadata`, `WorkspacePackage`, `domain.workspaces`,
  `numeria_forge.workspace`, stray `workspaces:` YAML keys) found zero
  leftover references anywhere in `src/`, `tests/`, docs, or
  `pyproject.toml`.
- **A full real load**: `CanonLoader` against the actual `knowledge/`
  tree, before and after adding the two new entities -- 1,091 entities
  then 1,093, **zero load errors** both times.
- **The full default validator set** (all 20 validators, including
  `CrossReferenceIntegrityValidator`, `CanonLawValidator`,
  `EntitySchemaValidator`, `DuplicateIdValidator`,
  `DuplicateSlugValidator`) run against the real Canon with the new
  entities present: **zero errors**. The only new warnings (2, both
  `canon.semantics.orphaned-entity`) are expected and benign -- the
  new Workspace and Project have no *relationship*-entity edges
  pointing to or from them yet, which is exactly what you'd expect
  for two brand-new root-level entities.
- **A synthetic discrimination test**: a Canon with one Workspace, two
  Projects, one global Character, and one Project-scoped Character,
  confirming `in_project()` returns the global Character to *both*
  Projects and the local Character to *only* its own Project.
- **A real, unabridged `FoundationCompiler().compile(".")`** against
  this repository with both the rename and the new entities in place:
  **success, 13 stages executed, zero errors** -- run twice, with
  every diagnostic byte-for-byte identical between runs (Compiler Law
  #1).
- **`KnowledgeQuery.in_project()` against the real Canon**: with no
  entity yet opted into project-local scoping, it returns exactly the
  396 non-relationship entities `non_relationships()` does -- proving
  this release changes nothing about any compile that doesn't
  explicitly ask for the new behavior.

Not yet verified (needs your machine, same as `forge reel export`
before it): actually running `forge workspace create` / `forge
project create` / `forge workspace list` / `forge project list`
through the real Typer CLI. The underlying logic those commands call
(`commands/_workspace_shared.py`'s id assignment and entity-writing,
plus the exact YAML each command builds) was exercised directly and
used to create the real migration content above, so the CLI layer
itself is thin, well-precedented (matches `forge reel`'s shape
exactly), and low-risk -- but genuinely untested through Typer/Click's
argument parsing. After pulling this, the usual reinstall is needed
before the new commands are visible:

```
pip uninstall numeria-forge -y && pip install ".[openai]"
forge workspace list
forge project list
```
