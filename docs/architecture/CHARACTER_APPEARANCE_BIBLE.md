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
## v1.6.8 -- Character Diversity Attributes + the Character Identity Lock Rule

Numeria's design principle is that **Character identity is immutable
and diversity happens through new Characters** -- this release makes
that inclusive by construction rather than by afterthought, by
extending the existing `CharacterAppearance` entity (a minor release,
not a new Canon type) with two purely additive, optional blocks.

### `diversity_attributes`

An optional nested block on `CharacterAppearance`:

```yaml
diversity_attributes:
  hair_texture: "coily"        # closed vocabulary
  body_type: "athletic"        # closed vocabulary
  disability_traits: ["wheelchair user"]     # freeform list
  cultural_signifiers: ["hijab"]             # freeform list
```

`hair_texture` and `body_type` are governed by a new
`DIVERSITY_ATTRIBUTE_VOCABULARY` table in
`numeria_forge.appearance.vocabulary` -- `hair_texture` accepts
`straight`/`wavy`/`curly`/`coily`/`locs`/`bald`; `body_type` accepts
`slim`/`athletic`/`average`/`curvy`/`stocky`/`plus-size`. These stay
closed because both are small, recognizable categories, the same
reasoning `SUPPORTED_HEIGHT_CATEGORIES` already applies to `height`.
`disability_traits` and `cultural_signifiers` are deliberately
**freeform** lists, not enums -- lived experience of disability and
cultural dress is too varied and too personal to reduce to a fixed,
potentially stereotyping vocabulary, so authors describe them in their
own words, the same way `accessories`/`forbidden` already work.

`ResolvedAppearance` gained a new optional `diversity:
ResolvedDiversityAttributes | None` field (`None` when the block is
absent or every sub-field is empty, keeping every pre-v1.6.8
Appearance Bible byte-for-byte backward compatible).
`APPEARANCE_RESOLVER_VERSION` moved `"1.0"` -> `"1.1"` to reflect the
resolver's own new normalization shape. `_appearance_clause()` in
`numeria_forge.artwork.prompt` folds a populated `diversity` block
into one additional trailing sentence in the portrait prompt (e.g.
*"Coily hair texture; athletic body type; represents wheelchair user;
wears hijab."*) -- when `diversity` is `None`, the generated prompt
text is byte-identical to what it would have been before this
release. `CharacterAppearanceValidator` gained matching WARNING checks:
an unrecognized `hair_texture`/`body_type`
(`canon.character-appearance.unrecognized-diversity-value`) and
duplicate entries within `disability_traits`/`cultural_signifiers`
(reusing the existing `canon.character-appearance.duplicate-list-entry`
code).

### The Character Identity Lock Rule

> Once a Character is published, any change to identity-defining
> appearance attributes (skin tone, facial structure, hair texture,
> signature hairstyle, or other core visual traits) requires creating
> a new Character or a formal Canon revision. Routine regeneration
> must reproduce the published identity exactly.

Enforced with a single checksum function so the two enforcement points
below can never quietly diverge:
`numeria_forge.appearance.identity_lock.compute_identity_checksum(data)`
hashes (sha256, over a `sort_keys=True` canonical JSON snapshot) a
fixed set of **identity-defining** fields --
`hair`/`eyes`/`face_shape`/`skin_tone`/`height` from the original
governed fields, plus `diversity_attributes.hair_texture`/
`diversity_attributes.body_type` from this release. Deliberately
narrower than every governed field: `build`/`smile`/`expression_range`/
`accessories`/`forbidden`/`description` describe how a Character is
posed or dressed in one take, not who they structurally are, so they
stay outside the lock.

- **Hard enforcement** -- `numeria_forge.artwork.pipeline.publish_take()`.
  The first time a take built from a `CharacterAppearance` (i.e.
  `generation.appearance_id` is present) publishes, the Appearance Bible
  is auto-locked: a new `identity_lock` block (`locked: true`,
  `checksum`, `locked_at`, `locked_by_take_id`) is written by a new
  `_rewrite_entity()` helper (a generalization of the existing
  `_rewrite_take()` to any Canon entity). Every later publish of a take
  built from an already-locked Appearance Bible recomputes the checksum
  and compares it; on a mismatch, `publish_take()` raises
  `ArtworkPipelineError` and the publish is blocked, naming the
  violating take and field categories in the error message. Studio
  never writes `identity_lock` -- it is machine-written only, by this
  one pipeline function.
- **Advisory enforcement** -- a new opt-in (`default_enabled=False`)
  `CharacterIdentityLockValidator`
  (`domain/canon/validation/character_identity_lock.py`,
  `canon.character-appearance.identity-lock-violation`) flags any
  *locked* `CharacterAppearance` whose current checksum no longer
  matches its recorded one, surfacing drift on every `forge validate`
  run even without a new take being published. It is the one
  **ERROR**-severity validator in this entity's family (every other
  `CharacterAppearance`/diversity check stays WARNING) -- matching how
  seriously the Character Identity Lock Rule treats Numeria's IP.

