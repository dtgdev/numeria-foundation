# Project References (v0.80.0)

v0.78.0 ("Workspace Foundation") gave every Project a broad,
automatic view of the Canon: `KnowledgeQuery.in_project()` returns
every global entity plus anything explicitly scoped local to that
Project. That answers "what can this Project *see*." v0.79.0 made
that view visible in Studio, honestly labeled as a "Global: 398 /
Local: 0" split -- everything visible, nothing yet declared.

This release answers a different question: what does a Project
*intentionally use*. A Project referencing "Detective Derivative,
Delta, six Book 1 scenes, NUM-REEL-000001" is a real, meaningful
composition -- something a future package/permissions/publishing
system needs to reason about -- and it can't be built out of
`in_project()` alone, because that method treats "visible" and "used"
as the same thing. This release adds a second, stricter, opt-in view
next to it, built the way the brief asked: as real graph
relationships, not copied ID arrays, so they participate in
traversal, validation, and impact analysis like every other
relationship type in this Canon.

## What this release is, and isn't

**Is:**
- A new governed relationship type, `PROJECT_REFERENCES`, registered
  in the ontology the same way every other relationship type is.
- `KnowledgeQuery.for_project(project_id)` -- local entities, plus
  explicitly referenced global entities, plus each reference's
  required structural dependencies.
- `forge project reference add/remove/list` CLI commands.
- `ProjectReferenceValidator`, catching cross-boundary references
  (referencing an entity local to a *different* Project) and
  redundant ones (referencing an entity already local to the
  referencing Project).
- A "Referenced Canon" section in Project Studio, alongside (not
  replacing) v0.79.0's "Canon Summary" card.

**Isn't (explicitly deferred):**
- **A replacement for `in_project()`.** That method is untouched and
  still what every existing caller gets by default -- see "Preserving
  `in_project()`" below.
- **Permissions.** Referencing an entity doesn't grant or restrict
  access to it; that's the planned **v0.81 "Permissions"** release.
- **Versioned or dated references.** A `PROJECT_REFERENCES` edge
  points at an entity id, not a specific version of it -- there's no
  "pin to v1.0.0" semantics here.
- **Compiler wiring.** `FoundationCompiler`'s default pipeline still
  compiles the full, unscoped Canon exactly as before. `for_project()`
  is a query primitive for callers (Studio, a future scoped-package
  system) to opt into, matching `in_project()`'s own precedent.

## The relationship type

```yaml
id: NUM-REL-000697
type: PROJECT_REFERENCES
status: CANON
version: 1.0.0
source:
  id: NUM-PROJ-000001
  type: Project
  name: Numeria Core
target:
  id: NUM-CHR-000001
  type: Character
  name: Detective Derivative
description: The flagship character this Project is built around.
```

Registered in `knowledge/ontology/relationship-types.yaml` with
`source: Project`, a `target` list of every entity type a Project
might reasonably reference (Character, Book, Scene, Concept, Reel,
and 24 others -- every registered Canon type except `Workspace` and
`Project` themselves), and `category: platform`.

Because `RelationshipValidator` (v0.14.0) "does not hardcode a fixed
list of relationship type names" -- it drives `SOURCE_NOT_FOUND`/
`TARGET_NOT_FOUND`/`INVALID_SOURCE_TYPE`/`INVALID_TARGET_TYPE`
entirely from the ontology -- registering `PROJECT_REFERENCES` here
was enough to get missing-reference and wrong-type-reference checking
for free. No changes to `RelationshipValidator` itself were needed.

## `KnowledgeQuery.for_project()`

```python
@dataclass(frozen=True, slots=True)
class ProjectComposition:
    project_id: str
    local: tuple[CanonEntity, ...]
    referenced: tuple[CanonEntity, ...]
    dependencies: tuple[CanonEntity, ...]

    @property
    def all(self) -> tuple[CanonEntity, ...]: ...  # deduped, sorted
```

Three distinct sets, matching the brief's own vocabulary:

