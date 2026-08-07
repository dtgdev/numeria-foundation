# Hero Identity

*v4.39.0 -- the permanent identity specification. Companions:
CHARACTER_PRESENCE.md (what a hero says), LIVING_WORLD.md (where a
hero lives), ASSISTED_STORY_DIRECTION.md (the targeted-write
contract this Studio reuses).*

## Principle: one identity, edited in one place

A hero's identity is the foundation every story, illustration, voice
line, animation, and lesson builds on. It is authored once, on the
Character, through the Hero Identity Studio -- never scattered across
studios, never duplicated downstream, never edited in raw YAML.

## The identity model

**Governed on Character (editable in the Identity tab):**

| Field | Notes |
|---|---|
| `title` | e.g. "The Direction Scout" |
| `role` | e.g. "Guardian of Direction and Magnitude" |
| `age_range` | governed vocabulary (below); NEW in v4.39.0 |
| `species` | free text; NEW in v4.39.0 |
| `galaxy` | validated against real Galaxy entities' slugs |
| `presence.motto` | the Guardian Motto (Presence model, v4.33.0) |

**Derived (displayed read-only, edited at the single source):**
Primary Mathematical Concept (`REPRESENTED_BY` Concept -> Character),
Home (Location `guardian`/`primary_resident`, v4.34.0), Status
(Canon lifecycle). Duplicating these onto the Character would create
a second source of truth -- the exact disease this Studio cures.

**Not editable here, deliberately:** Name (renames touch directory
names and every reference -- a migration operation, not a form
field); Appearance (hair/eyes/clothing/palette live in the Character
Appearance Studio -- Identity answers *who*, Appearance answers *what
they look like*); Constellation (no governed per-hero field exists).

## The Age Range vocabulary (governed)

Toddler (2–4) · Young Child (5–7) · Child (8–10) · Preteen (11–12) ·
Teen (13–17) · Young Adult · Adult · Senior

Served by `GET /api/characters/identity/vocabulary` (the source the
editor renders); mirrored by `HeroIdentityValidator`. Free text is
rejected at write time.

## Editing workflow

Identity tab -> edit fields -> Save -> each changed field goes
through `POST /api/characters/{id}/identity` -- deterministic
validation (vocabulary membership, real-Galaxy check, bounded
non-empty text) gates the write; a write touches only the named
field; failures return diagnostics and write nothing. Changing Age
Range shows an informational impact notice; **nothing regenerates
automatically** -- existing artwork/voice/animation stay untouched
until explicitly regenerated. Provenance is git history (the
standing Canon-audit/timestamp gap applies here as everywhere).

## Downstream consumers

- **Story Architect (wired now):** the hero's governed age_range
  flows into the blueprint context automatically with the
  instruction to write age-appropriate dialogue/behavior and never
  restate the age.
- **Artwork / Voice / Animation / Reader (documented consumers):**
  each resolves `age_range` from the Character when its prompt/
  presentation contract next changes; none may store a duplicate
  age field. That rule is this document's contract.

## Validation

`HeroIdentityValidator` (`canon.hero-identity`, opt-in, WARNING, 6
codes): missing title/role/age_range, out-of-vocabulary age_range,
no REPRESENTED_BY concept, no Location home. Unlike other creative
validators it does NOT ship green: age_range is new and unauthored,
so the current findings (38: 19 missing age ranges, 2 titles, 14
homes, 3 concepts) are the honest authoring backlog. Migration rule:
missing values stay missing until a human authors them -- **no
guessed values, ever.**