No migration is required -- both blocks are purely additive Canon
fields, and every pre-v1.6.8 `CharacterAppearance` (including
`NUM-APPEAR-000001`) continues to resolve, validate, and prompt exactly
as before.

### Character Appearance Studio

`CharacterAppearanceStudio.tsx` gained a new "Diversity Attributes"
form section (closed `<select>`s for `hair_texture`/`body_type`,
sourced from a new `GET /api/character-appearance/vocabulary`
endpoint mirroring `CompositionBibleStudio`'s own `/vocabulary` route;
comma-separated free-text inputs for `disability_traits`/
`cultural_signifiers`) directly below the existing governed-fields
form, and the Metadata panel now surfaces a read-only "Identity Lock"
row (*"Locked -- reproduced by take NUM-ARTTAKE-######"*) once an
Appearance Bible has been locked. Studio can freely edit an unlocked
Appearance Bible's diversity attributes; once `identity_lock.locked`
is `true`, further identity-defining edits are still accepted by
Studio's own governed-field form (Studio never enforces the lock
itself) but will be caught the next time a take is published, per the
hard-enforcement path above.

### Proof-of-concept content

A second real `CharacterAppearance` record,
`NUM-APPEAR-000002` ("Professor Probability -- Appearance Bible",
`knowledge/character-appearances/
NUM-APPEAR-000002-professor-probability-appearance/`), is the first
Appearance Bible in the Foundation to carry a `diversity_attributes`
block: `hair_texture: locs`, `body_type: average`,
`disability_traits: ["hearing aid"]`,
`cultural_signifiers: ["gele headwrap"]`. Chosen deliberately as a
*new* Character (Professor Probability, `NUM-CHR-000015`) that
previously had no Appearance Bible at all, rather than modifying the
existing, already-canonical `NUM-APPEAR-000001` -- exactly the
"diversity happens through new Characters" principle this release
exists to serve.

### Verification

- `resolve_character_appearance("NUM-APPEAR-000002", canon=canon)`
  against the real Canon resolves cleanly, with `resolved.diversity ==
  ResolvedDiversityAttributes(hair_texture='locs', body_type='average',
  disability_traits=('hearing aid',), cultural_signifiers=('gele
  headwrap',))`.
- `_appearance_clause()` against that resolved appearance produces the
  expected trailing sentence, folded in after the existing governed-
  field sentences: `"...Locs hair texture; average body type;
  represents hearing aid; wears gele headwrap."`
- `CharacterAppearanceValidator` and `CharacterIdentityLockValidator`
  both produce zero diagnostics against the real Canon, including the
  new record.
- A real `FoundationCompiler().compile()` run against this repository
  -- 0 errors, warning count moves from the documented 77-warning
  baseline to 78, entirely accounted for by one new
  `canon.semantics.orphaned-entity` warning on `NUM-APPEAR-000002`
  itself -- the same pre-existing warning `NUM-APPEAR-000001` has
  always carried (a `CharacterAppearance` is referenced by its
  `character` id-only pointer, not by a `Relationship` entity, so the
  orphan detector flags every Appearance Bible the same way; not a
  regression).
