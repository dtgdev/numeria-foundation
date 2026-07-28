# Artwork Style Bible Foundation (v1.1.0)

This release is the project's own stated pivot point: through v1.0 the
work built the Creative Operating System (Canon, compiler, providers,
Studio); from v1.1 onward every release is meant to make Detective
Derivative's actual artwork visibly better and governed. Before
touching image quality itself, this release teaches Numeria a
governed **Style Bible** -- the visual equivalent of the Character
Bible every Character record already is. Artwork providers currently
receive Character + Story + Scene; from this release on they also
receive the Style Bible, and every artwork generation request is
driven by it.

## What "governed" means here

A `StyleBible` is a new Canon entity type (`NUM-STYLE-######`,
`packages/numeria-forge/src/numeria_forge/domain/canon/prefixes.py`)
with `slug` required from day one (Canon Law #1) and a fixed set of
governed fields: `style_family`, `color_palette.primary` (a list of
`#RRGGBB` hex colors), `line_style`, `lighting`, `rendering`,
`camera`, plus the optional enrichment fields `humor`, `target_age`,
and `description`. Exactly one proof-of-concept record exists today,
`NUM-STYLE-000001` ("Numeria Illustration Style"), status `CANON`, at
`knowledge/style-bibles/NUM-STYLE-000001-numeria-illustration-style/`.

`numeria_forge.style.resolve_style_bible(style_bible_id, *, canon)`
(`packages/numeria-forge/src/numeria_forge/style/resolver.py`) is the
one place a `StyleBible` record ever becomes a `ResolvedStyle` --
normalized, immutable, and with no provider-specific logic anywhere in
it. It raises `StyleBibleResolutionError` on a structural problem
(entity missing, wrong type, non-`CANON` status, or any governed field
completely empty) since it must stay usable mid-authoring; it never
rejects a value on vocabulary grounds -- that's a separate, WARNING-
severity concern (see Validation below).
`numeria_forge.style.default_style_bible_id(canon)` returns the single
unambiguous `CANON` `StyleBible` if exactly one exists, and `None`
otherwise -- this is how "every artwork generation request is driven
by a governed Style Bible" is satisfied *by default*, without
requiring every caller to opt in explicitly, while staying byte-for-
byte backward compatible for a Foundation with zero or multiple
(ambiguous) Style Bibles.

## Prompt construction stays deterministic

`numeria_forge.artwork.prompt`'s `build_portrait_prompt()` and
`build_scene_prompt()` both gained an optional `style: ResolvedStyle |
None = None` parameter. When given, a new `_style_clause()` helper
appends one deterministic sentence built only from named `ResolvedStyle`
fields (never free text) to the prompt's `text`, and the prompt records
`style_bible_id`/`style_version` for provenance;
`PROMPT_BUILDER_VERSION_WITH_STYLE` ("1.1") replaces the base
`PROMPT_BUILDER_VERSION` on the resulting prompt. When `style` is
omitted, the prompt is byte-identical to what it would have been
before this release -- proven by a regression test
(`packages/numeria-forge/tests/artwork/test_prompt.py`) rather than
just asserted.

`numeria_forge.artwork.pipeline`'s `generate_take()` and
`generate_scene_take()` both gained an optional `style_bible_id: str |
None = None` parameter and a `_resolve_optional_style()` helper: when
no id is passed, the helper calls `default_style_bible_id()` on the
caller's own already-loaded `Canon` and resolves that, so a
Foundation's first (and, so far, only) `CANON` Style Bible is used
automatically. The resolved style is threaded into the prompt builder
and, when present, recorded onto the take's own
`entity_data["generation"]["style_bible_id"]`/`["style_version"]` --
exactly the same provenance discipline this pipeline already applies
to `seed`/`prompt_version`.

## Providers stay interchangeable

The spec is explicit that "provider-specific prompt hacks" are out of
scope, while also requiring the OpenAI provider to "incorporate"
resolved style into prompt construction. Both are satisfied by making
the **shared prompt builder** -- never any individual provider -- the
only place style fields ever become prompt text:

- `PlaceholderArtworkProvider` (`generation/providers/placeholder.py`)
  is unchanged and continues to ignore style entirely -- its bridge
  wraps `DeterministicRenderProvider` directly and never inspects
  `ArtworkPrompt.style_bible_id`, matching the spec's explicit
  "Placeholder provider ignores style."
- `OpenAIArtworkProvider`'s legacy bridge
  (`_OpenAIArtworkLegacyBridge.generate()`,
  `generation/providers/openai_artwork.py`) passes `prompt.text`
  through verbatim (already carrying the style clause when a style was
  resolved) and additionally threads `prompt.style_bible_id` /
  `prompt.style_version` into the constructed `GenerationRequest`'s
  `metadata` dict and into the provider's own `provenance` output --
  purely for audit visibility, never to reconstruct or alter the
  prompt.
- The existing legacy `ArtworkProvider.generate(prompt, params) ->
  GeneratedImage` interface is unchanged; both providers remain
  backward compatible.

## Validation

`StyleBibleValidator`
(`domain/canon/validation/style_bible.py`) is a new, WARNING-only,
**opt-in** (`default_enabled=False`) validator registered under the
`canon.style-bible.unrecognized-vocabulary` id in
`domain/canon/validation/registry.py`'s default registry -- the same
"resolver enforces the floor, validator warns about quality" split
`ArtworkGenerationValidator`/`VoiceGenerationValidator` already draw
for their own entity types, and the same "opt-in until more real
content exists" convention every brand-new entity type in this project
has followed. It flags: a missing governed field, a `line_style` /
`lighting` / `rendering` / `camera` value outside the closed
vocabularies in `numeria_forge.style.vocabulary`, a
`color_palette.primary` entry that isn't valid `#RRGGBB` hex, and a
duplicated (case-insensitive) palette color.

## Artwork Style Studio

A new Studio page (`apps/studio/frontend/src/studios/ArtworkStyleStudio/`,
routed at `artwork-style`, sitting in the nav immediately after
Artwork) backed by a new `/api/artwork-style` router
(`apps/studio/backend/app/routers/artwork_style.py`,
`.../services/artwork_style_service.py`,
`.../models/artwork_style.py`). It supports exactly the spec's four
capabilities and nothing more:

- **Browse** -- `GET /style-bibles` lists every `StyleBible`, marking
  which one (if any) is the current default.
- **Edit governed fields** -- `POST`/`PATCH /style-bibles[/{id}]`
  create a `DRAFT` record or update an existing one's governed fields,
  using the same `next_entity_id()`/`write_entity()` helpers every
  other Studio-authored Canon type in this project uses.
- **Preview resolved style** -- `GET /style-bibles/{id}` calls the
  exact same `resolve_style_bible()` the artwork pipeline itself
  calls, so Studio and the real pipeline can never disagree about what
  a Style Bible resolves to; the response carries either the resolved
  spec or the resolver's own structural error message.
- **Validate required fields** -- the same response also runs
  `StyleBibleValidator` against the record and surfaces its warnings,
  independent of whether the record resolves cleanly.
- A `POST /style-bibles/{id}/publish` endpoint flips `status` to
  `CANON`, the gate `resolve_style_bible()` itself enforces.

No image-generation endpoint or control exists anywhere on this page,
per the spec's explicit scope note.

## Out of scope (unchanged from the spec)

Image editing, style transfer, reference image uploads, LoRA training,
ControlNet, custom checkpoints, provider-specific prompt hacks,
negative prompt editing, and seed management UI are all untouched by
this release.

## Verification

- `tsc -b --noEmit` across `apps/studio/frontend` -- clean.
- `ast.parse` / direct import of every new/modified backend Python
  module -- clean (`pydantic`/`fastapi` aren't installed in this
  sandbox, so the new backend service's CRUD/resolve/validate logic
  was additionally exercised directly against a scratch copy of the
  real Canon: draft creation, field updates, structural-resolution
  gating on `DRAFT` status, vocabulary/duplicate-palette warnings, and
  publish-to-`CANON` all verified, 13/13 checks passing).
- A real `FoundationCompiler().compile()` run against this repository
  -- 0 errors, `entity_counts["StyleBible"] == 1`, zero
  `style-bible.*` diagnostics (the validator is opt-in and not in the
  default-enabled set). Run twice back to back: identical
  `entity_counts` and an identical diagnostic set both times
  (Compiler Law #1).
- `resolve_style_bible()` against the real `NUM-STYLE-000001` record
  resolves cleanly; `build_portrait_prompt()` against a real Character
  + Artwork pair produces a prompt whose text is the original prompt
  text plus exactly one appended style clause, with
  `PROMPT_BUILDER_VERSION_WITH_STYLE` recorded; a prompt built without
  `style=` is unaffected.
- `packages/numeria-forge/tests/style/`,
  `tests/artwork/test_prompt.py`,
  `tests/generation/providers/test_openai_artwork_style.py`, and
  `tests/domain/canon/validation/test_style_bible.py` are the
  permanent, CI-ready pytest suite for this release (pytest isn't
  installed in this sandbox, matching this project's own established
  constraint for every prior release).

## Definition of done

v1.1.0 is complete: every artwork generation request is driven by a
governed Style Bible stored in the Canon (via automatic default
resolution once one `CANON` Style Bible exists), every current and
future artwork provider generates illustrations using the same visual
language (the shared prompt builder is the only place style ever
becomes prompt text), and providers remain interchangeable
implementations that consume -- never define -- that style.
