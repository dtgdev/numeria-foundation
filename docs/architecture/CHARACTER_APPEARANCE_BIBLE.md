# Character Appearance Bible (v1.2.0)

v1.1.0 taught Numeria a governed **Style Bible** -- the shared visual
language every artwork request now draws from. This release adds its
per-character counterpart: a governed **Character Appearance Bible**
that locks down what a specific character actually looks like --
hair, eyes, face shape, build, height, skin tone, smile, an allowed
expression range, and optional accessories/forbidden traits -- so a
Character's portrait generation stays visually consistent across every
take, provider, and regeneration, the same way the Style Bible keeps
the *rendering style* consistent across every character.

## What "governed" means here

`CharacterAppearance` is a new Canon entity type (`NUM-APPEAR-######`,
`packages/numeria-forge/src/numeria_forge/domain/canon/prefixes.py`)
with `slug` required from day one (Canon Law #1) and a fixed set of
governed fields: `character` (a pointer to the `Character` this record
describes), `hair`, `eyes`, `face_shape`, `build`, `height`,
`skin_tone`, `smile`, and `expression_range` (a non-empty list of
allowed expressions), plus the optional enrichment fields
`accessories`, `forbidden`, and `description`. Unlike the Style
Bible's four closed-vocabulary fields, only `height` has a closed
vocabulary here (`numeria_forge.appearance.vocabulary.
SUPPORTED_HEIGHT_CATEGORIES` -- `child`, `teen`, `young-adult`,
`adult`, `elder`); `hair`/`eyes`/`face_shape`/`build`/`skin_tone`/
`smile` are deliberately open freeform text, since character
appearance vocabulary is far more varied than a fixed rendering-style
palette. Exactly one proof-of-concept record exists today,
`NUM-APPEAR-000001` ("Detective Derivative -- Appearance Bible"),
status `CANON`, at
`knowledge/character-appearances/NUM-APPEAR-000001-detective-derivative-appearance/`.

`numeria_forge.appearance.resolve_character_appearance(appearance_id,
*, canon)` (`packages/numeria-forge/src/numeria_forge/appearance/
resolver.py`) is the one place a `CharacterAppearance` record ever
becomes a `ResolvedAppearance` -- normalized, immutable, and with no
provider-specific logic anywhere in it. It mirrors
`resolve_style_bible()`'s own structural-only gate: it raises
`AppearanceResolutionError` on a structural problem (entity missing,
wrong type, non-`CANON` status, a missing `character` pointer, or any
required governed field completely empty, including an empty
`expression_range`) since it must stay usable mid-authoring; it never
rejects a value on vocabulary grounds -- that's a separate, WARNING-
severity concern (see Validation below).
`numeria_forge.appearance.find_appearance_for_character(character_id,
*, canon)` returns the single unambiguous `CANON` `CharacterAppearance`
for that character if exactly one exists, and `None` otherwise -- the
per-Character analog of `default_style_bible_id()`, satisfying
"portrait generation is driven by a governed Appearance Bible by
default" without requiring every caller to opt in explicitly, while
staying byte-for-byte backward compatible for any Character with zero
or multiple (ambiguous) Appearance Bibles.

## Prompt construction stays deterministic, and portrait-only

`numeria_forge.artwork.prompt`'s `build_portrait_prompt()` gained an
optional `appearance: ResolvedAppearance | None = None` parameter. When
given, a new `_appearance_clause()` helper appends one deterministic
sentence built only from named `ResolvedAppearance` fields (never free
text) to the prompt's `text`, folded in after the style clause when
both are present, and the prompt records
`appearance_id`/`appearance_version` for provenance. The version
ladder is: `appearance` given -> `PROMPT_BUILDER_VERSION_WITH_APPEARANCE`
("1.2"), regardless of whether `style` is also given; else `style`
given -> `PROMPT_BUILDER_VERSION_WITH_STYLE` ("1.1"); else the base
`PROMPT_BUILDER_VERSION` ("1.0"). When `appearance` is omitted, the
prompt is byte-identical to what it would have been before this
release -- proven by a regression test
(`packages/numeria-forge/tests/artwork/test_prompt.py`) rather than
just asserted.

`build_scene_prompt()` is deliberately **unchanged** by this release --
appearance folding is portrait-only. A Scene can involve multiple
characters at once, so there is no single `ResolvedAppearance` a scene
prompt could fold in without ambiguity; that remains out of scope
until a multi-character appearance model exists.

`numeria_forge.artwork.pipeline`'s `generate_take()` gained an optional
`appearance_id: str | None = None` parameter and a
`_resolve_optional_appearance()` helper: when no id is passed, the
helper calls `find_appearance_for_character()` against the take's own
Character on the caller's already-loaded `Canon`, so a character's
first (and, so far, only) `CANON` Appearance Bible is used
automatically. The resolved appearance is threaded into the prompt
builder and, when present, recorded onto the take's own
`entity_data["generation"]["appearance_id"]`/`["appearance_version"]`
-- exactly the same provenance discipline this pipeline already
applies to `seed`/`prompt_version`/`style_bible_id`. When no appearance
resolves, the take's `generation` block is shaped exactly as it was
before this release. `generate_scene_take()` is unchanged, matching
`build_scene_prompt()`'s own scope boundary above.

## Validation

`CharacterAppearanceValidator`
(`domain/canon/validation/character_appearance.py`) is a new,
WARNING-only, **opt-in** (`default_enabled=False`) validator
registered right after `StyleBibleValidator`'s own registration in
`domain/canon/validation/registry.py`'s default registry -- the same
"resolver enforces the floor, validator warns about quality" split
`StyleBibleValidator` draws for its own entity type, and the same
"opt-in until more real content exists" convention every brand-new
entity type in this project has followed. It flags: a missing governed
field (`canon.character-appearance.missing-governed-field`), a
`height` value outside `SUPPORTED_HEIGHT_CATEGORIES`
(`canon.character-appearance.unrecognized-height`), and a duplicated
(case-insensitive) entry within `accessories` or `forbidden`
(`canon.character-appearance.duplicate-list-entry`).

## Character Appearance Studio

A new Studio page
(`apps/studio/frontend/src/studios/CharacterAppearanceStudio/`, routed
at `character-appearance`, sitting in the nav grouped with the other
media Studios) backed by a new `/api/character-appearance` router
(`apps/studio/backend/app/routers/character_appearance.py`,
`.../services/character_appearance_service.py`,
`.../models/character_appearance.py`). It reuses the same shared Bible
layout the Artwork Style Studio was refactored onto this release
(`apps/studio/frontend/src/components/bible/` -- `BibleRail`,
`BibleMetadataPanel`, `BibleResolvedSpecificationPanel`,
`BibleDiagnosticsPanel`, `BibleUsagePanel`), so both Bible-type Studios
share one Metadata / Governed Fields / Resolved Specification /
Diagnostics / Usage layout instead of two hand-rolled ones. It
supports the same four capabilities as the Artwork Style Studio:

- **Browse** -- `GET /appearances` lists every `CharacterAppearance`,
  and `GET /characters` lists every `Character` so the create form can
  offer a picker instead of requiring a raw entity id.
- **Edit governed fields** -- `POST`/`PATCH /appearances[/{id}]`
  create a `DRAFT` record or update an existing one's governed fields,
  using the same `next_entity_id()`/`write_entity()` helpers every
  other Studio-authored Canon type in this project uses.
- **Preview resolved appearance** -- `GET /appearances/{id}` calls the
  exact same `resolve_character_appearance()` the artwork pipeline
  itself calls, so Studio and the real pipeline can never disagree
  about what an Appearance Bible resolves to; the response carries
  either the resolved spec or the resolver's own structural error
  message.
- **Validate required fields** -- the same response also runs
  `CharacterAppearanceValidator` against the record and surfaces its
  warnings, independent of whether the record resolves cleanly.
- A `POST /appearances/{id}/publish` endpoint flips `status` to
  `CANON`, the gate `resolve_character_appearance()` itself enforces.
- A **Usage** panel scans `ArtworkTake` records for
  `generation.appearance_id` matches, the same real-data usage
  tracking `StyleBibleUsageItem` added to the Artwork Style Studio this
  release.

## Out of scope

Image editing, reference image uploads, multi-character scene
appearance resolution, appearance versioning/history UI beyond the
existing publish gate, and any provider-specific prompt hacks are all
untouched by this release -- consistent with the Style Bible's own
scope boundary.

## Verification

- `tsc -b --noEmit` across `apps/studio/frontend` -- clean, including
  the `ArtworkStyleStudio.tsx` refactor onto the shared Bible
  components.
- `ast.parse` / direct import of every new/modified backend and
  package Python module -- clean (`pydantic`/`fastapi` aren't
  installed in this sandbox, so the new backend service's
  list/get/create/update/publish logic and the resolver/prompt-builder
  logic were additionally exercised directly against a scratch copy of
  the real Canon).
- A real `FoundationCompiler().compile()` run against this repository
  -- 0 errors, `entity_counts["CharacterAppearance"] == 1`. Run twice
  back to back: identical `entity_counts` and an identical diagnostic
  set both times (Compiler Law #1).
- A real end-to-end pipeline proof on a scratch Canon copy:
  `generate_take()` produced a take with
  `generation.style_bible_id="NUM-STYLE-000001"`,
  `generation.appearance_id="NUM-APPEAR-000001"`,
  `generation.appearance_version="1.0"`, and
  `generation.prompt_version="1.2"`, with the prompt text carrying
  both the style clause and the appearance clause.
- `resolve_character_appearance()` against the real
  `NUM-APPEAR-000001` record resolves cleanly with zero
  `CharacterAppearanceValidator` warnings.
- `packages/numeria-forge/tests/appearance/test_resolver.py` (11
  tests: field normalization, every structural-error path, and all
  three `find_appearance_for_character()` outcomes),
  `tests/domain/canon/validation/test_character_appearance.py` (5
  tests: clean record, missing field, unrecognized height, duplicate
  accessory, duplicate forbidden entry), and 4 new tests appended to
  `tests/artwork/test_prompt.py` (appearance-none byte-identity,
  governed-field folding, appearance-without-style still versioning
  1.2, and determinism) are the permanent, CI-ready pytest suite for
  this release. pytest isn't installed in this sandbox, matching this
  project's own established constraint for every prior release, so all
  29 assertions across the two new test files plus all 9 functions in
  the extended `test_prompt.py` were additionally executed directly
  (not via pytest) against the real resolver/validator/prompt-builder
  code, confirming every assertion holds.

## Definition of done

v1.2.0 is complete: every portrait-category artwork generation request
is driven by a governed Character Appearance Bible stored in the Canon
(via automatic default resolution once one `CANON` Appearance Bible
exists for that character), appearance and style compose additively in
the shared prompt builder without either depending on the other, scene
generation remains untouched by design, and the new Character
Appearance Studio governs authoring through the same Metadata /
Governed Fields / Resolved Specification / Diagnostics / Usage layout
the Artwork Style Studio uses -- one shared Bible-authoring experience
across both governed entity types.