- **`local`** -- entities created specifically inside this Project
  (`project: {id: this_project_id}`). Identical to the subset
  `in_project()` already includes.
- **`referenced`** -- global entities this Project explicitly
  declares via a `PROJECT_REFERENCES` edge. Deliberate, not
  automatic -- unlike `in_project()`, a global Character isn't part
  of this set just by existing.
- **`dependencies`** -- entities a referenced entity structurally
  requires (a referenced Book's own Pages, the Scenes those Pages
  compose, and so on), resolved automatically by walking outward from
  each referenced entity.

### Why the dependency walk is scoped to `production`/`publishing` edges

The naive version of "walk every outgoing edge from each referenced
entity" doesn't work: a referenced Character has `FRIEND_OF`,
`GUIDED_BY`, `LIVES_AT`, and other narrative edges to most of the
rest of the cast, and a referenced Concept sits inside a `REQUIRES`
chain that can reach a large fraction of the curriculum. Walking all
of that would make "referenced Canon" barely narrower than "visible
Canon" -- defeating the point of building a stricter view at all.

`for_project()` instead only walks edges whose ontology `category` is
`production` or `publishing` (via the new
`RelationshipOntology.category_type_names()`, added alongside
`for_project()` and mirroring the existing `acyclic_type_names()`).
Those categories are genuine compositional/ownership edges (a Book
*has* Pages, Pages *use* Assets) rather than narrative or learning
relationships between otherwise-independent entities. This was
verified directly: in a fixture Canon, a referenced Book's Page
correctly appears in `dependencies`, while a Character the same Book
`FEATURES` (a `narrative`-category edge) correctly does not.

### Preserving `in_project()`

Per the brief's explicit requirement ("preserve the existing broad
`in_project()` behavior until consumers deliberately adopt the
stricter reference-aware query"), `in_project()` was not modified in
any way. `for_project()` was built entirely additively beside it. A
test in `tests/knowledge/test_project_references.py` confirms this
directly: with `for_project()` returning a narrow, reference-scoped
set, `in_project()` on the same fixture Canon still returns the full,
broad set -- including entities never referenced at all.

## The validator

`ProjectReferenceValidator` (`domain/canon/validation/
project_reference.py`) deliberately does not re-check missing targets
or wrong target types -- `RelationshipValidator` already covers those
once the ontology registration above is in place. It adds exactly one
new check, specific to `PROJECT_REFERENCES`' own semantics:

- **`canon.project-reference.cross-boundary-reference`** (ERROR) --
  the referenced entity is `project`-scoped to a *different* Project
  than the one referencing it. That entity is invisible outside its
  own Project's `in_project()` view, so the reference could never
  actually resolve to anything a compiler or Studio could show.
- **`canon.project-reference.redundant-local-reference`** (WARNING)
  -- the referenced entity is already local to the *same* Project.
  Not broken -- `in_project()` already grants that Project visibility
  -- just pointless.

Registered in `CanonValidatorRegistry` as `canon.project-reference`,
`default_enabled=True`, depending on `canon.relationships` (so
`RelationshipValidator` runs first and reports missing/invalid-type
references before this validator adds its own boundary checks on top
of confirmed-real edges). The default pipeline is now 21 validators
(32 registered in total).

## CLI

```
forge project reference add NUM-PROJ-000001 NUM-CHR-000001 \
    [--description "..."] [--json]

forge project reference remove NUM-PROJ-000001 NUM-CHR-000001

forge project reference list NUM-PROJ-000001 [--json]
```

`add` fails fast (exit code 1, before writing anything) if the
Project doesn't resolve, the target entity doesn't resolve, the
target's type isn't a valid `PROJECT_REFERENCES` target per the
ontology, or the exact reference already exists -- the same
"fail before writing, not after" precedent `forge project create`
set for its own `--workspace` check. `remove` is the first command in
this codebase that deletes a Canon entity file rather than only ever
creating or updating one; reasonable here because undeclaring a
reference is meant to be cheap and reversible (`reference add` it
back), unlike deleting authored content. `list` prints the "N
referenced / M resolved dependencies / K local" breakdown the brief
asked a project summary to show, resolved through `for_project()`.

