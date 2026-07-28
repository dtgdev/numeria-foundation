# Composition Bible Foundation (v1.3.0)

v1.1.0 taught Numeria a governed **Style Bible** (how the universe
looks) and v1.2.0 added a governed **Character Appearance Bible** (how
a character looks). This release completes the third governed
ingredient a storybook illustration needs: a **Composition Bible** --
how a scene is framed, balanced, and visually communicated. Camera
distance and angle, subject placement, reading direction, focus
strategy, background/foreground density, negative space, visual
emphasis, page orientation, text-safe area, horizon position, and
depth layering are all Canon now, not an implicit prompt-writing
concern left to whichever provider happens to render an image.

```
Canon defines composition.
Resolvers normalize composition.
The shared prompt builder translates composition.
Providers render composition.
```

## What "governed" means here

`CompositionBible` is a new Canon entity type (`NUM-COMP-######`,
`packages/numeria-forge/src/numeria_forge/domain/canon/prefixes.py`)
with `slug` required from day one (Canon Law #1) and a fixed set of
governed fields: twelve single-select fields (`camera_distance`,
`camera_angle`, `subject_placement`, `reading_direction`,
`focus_strategy`, `background_complexity`, `foreground_density`,
`negative_space`, `visual_emphasis`, `page_orientation`,
`text_safe_area`, `horizon_position`), two ordered/multi-select fields
(`depth_layers`, `target_use`), the governance flag `is_default`, and
the optional enrichment field `description`. Unlike `StyleBible`
(exactly one shared technique, "default" meaning "the only CANON one")
or `CharacterAppearance` (one per Character), `CompositionBible` is
Foundation-wide *and* designed to support multiple named, coexisting
compositions -- only one of which is ever the *active default* at a
time, tracked by an explicit `is_default` field rather than inferred
from "how many exist." Exactly one proof-of-concept record exists
today, `NUM-COMP-000001` ("Numeria Storybook Composition"), status
`CANON`, `is_default: true`, at
`knowledge/composition-bibles/NUM-COMP-000001-numeria-storybook-composition/`.

## One authoritative controlled vocabulary

`numeria_forge.composition.vocabulary` (`packages/numeria-forge/src/
numeria_forge/composition/vocabulary.py`) is the single source of
truth for every controlled field's allowed values --
`SINGLE_SELECT_VOCABULARY` (the twelve single-select fields),
`SUPPORTED_DEPTH_LAYERS`, `SUPPORTED_TARGET_USE`, and `FULL_VOCABULARY`
(all fourteen, combined). Nothing else hand-duplicates these lists:
`CompositionBibleValidator` reads `SINGLE_SELECT_VOCABULARY` to
generate one `composition.invalid-<field-name>` diagnostic code per
field; the backend's `GET /api/composition-bible/vocabulary` endpoint
serializes `FULL_VOCABULARY` directly; and the frontend
`CompositionBibleStudio.tsx` fetches that endpoint once and renders
every dropdown/checklist from the response -- it carries no
hand-typed TypeScript vocabulary array of its own, satisfying the
spec's own "Python and TypeScript do not rely on separately
hand-maintained vocabulary lists" requirement.

## Resolver and default precedence

`numeria_forge.composition.resolve_composition_bible(composition_bible_id,
*, canon)` (`packages/numeria-forge/src/numeria_forge/composition/
resolver.py`) is the one place a `CompositionBible` record ever
becomes a `ResolvedCompositionBible` -- normalized, immutable, and
with no provider-specific logic anywhere in it. It mirrors
`resolve_style_bible()`/`resolve_character_appearance()`'s own
structural-only gate: entity exists, correct type, `CANON` status,
every governed field non-empty (including non-empty `depth_layers`/
`target_use`). It never rejects a value on vocabulary grounds -- that
stays `CompositionBibleValidator`'s job.

`default_composition_bible_id(canon)` returns the single unambiguous
`CANON` `CompositionBible` with `is_default: true`, or `None` if zero
or more than one exists -- the Foundation-wide default tier of the
spec's own precedence model. `default_composition_bible_id_for_target_use(
canon, target_use)` additionally filters to a default whose own
`target_use` list actually includes the requested context, which is
what the pipeline calls so a default that doesn't apply to a given
generation request is silently skipped rather than misapplied. The
spec's middle precedence tier -- a Composition Bible linked directly to
an Artwork or Book record -- is not implemented in this release: no
`composition_bible_id` pointer field exists yet on `Artwork`/`Book`,
and every acceptance criterion this release must satisfy ("Explicit
resolution works," "Default resolution works") is met by the explicit
and Foundation-default tiers alone. Adding the linked tier is a
natural, additive follow-up once a real per-Artwork/per-Book override
need exists.

## Prompt construction stays deterministic, and applies to both builders

Unlike `CharacterAppearance` (portrait-only, since a Scene can involve
several characters), a Composition Bible's own `target_use` can
declare `portrait`, `book_page`, and `scene_illustration` support
alike -- so `numeria_forge.artwork.prompt`'s `build_portrait_prompt()`
**and** `build_scene_prompt()` both gained an optional `composition:
ResolvedCompositionBible | None = None` parameter. When given, a new
`_composition_clause()` helper appends one deterministic paragraph
built only from named `ResolvedCompositionBible` fields (never free
text) to the prompt's `text`, folded in after the style and appearance
clauses (when present), and the prompt records
`composition_bible_id`/`composition_version` for provenance.
`PROMPT_BUILDER_VERSION_WITH_COMPOSITION` ("1.3") replaces whichever
version style/appearance alone would have produced whenever
composition is given -- composition is the highest-priority ingredient
in the version ladder (`composition` given -> "1.3" regardless of
`style`/`appearance`; else `appearance` given -> "1.2"; else `style`
given -> "1.1"; else "1.0"). When `composition` is omitted, both
prompt builders are byte-identical to what they would have produced
before this release -- proven by a regression test
(`packages/numeria-forge/tests/artwork/test_prompt.py`) rather than
just asserted.

## Automatic, target-use-aware pipeline resolution

`numeria_forge.artwork.pipeline`'s `generate_take()` (portrait takes)
and `generate_scene_take()` (scene-illustration takes) both gained an
optional `composition_bible_id: str | None = None` parameter and a
shared `_resolve_optional_composition(canon, target_use,
composition_bible_id)` helper:

- **Explicit id given** -- resolves exactly that Composition Bible,
  raising `ArtworkPipelineError` if it doesn't resolve at all, *or* if
  it resolves but its own `target_use` doesn't declare support for
  this generation context (`"portrait"` for `generate_take()`,
  `"scene_illustration"` for `generate_scene_take()`) -- an explicit
  request for a Composition Bible that doesn't apply here is a caller
  mistake, loud enough to reject.
- **No id given** (every call site before this release, and every
  call site after it that doesn't pass one) -- auto-resolves via
  `default_composition_bible_id_for_target_use()`, which is `None`
  whenever no default exists, more than one exists, or the default
  doesn't declare support for this `target_use`. A Foundation without
  applicable composition governance generates exactly as it did before
  this release, byte for byte -- the *quiet* half of the same
  "unsupported target types don't receive composition accidentally"
  acceptance criterion the explicit path enforces loudly.

The resolved composition is threaded into the relevant prompt builder
and, when present, recorded onto the take's own
`entity_data["generation"]["composition_bible_id"]`/
`["composition_version"]` -- exactly the same conditional-recording
provenance discipline this pipeline already applies to
`style_bible_id`/`appearance_id`.

## Validation

`CompositionBibleValidator`
(`domain/canon/validation/composition_bible.py`) is a new, WARNING-only,
**opt-in** (`default_enabled=False`) validator registered right after
`CharacterAppearanceValidator` in `domain/canon/validation/registry.py`'s
default registry. It checks, per `CompositionBible` record: a missing
`name` (`composition.missing-name`); an unrecognized controlled-
vocabulary value on any of the twelve single-select fields (one
`composition.invalid-<field-name>` code per field, generated from
`SINGLE_SELECT_VOCABULARY`'s own keys); an invalid or non-boolean
`is_default`, or `is_default: true` on a non-CANON record
(`composition.invalid-default`); more than one active CANON default
(`composition.multiple-defaults`, one diagnostic per offending record);
an unrecognized, duplicated, or out-of-canonical-order `depth_layers`
list (`composition.invalid-depth-layers`); an empty or unsupported
`target_use` (`composition.invalid-target-use`); and a `portrait`
`page_orientation` paired with a corner-anchored `text_safe_area`
(`composition.incompatible-text-safe-area`) -- a narrow portrait page
rarely has room for a corner safe area without crowding the subject.
It also runs two cross-entity checks scanning `ArtworkTake` records'
own `generation.composition_bible_id` provenance:
`composition.not-found` (a take references a Composition Bible id that
no longer resolves) and `composition.unsupported-target` (a take was
generated with a Composition Bible whose own `target_use` doesn't
declare support for that take's kind).

## Composition Bible Studio

A new Studio page
(`apps/studio/frontend/src/studios/CompositionBibleStudio/`, routed at
`composition-bible`, sitting in the nav right after Character
Appearance) backed by a new `/api/composition-bible` router
(`apps/studio/backend/app/routers/composition_bible.py`,
`.../services/composition_bible_service.py`,
`.../models/composition_bible.py`). It reuses the same shared Bible
layout the Artwork Style and Character Appearance Studios already use
(`apps/studio/frontend/src/components/bible/`), so all three governed
"Bible" Studios share one Metadata / Governed Fields / Resolved
Specification / Diagnostics / Usage layout. It supports:

- **Browse** -- `GET /composition-bibles` lists every
  `CompositionBible`, marking which one (if any) is the current
  Foundation-wide default.
- **Edit governed fields** -- `POST`/`PATCH /composition-bibles[/{id}]`
  create a `DRAFT` record or update an existing one's governed fields.
  Every controlled field renders as a `<select>` (single-value) or a
  checkbox group (`depth_layers`/`target_use`) populated from
  `GET /vocabulary` -- there is no free-form prompt editor anywhere on
  this page, per the spec's explicit requirement.
- **Preview resolved composition** -- `GET /composition-bibles/{id}`
  calls the exact same `resolve_composition_bible()` the artwork
  pipeline itself calls, so Studio and the real pipeline can never
  disagree about what a Composition Bible resolves to.
- **Validate governed fields** -- the same response also runs
  `CompositionBibleValidator` against the record and surfaces its
  warnings.
- A `POST /composition-bibles/{id}/publish` endpoint flips `status` to
  `CANON`, the gate `resolve_composition_bible()` itself enforces
  (and a prerequisite for `is_default: true` to actually count toward
  default resolution).
- A **Usage** panel scans `ArtworkTake` records for
  `generation.composition_bible_id` matches, mirroring the real-data
  Usage panels the Artwork Style and Character Appearance Studios
  already have.

No image-generation endpoint or control exists anywhere on this page.

## Out of scope

Reference images, image-to-image generation, character pose locking,
ControlNet, provider-specific camera syntax, provider-specific
negative prompts, automatic scene composition by AI, visual quality
scoring, image cropping, page-layout rendering, speech-bubble
rendering, image editing, multi-panel comic layout, and animation shot
planning are all untouched by this release, per the spec's own scope
boundary. The Artwork/Book-linked precedence tier (see Resolver
section above) is likewise deferred.

## Verification

- `tsc -b --noEmit` across `apps/studio/frontend` -- clean.
- `ast.parse` / direct import of every new/modified backend and
  package Python module -- clean (`pydantic`/`fastapi` aren't
  installed in this sandbox, so the backend service's CRUD/resolve/
  validate logic and the resolver/validator/prompt-builder logic were
  additionally exercised directly against a scratch copy of the real
  Canon: 18 resolver assertions, 15 validator assertions, and all 15
  functions in the extended `tests/artwork/test_prompt.py` executed
  directly, all passing).
- A real `FoundationCompiler().compile()` run against this repository
  -- 0 errors, `entity_counts["CompositionBible"] == 1`, zero
  `composition.*` diagnostics (the validator is opt-in, not in the
  default-enabled set). Run twice back to back: identical
  `entity_counts` and an identical diagnostic set both times
  (Compiler Law #1).
- A real end-to-end pipeline proof on a scratch Canon copy:
  `generate_take()` against Detective Derivative's real Artwork
  produced a take with `generation.style_bible_id`,
  `generation.appearance_id`, `generation.composition_bible_id`, and
  `generation.prompt_version="1.3"` all recorded, with the prompt text
  carrying the style, appearance, *and* composition clauses together
  -- the complete governed artwork brief. A second run of
  `generate_scene_take()` against a real `SceneArtwork` confirmed the
  same auto-resolution and `prompt_version="1.3"` for the
  `scene_illustration` path.
- `packages/numeria-forge/tests/composition/test_resolver.py` (13
  tests: field normalization, every structural-error path, and every
  `default_composition_bible_id()`/`default_composition_bible_id_for_target_use()`
  outcome), `tests/domain/canon/validation/test_composition_bible.py`
  (13 tests: clean record plus one per diagnostic code), and 6 new
  tests appended to `tests/artwork/test_prompt.py` (composition-none
  byte-identity for both builders, governed-field folding for both
  builders, composition-without-style-or-appearance still versioning
  1.3, and determinism) are the permanent, CI-ready pytest suite for
  this release. pytest isn't installed in this sandbox, matching this
  project's own established constraint for every prior release, so
  every assertion in all three files was additionally executed
  directly (not via pytest) against the real resolver/validator/
  prompt-builder code, confirming every assertion holds.

## Definition of done

v1.3.0 is complete: Numeria can deterministically resolve a governed
Composition Bible and incorporate it alongside Character Appearance
and Artwork Style into every applicable artwork-generation request
(both portrait and scene-illustration), while preserving provider
neutrality (composition is translated into text only in the shared
prompt builder, never by a provider), provenance
(`composition_bible_id`/`composition_version` recorded on every take
that used one), validation (opt-in, WARNING-only, twenty-plus stable
diagnostic codes), backward compatibility (composition absent ->
byte-identical output to pre-v1.3.0), and the shared Bible Studio
experience. The complete governed artwork brief is now:

```
Character
+ Appearance Bible
+ Style Bible
+ Composition Bible
+ Story
+ Scene
        |
        v
Shared Artwork Prompt Builder
        |
        v
Generation Provider
        |
        v
Artwork Take with complete provenance
```
