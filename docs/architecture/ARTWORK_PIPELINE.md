# Artwork Pipeline Foundation (v0.52.0)

## What this is

Every real Character in the Canon has an `artwork_prompt` field --
real, hand-authored prose describing what the character should look
like -- but nothing in the Canon has ever recorded whether that prompt
has actually been turned into art, whether the art is approved, or
which piece of art (if any) is the character's current, presentable
visual identity. Character Studio's hero header has shown initials
(`DD`, `CR`, ...) since v0.15.0 because there was never anywhere for
a real image to come from.

This release is explicitly the foundation, not image generation
itself: a canonical `Artwork` entity type, one record per piece of
character art, with real approval/provenance tracking and a Character
Studio gallery -- so that when image generation is wired up in a later
round, there's already a Canon-first place for it to write records
into, following the exact "Canon-first discipline" every other Studio
surface in this project already follows (Production Planning Canon
before Production Planning Studio, Scene Production Cards before
Scene Explorer).

## The `Artwork` entity type

One record per piece of character art. Fields:

- `character` -- pointer to the Character this art belongs to
  (`{id: ...}`, the same lightweight shape `Shot`'s `scene` field
  already uses).
- `category` -- one of `turnaround`, `expression`, `pose`, `palette`,
  `costume`, `prop`. Not an enum enforced by the schema layer (no
  Canon entity type enforces enum values today -- `Asset.asset_type`
  and `Sequence`'s own fields are free strings too), but the six
  values above are the ones the release brief named and the ones the
  proof-of-concept content below actually uses, one of each.
- `approval_status` -- `draft` or `approved`. Deliberately a separate
  field from the Canon-lifecycle `status` every entity already has
  (which stays `CANON` the way every other entity's does) --
  `approval_status` tracks whether *this specific piece of art* is
  ready to represent the character, not whether the record itself is
  canon.
- `portrait_slot` (bool, optional, default false) -- marks this record
  as the character's current, presentable visual identity.
  Independent of `category`: a portrait is most naturally a `pose`
  shot, but the schema doesn't force that -- a `turnaround` or
  `expression` record can just as validly be the portrait.
- `source_prompt` -- the prompt this art was made from (usually
  derived from, but not required to be identical to, the character's
  own `artwork_prompt`).
- `generation_metadata` (dict, optional) -- model/seed/generator
  fields, for whenever this pipeline is actually wired to a generator.
  Empty for every real record today, honestly: this release is the
  Canon foundation, not image generation, so every proof-of-concept
  record below is hand-authored, not machine-generated.
- `supersedes` (optional `{id: ...}` pointer to another Artwork) --
  version/provenance chaining. A revised, approved piece of art can
  point back at the draft it replaced.
- `image_path`, `notes` -- optional. `image_path` is empty for every
  real record today, for the same reason `generation_metadata` is.

Required: `id`, `name`, `type`, `status`, `version`, `slug`,
`character`, `category`, `approval_status`. Brand-new type, no legacy
entities to migrate, so (same as `Realm`/`Shot`/`Page`/`Asset`/
`Sequence` before it) it requires `slug` from day one rather than
falling back to the graduated enforcement the ~90 pre-Canon-Law-#1
entities still rely on.

Registered in `packages/numeria-forge/src/numeria_forge/domain/canon/
prefixes.py`: prefix `NUM-ARTWORK` (the existing `Artifact` type
already owns `NUM-ART` -- a narrative in-world object like a magic
sword, a completely different concept from a visual-identity record,
so it needed its own prefix rather than colliding).

## `HAS_ARTWORK`

Registered in `knowledge/ontology/relationship-types.yaml`:
`Character -> Artwork`, category `production`. Dual-modeled the same
way `HAS_SHOT`/`HAS_PAGE` are for Production Planning Canon -- the
embedded `character` pointer field on Artwork *and* a separate
`HAS_ARTWORK` relationship entity for graph traversal. Every real
Studio/compiler consumer of a character's Artwork gallery walks the
graph edge, not the embedded field directly, so both halves need to be
authored for a record to actually show up anywhere.

## `ArtworkValidator`

`packages/numeria-forge/src/numeria_forge/domain/canon/validation/
artwork.py`, following `ProductionPlanningValidator`'s exact shape.
Three checks:

1. **Orphan check.** An Artwork with a `character` field but no
   `HAS_ARTWORK` edge behind it would render fine directly but never
   surface in a Character-outward gallery walk -- the same dual-model
   gap `ProductionPlanningValidator` closes for Shot/Page.
2. **Unapproved portrait.** `portrait_slot: true` on a `draft` record
   is flagged -- a character's live portrait should be approved art,
   not an unreviewed draft.
3. **Ambiguous portrait.** More than one `approved` + `portrait_slot:
   true` record for the same character is flagged -- exactly one
   should be "the" portrait Character Studio resolves to.

All three are `WARNING`, not `ERROR`, and the validator is registered
`default_enabled=False` in `CanonValidatorRegistry` -- the same
opt-in-until-content-matures precedent `ProductionPlanningValidator`
and `IllustrationValidator` both set. Today only 3 of 19 real
characters have any Artwork at all; treating a gap as build-blocking
would fail `forge compile` against the real Foundation immediately.

## Compiler wiring

`GenerateMissingAssetsStage` (`compiler/stages/
generate_missing_assets.py`):

- Artwork stays in the default `"canon"` bucket -- no new
  `TYPE_DIRECTORY_BY_ENTITY_TYPE` entry needed, since
  `canon/artwork/<id>-<slug>/` is already a clean, non-redundant path.
- A new `artwork_record` artifact (`ARTWORK_RECORD.md.j2`, registered
  in `domain/artifacts/builtin.py`, present in both the packaged and
  runtime `templates/` copies) renders each Artwork's identity,
  resolved Character, source prompt, generation metadata, provenance,
  and notes.
- `_entity_view`'s Character branch gained a resolved `artworks` tuple
  (via `query.related(entity.id, "HAS_ARTWORK")`, sorted by id for
  determinism), and `CHARACTER_CARD.md.j2` gained an "Artwork Gallery"
  section listing each resolved record (name, category,
  approval_status, a ★ marker for the portrait) -- or, when the list
  is empty, an honest fallback: *"No approved or draft artwork
  recorded in the Canon yet -- this character's visual identity still
  falls back to initials in Studio."* This is the "safe fallback when
  no approved artwork exists" the release brief asked for, verified
  directly against 16 of the 19 real characters that have no Artwork
  yet.

## Proof-of-concept content

Three characters, chosen for real variety rather than uniform
coverage: **Detective Derivative** (the protagonist, richest existing
data), **Captain Chain Rule** (the one demo-era character with a
literal `power` field), and **Lady Limit** (a second book's
protagonist). Eight real `Artwork` records total, in
`knowledge/artwork/`, with matching `HAS_ARTWORK` relationship
entities in `knowledge/relationships/`:

| Character | Records |
| --- | --- |
| Detective Derivative | `turnaround` (approved, portrait), `expression` (draft), `pose` (draft), `expression` (approved revision, `supersedes` the draft) |
| Captain Chain Rule | `costume` (approved, portrait), `palette` (draft) |
| Lady Limit | `expression` (approved, portrait), `prop` (draft) |

All six named categories appear at least once across the set. The
`supersedes` chain (Detective Derivative's revised expression sheet
pointing back at the draft it replaced) proves the version/provenance
bullet with a real example, not just a schema field nobody exercises.
The other 16 characters deliberately have zero Artwork records --
proving the safe-fallback path against real data rather than a
synthetic empty case.

## Character Studio wiring

`characterProfile.ts` gained `getCharacterArtworks` (resolves
`HAS_ARTWORK`, Character -> Artwork, from the character's own 1-hop
`neighborData` -- the same shape `getStoryAppearances` already uses
for `FEATURES_CHARACTER`, just with the character as the edge's
*source* instead of its *target*) and `resolvePortraitArtwork` (the
one `approved` + `portrait_slot: true` record, if any).

`HeroBanner.tsx`: an approved portrait's `image_path` now takes
priority over the character's legacy `portrait_path` field for the
hero image. Neither is populated for any real character yet, so the
initials placeholder still renders today -- but a new status line
underneath it is now honest about *why*: "Portrait approved (...) --
artwork pending" when an approved portrait record exists but has no
image yet, or "No approved portrait artwork yet" when it doesn't. A
fifth header stat, "Artwork Records", was added alongside the four
v0.51.0 introduced, linking to the new gallery section.

`CharacterStudio.tsx`: a new "Artwork Gallery" card lists every
resolved Artwork record for the selected character -- name, a
"Portrait" badge where applicable, an approved/draft badge, and a
category badge -- or an honest empty state when none exist yet.

## Verification

Same sandbox constraints as every round this session: no network,
neither `.venv` is usable, `numeria_forge` has no `pydantic`
dependency and runs directly via `PYTHONPATH=src` against the system
Python. What was verified directly:

- **A real `FoundationCompiler().compile()` run** against this actual
  repository, twice in a row for a determinism check: all 530 files
  under `build/` were byte-identical between the two runs except
  `build/reports/compile.json`, whose only difference was
  `duration_seconds` (a timing field, not content) -- Compiler Law #1
  holds for every new Artwork/Character-gallery artifact this release
  adds.
- **`ArtworkValidator` run directly against the real Canon**: 0
  diagnostics across the 8 real Artwork records and 8 `HAS_ARTWORK`
  edges -- every record is correctly parented, every portrait is
  approved, and no character has more than one.
- **Six new unit tests** (`tests/domain/canon/validation/
  test_artwork.py`, mirroring `test_production_planning.py`'s
  structure exactly): orphan-with-edge produces nothing, orphan
  -without-edge warns, draft-portrait-slot warns, approved-portrait-
  slot is clean, two-approved-portraits-for-one-character is flagged
  ambiguous, a non-portrait draft record is never flagged for
  approval. All 6 pass, run directly (no `pytest` binary in this
  sandbox -- executed as plain functions the same way every prior
  round's tests were verified here).
- **A standalone Python cross-check** of the frontend's portrait-
  resolution logic against the real YAML (not just the compiler's
  Jinja rendering): for each of the 3 characters with Artwork, exactly
  one portrait resolves (`NUM-ARTWORK-000001`, `000004`, `000006`
  respectively); the other 16 characters correctly resolve to "none"
  (initials fallback).
- **`tsc -b` (this project's own typecheck step) passes clean, exit
  0** against the real project `tsconfig` -- `characterProfile.ts`'s
  new exports, `HeroBanner.tsx`'s new props, and `CharacterStudio.tsx`'s
  new gallery card all typecheck together. (`vite build`/`oxlint`
  remain blocked on the same pre-existing, unrelated native-binary
  sandbox issue documented since v0.29.0.)

## What's deferred

- **Actual image generation.** Explicitly out of scope per the release
  brief. `generation_metadata`/`image_path` exist on the schema and
  are exercised by nothing real yet -- the next natural round.
- **Authoring Artwork from Studio.** This release is read-only against
  the live Canon-authoring graph, same as every other Studio surface
  before writes were added for it (Character/Concept/Scene creators
  came in v0.30.0, well after their read-only display existed).
- **Populating Artwork for the other 16 characters.** Real,
  separate content-authoring work, same "scoped core first" precedent
  every prior round in this project has followed.
- **Enum enforcement for `category`.** No Canon entity type enforces
  field-level enums today; adding that would be a schema-validator
  capability affecting every entity type, not something specific to
  Artwork.


## Coverage completion (content-only, no version tag)

The "Populating Artwork for the other 16 characters" item above is
closed, with two characters already counted as done before this pass:
Lady Limit and Captain Chain Rule already had an approved,
`portrait_slot: true` record each from earlier content rounds. The
remaining 16 characters now each have one `category: turnaround`,
`approval_status: approved`, `portrait_slot: true` record --
`resolvePortraitArtwork`'s "exactly one qualifying record per
character" assumption is confirmed true for all 19 real characters.

Every one of these 16 records reuses that character's own
already-authored `artwork_prompt` field verbatim as `source_prompt` --
15 of the 19 real characters had that field written during the
Character Canon epic and never converted into an actual `Artwork`
entity; this pass is that conversion, not new visual invention. The 4
characters without one (Delta, Function, Variable, Constant) got a
freshly authored `artwork_prompt` first (see the matching note in
`VOICE_CANON.md`), then the same conversion.

Pure content authoring: no schema change, no new validator, no
compiler change. Not tagged as a version release, matching the
"Character Canon" content epic's own precedent (plain descriptive
commit, no `vX.Y.0` tag) rather than the feature-release convention
every `vX.Y.0` entry in this doc otherwise follows.
