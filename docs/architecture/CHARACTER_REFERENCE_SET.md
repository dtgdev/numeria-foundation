# Character Reference Set Foundation (v1.5.0)

v1.1.0 through v1.4.0 each taught Numeria what to create -- Style,
Character Appearance, Composition, and (in a first pivot toward
execution) an evaluable production contract for what got created.
This release continues that pivot. A `CharacterReferenceSet` bridges
Canon to reference-guided image generation: it says, in effect, "use
these already-published canonical images as the authoritative visual
references" -- structured pointers a reference-capable provider can
consume alongside a governed prompt, never prose describing what a
Character looks like (that stays `CharacterAppearance`'s job).

```
An ArtworkTake gets published, becoming Canon-legal media.
A CharacterReferenceSet points a governed role at that published take.
The resolver turns those pointers into checksummed, provider-ready references.
generate_take() resolves the active set automatically and hands references to the provider.
Every take generated this way records exactly which references it used.
```

## What "governed" means here

`CharacterReferenceSet` is a new Canon entity type (`NUM-CHARREF-######`,
`packages/numeria-forge/src/numeria_forge/domain/canon/prefixes.py`)
scoped per-Character, exactly like `CharacterAppearance`: one Character
may have several reference sets over time (a superseded set kept
around for history, still `CANON`), but at most one is ever the
Character's *active* set, tracked by an explicit `is_active` field
(mirroring `ArtworkQualityProfile`'s own `is_default` convention,
applied per-Character rather than Foundation-wide). Its governed
content is `references[]`, a list of `{role, artwork_take_id}`
pointers -- never raw image data, never a free-text description.
`role` is drawn from a closed vocabulary
(`numeria_forge.reference.vocabulary.REFERENCE_ROLES`): `front_portrait`,
`three_quarter_view`, `profile`, `full_body`, `expression_sheet`,
`costume_reference`, `accessory_detail`, `color_reference`. Only
`front_portrait` is required (`REQUIRED_REFERENCE_ROLES`) -- the
minimum authoritative visual reference the vision statement above
describes; every other role is optional enrichment.

The Canon Rule this release states most directly: **references must
point only to Published Artwork Takes -- never arbitrary uploaded
images.** This keeps Canon self-contained -- every visual reference
this Foundation ever hands to a provider was itself generated,
reviewed, and published through this Foundation's own pipeline. This
rule is enforced *structurally*, inside the resolver itself, not left
to opt-in governance warnings (see Resolver, below); a separate,
opt-in validator additionally flags the same problem for visibility
during authoring, before anyone tries to actually resolve or generate
against it.

Deliberately **not** a prompt-text ingredient, unlike every other Bible
this codebase has shipped so far: `numeria_forge.artwork.prompt`
carries a resolved reference set's id/version/references through onto
`ArtworkPrompt` *structurally*, but never folds any of it into
`.text`. The acceptance criterion this release is built against is
explicit -- "Prompt builder remains the only place that converts
governed specifications into text" -- and reference images are never
that; they stay structured data a reference-capable provider consumes
directly, exactly the same way `GenerationRequest.metadata` already
carries information a provider may or may not use without ever
becoming prompt prose.

## Resolver

`numeria_forge.reference.resolve_character_reference_set(reference_set_id,
*, canon)` (`packages/numeria-forge/src/numeria_forge/reference/
resolver.py`) is structurally distinct from every prior Bible resolver
in one important way: a `CharacterReferenceSet`'s own governed content
doesn't live entirely on the entity itself. Each `references[]` entry
is a pointer to a real `ArtworkTake` elsewhere in Canon, so resolution
also reads those `ArtworkTake` records and folds their own `image.
checksum`/`published` state into the resolved value. Raises
`ReferenceResolutionError` if: the entity doesn't exist or isn't a
`CharacterReferenceSet`; its `status` isn't `CANON`; `character.id` is
missing; `references` is empty; any one entry is missing `role`/
`artwork_take_id`; that `artwork_take_id` doesn't resolve to a real
`ArtworkTake`; that take isn't `published`; or that take has no
recorded `image.checksum` (a real, observed case in this Foundation --
takes generated before v1.4.0's checksum-provenance pipeline). None of
these are governance/vocabulary problems (an unrecognized `role`, a
duplicated role) -- those stay `CharacterReferenceSetValidator`'s job,
at WARNING severity, so a reference set still being assembled doesn't
become impossible to resolve.

`find_active_reference_set_for_character(character_id, *, canon)`
returns the one unambiguous `CANON` `CharacterReferenceSet` id with
`is_active: true` for that Character, or `None` if zero or more than
one exists -- mirroring `find_appearance_for_character()`'s own
per-Character scoping, with the added `is_active` gate so a Foundation
can keep a superseded-but-still-CANON set around for history without
it ever being ambiguously picked up as active.

## Provider integration

Two parallel provider interfaces exist in this codebase, and both were
extended:

- `ArtworkPrompt` (the object the legacy `ArtworkProvider.generate()`
  interface actually receives, and what `generate_take()` really
  calls) gained `reference_set_id`, `reference_version`, and
  `references: tuple[ResolvedReferenceAsset, ...]` fields.
  `build_portrait_prompt()` takes an optional `reference_set` argument
  and threads it onto these three fields -- structurally, never into
  `.text` (see above).
- `GenerationRequest` (the domain-neutral framework's own request
  object) gained `reference_assets: tuple[ReferenceAsset, ...]`
  (`numeria_forge.generation.reference.ReferenceAsset` -- role/asset_id/
  checksum/media_type/path, domain-neutral, mirrors `GenerationOutput`'s
  own shape). `_OpenAIArtworkLegacyBridge` is the real translation
  point between the two: it converts each `numeria_forge.reference.
  ResolvedReferenceAsset` into a `numeria_forge.generation.reference.
  ReferenceAsset` when building a `GenerationRequest`.
- `ProviderCapabilities` gained `supports_reference_images: bool =
  False`. Both shipped providers (`PlaceholderArtworkProvider`,
  `OpenAIArtworkProvider`) honestly report `False` today -- neither
  actually consumes reference images yet, they just don't error when
  handed them. A provider that doesn't support reference-guided
  generation simply never reads `GenerationRequest.reference_assets`;
  it stays an inert, always-optional field, the same "ignore what you
  don't recognize" contract `GenerationRequest.metadata` already has.

## Pipeline wiring

`generate_take()` (`packages/numeria-forge/src/numeria_forge/artwork/
pipeline.py`) gained an optional `reference_set_id` parameter.
`_resolve_optional_reference_set()` auto-resolves the Character's
active reference set (`find_active_reference_set_for_character()`)
when no explicit id is passed -- `None` if none exists, never an
error; generation must always be able to proceed even before any
Reference Set is registered, the same convention Style/Appearance/
Composition/Quality Profile auto-resolution already established. If a
reference set resolves, `build_portrait_prompt()` receives it and the
new take's `generation:` block records `reference_set_id`,
`reference_set_version`, and `reference_assets` (each entry's
`role`/`artwork_take_id`/`checksum`) -- conditionally, only when
actually resolved, so a Character with no reference set yet generates
byte-for-byte identical output to before this feature existed.
`generate_scene_take()` was deliberately left untouched -- reference
sets are Character-scoped by design, and a scene illustration can
involve several Characters at once (the same reasoning
`build_portrait_prompt()`'s own Appearance Bible integration already
established as portrait-only scope).

## Provenance

Every `ArtworkTake` generated while a Character has an active
Reference Set now carries, on its own `generation:` block:
`reference_set_id`, `reference_set_version`, and `reference_assets`
(the exact role/artwork_take_id/checksum triples that were resolved at
generation time) -- reproducible provenance, the same discipline every
prior provenance field in this pipeline (`style_bible_id`,
`appearance_id`, `composition_bible_id`, `prompt_checksum`,
`output_checksum`) already follows.

## Validator

`CharacterReferenceSetValidator` (`packages/numeria-forge/src/
numeria_forge/domain/canon/validation/character_reference_set.py`,
validator name `canon.reference-set.governance`) is WARNING-only,
opt-in (`default_enabled=False` -- today only one proof-of-concept
Reference Set exists in the real Foundation, and nothing here should be
build-blocking yet). Eight diagnostic codes: missing `name`
(`reference-set.missing-name`); an invalid or non-`CANON`-but-active
`is_active` (`reference-set.invalid-active`); more than one active
`CANON` set for the *same* Character (`reference-set.multiple-active`,
emitted once per conflicting entity -- scoped per-Character, unlike
`ArtworkQualityProfileValidator`'s own Foundation-wide
`quality-profile.multiple-defaults`, since a Foundation may have
several Characters each with their own independent ambiguity); a
duplicated role within one set (`reference-set.duplicate-role`); a
role outside the closed vocabulary (`reference-set.invalid-role`); a
missing required role (`reference-set.missing-required-role`); a
reference pointing at an `ArtworkTake` that exists but isn't published
(`reference-set.unpublished-reference`); and a reference pointing at
an id that doesn't resolve to a real `ArtworkTake` at all
(`reference-set.orphaned-reference` -- deliberately a different code
from the unpublished case, since "doesn't exist" and "exists but isn't
published yet" are different authoring problems worth surfacing
differently).

## Studio

**Character Appearance Studio** (`apps/studio/frontend/src/studios/
CharacterAppearanceStudio/`) gained a new section, not a new
top-level Studio page -- per the product framing that this release is
production execution riding alongside the Appearance Bible it
complements, not a new creative-specification surface.
`CharacterReferenceSetSection.tsx` renders below the existing
Appearance Bible detail view, scoped to the currently-selected
Appearance's `character_id`, and is built from the same shared
`components/bible/` primitives (`BibleMetadataPanel`,
`BibleResolvedSpecificationPanel`, `BibleDiagnosticsPanel`,
`BibleUsagePanel`) every prior Bible Studio already reuses, plus its
own local mini-rail (a filtered list of this Character's own reference
sets) and a repeatable role/take-picker row editor. The take picker
only ever offers published takes (`GET /api/character-reference-set/
published-takes?character_id=...`) -- the same Canon Rule the resolver
enforces, surfaced during authoring rather than only at resolution
time; a take with no recorded checksum is shown but flagged inline as
"can't resolve yet."

Backend: `apps/studio/backend/app/{models,services,routers}/
character_reference_set.py`, mirroring `character_appearance`'s own
shape (thin CRUD/preview layer over the resolver/validator, never a
second implementation of what "valid" or "resolved" means), plus two
reference-picker-specific reads a flat-fields Bible doesn't need:
`GET /api/character-reference-set/roles` (the closed vocabulary) and
`GET /api/character-reference-set/published-takes` (the Canon-legal
candidate pool, optionally filtered by `character_id`, resolving each
take's owning Character by reading its `Artwork` slot's own
`character.id` -- an `ArtworkTake` doesn't carry a Character pointer
directly).

## Proof of concept

Built against the real Detective Derivative Canon (not a scratch
copy). The Character's only previously-published take,
`NUM-ARTTAKE-000003`, predates v1.4.0's checksum-provenance pipeline
and has no recorded `image.checksum` -- confirmed unusable as a
reference by the resolver's own structural check. A fresh take,
`NUM-ARTTAKE-000016`, was generated for real through `generate_take()`
against `DeterministicRenderProvider`, approved, and published,
producing a real checksum. `NUM-CHARREF-000001` ("Detective
Derivative -- Canon Reference Set") was authored pointing
`front_portrait` at that take, `is_active: true`, then published to
`CANON`. `resolve_character_reference_set()` resolved it cleanly, and
`find_active_reference_set_for_character("NUM-CHR-000001", ...)`
correctly returned its id. A second take, `NUM-ARTTAKE-000017`, was
then generated with no explicit `reference_set_id` argument at all --
`generate_take()` auto-resolved the Character's active set and
recorded `reference_set_id: NUM-CHARREF-000001`,
`reference_set_version: "1.0"`, and the exact `front_portrait`
reference (role/artwork_take_id/checksum) on its own `generation:`
block, proving the end-to-end auto-resolution path works without any
manual wiring. `NUM-ARTTAKE-000017` was rejected afterward (reason:
"Reference-provenance proof-of-concept only") so `NUM-ARTTAKE-000016`
remains the Character's one published front-turnaround take --
avoiding an ambiguous double-publish on the same Artwork slot.
`CharacterReferenceSetValidator` produced zero diagnostics against the
real Canon in this state.

## Compiler and determinism

The real Foundation was compiled twice via `FoundationCompiler().compile()`
after this release's Canon and pipeline changes; both runs reported
`success: True`. All build artifacts were confirmed byte-identical
between the two runs except `reports/compile.json`'s own volatile
fields (`duration_seconds`, `compilation_id`, `compiled_at`) -- the
same accepted non-determinism every prior release's own Compiler Law
#1 verification already establishes; see `governance/COMPILER_LAWS.md`.

## Tests

- `packages/numeria-forge/tests/reference/test_resolver.py` -- field
  normalization, every structural rejection case (unknown id, wrong
  type, non-`CANON` status, missing character pointer, empty
  references, missing role/take id, nonexistent take, unpublished
  take, missing checksum), and `find_active_reference_set_for_character()`'s
  single-match/zero-match/ambiguous/inactive-is-ignored cases.
- `packages/numeria-forge/tests/domain/canon/validation/
  test_character_reference_set.py` -- all eight
  `CharacterReferenceSetValidator` diagnostic codes, including the
  per-Character (not Foundation-wide) `multiple-active` scoping,
  mirroring `test_artwork_quality_profile.py`'s own structure and
  shared `conftest.py` helpers.

Both suites were run functionally against the real implementation with
a minimal in-process harness (this sandbox has no PyPI network access,
so `pytest` itself isn't installed) -- all 25 tests passed.