- `tsc -b --noEmit` across `apps/studio/frontend` -- clean, including
  the new Diversity Attributes form section and Identity Lock metadata
  row.
- The Identity Lock Rule's hard-enforcement mechanism itself
  (`publish_take()`'s auto-lock-then-verify checksum logic,
  independent of which fields feed the checksum) was already proven
  end-to-end on a `/tmp` scratch copy of the real Canon in this same
  release cycle: first publish of a take built from
  `NUM-APPEAR-000001` auto-locked it; a second publish of a different,
  unmodified take left the lock untouched; directly mutating the
  locked Appearance's `hair` field on disk and re-publishing correctly
  raised `ArtworkPipelineError` naming the violated identity fields.
  `compute_identity_checksum()` was additionally confirmed to fold in
  `diversity_attributes.hair_texture`/`body_type` for the new
  `NUM-APPEAR-000002` record specifically.

### Definition of done

v1.6.8 is complete: `CharacterAppearance` supports optional,
inclusive `diversity_attributes` with a governed vocabulary for
`hair_texture`/`body_type` and freeform lists for
`disability_traits`/`cultural_signifiers`; diversity attributes fold
into portrait prompts exactly like every other governed field; the
Character Identity Lock Rule is enforced both hard (blocking a
publish on identity drift) and advisory (flagging drift on any
`forge validate` run) from the exact same checksum function; the
Character Appearance Studio authors both new blocks through the same
shared Bible layout; and a real, second Appearance Bible
(`NUM-APPEAR-000002`, for a new Character) proves the whole path
end-to-end with zero regression to the pre-existing
`NUM-APPEAR-000001` record or any other Canon content.

v1.8.0 ("Character Appearance Approval & Publishing Workflow") builds
the `Draft -> Approve -> CANON` lifecycle this doc's records had never
needed until more than one Appearance Bible per Character was
possible: see `docs/architecture/CHARACTER_APPEARANCE_APPROVAL_WORKFLOW.md`.

## v1.9.0 -- Character Diversity Attributes (extension)

Real product feedback asked for a much richer set of governed
appearance options -- skin tone, eye color/shape, hair color/texture/
style/length, facial features (nose profile, lips, jaw shape,
cheekbones), freckles, facial hair, body type, height category, and
age range -- so authors can build a visibly diverse cast of *new*
Characters from day one, while every existing design principle from
v1.6.8 stays exactly as strict: Character identity is still immutable
once published, diversity still only ever happens through new
Characters (never regional variants or alternate versions of an
existing one), and this is still a minor release because it only
extends the existing `CharacterAppearance` entity, never introduces a
new Canon type.

### Reconciling the request against the existing schema

The request's own YAML sketched a new nested `appearance:` block.
Extending the actual schema instead of introducing a parallel,
overlapping one meant three reconciliation decisions, made once here
rather than left ambiguous:

- **`skin_tone` already exists** (a required, freeform top-level field
  since v1.2.0). Rather than add a second, redundant `skin_tone` under
  a new block, this release adds an advisory closed vocabulary
  (`SUPPORTED_SKIN_TONE_CATEGORIES`: `Very Light`/`Light`/`Light
  Medium`/`Medium`/`Medium Brown`/`Dark Brown`/`Deep Brown`) that
  `CharacterAppearanceValidator` checks the *existing* field against
  as a new WARNING
  (`canon.character-appearance.unrecognized-skin-tone`) -- never
  enforced, never a new requirement, so every skin_tone value authored
  before this release (`"Medium"`, `"Deep Brown"`, `"Fair"`, ...)
  keeps validating exactly as it did, just with an optional advisory
  the next time `forge validate` runs with this opt-in check enabled.
- **`height_category` already exists** as the pre-existing top-level
  `height` field's own closed vocabulary
  (`SUPPORTED_HEIGHT_CATEGORIES`). No new field was added for it --
  the request's `height_category` and the existing `height` are the
  same concept.