## Studio

Project Studio's existing "Canon Counts" card (v0.79.0) is renamed
"Canon Summary" and now shows a one-line `visible · referenced ·
local` breakdown in its description, with the previously
always-visible entity-type table now collapsed behind a "View
breakdown" toggle -- a UI refinement requested directly against the
v0.79.0 screenshot, applied to both Workspace Studio's and Project
Studio's entity-count cards.

A new "Referenced Canon" card sits beside it: three summary badges
(`Referenced`, `Dependencies`, `Local`) and a list of every
`ReferencedCanonItem`, each showing its own type badge -- unlike the
existing Books/Stories/Reels lists (one shared type per section), a
Project's references are heterogeneously typed, so each row needs to
say so explicitly. Backed by `ProjectDetail`'s three new fields
(`referenced_entity_count`, `dependency_entity_count`, `referenced`),
populated by `workspace_studio_service.py`'s `get_project_summary()`
calling `query.for_project(project_id)` alongside its existing
`in_project()`-based fields. `ProjectRef` (the shared model already
used for Books/Stories/Reels) gained an optional `type` field for
this -- defaulted, so every existing homogeneous list stays
source-compatible.

## Verification

This sandbox has no network access, so `pytest` and the `typer`-based
CLI itself couldn't be executed here -- the same constraint every
release since v0.76.0 has hit. What was verified directly:

- **Every touched and new `.py` and `.tsx`/`.ts` file** parses
  cleanly (`ast.parse` / `tsc -b`, the latter with zero errors across
  the whole frontend).
- **`KnowledgeQuery.for_project()`** against a purpose-built fixture
  Canon (`tests/knowledge/test_project_references.py`, 7 tests, all
  passing when run directly against `CanonicalKnowledgeModel`):
  local/referenced/dependency sets resolve correctly; the dependency
  walk includes a `production`-category edge and excludes a
  `narrative`-category one from the same source entity; an unrelated
  global entity and another Project's local entity are both
  correctly excluded; `in_project()` on the same fixture stays broad
  and unaffected.
- **`ProjectReferenceValidator`** against six hand-built `Canon`
  cases (`tests/domain/canon/validation/test_project_reference.py`,
  all passing): no references, a reference to a global entity, a
  redundant same-Project reference (warning), a cross-boundary
  reference (error), a reference to a missing target (correctly
  silent -- `RelationshipValidator`'s job), and a non-`PROJECT_
  REFERENCES` relationship (correctly ignored).
- **The `forge project reference add/remove/list` command bodies**,
  reimplemented standalone (without the unavailable `typer`/`rich`
  imports) against the exact fixture `tests/test_cli_project_
  reference.py` seeds, exercising every scenario that pytest file
  covers: successful add (correct YAML shape written), unknown
  Project, unknown entity, invalid target type, duplicate reference,
  list with correct counts and cross-Project isolation, remove
  (relationship file actually deleted), remove of a nonexistent
  reference. All passed. The CLI's Typer argument-parsing layer
  itself is unexercised here, matching the same gap every prior
  `forge <noun> <verb>` command shipped with in this sandbox.
- **Real repository check**: `PROJECT_REFERENCES` is registered in
  the real ontology; `for_project("NUM-PROJ-000001")` against the
  real `knowledge/` honestly returns all-zero counts (no references
  declared yet, as expected); the new validator is present in the
  real default pipeline (21 active, 32 registered) with the correct
  `canon.relationships` dependency; running the full default
  validator pipeline against the real Canon produces zero
  `canon.project-reference` diagnostics and no crashes.

Not yet verified (needs your machine): `forge project reference
add/remove/list` through the real Typer CLI, and a visual check of
the new "Referenced Canon" card and "View breakdown" toggle in a
running Studio.

```
pip uninstall numeria-forge -y && pip install ".[openai]"
forge project reference add NUM-PROJ-000001 NUM-CHR-000001
forge project reference list NUM-PROJ-000001
```
