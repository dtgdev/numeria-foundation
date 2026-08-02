# Future Civilization Framework (v3.4.0)

## Objective

"Prepare each galaxy for long-term expansion. Although this release
does not introduce civilizations, every galaxy should be capable of
eventually containing: mathematical cities, academies, observatories,
libraries, mentors, quests, books, curricula." (Task 5 PRD, verbatim.)
"Only reserve the architectural capability. No cities are authored in
this release."

This release adds no content, no resolver, no validator, no CLI
command, and no Studio surface. It extends two lookup tables in
`packages/numeria-forge/src/numeria_forge/domain/canon/prefixes.py` --
`PREFIX_BY_TYPE` and `REQUIRED_FIELDS_BY_TYPE` -- so that six brand-new
Canon entity types are *recognized* the moment a future release
authors one, exactly the restraint precedent `Realm` established in
v0.19 ("registered on request; no Realm content exists yet -- this
only makes `forge validate` recognize the type once someone authors
one") and `Shot`/`Page`/`Asset`/`Sequence` followed in v0.48.

## The PRD's eight nouns, sorted by what they actually need

The PRD lists eight things a galaxy should eventually contain. Two of
them already have full Canon representation and need nothing new;
six are genuine brand-new reservations.

**Already fully governed, zero work needed:**

- **Books** -- `Book` (`NUM-BOOK`) has existed since v0.53.0's Book
  Composition Pipeline, with its own resolver, five validators,
  compiler stage, PDF/HTML rendering, and a full Book Studio. A
  City's authored book is just a `Book` record; nothing about "a
  galaxy can contain books" required any schema change.
- **Mentors** -- a mentor is a `Character` (`NUM-CHR`) playing a
  role, not a new kind of thing. `Character` already exists, is
  already fully governed, and needs no schema change to eventually
  name a City, Academy, or Quest -- the same reasoning Task 3's
  Constellation Framework used for its own deferred "Hero discovery":
  "becomes live automatically once a future release has a Character's
  own Canon record reference one." No plumbing was built for that
  either, and none is built here.

**Six brand-new reservations** (this release's actual work):

| Type | Prefix | PRD noun |
|---|---|---|
| `City` | `NUM-CITY` | "mathematical cities" |
| `Academy` | `NUM-ACAD` | "academies" |
| `Observatory` | `NUM-OBSV` | "observatories" |
| `Library` | `NUM-LIB` | "libraries" |
| `Quest` | `NUM-QUEST` | "quests" |
| `Curriculum` | `NUM-CURR` | "curricula" |

Each is registered in `PREFIX_BY_TYPE` (its ID prefix) and
`REQUIRED_FIELDS_BY_TYPE` (its required fields: `id`, `name`, `type`,
`status`, `version`, `slug`, `galaxy` -- the identical minimal shape
every brand-new type in this table starts with, requiring `slug` from
day one per Canon Law #1). No other field is required, deliberately:
requiring more would mean guessing at content no one has authored yet,
which is exactly what this release must not do.

`galaxy` is the pointer back to the one Galaxy each future record will
belong to -- the identical convention `Constellation.galaxy`
established in v3.2.0 (the parent's own `slug`, not a relationship
entity). A future `NUM-CITY-000001` for "Delta City" would set
`galaxy: calculus`, resolved the same way
`list_constellation_summaries(galaxy=...)` already resolves a
Galaxy's Constellations -- live, computed, never trusted from a
stored list on the Galaxy record.

## Why the PRD's own example names are not in this release

The PRD illustrates the *shape* of future content with concrete
names -- Calculus Galaxy's Delta City, Integral Harbor, Chain
Mountains; Number Theory Galaxy's Prime Kingdom, Divisibility Valley,
Modular Fortress. None of these were authored as Canon records, and
`Galaxy.future_expansion` (the empty list every Galaxy record already
carries, since v3.1.0) was deliberately left untouched and empty.
Populating either with these illustrative names would be authoring
placeholder content with no real Canon backing it -- precisely what
"No cities are authored in this release" rules out. The examples
exist to show what a City, a Library, or a Quest inside a named
Galaxy will eventually look like; they are not a to-do list for this
release.

## What "prepared" actually means today

- `forge validate` (via `EntitySchemaValidator`, `canon.schema`) will
  recognize `City`/`Academy`/`Observatory`/`Library`/`Quest`/
  `Curriculum` entities and enforce their minimal required fields the
  moment a future release's author creates one under
  `knowledge/cities/`, `knowledge/academies/`, etc. -- no code change
  needed at that point, only content.
- `CanonLoader`/`Canon.by_type()` already resolve these types
  correctly today (verified below), returning an empty tuple until
  content exists.
- Every existing consumer of `PREFIX_BY_TYPE` (ID-prefix checks in
  `identity.py`, `cross_reference_integrity.py`,
  `production_assets.py`, the `forge init`/workspace-shared commands)
  works by dictionary lookup keyed on entity type -- adding six new
  keys is additive by construction and changes no existing behavior.

## What this release deliberately did not touch

- No `resolver.py`, `validator.py`, CLI command, or Studio
  backend/frontend for any of the six new types -- unlike
  `Constellation` (Task 3), which built all of that because Task 3
  explicitly asked for a working framework. Task 5 explicitly does
  not.
- No content under `knowledge/` -- no City, Academy, Observatory,
  Library, Quest, or Curriculum record exists anywhere in this repo
  after this release.
- `Galaxy.future_expansion` -- left exactly as it was (an empty list
  on every Galaxy record). This release doesn't populate it with the
  PRD's example names; a future release will, once real content is
  authored for a specific Galaxy.
- The pre-existing `Location` (`NUM-LOC`) entity type -- a "city" is a
  new, Galaxy-scoped concept distinct from `Location`'s own pre-Galaxy
  Realm/Region hierarchy; this release doesn't merge or alias the two.
- Ontology relationship registration (`knowledge/ontology/
  relationship-types.yaml`) -- no new relationship type was needed,
  since Mentor resolves to the existing `Character` type and no other
  noun required a cross-entity edge to reserve.

## Verification

- `ast.parse` on the edited `prefixes.py` -- clean.
- Real `CanonLoader().load(Path("knowledge"))` against the actual
  repo -- loads 1,280 entities unchanged; `canon.by_type(t)` for each
  of the six new types returns zero records, confirming the
  reservation adds no phantom content.
- `EntitySchemaValidator` run against the real, loaded Canon --
  zero diagnostics, zero errors: this release is a byte-for-byte
  no-op against every entity that already exists.
- `git diff --stat` on the touched file -- 44 insertions, 0
  deletions: purely additive.

## Acceptance criteria

- **Every galaxy supports the eventual capability.** `galaxy` is a
  plain pointer field with no cardinality limit, mirroring
  `Constellation.galaxy` -- any Galaxy's `slug` can be referenced by
  any number of future City/Academy/Observatory/Library/Quest/
  Curriculum records.
- **No cities (or any of the six) are authored.** Confirmed by
  `canon.by_type()` returning zero for all six types and by `git
  status` showing no new files under `knowledge/`.
- **Existing Canon and validation behavior is unchanged.**
  `EntitySchemaValidator` reports zero diagnostics against the real
  repo, and every existing `PREFIX_BY_TYPE` consumer is a pure
  dictionary lookup unaffected by new keys.