- **Eye color already exists** as part of the pre-existing top-level
  `eyes` field (freeform, e.g. `"Emerald Green"`) -- so this release
  adds `eye_shape` (the genuinely new concept) rather than a
  duplicate, competing `eye_color`.

Everything else -- `eye_shape`, `hair_style`, `hair_length`,
`nose_profile`, `lips`, `jaw_shape`, `cheekbones`, `freckles`,
`facial_hair`, `age_range` -- is new, and lives flat inside the
existing, optional `diversity_attributes` block (not a separate nested
`facial_features` sub-block as originally sketched): `hair_texture`/
`body_type`/`eye_shape`/`age_range` join the closed-vocabulary side of
that block (see `DIVERSITY_ATTRIBUTE_VOCABULARY` in
`numeria_forge.appearance.vocabulary`); the other eight
(`hair_style`/`hair_length`/`nose_profile`/`lips`/`jaw_shape`/
`cheekbones`/`freckles`/`facial_hair`, listed in the new
`DIVERSITY_FREEFORM_FIELDS` for reference) stay open freeform scalars,
the same "too varied and too personal for a fixed enum" reasoning
`disability_traits`/`cultural_signifiers`/`accessories`/`forbidden`
already established -- facial structure beyond overall eye shape has
far more honest real-world variety than any short enum could capture
without flattening it into something reductive. Flattening (instead of
nesting a nested `facial_features` object) means every existing
resolver/validator loop that already iterates `diversity_attributes`
generically picked up the two new closed-vocabulary fields with zero
additional code, and needed only mechanical repetition (not new
branching logic) for the eight new freeform ones.

```yaml
diversity_attributes:
  hair_texture: curly          # existing (v1.6.8), closed vocabulary
  hair_style: Afro             # new, freeform
  hair_length: Shoulder Length # new, freeform
  eye_shape: almond            # new, closed vocabulary
  body_type: athletic          # existing (v1.6.8), closed vocabulary
  age_range: young-adult       # new, closed vocabulary
  nose_profile: Straight bridge  # new, freeform
  lips: Full                     # new, freeform
  jaw_shape: Rounded              # new, freeform
  cheekbones: High                # new, freeform
  freckles: Light scatter across nose  # new, freeform
  facial_hair: Clean shaven             # new, freeform
  disability_traits: []          # existing (v1.6.8), freeform list
  cultural_signifiers: []        # existing (v1.6.8), freeform list
```

### Resolver, prompt builder, Identity Lock Rule

`ResolvedDiversityAttributes` gained the ten new fields (all
`str | None`, `None` when absent, the same convention every other
field in this dataclass already follows);
`resolve_character_appearance()` only builds a non-`None` `diversity`
value when *any* of the now-fourteen sub-fields (four original plus
ten new) is present, so a pre-v1.9.0 Appearance Bible with no
`diversity_attributes` block at all keeps resolving byte-identically.
`_appearance_clause()` folds the new fields into the same trailing
diversity sentence -- hair color/texture/style/length group together
(e.g. *"Curly texture, afro, shoulder length hair"*, matching the
product feedback's own before/after example verbatim), followed by
eye shape, body type, age range, a grouped facial-structure clause,
then freckles and facial hair -- contributing nothing when `diversity`
is absent, exactly like v1.6.8's own sentence.

The Character Identity Lock Rule (`IDENTITY_DEFINING_DIVERSITY_FIELDS`
in `numeria_forge.appearance.identity_lock`) gained six of the ten new
fields: `eye_shape`, `age_range`, `hair_style`, `nose_profile`,
`jaw_shape`, `facial_hair` -- every new field that reads as "facial
structure," "signature hairstyle," or "other core visual trait" per
the rule's own wording, the same standard that already selected
`hair_texture`/`body_type` in v1.6.8. `hair_length`/`lips`/
`cheekbones`/`freckles` deliberately stay outside the lock -- a
haircut or a change in styling notes shouldn't force a new Character
or formal Canon revision the way a change to *structural* facial
features would, the same "how this Character is depicted, not who
they are" line `disability_traits`/`cultural_signifiers` already draw.
`identity_snapshot()` needed no code change to pick these up -- it
already reads `IDENTITY_DEFINING_DIVERSITY_FIELDS` generically off the
`diversity_attributes` block.

### Character Appearance Studio

The Diversity Attributes form section gained: two more closed-vocabulary
pickers (Eye Shape, Age Range) using the same `<select>` pattern as
Hair Texture/Body Type; a "Hair" sub-heading with freeform Hair Style/
Hair Length inputs (color stays on the existing governed Hair field
above); a "Facial Features" sub-heading with freeform Nose Profile/
Lips/Jaw Shape/Cheekbones/Freckles/Facial Hair inputs. The existing
Skin Tone field stayed a plain freeform `TextInput` (not converted to a
`<select>`) specifically because real pre-existing values (`"Fair"`)
don't match the new advisory vocabulary and a native `<select>` would
silently drop them from view -- instead it gained an HTML `<datalist>`
of suggested categories, offering autocomplete without ever discarding
an existing or hand-typed value. The Resolved Specification panel
surfaces every new populated field the same way it already surfaces
Hair Texture/Body Type. `CharacterAppearanceVocabulary`'s backend
response (`GET /api/character-appearance/vocabulary`) now also
includes `skin_tone` alongside `hair_texture`/`body_type`/`eye_shape`/
`age_range`, even though `skin_tone` is a top-level field, not a
`diversity_attributes` sub-field -- one vocabulary endpoint, every
governed picker source.

### Verification

Ran against the real, mutated `knowledge/` directory:

- Three new Appearance Bibles created and approved through the real
  `create + validate_for_approval + approve_appearance` workflow, for
  three real Characters that had no Appearance Bible at all before
  this release (`NUM-CHR-000004` Variable, `NUM-CHR-000006` Lady
  Limit, `NUM-CHR-000010` Sir Sigma) -- each exercising a distinct,
  intentionally diverse combination of the new fields (East Asian,
  West African, and Middle Eastern representation respectively, per
  the "diversity happens through new Characters" principle), each
  auto-defaulted on approval (AC-11 from v1.8.1, unchanged), each
  round-tripping cleanly through `resolve_character_appearance()` with
  every new field present on the resolved `ResolvedDiversityAttributes`
  value.
- `NUM-APPEAR-000001` (Detective Derivative)'s own resolved appearance
  confirmed byte-identical/untouched (`diversity=None`, exactly as
  before this release) -- proving existing flagship characters render
  identically unless their own appearance spec is intentionally
  updated, per this release's own acceptance criteria.
- Full 22-validator default sweep against the real, mutated `knowledge/`:
  **0 ERROR-severity diagnostics**. The opt-in
  `CharacterAppearanceValidator` returned exactly one diagnostic across
  the entire real Foundation -- the expected advisory WARNING on a
  pre-existing (`NUM-APPEAR-000005`, authored in v1.8.1) `skin_tone:
  "Fair"` that predates the new vocabulary, proving the new check fires
  correctly with zero false positives against any of this release's own
  new content.
- A real `FoundationCompiler().compile()` run against the repository
  root: `success: True`.
- `npx tsc -b --force` across the whole `apps/studio/frontend`
  workspace: zero errors.

### Definition of done

v1.9.0 is complete: `CharacterAppearance` supports the full, richer
set of optional, governed appearance attributes the product feedback
requested (skin tone advisory vocabulary, eye shape, hair style/
length, facial features, freckles, facial hair, age range) without
introducing a single duplicate or competing field against what already
existed; every new field is optional and fully backward compatible
(zero migration, zero re-validation required for existing content);
artwork generation automatically incorporates every new field through
the unchanged prompt pipeline; the Character Identity Lock Rule
extends to cover the new fields that are genuinely identity-defining;
the Character Appearance Studio exposes editors for all of them; the
validator reports clear, correctly-scoped diagnostics for invalid
values; and a real, three-Character end-to-end proof demonstrates
distinct, richly diverse, governed appearances while every pre-existing
Character (Detective Derivative included) keeps rendering exactly as
it did before this release.
