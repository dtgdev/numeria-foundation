# Artwork Generation Experience (v1.6.1)

Codename: **First Creation**.

Every release from v1.1.0 through v1.6.0 taught Numeria how to
resolve one governed input well -- Style, Character Appearance,
Composition, a Quality gate, a reference-guided provider, and now a
Scene Plan. By v1.6.0 a fully-authored Character had five separate
governed Bibles standing behind it, all wired into
`artwork_pipeline.generate_take()` -- but there was still no place in
Studio where a producer could just *click Generate*. The only doors
into image generation were an opt-in "Author" panel buried under the
read-only Artwork gallery, or the CLI. This release adds no new
backend architecture; it exposes the architecture already built,
exactly as scoped: a producer picks a Character, sees exactly which
of the five Bibles resolve for it, picks a provider, and clicks one
button. No prompt box, no JSON, no CLI, no AI settings unless they
explicitly expand "Advanced."

```
Target (Character + optional Scene Plan + Artwork Type)
  -> get_creative_brief() resolves Style/Appearance/Composition/Reference Set/Quality
     (the exact same default_*/find_* lookups generate_take() itself calls)
  -> producer picks a Generation Provider (or accepts the resolved default)
  -> generate_for_target() finds-or-creates the Artwork slot for (Character, Type),
     then calls the existing artwork_pipeline.generate_take(..., scene_plan_id=...)
  -> take renders as a Result card (Approve / Reject / Regenerate / Publish)
  -> every take for that slot renders underneath as git-like History
     ("Attempt 1 / Attempt 2 / ...", each with its own approval status)
```

## What's new, and what isn't

The only genuinely new backend behavior is `generate_for_target()` and
its companion `get_creative_brief()`
(`apps/studio/backend/app/services/artwork_authoring_service.py`) --
everything else is a new Studio surface calling machinery that already
shipped:

- `default_style_bible_id()`, `find_appearance_for_character()`,
  `default_composition_bible_id_for_target_use()`,
  `find_active_reference_set_for_character()`,
  `default_artwork_quality_profile_id()` -- the same five "quiet if
  absent" resolvers `generate_take()` itself calls, called here one
  step earlier so the Studio can *show* what would resolve before
  anything generates.
- `numeria_forge.generation.default_registry()` -- the Generation
  Provider Registry from v0.96.0, unchanged; the Studio simply lists
  `by_capability(DOMAIN_ARTWORK)` and marks whichever one
  `get_default()` would pick.
- `artwork_pipeline.generate_take(..., scene_plan_id=...)` -- the
  v1.6.0 passthrough parameter, now reachable from a Target picker
  instead of only from a manual authoring form or the CLI.

## `get_creative_brief()`

`GET /api/artwork-authoring/creative-brief?character_id=...&category=...&scene_plan_id=...`

Returns a `CreativeBriefResponse`: for each of Style, Appearance,
Composition, Reference Set, Quality Profile, and (if a `scene_plan_id`
was supplied) Scene Plan, a `ResolvedBibleStatus` of either
`{resolved: false}` ("not authored yet" -- informational, never
blocking, matching every resolver's own quiet-if-absent contract) or
`{resolved: true, id, name, version}`. Composition always resolves
against `target_use="portrait"`, because `generate_take()` hardcodes
that same `target_use` for every `ArtworkCategory` regardless of the
slot's own category (see its own call site) -- resolving against
anything else here would show a checklist that doesn't match what
generation itself actually uses. The response also carries the full
list of artwork-capable `GenerationProvider`s, with `is_default`
marking whichever one the domain default would resolve to.

There is deliberately no `prompt` field anywhere on this response. The
governed prompt `build_portrait_prompt()` constructs from these five
resolved inputs is only ever visible after generation, on the take's
own `generation.prompt`, behind an explicit "Advanced" disclosure --
never something the Studio asks a producer to author or edit here.

## `generate_for_target()`

`POST /api/artwork-authoring/generate-for-target`
`{character_id, category, scene_plan_id?, provider_id?}`

A producer never supplies or sees an Artwork id. The Target section
only asks for a Character and an Artwork Type (mapped onto the
existing closed `ARTWORK_CATEGORIES` vocabulary --
`turnaround`/`expression`/`pose`/`palette`/`costume`/`prop`; no new
"portrait" category was added, since `target_use` is already hardcoded
to `"portrait"` internally for every one of them, and the release's
own framing explicitly argues against a schema change here) and,
optionally, a Scene Plan and a provider.

`_find_or_create_artwork_slot()` resolves the Artwork id for real:

- If an `Artwork` already exists for this exact `(character_id,
  category)` pair, reuse it. A second "Generate" for the same Target
  is a second take against the same slot -- this is the entire
  mechanism behind the git-like "Attempt 1 / Attempt 2 / ..." History
  the Studio renders; no new entity type was needed for it.
- Otherwise, create one via the same `create_artwork()` the manual
  authoring path has always used.

The resolved provider (explicit `provider_id`, or the domain default)
and the found-or-created `artwork_id` are then handed straight to the
existing `artwork_pipeline.generate_take()` -- the same call every
other generation call site in this Foundation (the CLI, the manual
Author panel, the Governed Production Handlers) already goes through,
so Studio can never disagree with the CLI about what a take is or
which hard gates apply. The response bundles the take result together
with a freshly re-resolved `CreativeBriefResponse`, so the "after
generation" card renders without a second round trip.

## Frontend: `ArtworkGenerationPanel`

`apps/studio/frontend/src/components/authoring/ArtworkGenerationPanel/`
is a single self-contained component (loads its own Characters and
Scene Plans by reusing v1.6.0's existing `listCharacters()` /
`listScenePlans()` client functions from `api/scenePlanning.ts` rather
than duplicating that listing logic here) implementing the full
vertical flow as one stack of Cards:

1. **Target** -- Character / Scene (optional) / Artwork Type selects.
2. **Resolved Canon** -- a checklist, not a form: a checkmark (or
   dash) plus the resolved record's own name for each of the five
   Bibles, re-resolved via `getCreativeBrief()` every time the Target
   changes so it never shows a stale resolution.
3. **Generation Provider** -- a select (pre-populated with the
   resolved default) plus the single "Generate Artwork" button.
4. **Result** (once a take exists) -- status/quality/published badges,
   the rendered image, provider/timing/dimension metadata,
   Approve/Reject/Regenerate/Publish/Re-evaluate-Quality actions, and
   an "Advanced" toggle that reveals the take's raw
   `generation.prompt` text and full JSON metadata block -- collapsed
   by default, exactly matching "no AI settings unless the user
   explicitly expands an Advanced panel."
5. **History** -- every take for the resolved Artwork slot, rendered
   as "Attempt 1 / Attempt 2 / ...", each with its own approval-status
   badge and a "View" control to inspect an earlier attempt.

`apps/studio/frontend/src/studios/ArtworkStudio/ArtworkStudio.tsx` now
opens on a **Generate / Browse** toggle, defaulting to **Generate**
(`ArtworkGenerationPanel`, above). **Browse** preserves the v0.54.0
gallery/detail/version-history/manual-authoring experience unchanged,
for inspecting or hand-editing existing records -- including its own
"no Artwork records yet" empty state, which no longer gates the whole
Studio (Generate works identically whether or not any Artwork records
exist yet; only Browse's empty-gallery message changed, to point back
at Generate instead of implying the Studio itself has nothing to
offer).

## Proof of concept

Detective Derivative (`NUM-CHR-000001`) had never had a `costume`
Artwork slot. A real run against this Foundation's live Canon:

- **Attempt 1** (`NUM-ARTWORK-000025`, take `NUM-ARTTAKE-000018`) --
  first Generate for `(NUM-CHR-000001, costume)` with
  `scene_plan_id=NUM-SCPLAN-000001` ("Scene 1: Derivative Meets
  Delta"). Confirmed `_find_or_create_artwork_slot()` created a new
  slot (none existed), and the resulting take records
  `generation.scene_plan_id == "NUM-SCPLAN-000001"`. Rejected, to
  exercise that branch of the take-review flow.
- **Attempt 2** (same slot, take `NUM-ARTTAKE-000019`) -- a second
  Generate for the identical Target, this time with no Scene Plan.
  Confirmed the slot was *reused*, not recreated
  (`_find_or_create_artwork_slot()` returned the same
  `NUM-ARTWORK-000025`), and the new take's `generation.scene_plan_id`
  is `None` -- provenance is per-take, not smeared across the whole
  slot. Approved, then published.

The resulting `NUM-ARTWORK-000025` slot's two-take history is exactly
the mockup's "Attempt 1 Rejected / Attempt 2 Approved -> Published"
shape, produced entirely through the new Target-first flow with no
manually-authored Artwork id at any point.

## Verification

- `tsc -b --noEmit` across the frontend: clean, zero errors.
- The proof-of-concept run above, executed directly against
  `numeria_forge.artwork.pipeline` and the real Canon (the FastAPI/
  pydantic layer itself can't be imported in this sandbox -- no
  network access to install `pydantic`/`fastapi`; the router and
  service modules were instead verified with `ast.parse` after every
  edit, and their logic is exercised here one layer down, through the
  exact same `numeria_forge` calls they make).
- A full real compile (`FoundationCompiler().compile()`) against the
  Foundation with this release's proof-of-concept content present:
  `success=True`, 0 errors, 77 pre-existing warnings (unchanged by
  this release).
- Determinism: two consecutive compiles of the same Canon produce
  identical `entity_counts`, `diagnostics`, and `graph_statistics`;
  the only differing fields between the two `CompilationReport`s are
  `duration_seconds`, `provenance.compilation_id`,
  `provenance.compiled_at`, and per-stage `duration_seconds` --
  exactly the volatile fields Compiler Law #1 has always excluded from
  the determinism guarantee (see `governance/COMPILER_LAWS.md`).

## v1.6.2 -- Polish round

A round of pure UX feedback on the shipped v1.6.1 flow, from someone
actually using it against real Canon data (Detective Derivative,
Captain Chain Rule). None of it changed what gets generated or how --
every change here is either a Studio-only presentation detail or a
small, backward-compatible default-resolution preference.

**Default to the best provider.** `GenerationProviderRegistry.
get_default()`'s fallback step used to be "the first-registered
provider that supports this domain" -- correct, but it meant a
Foundation with both `PlaceholderArtworkProvider` (always registered
first, for offline safety) and a real provider like
`OpenAIArtworkProvider` (only registered when `OPENAI_API_KEY` is
set) would still default to the placeholder unless a producer knew to
configure `numeria.yaml`'s `generation:` block by hand. `Provider
Capabilities` gained a new `is_placeholder: bool` flag (`True` only
for `PlaceholderArtworkProvider`/`PlaceholderVoiceProvider`); `get_
default()`'s fallback now prefers the first registered *non-
placeholder* provider, falling back to the placeholder only if
nothing else is registered. An explicit `numeria.yaml` provider
preference (the resolver's first, highest-priority step) is
completely unaffected -- a producer who explicitly pinned the
placeholder (for a deterministic CI run, say) is never silently
overridden. This sandbox has no `OPENAI_API_KEY`, so its own registry
still only ever has the placeholder registered -- this change has
zero observable effect here, verified by a standalone test registering
a fake real provider (see "Verification" below).

**Provider display.** `ArtworkProviderOption` gained `display_name`
(a small Studio-only lookup table -- `"placeholder-artwork"` ->
`"Local Placeholder Renderer"`, `"openai-artwork"` -> `"OpenAI GPT
Image"`, with a title-cased fallback for anything else -- kept out of
the core `GenerationProvider` interface entirely, so it can never
collide with the v0.39.0 plugin-API compatibility lock) and `ready`
(always `True` for anything actually listed, since a provider that
fails to construct -- e.g. missing credentials -- was never registered
in the first place; see `defaults.py`). The Provider select now shows
`OpenAI GPT Image (default)` instead of `openai-artwork (default)`,
next to a small "✓ Ready" badge.

**Resolved Creative Brief.** The "Resolved Canon" card is renamed
"Resolved Creative Brief" and each row now stacks its label and
resolved value on two lines instead of one crowded row -- reads as a
brief being assembled, not a table being filled in. The underlying
data is unchanged (still `get_creative_brief()`'s five
`ResolvedBibleStatus` rows); this is styling only.

**Generation Readiness.** A new card, computed entirely client-side
from the already-resolved `CreativeBriefResponse` plus the selected
Character/Provider -- no new endpoint. Consistent with every resolver
in this pipeline being "quiet if absent" (see `numeria_forge.artwork.
pipeline`'s own contract), none of the five governed Bibles can ever
block Generate -- a missing one is a warning row (`"Appearance
Missing"`), never a wall. Only two things are true blockers, because
they mean there is nothing to generate *with*: no Character selected,
and no ready Provider registered for the artwork domain. `"Canon
Complete"` reports green when Style, Composition, and Quality Profile
(the three Foundation-level Bibles, almost always authored once and
shared across every Character) are all resolved, regardless of
whether the two per-Character Bibles (Appearance, Reference Set) are
-- exactly reproducing the real screenshot's own state (Style/
Composition/Quality resolved, Appearance/Reference Set not yet
authored for this Character) as "Canon Complete ✓" plus two explicit
warning rows underneath. `Ready: N / 5` counts how many of the five
Bibles are actually resolved, independent of that narrower "Canon
Complete" definition. Overall card color (and the Generate button's
own disabled state) is red only when blocked, yellow when merely
warned, green otherwise -- red disables Generate, yellow still allows
it (with a one-line note that Numeria will fall back to its own
structural defaults for whatever's missing).

**Hero CTA.** "Generate Artwork" moved into the new Readiness card,
directly beneath the checklist, full-width and visually heavier
(larger type, more padding) than every other button on the page --
the one thing this page exists to lead a producer's eye to. Everything
above it (Target, Resolved Creative Brief, Provider, Readiness)
explains why it's ready to click; everything below it (Result,
History) explains what happened after it was clicked.

**Target thumbnail.** `CreativeBriefResponse` gained `current_artwork:
ArtworkPreview | null` -- a small, read-only preview of whatever
Artwork already exists for the exact (Character, Artwork Type) Target
currently selected: the published take if one exists, otherwise the
most recent take of any status, otherwise `null` (no slot yet). Backed
by a new read-only `_find_existing_artwork_slot()` (the same lookup
`_find_or_create_artwork_slot()` already did, minus the "create"
half) plus `_artwork_preview()`. Purely informational -- it never
influences `generate_for_target()`'s own find-or-create logic. The
Target card now shows this as a small thumbnail (with a status badge)
next to the Character/Scene/Artwork Type fields, or a plain "No
artwork yet" placeholder when `current_artwork` is `null`.

**Celebration.** The Result card now distinguishes a take a producer
just generated from one they're merely browsing to from History: right
after a successful `generate_for_target()` call, the card header reads
"🎉 Artwork Generated" with the take id on its own line underneath;
selecting an older Attempt via History's "View" (or changing the
Target) clears that state, and the same card reverts to its plain
`Artwork Take ######` header. Purely a `justGenerated` boolean in
component state -- no backend change.

### Item not implemented: Book -> Scene -> Character workflow inversion

The feedback's own "one future improvement" -- inverting today's
Character-first Target ("Character, then optionally a Scene") into a
Scene-first Target ("Book, then Scene, then whichever Character(s) the
Scene already names") -- is intentionally **not** built in this
release. It depends on Scene Planning (v1.6.0) being adopted widely
enough that most Artwork generation naturally starts from a Scene
rather than a bare Character, which isn't yet true of this Foundation
(most Characters still have zero linked ScenePlans). Recorded here as
the natural next step once that adoption happens, not implemented
speculatively ahead of it.

### Verification

- `tsc -b --noEmit` across the frontend: clean, zero errors.
- `ast.parse` on every edited backend file
  (`models/artwork_authoring.py`, `services/artwork_authoring_service.
  py`, `generation/provider.py`, `generation/registry.py`,
  `generation/providers/placeholder_artwork.py`, `generation/
  providers/placeholder_voice.py`).
- A standalone test registering a fake non-placeholder provider
  alongside the real `PlaceholderArtworkProvider` confirms:
  `get_default()` now prefers the fake real provider when unconfigured
  (despite the placeholder being registered first); an explicit
  `numeria.yaml` preference for the placeholder still wins over that
  preference; a placeholder-only registry (this sandbox's actual
  state, no `OPENAI_API_KEY`) still resolves exactly as before; an
  empty registry still raises `ProviderNotFoundError`.
- The `current_artwork` preview logic verified against
  `NUM-ARTWORK-000025` (the v1.6.1 proof-of-concept slot, now with an
  approved + published take): resolves to the published take
  (`NUM-ARTTAKE-000019`), and a Target with no existing Artwork slot
  (Detective Derivative / `prop`) correctly resolves to no preview.
- A full real compile (`FoundationCompiler().compile()`): `success=
  True`, 0 errors, 77 warnings -- identical to the v1.6.1 baseline,
  confirming this UI/registry-preference polish round changed no
  Canon content and introduced no new diagnostics.

## v1.6.3 -- Real Provider Readiness

`ArtworkProviderOption.ready` used to be `always True for anything
actually listed` (see v1.6.2's own note above) -- correct only because
a real provider that failed to construct (missing credentials) was
never registered at all, so "listed" and "usable" were the same fact.
That stopped being true the moment `OpenAIArtworkProvider` began
registering itself unconditionally (see `REAL_PROVIDER_READINESS.md`),
so `ready` is now a genuine, provider-reported boolean sourced from
`GenerationProvider.readiness()` -- `True` only when the provider is
registered, enabled, has credentials, and is validly configured.

**Provider Select.** Every `<option>` still shows `display_name`
(never a raw provider id, unchanged from v1.6.2), but a non-ready
provider is now `disabled` in the dropdown (unless it's already the
selected value, so a producer can still see *why* their explicit
choice isn't ready rather than having it vanish) and its label gains
a `" -- Not Ready"` suffix. Selecting a non-ready provider shows its
own diagnostics as a small bulleted list directly under the field --
the exact messages `OpenAIArtworkProvider.readiness()` produced
(`"OPENAI_API_KEY is not set. Export it in your own shell
environment..."`), never a generic "something went wrong."

**Generation Readiness card.** The provider-related blocking row from
v1.6.2 ("No ready Provider registered") is now precise instead of
generic: "No Provider Selected" if nothing is chosen at all; one row
per unique diagnostic (mapped to a friendly label -- e.g.
`generation.credentials-missing` -> "Provider Credentials Missing")
if a provider is selected but not ready; a plain "Provider Ready" ok
row otherwise. A new nonblocking warning row appears when the selected
provider is ready but doesn't advertise `supports_reference_images`
and the Target's Reference Set has actually resolved -- informational
only, since `OpenAIArtworkProvider.generate()` still receives
reference assets structurally (see that module's own docstring) even
though it doesn't yet call an image-edit endpoint that would use
them.

**Server-side gate, not just a UI courtesy.** `generate_for_target()`
and `generate_artwork()` (the "Regenerate" action) both now call a new
`_require_ready()` pre-flight check immediately before invoking
`artwork_pipeline.generate_take()`, regardless of how the provider was
resolved -- an explicit `request.provider_id`, an explicit
`numeria.yaml` default, or the registry's own readiness-aware
fallback. A request naming a non-ready provider gets HTTP 409 with a
message naming the provider and its diagnostics, never a silent
fallback to the placeholder and never an attempted network call with
no credentials. This closes the gap the UI-only disabling above can't
by itself: nothing stops a direct API call from bypassing the
disabled `<option>`.

See `docs/architecture/REAL_PROVIDER_READINESS.md` for the full
`ProviderReadiness` model, the 8 stable diagnostic codes, and the
selection-precedence rules this section only summarizes.

### Verification

- `tsc -b --noEmit` across the frontend: clean, zero errors.
- `ast.parse` on every edited/new backend file (`generation/
  readiness.py`, `generation/provider.py`, `generation/registry.py`,
  `generation/config.py`, `generation/defaults.py`, `generation/
  providers/openai_artwork.py`, and every new/edited Studio backend
  module).
- 34 new unit tests (`packages/numeria-forge/tests/generation/
  test_readiness.py`, `test_registry_readiness.py`, `providers/
  test_openai_artwork_readiness.py`) executed directly in-sandbox
  (no real pytest install available here -- run via a minimal
  pytest-compatible shim built for this verification) -- all passing,
  covering the ready-rule conjunction, all four precedence rules, the
  synthesized "configured but unregistered" entry, all of
  `OpenAIArtworkProvider.readiness()`'s individual checks, and that no
  field anywhere ever carries a credential value.
- 3 new Studio backend integration test files (`test_generation_
  readiness_router.py`, `test_generation_providers_router.py`,
  `test_artwork_authoring_readiness_gate.py`) written against the real
  `TestClient`/`fastapi` convention this repo's existing router tests
  use; their underlying service-layer logic (`generation_readiness_
  service.get_provider_readiness()`, `generation_providers_service.
  get_generation_providers()`, `artwork_authoring_service.
  _require_ready()`/`generate_for_target()`) was additionally
  exercised directly in-sandbox and confirmed correct (real fastapi/
  pydantic aren't installable in this offline sandbox, so the
  `TestClient` layer itself couldn't be executed here -- see this
  release's own commit message for the full verification note).
- A 10-step proof of concept, run against this Foundation's real
  (keyless) state: confirmed the readiness endpoint and dashboard both
  correctly report `placeholder-artwork` as ready/default and
  `openai-artwork` as registered-but-not-ready with a `generation.
  credentials-missing` diagnostic; confirmed an explicit request for
  `openai-artwork` is blocked server-side with a message naming the
  provider and containing no credential value; confirmed that setting
  a fake `OPENAI_API_KEY` flips `get_default()` to prefer the now-
  ready real provider over the placeholder; confirmed an explicit
  `numeria.yaml` preference for a not-ready provider is reported
  honestly rather than silently swapped; confirmed a typo'd/removed
  provider id in `numeria.yaml` produces a synthesized, visible
  diagnostic entry rather than vanishing; confirmed the placeholder
  provider's own real generation path is completely unaffected by all
  of the above. No real image was generated by this proof of concept,
  per this release's own Out of Scope.
- A full real compile (`FoundationCompiler().compile()`) run twice
  back-to-back: `success=True`, 0 errors, 77 warnings both times;
  `entity_counts`, `relationship_count`, and every `CompilationReport`
  field except the already-volatile `duration_seconds`/`provenance`/
  `stage_timings` fields (excluded from the determinism guarantee by
  Compiler Law #1, same as every prior release) are byte-identical
  across the two runs -- confirming this release changed no Canon
  content and introduced no new build-time nondeterminism.

## v1.6.4 -- "First Real Image"

Every release from v0.96.0 (Creative Generation Provider Framework)
through v1.6.3 (Real Provider Readiness) built the *scaffolding* for
real generation -- a domain-neutral provider interface, an OpenAI
adapter, readiness detection, a governed prompt pipeline, and a Studio
experience that resolves a full creative brief and shows a producer
exactly what will be generated. None of it had ever produced and
persisted a real image inside `generate_take()`/`generate_scene_take()`
with the same rigor the placeholder path has always had. This release
adds no new creative-governance entity and no new provider framework
-- it activates and proves what already exists: real bytes, written to
disk, read back and checksum-verified before a Take counts as valid,
with full provenance and honest, structured failure reporting.

### Readback-checksum verification

`generate_take()`/`generate_scene_take()` no longer trust a successful
`image_path.write_bytes(...)` call at face value. Both now read the
just-written file back (`image_path.read_bytes()`), hash it, and
compare that hash against the checksum already computed from the
in-memory generated bytes. A mismatch -- or an `OSError` during either
the write or the read-back -- raises `ArtworkPipelineError` prefixed
with the new `generation.output-write-failed` code, refusing to record
an unverified Take rather than silently persisting one that might not
match what the provider actually produced (a truncated write, a full
disk, a race with another process). This is the literal mechanism the
spec's "read the persisted file back, calculate its checksum, and
confirm it matches" requirement describes -- not a new validation
rule, a hardening of the existing one.

### The 10 stable `generation.*` diagnostic codes

Failure reporting across the real generation path now speaks one
stable, spec-named vocabulary. Seven live in `OpenAIArtworkProvider.
generate()`'s own exception-to-code mapping (replacing the old,
coarser three-way split); three are new, non-fatal diagnostics
`artwork.pipeline.generate_take()`/`generate_scene_take()` record
themselves:

| Code | Where it's produced | Fatal? |
|---|---|---|
| `generation.provider-not-ready` | `ArtworkAuthoringService._require_ready()` | yes (409) |
| `generation.authentication-failed` | `openai_artwork.generate()` -- `AuthenticationError` | yes |
| `generation.rate-limited` | `openai_artwork.generate()` -- `RateLimitError` | yes |
| `generation.request-rejected` | `openai_artwork.generate()` -- `BadRequestError`/`PermissionDeniedError`/`UnprocessableEntityError` | yes |
| `generation.provider-timeout` | `openai_artwork.generate()` -- `APITimeoutError` | yes |
| `generation.provider-unavailable` | `openai_artwork.generate()` -- `APIConnectionError`/`APIError`/any other exception | yes |
| `generation.invalid-output` | `openai_artwork.generate()` -- unparseable response or non-PNG bytes | yes |
| `generation.output-write-failed` | `artwork.pipeline.generate_take()`/`generate_scene_take()` -- readback checksum mismatch or `OSError` | yes |
| `generation.quality-failed` | `artwork.pipeline` -- fresh `QualityReport.status == "FAIL"` | no (recorded) |
| `generation.reference-images-unsupported` | `artwork.pipeline` -- Reference Set resolved but provider didn't consume it | no (recorded) |

The seven "yes" rows are never raised bare -- each surfaces as
`GenerationResult(success=False, diagnostics=("<code>: <detail>",))`
(the `OpenAIArtworkProvider` layer) or as a raised `ArtworkPipelineError`
whose message is prefixed with the code (the pipeline layer,
including `_require_ready()`'s `ValueError`). The two "no" rows are
appended to `entity_data["generation"]["diagnostics"]` on the Take
itself and to the in-memory `GenerateResult.diagnostics` tuple --
informational, never a reason generation was refused. `generation.
output-invalid` (pre-v1.6.4) is renamed to `generation.invalid-output`;
`generation.timeout` is renamed to `generation.provider-timeout`;
`generation.provider-failed` is retired, split across `.rate-limited`,
`.request-rejected`, `.provider-timeout`, and `.provider-unavailable`.

### `generation.creative_brief` provenance block

Every Take now carries a new, additive nested block recording exactly
which governed Canon it was generated from:

```yaml
generation:
  creative_brief:
    character_id: NUM-CHR-000001
    scene_plan_id: null
    style_bible_id: NUM-STYLE-000001
    appearance_id: NUM-APPEAR-000001
    composition_bible_id: NUM-COMP-000001
    reference_set_id: null
    quality_profile_id: NUM-QUALITY-000001
```

This sits alongside -- never replaces -- the flat `generation.
style_bible_id`/`generation.appearance_id`/etc. keys every prior
release since v1.1.0 already wrote when each was resolved; a Take
generated before this release simply lacks the nested block, exactly
like every other conditionally-recorded provenance field in this
project's history. `generate_scene_take()`'s own block always has
`appearance_id`/`reference_set_id` as `null` (a Scene Take was never
resolved against a per-character Appearance or Reference Set).

### `reference_images_supported` provenance + `GenerateResult.diagnostics`

`OpenAIArtworkProvider.generate()` now records `provenance[
"reference_images_supported"] = self.capabilities.
supports_reference_images` whenever `request.reference_assets` is
non-empty -- honestly `False` as of this release, since this adapter
still calls the text-to-image endpoint, not an image-edit/variation
endpoint that would actually consume them. This flows, unmodified,
through `_OpenAIArtworkLegacyBridge` into `GeneratedImage.metadata` and
then into `entity_data["generation"]["provider_metadata"]`, where
`generate_take()`'s own new check reads it: if a Reference Set was
resolved but this key is `False`, it appends the `generation.
reference-images-unsupported` diagnostic rather than letting a
producer assume the reference images silently guided the result.
`GenerateResult` (the pipeline's own return dataclass) gained a
matching `diagnostics: tuple[str, ...] = ()` field, threaded through
both `generate_take()` and `generate_scene_take()`.

### Studio surfacing -- zero new backend model code required

`ArtworkTakeSummary.image`/`.generation` (the Studio backend's
response models) have been open, unfiltered `dict[str, Any]` fields
since their introduction -- `get_artwork_detail()` populates them
directly from `take.get("image")`/`take.get("generation")` with no
field allowlist. Every new key this release adds to a Take's YAML
(`checksum` was already present since v1.4.0; `creative_brief` and
`diagnostics` are new) therefore surfaces through the HTTP API
automatically, with no backend model or service change. The one real
backend change this release needed was prefixing `_require_ready()`'s
raised message with `generation.provider-not-ready:` -- the exact
substrings the pre-existing `test_artwork_authoring_readiness_gate.py`
assertions already check (`"openai-artwork" in detail`, `"not ready"
in detail.lower()`) still hold.

`ArtworkGenerationPanel`'s Result Card gained: a "Model" row (read from
`generation.provider_metadata.model`), truncated "Prompt Checksum" and
"Output Checksum" rows, a warning-styled diagnostics list (rendering
`generation.diagnostics` verbatim -- the exact stable-code strings this
doc's table above lists), and a failed/warned quality-checks list
mirroring the one `AssetDetailPanel.tsx` already has. `ArtworkTakeSummary
.image` gained a `checksum?: string` field on the frontend type (the
one `tsc` fix this release required).

### Security

Every constraint already enforced by v0.96.0 through v1.6.3 remains
unchanged and unrelaxed by this release: credentials stay server-side
and are never recorded in Canon, Takes, logs, or diagnostics; every
diagnostic string embeds the OpenAI SDK's own exception message
verbatim (never a credential, never a raw response body) after its
stable code prefix; destination paths for persisted images are still
generated internally, never trusted from a provider-supplied filename;
generation actions still flow through the existing authenticated-actor
plumbing. Nothing in this release reads, logs, or persists an API key
value at any point in the readback-verification, diagnostic-recording,
or provenance-construction paths added above.

### Verification

- `ast.parse` on every edited backend/package file (`artwork/
  pipeline.py`, `generation/providers/openai_artwork.py`,
  `apps/studio/backend/app/services/artwork_authoring_service.py`).
- `tsc -b --noEmit` across the frontend: clean, zero errors, after
  adding `ArtworkTakeSummary.image.checksum`.
- New unit test module `packages/numeria-forge/tests/generation/
  providers/test_openai_artwork_diagnostic_codes.py`: a parametrized
  test proving all 8 `OpenAIArtworkProvider.generate()`-level
  exception classes (`AuthenticationError`, `RateLimitError`,
  `BadRequestError`, `PermissionDeniedError`, `UnprocessableEntityError`,
  `APITimeoutError`, `APIConnectionError`, `APIError`) map to their
  correct stable code, plus the bare-`Exception` fallback, the
  `generation.invalid-output` rename, the `reference_images_supported`
  provenance key, the `readiness().display_name` rename, and a
  regression check that the pre-existing style-provenance threading
  (v1.1.0) is untouched. New unit test module `packages/numeria-forge/
  tests/artwork/test_generate_result_diagnostics.py` covers
  `GenerateResult.diagnostics`'s field shape and default. Real pytest
  is not installable in this offline sandbox (no live network,
  confirmed again this release via `ModuleNotFoundError` for `pytest`/
  `fastapi`/`pydantic`/`openai`) -- both new test files were executed
  directly by running their exact assertions through a scratch runner
  that imports the real, unmodified `numeria_forge` modules (not
  pytest's collector), and all pass. Whoever deploys this with a real
  `pytest` install can run these files unmodified.
- A real (not mocked) proof of concept run against this Foundation's
  own live Detective Derivative Canon, using the always-ready
  `DeterministicRenderProvider` for the "everything succeeds" path
  (this sandbox still has no outbound network access, so
  `OpenAIArtworkProvider.generate()` itself could not be exercised
  against the real OpenAI API here -- see that module's own docstring):
  a real `generate_take()` call against `NUM-ARTWORK-000001` (`NUM-
  ARTTAKE-000020`, attempt 8) produced a Take with `diagnostics=()`,
  a fully populated `generation.creative_brief` block, quality status
  `WARNING`, and passed readback-checksum verification silently (the
  common case: no diagnostic, no error). Two additional hand-written
  fake-provider stubs (conforming to the legacy `ArtworkProvider`
  protocol, never registered in `defaults.py`) were used to
  deterministically trigger `generation.reference-images-unsupported`
  and `generation.quality-failed` respectively, confirming both fire
  correctly and are recorded (not raised) -- these two synthetic-
  provider verification Takes were deleted after confirming the
  diagnostics fired, since a non-real `provider_id` has no place in
  this Foundation's permanent Canon. `NUM-ARTTAKE-000020` (real
  placeholder provider, real Canon dependencies) is this release's
  one committed proof-of-concept artifact.
- A full real compile (`FoundationCompiler().compile()`) run twice
  back-to-back against this Foundation with `NUM-ARTTAKE-000020` and
  its relationship present: `success=True`, 0 errors, 77 warnings both
  times (identical to v1.6.3's own last recorded count) -- confirming
  this release's new provenance fields don't trip any validator and
  introduce no new build-time nondeterminism.

## v1.6.5 -- "Image-First Result Card"

Direct producer feedback after the first real OpenAI-generated take
went through the v1.6.4 pipeline: the Result Card buried its own
emotional payoff. The image existed in the DOM (it was never actually
missing), but it competed for attention with a six-field metadata
grid and sat visually behind the celebration header and badges rather
than commanding the card the moment it renders. This release inverts
that hierarchy and gives Take History the same treatment.

### Result Card: image first, everything else after

The generated image now renders immediately below the card's title --
before the Take id, before the approval/quality badges, before
Provider/Model. It's also considerably larger (`max-height` raised
from `560px` to `720px`) and now carries a soft elevation shadow
(`--numeria-shadow-hero`) instead of a flat border, visually marking
it as the card's hero content rather than one attachment among many.

Everything that used to sit in a dense six-field grid alongside the
image -- Provider, Model, the raw generation timestamp, pixel
dimensions, and both checksums -- is now split by importance:
Provider and Model (what a producer actually wants to know at a
glance) stay in a compact summary block directly under the image,
right where the Take id and status badges are. The purely audit-trail
fields -- timestamp, dimensions, both checksums -- moved into the
existing Advanced panel, one click away, never deleted. Diagnostics
and failed quality checks stay visible in the primary view (they're
safety-relevant, not just provenance trivia) directly below the
summary block, before the action row.

### Take History: git-commit-with-a-preview

Every attempt in the History list now renders its own 56×56 thumbnail
(lazy-loaded) to the left of its "Attempt N" label and status badges,
instead of a plain text row. The goal named directly in the feedback
that prompted this release: scan the images to recognize the take you
remember, and read the badge only to confirm its status -- rather
than reading "Attempt 3" and having to click "View" blind to see what
it actually looked like.

### What didn't change

No backend change was needed -- every field this release re-positions
was already present on `ArtworkTakeSummary`/`ArtworkDetail` (the open-
dict `image`/`generation`/`quality` fields v1.6.4's own note already
relied on). This is a pure frontend reflow: JSX reordering plus CSS.
No new component, no new API call -- the History thumbnails reuse the
exact same `mediaUrl("artwork-take", take.id)` call the Result Card's
own image already made, just once per attempt instead of once for the
active one.

### Verification

- `tsc -b --noEmit` across the frontend: clean, zero errors.
- Static structural check: `<Card>`/`</Card>` tag counts balanced (6
  each) after the JSX reorder; exactly one `artwork-generation-result-
  image` and one `artwork-generation-history-thumb` reference, ruling
  out an accidental duplicate block from the rewrite.
- Visual/static review of the full re-ordered Result Card and History
  JSX against the feedback's own mockup: title -> image -> Take id/
  badges/Provider/Model -> diagnostics/quality warnings -> actions ->
  Advanced (timestamp/dimensions/checksums/raw prompt/raw JSON), and
  History as thumbnail + Attempt label + status badges + View.

## v1.6.6 -- "Scene Illustration Generation"

Direct producer feedback after using the real (OpenAI-backed) Character
generation path end to end: a Character's own generated Artwork never
appeared on the Book page it should illustrate. Not a bug in either
pipeline -- `generate_take()` (Character portraits/turnarounds/etc.)
and `generate_scene_take()` (Scene illustrations) have always targeted
two different Canon slot types, `Artwork` and `SceneArtwork`, and only
`Artwork` had a Studio generation path. `generate_scene_take()` itself
has existed, fully governed (readback-checksum verification, the same
`generation.creative_brief` block, the same 10 diagnostic codes), since
v0.70.0 -- it simply had no CLI command, no production-job handler, and
no Studio surface. This release adds the missing Studio path -- a
parallel "Generation Mode" alongside Character Artwork, targeting the
`SceneArtwork` slot a Book's own page already references -- and fixes
two real correctness gaps that quietly stood between "Publish" and "the
Book shows it": `resolve_book()`'s naive `takes[0]` take selection, and
the total absence of any automatic Book recompile tied to a publish.

### `resolve_book()`: publish now actually changes what a Book resolves

`books.resolver.resolve_book()` picked whichever `ArtworkTake` its own
`query.related(scene_artwork.id, "USES_ARTWORK_TAKE")` lookup happened
to return first -- for a slot with more than one take (any slot that's
ever been regenerated), that's not necessarily the currently published
one, and is never guaranteed stable across compiler runs. Fixed to
prefer the take with `published: true`, falling back to the same
`takes[0]` behavior only when no take is published yet (preserving this
release's own real-data proof that a Book with zero SceneArtwork
publishes still compiles exactly as before). Verified directly against
this Foundation's own live Detective Derivative Canon: publishing a
fresh take for `NUM-SCNART-000001` (Scene 1's illustration slot, already
carrying one prior take from v0.70.0's own proof-of-concept) correctly
unpublished the old take and made `resolve_book("NUM-BOOK-000001")`
resolve the new one -- not the old, not an arbitrary one.

### `find_book_ids_for_scene()`: the missing Scene -> Book lookup

New function in `numeria_forge.books.resolver` (exported from
`numeria_forge.books`): given a `scene_id`, scans `BookPage` entities
(a simple direct-pointer entity type -- no relationship traversal
needed, matching `resolve_book()`'s own approach to the same data) for
every one whose `scene.id` matches, and returns the unique, sorted set
of `book.id`s that compose it. This is the one piece of plumbing that
was actually missing to make "Publish -> Book updates" possible at all
-- without it, nothing in this Foundation could answer "which Book(s)
does this Scene's illustration affect?"

### Studio backend: a parallel Target -> Brief -> Generate path

Four new pieces, deliberately mirroring the Character Artwork path's
own shape field-for-field rather than inventing a new one:

- `list_scene_illustration_targets()` -- every CANON `SceneArtwork`
  slot with a resolvable CANON `Scene`, with that Scene's participants
  (display only -- never a generation input) and its Book placement
  (page number, layout, book title -- `None` when not yet placed).
- `get_scene_illustration_brief(scene_artwork_id)` -- the Scene
  counterpart to `get_creative_brief()`: resolves Style, Composition
  (against `target_use="scene_illustration"`), and Quality Profile the
  same way `generate_scene_take()` itself will, with no Appearance,
  Reference Set, or ScenePlan rows -- `generate_scene_take()` has no
  such parameters, so this brief simply doesn't fabricate always-empty
  ones for them.
- `generate_for_scene_target(request)` -- the "Generate" action itself:
  no Artwork-slot find-or-create step (unlike the Character path, a
  `SceneArtwork` slot is a pre-existing, producer-selected Canon
  record, never created here), calls `artwork_pipeline.
  generate_scene_take()` directly.
- `_recompile_books_for_published_take(take)` -- called as the last
  step of `publish_take()`, after the publish itself already succeeded.
  Reads the take's own `artwork.id` slot pointer; if (and only if) that
  slot is a `SceneArtwork`, resolves its Scene, calls
  `find_book_ids_for_scene()`, and recompiles each affected Book via
  the exact same `book_studio_service.compile_book()` `forge book
  compile` and Book Studio's own manual Compile action already call --
  never a parallel, potentially-divergent implementation. A recompile
  failure is swallowed (`except Exception: continue`) rather than
  rolling back the publish that already succeeded; the empty
  `recompiled_book_ids` list is itself the signal, and Book Studio's
  own manual Compile remains available to retry by hand. Publishing a
  Character Artwork take never touches this path at all --
  `recompiled_book_ids` stays `[]`, zero behavioral change to the
  Character flow this release doesn't touch.

`get_artwork_detail()` and `list_takes()` both relaxed their entity-type
check from `== "Artwork"` to `in ("Artwork", "SceneArtwork")` -- every
other field on `ArtworkTakeSummary`/`ArtworkDetail` (image, generation,
quality, validation) was already an open, untyped dict, so a
scene-illustration take needed zero new backend model code to render
correctly through the *existing* detail/History machinery.

Three new endpoints under `/api/artwork-authoring/scene-illustration/`:
`GET .../targets`, `GET .../brief?scene_artwork_id=...`, `POST
.../generate`. `TakeActionResponse` gained `recompiled_book_ids: list[str]`
(always `[]` for a Character Artwork publish).

### Studio frontend: Generation Mode, reusing the Result Card unchanged

`ArtworkGenerationPanel.tsx` gained a "Generation Mode" toggle (Character
Artwork / Scene Illustration) above the existing Target card. Selecting
Scene Illustration swaps the Target card's fields (Character / Scene /
Artwork Type selects) for a Scene picker, a read-only "Character(s):
inferred from the Scene" line, and a read-only Book-placement line --
and swaps the Resolved Creative Brief's five rows for the narrower
three (Style / Composition / Quality Profile) that `SceneIllustration
BriefResponse` actually carries. Everything below that -- Provider
selection, Generation Readiness, the Generate button, and critically
the entire Result Card and Take History -- is completely unmodified:
both `generateForTarget()` and `generateForSceneTarget()` return the
same `take_id`/`image_path`/`width`/`height`/`validation_*` shape, and
`getArtwork(artworkId)` already accepts either an `Artwork` or
`SceneArtwork` id generically (see the backend relaxation above), so
the "after generation" experience a producer already knows never had
to be duplicated. A publish that triggers an automatic recompile
surfaces a "Book updated: NUM-BOOK-000001." note directly on the same
Result Card, right where the Publish button that triggered it lives.

### What didn't change

The Character Artwork flow (`generate_take()`, `generate_for_target()`,
every existing endpoint, every existing field in the Target/Brief/
Provider/Readiness cards) is byte-for-byte unmodified -- this release
adds a parallel path, per the feedback's own explicit request ("I
wouldn't change the current Character generation flow at all"), rather
than reworking the one that already worked.

### Verification

- `ast.parse` on every edited backend/package file (`books/resolver.py`,
  `books/__init__.py`, `artwork/pipeline.py`, `artwork_authoring.py`
  models/service/router).
- `tsc -b --noEmit` across the frontend: clean, zero errors.
- A real (not mocked) proof of concept against this Foundation's own
  live Detective Derivative Canon, using the always-ready
  `DeterministicRenderProvider` (this sandbox has no outbound network
  access, so `OpenAIArtworkProvider` itself could not be exercised
  here): `generate_scene_take()` against `NUM-SCNART-000001` produced
  `NUM-ARTTAKE-000023` with zero diagnostics; approving and publishing
  it correctly unpublished the slot's prior take (`NUM-ARTTAKE-000005`)
  and made `resolve_book("NUM-BOOK-000001")` resolve the new take, not
  the old one -- proving the `resolve_book()` fix. A real, direct
  `compile_book()` call against `NUM-BOOK-000001` then produced HTML
  that references `NUM-ARTTAKE-000023`'s own image path -- proving the
  full "Publish -> Book immediately shows the new image" chain end to
  end, not just each piece in isolation. `NUM-ARTTAKE-000023` (real
  placeholder-provider take, real Canon dependencies, real publish) is
  this release's one committed proof-of-concept artifact, matching
  v1.6.4's own precedent.
- A full real compile (`FoundationCompiler().compile()`) run twice
  back-to-back against this Foundation with the new take and
  relationship present: `success=True`, 0 errors, 77 warnings both
  times -- identical to the count recorded before this release, and
  identical between both runs -- confirming this release introduces no
  new build-time nondeterminism.

## v1.6.7 -- "Scene Artwork Resolution Fix" (verification) + Asset Kind Badge

Direct follow-up question after v1.6.6 shipped: does Scene Illustration
mode's "Generate" actually call `resolve_scene_artwork(scene_id)`, or
does it silently fall through to the Character path's
`resolve_character_artwork(...)`? The suspicion was specific and
falsifiable -- inspect a Scene-generated Take's parent Artwork; if it
names a Character turnaround, the bug is confirmed, if it names a
Scene Illustration, it isn't.

### The resolution bug: not present

Traced the real call chain end to end, not just read the code in
isolation: `ArtworkGenerationPanel.handleGenerate()` branches on
`mode` and calls `generateForSceneTarget({ scene_artwork_id })` --
never `generateForTarget()` -- for Scene Illustration mode (`Artwork
GenerationPanel.tsx` line ~562). That reaches `POST /api/
artwork-authoring/scene-illustration/generate`, `ArtworkAuthoringService
.generate_for_scene_target()`, and `artwork_pipeline.generate_scene_take
()` -- which loads the named `SceneArtwork` entity directly (raising
`ArtworkPipelineError` if the id doesn't resolve to one), reads its own
`scene: {id: ...}` pointer, and builds the prompt via `build_scene_prompt
()` from the Scene's own Canon fields. Nowhere in this path does a
Character id or `resolve_character_artwork()`-equivalent get consulted.
Confirmed directly against this Foundation's own real proof-of-concept
take from v1.6.6, `NUM-ARTTAKE-000023`: its `artwork: {id: ...}` pointer
is `NUM-SCNART-000001` (type `SceneArtwork`, name "Derivative Meets
Delta -- Scene Illustration"), matching the acceptance criteria's own
"not a bug" example verbatim, not its "bug confirmed" one. `v1.6.6`'s
own Acceptance Criteria diagram (`Scene -> resolve_scene_artwork(scene_id)
-> SceneArtwork -> ArtworkTake -> Publish -> Book reflects it`) already
describes the real, shipped path.

### What the investigation did surface: a real Regenerate bug

`AssetDetailPanel`'s "Regenerate" button (Production Assets Studio,
v0.98.0) always called `generateArtwork(artwork_id)` -- the Character-
only `POST /artwork/{artwork_id}/generate` endpoint, which calls
`generate_take()` and raises against a `SceneArtwork` id. Clicking
Regenerate on a Scene take from this Studio would have failed. Fixed:
the button now checks `asset.artwork_kind` and calls
`generateForSceneTarget({ scene_artwork_id })` for a Scene take,
`generateArtwork()` (unchanged) for a Character take.

### Asset Kind Badge

Separately raised alongside the resolution question: Production Assets
had no way to tell a Character turnaround take from a Scene
illustration take apart at a glance -- exactly the ambiguity that made
the resolution question hard to answer visually in the first place.
This Foundation's `ArtworkTake` pipeline distinguishes exactly two real
slot kinds today (`Artwork` and `SceneArtwork` -- see `generate_take()`
vs. `generate_scene_take()`); "Book Cover"/"Concept"/"Reference" named
in the request aren't yet distinct Canon slot types, so this release
adds the two kinds that actually exist rather than fabricating three
that don't.

- `AssetSummary` (backend model) gained `artwork_kind: "character" |
  "scene" | null`, plus `scene_id`/`scene_name` alongside the existing
  `character_id`/`character_name` -- populated exactly once per take,
  never both, since a take fulfills exactly one slot type.
- `_AssetContext.resolve()` derives `artwork_kind` from the take's own
  `artwork.id` pointer's entity type -- the same discriminator
  `generate_take()`/`generate_scene_take()` already split on, restated
  here as a Studio-facing label. For a Scene take, `book_id` now also
  resolves (via v1.6.6's own `find_book_ids_for_scene()`) -- a gap this
  class's own docstring previously called out by name ("not resolved
  here: which *Story*/Book a SceneArtwork's illustration belongs to").
- `list_artwork_takes()` gained an `artwork_kind` filter, mirroring
  every other column's existing filter shape.
- Production Assets (`AssetManagementStudio`/`AssetDetailPanel`): a new
  "All kinds" filter dropdown, a Kind badge on every grid card and the
  detail header (violet for Character, teal for Scene -- a distinct hue
  family from the status badges so the two never get confused), and the
  Metadata panel's "Character" row now reads "Scene" with the Scene's
  own name for a Scene take instead of showing blank Character fields.

### Verification

- `ast.parse` on every edited backend file.
- `tsc -b --noEmit` across the frontend: clean, zero errors.
- Real, direct re-derivation against this Foundation's own Canon
  (bypassing the FastAPI app layer, which this offline sandbox can't
  import): `NUM-ARTTAKE-000023`'s and `NUM-ARTTAKE-000005`'s `artwork.id`
  both resolve to a `SceneArtwork` entity (kind "scene"); a Character
  take (`NUM-ARTTAKE-000001`) resolves to an `Artwork` entity (kind
  "character") -- confirming the new discriminator lands correctly on
  real data, including the exact take named in the original bug report.
  `find_book_ids_for_scene("NUM-SCN-000001", query)` returns
  `("NUM-BOOK-000001",)` -- confirming a Scene take's `book_id` now
  resolves too.
- Full `FoundationCompiler().compile()` run twice back-to-back:
  `success=True`, 0 errors, 77 warnings both times -- unchanged from
  the v1.6.6 baseline; this release touches no Canon content, only
  Studio-layer read/display code.


## v1.9.1 -- "Published Scene Artwork Propagation Fix"

A bug report, quoted here for fidelity: after publishing a new Scene
Illustration take, "the Book continues showing the old take" --
suspected root cause, `SceneArtwork.published_take_id` not being kept
in sync on publish, with `resolve_book()` possibly falling back to a
positional or stale take instead. Explicitly *not* the same question
v1.6.7 above already answered ("does Generate dispatch to the right
slot kind") -- this is one level deeper: once a take already fulfills
the correct `SceneArtwork` slot, does *publishing* it correctly update
what that slot's own Canon record says is live?

### Root cause: confirmed, but not where first suspected

`numeria_forge.books.resolver.resolve_book()` was never actually
broken: it walks the `USES_ARTWORK_TAKE` relationship graph and has
always preferred whichever take carries `published: true` over
`takes[0]` (see the pre-existing v1.6.6 comment in `resolver.py`).
Real proof: `NUM-BOOK-000001`'s own compiled `manifest.json` already
recorded `NUM-ARTTAKE-000023` for page 1 (the latest published take at
the time) before any of this release's code changed -- the compiler
pipeline itself was correct end to end.

The actual bug: `SceneArtwork` has always carried a real,
pre-existing `published_take: {id: ...}` pointer field -- read by two
real consumers, `BookMediaValidator` (`domain.canon.validation.
book_composition`, an opt-in validator) and Book Studio's own frontend
page-dependency view (`BookStudio/bookProfile.ts`, which derives
"which take is live for this page" from this exact field for its
read-only client-side rendering, without a network round trip) -- but
`artwork_pipeline.publish_take()` never wrote to it. It only ever
toggled the take's own `published` boolean and unpublished siblings.
The field was set once, whenever a `SceneArtwork`'s proof-of-concept
content was first authored, and then frozen forever regardless of how
many times a producer published a new take afterwards.

Confirmed against this Foundation's own real data before any fix:
`NUM-SCNART-000001.published_take.id` still read `NUM-ARTTAKE-000005`
even though `NUM-ARTTAKE-000023` had been published later and was
already the one the real compiled Book used. `BookMediaValidator` was
silently emitting a false "references ArtworkTake ..., which is not
published" warning for this exact SceneArtwork the entire time -- the
validator was correct given the data it was fed; the data itself was
stale. Book Studio's frontend view would have shown the same stale
take indefinitely, which is the literal "Book continues showing the
old take" symptom reported, even though the actual compiled artifact
on disk was already right.

### Fix

- `numeria_forge.artwork.pipeline`: `publish_take()` (still the public
  entry point every existing caller uses) is now a thin wrapper around
  new `publish_take_with_result()`, which looks up the take's real
  parent entity and its actual type (`SceneArtwork` -> `"scene"`,
  `Artwork` -> `"character"`, dispatched by the live entity, never
  assumed) and, only for a `"scene"` parent, atomically rewrites that
  `SceneArtwork`'s own `published_take: {id: <take_id>}` immediately
  after flipping the take's own `published: true` -- via the same
  `_rewrite_entity()` helper v1.6.8's Identity Lock Rule already
  established for writing a non-take Canon entity. Returns a
  `PublishResult(take, parent_kind, parent_id)`.
- `numeria_forge.books.resolver.resolve_book()`: now reads
  `scene_artwork.get("published_take")` first and, when it resolves to
  a real `ArtworkTake` via `query.get(...)`, uses it definitively --
  "no positional or approved-status fallback should override a valid
  published pointer." The pre-existing graph-search-for-a-published-
  take logic still runs, unchanged, as the fallback for a `SceneArtwork`
  whose pointer is missing or dangling (an older record predating this
  release, or a slot that has genuinely never had anything published).
- Studio backend (`ArtworkAuthoringService.publish_take()`,
  `TakeActionResponse`): gained `parent_kind`, `parent_id`,
  `affected_books` (every Book depending on the take's Scene, whether
  or not its recompile succeeded -- a superset of the pre-existing
  `recompiled_book_ids`), and `books_refreshed` (true only when
  `affected_books` is non-empty and every one of them recompiled). The
  success message becomes "Book updated -- `<title>` now uses Take
  `<numeric id suffix>`." for every recompiled Book, using each Book's
  real `title` field, not its id.
- Studio frontend: `ArtworkGenerationPanel` (the Generate view's own
  Publish action) and `AssetManagementStudio` (Production Assets'
  Publish action) both now call the shared `StudioContext`'s
  `refreshStudio()` after a `books_refreshed` scene publish -- "refresh
  Canon; invalidate the Book query" -- so Book Studio's own
  `bookProfile.ts` (which now reads the correctly-maintained
  `published_take` field) reflects the newly published take without a
  producer needing to separately reload the page.
- Existing stale data self-healed as a side effect of simply
  re-publishing each `SceneArtwork`'s already-live take through the
  fixed pipeline once (`NUM-SCNART-000001` through `NUM-SCNART-000006`)
  -- no direct YAML edits, no special-cased migration script; the same
  code path a producer's next ordinary publish click already goes
  through.

### Regression test

Reproduced the user's own essential scenario against real
`NUM-SCNART-000002` / `NUM-BOOK-000001` data, not synthetic fixtures:
Take A (`NUM-ARTTAKE-000006`) published, Book resolves Take A;
generated, approved, and published a real new Take B
(`NUM-ARTTAKE-000030`); then -- critically -- reloaded the Canon fresh
(`CanonLoader().load()` again, a new `Canon`/`CanonicalKnowledgeModel`
instance, not the ones the mutations above already held in memory,
simulating a backend restart) before every final assertion:
`SceneArtwork.published_take.id == Take B`, `resolve_book()` resolves
Take B, the recompiled `manifest.json` records Take B for that page,
and Take A's own `published` flag reads `False`. All passed.

### Verification

- `ast.parse` on every edited Python file; `tsc -b --force` across the
  whole frontend: clean, zero errors.
- Full default validator sweep (`build_default_registry().active_
  pipeline()`) against the real Canon: 0 errors, 80 warnings, none
  referencing any `SceneArtwork`/`ArtworkTake` id this release touched
  -- the previously-silent false "not published" warning on
  `NUM-SCNART-000001` is gone now that its `published_take` field is
  correct.
- `FoundationCompiler(discover_extensions=False).compile()`:
  `success=True`.

## v1.9.2 -- "Scene Illustration Generation UX Fix"

### What the spec assumed vs. what already existed

The v1.9.2 request read as a from-scratch feature: expose Scene
Illustration as an explicit generation mode, because Artwork Studio
"exposes only character-reference artwork types." Reading the actual
code (`ArtworkGenerationPanel.tsx`, `artwork_authoring_service.py`,
`artwork_authoring.py`) turned up something different -- **v1.6.6
("Scene Illustration Generation") had already built almost this exact
feature**: a `GenerationMode = "character" | "scene"` radio toggle;
a Scene target card with a required Scene picker, a read-only
participants list, and Book-placement context; a parallel
`SceneIllustrationBriefResponse` resolution path (`getSceneIllustrationBrief()`)
with its own mode-correct copy ("What Numeria will use to illustrate
`<Scene>`.", not "...to produce `<Character>`."); scene-specific
readiness rows; and a dedicated `generateForSceneTarget()` call that
targets the `SceneArtwork` slot through `generate_scene_take()`,
never the `CharacterArtwork` path. None of that needed to be rebuilt.

The real, narrower gap between what v1.6.6 shipped and what this
spec asked for was five things:

1. The Generate button always read "Generate Artwork," regardless of
   mode -- the spec's own explicit complaint ("Do not label it
   generically as `Generate Artwork` when Scene Illustration mode is
   active.").
2. The backend's two generation endpoints (`generate-for-target`,
   `scene-illustration/generate`) had no explicit `generation_mode`
   wire field or stable diagnostic codes for a caller that gets the
   mode wrong.
3. There was no Book Studio -> Artwork Studio deep link: opening
   Artwork Studio from a Book page always landed on Character Artwork
   mode with nothing preselected.
4. The v1.9.1 publish-response shape (`parent_kind`, `affected_books:
   string[]`, `books_refreshed: bool`) needed a deliberate decision
   against this spec's own JSON example (`parent_type`,
   `affected_books` as `{id, name}` objects, `books_refreshed` as an
   int) -- addressed below.
5. "If the Scene does not yet have a SceneArtwork, create one through
   the governed workflow" -- explicitly scoped out; see below.

### Reconciliation decisions (explicit, not silent)

**Publish response shape.** Kept the v1.9.1 shape exactly as shipped
(`parent_kind`, `affected_books: list[str]`, `books_refreshed: bool`)
rather than adopting this spec's example verbatim. The spec itself
says "this must use the v1.9.1 propagation workflow rather than
duplicating publication logic" -- the intent is reuse, and the
example JSON is illustrative of that intent, not a literal contract
to match field-for-field against an already-shipped, already-tested,
already-frontend-consuming response model. No code changed here.

**No auto-create-SceneArtwork workflow.** The spec's Scene Illustration
selection behavior asks that a Scene without an existing `SceneArtwork`
get one "through the governed workflow" before generation. No such
creation workflow exists anywhere in this codebase today (Scene
Illustration has always targeted a pre-existing, producer-authored
`SceneArtwork` slot -- see `list_scene_illustration_targets()`'s own
docstring). Building one is a real, separate feature, not a "UX fix,"
so it's out of scope here. The real acceptance scenario this release
is judged against (Scene 1 / `NUM-SCNART-000001`, matching the
spec's own worked example) already has a `SceneArtwork`, so this gap
doesn't block the scenario that matters; Book Studio's new "Open in
Artwork Studio" action is simply disabled, with an explanatory
`title`, for a page whose Scene has no `SceneArtwork` slot yet.

**`generation_mode` as an explicit, optional, validated field --
not a polymorphic dispatcher.** The spec's Req 8/9 describe a single
generation endpoint that dispatches on `generation_mode`, rejecting
ambiguous combinations like `scene_illustration` + `artwork_type:
turnaround`. This codebase never had one endpoint -- v1.6.6 built two,
type-distinct from the start (`GenerateForTargetRequest` has no
`scene_artwork_id`; `GenerateForSceneTargetRequest` has no `category`/
`artwork_type` at all), which already makes the spec's "invalid
mixed request" class of bug structurally impossible rather than
merely validated away. Collapsing them into one polymorphic request
would have been a real regression -- trading compile-time impossibility
for a runtime `if` -- so both endpoints were kept, and `generation_mode:
str | None = None` was added to each request model purely as an
explicit self-description a caller can assert and have checked: `None`
(every existing caller) means "inferred from the endpoint," a value
that doesn't match this endpoint's own mode raises
`artwork.generation.invalid-type-for-mode` (a `ValueError` with `.code`
set, surfaced by the router as `{"code": ..., "message": ...}`, HTTP
409 -- the same contract v1.7.0 established for
`artwork.character-not-in-scene`). `generate_for_scene_target()`'s
"SceneArtwork not found" exception is additionally tagged
`artwork.generation.scene-artwork-not-found` for the same reason,
still surfaced as a 404 as before. The spec's other three recommended
codes (`scene-required`, `character-required`, `ambiguous-target`) are
enforced structurally by each request DTO's own required fields
(FastAPI/pydantic 422) rather than as a hand-written runtime check --
there is no shape in which either endpoint could be reached without
its own required identifying field already present.

### What changed

- `apps/studio/backend/app/models/artwork_authoring.py` --
  `GenerateForTargetRequest`/`GenerateForSceneTargetRequest` each
  gained an optional `generation_mode: str | None = None` field.
- `apps/studio/backend/app/services/artwork_authoring_service.py` --
  `generate_for_target()`/`generate_for_scene_target()` each validate
  an explicitly-supplied `generation_mode` against the mode that
  endpoint has always implemented, raising a `.code`-tagged
  `ValueError` (`artwork.generation.invalid-type-for-mode`) on
  mismatch; `generate_for_scene_target()`'s existing
  `SceneArtworkNotFoundError` is now additionally tagged
  `artwork.generation.scene-artwork-not-found`.
- `apps/studio/backend/app/routers/artwork_authoring.py` --
  `scene-illustration/generate`'s exception handling now mirrors
  `generate-for-target`'s existing `{"code": ..., "message": ...}`
  contract for both its `SceneArtworkNotFoundError` and `ValueError`
  branches.
- `apps/studio/frontend/.../ArtworkGenerationPanel.tsx` -- the
  Generate button now reads "Generate Character Artwork" /
  "Generate Scene Illustration" depending on the active mode, never
  the generic "Generate Artwork"; the panel now also consumes an
  incoming `selectedId`/`selectedEntity` from `StudioContext` on
  mount -- when it resolves to a `SceneArtwork`, the panel switches
  to Scene Illustration mode, preselects that `SceneArtwork`, and
  clears the selection so it doesn't fight a producer's later manual
  choices.
- `apps/studio/frontend/.../BookStudio.tsx` (+ `.css`) -- each page's
  Dependencies card gained an "Open in Artwork Studio" action, enabled
  only when that page's Scene already has a resolvable `SceneArtwork`;
  it calls the same `selectEntity()` + `setActiveSection("artwork")`
  cross-Studio navigation primitives `ArtworkGenerationPanel`'s own
  "Open Appearance Bible" action (v1.8.0) already established, rather
  than inventing a new query-param router.

### Verification

Real-data run against `NUM-SCNART-000001` ("Derivative Meets Delta --
Scene Illustration", published take `NUM-ARTTAKE-000023`, matching the
spec's own worked example) and `NUM-BOOK-000001`:

- **Scenario 1** (generate): `generate_scene_take()` produced a new
  draft `NUM-ARTTAKE-000031` whose `artwork: {id: ...}` pointer is
  `NUM-SCNART-000001`; `SceneArtwork.published_take` and
  `resolve_book()`'s resolution both still pointed at Take 23
  immediately after.
- **Scenario 2** (publish): approved and published Take 31 via
  `publish_take_with_result()`; a **fresh** `CanonicalKnowledgeModel`
  reload (new `CanonLoader().load()`, not the in-memory instance the
  mutations ran against) confirmed `SceneArtwork.published_take.id ==
  "NUM-ARTTAKE-000031"`, Take 23's `published` flag is `False`, Take
  31's is `True`, `find_book_ids_for_scene()` returns `NUM-BOOK-000001`,
  and `resolve_book()` now resolves Take 31 -- persisted, not merely
  correct in memory.
- **Scenario 3** (character turnaround with Scene provenance):
  generated a new turnaround take for Delta under her existing
  `CharacterArtwork` slot (`NUM-ARTWORK-000009`); confirmed the new
  take's parent pointer is that `Artwork`, never `NUM-SCNART-000001`,
  and that `SceneArtwork.published_take` was untouched by the call.
- **Scenario 4** (invalid mixed request): since pydantic/FastAPI
  aren't importable in this sandbox (no network access to install
  them; the backend's own `.venv` is a machine-local broken symlink),
  the exact branch condition added to both service methods was
  reproduced standalone and exercised directly: a `generation_mode`
  that contradicts the endpoint it's posted to raises with `.code ==
  "artwork.generation.invalid-type-for-mode"` in both directions;
  omitted or matching `generation_mode` passes through unchanged,
  confirming backward compatibility for every existing caller.
- Full default validator sweep after all of the above: 80 diagnostics,
  **0 errors** -- identical error count to the v1.9.1 baseline, no
  regressions from the new takes/publish state.
- `npx tsc -b --force` across the whole frontend: clean, zero errors,
  both before and after the Book Studio + Artwork Generation Panel
  changes.
- Scenario 5 (Book Studio deep link) and the disabled-when-unresolved
  action state were verified by code review + `tsc` rather than a
  live browser session -- no headless browser is available in this
  sandbox; the navigation reuses the identical `selectEntity()` +
  `setActiveSection()` primitives already exercised end-to-end by the
  v1.8.0 "Open Appearance Bible" action.


## v1.11.0 -- "Scene Illustration Storytelling Pass"

### Why

User feedback on the v1.9.2 panel (workflow-clarity score 8.5/10)
identified that the remaining gap was entirely about *context and
consequence*, not architecture: the header text stayed generic even in
Scene Illustration mode, the hero only showed a scene name instead of
"which book, which page, which illustration am I replacing," there was
no creative brief, no pipeline status, no prominent view of the
currently published take, and no visibility into which Book/Reel/
Animation a new take would silently update on publish. The ask: "The
page should feel like you're directing a scene in a film studio rather
than filling out a configuration form."

### What changed -- no backend, no schema changes

Every field the redesign needed was already present in the
client-side entity graph `useStudio()` loads once for the whole app,
continuing this codebase's "no new endpoint, the graph already has
it" pattern:

- `Scene.narrative_beat`, `Scene.atmosphere.mood` (Story Cinematics,
  v0.63.0), `Scene.summary`, `Scene.visual_action`,
  `Scene.misconception_addressed` / `Scene.transition_to_lesson`
  (Story Production Card, v0.46.0) -- feed the new Creative Goal card.
- `ScenePlan.sequence`, `ScenePlan.purpose` (Scene Planning
  Foundation, v1.6.0) -- feed the "Scene N" hero badge and the
  Creative Goal's Purpose field.
- `Reel.book` / `AnimationDirection.reel` pointers (v0.75.0 /
  v0.84.0) -- resolved the same "direct-pointer scan" way
  `_resolve_scene_page_context()` already resolves Book/Page/Layout
  for a Scene, just walked one hop further for the Publishing Impact
  card.
- `ArtworkPreview` (`artwork_authoring_service.py`, unchanged) already
  carried `take_id`, `published`, `approval_status` -- enough to
  derive every pipeline stage (Generate / Review / Approve / Publish)
  without a new field.

New pure helper module: `sceneStoryProfile.ts`
(`components/authoring/ArtworkGenerationPanel/`) --
`resolveSceneCreativeContext()`, `resolveDownstreamImpact()`,
`buildScenePipeline()`. Same shape as `bookProfile.ts` /
`dashboardProfile.ts`: side-effect-free, takes the already-loaded
`entities` array plus IDs already in hand, returns view-model objects.

### Frontend changes

- **`ArtworkGenerationPanel.tsx`** -- header is now mode-aware
  (`Generate Character Artwork` / `Generate Scene Illustration`, each
  with mode-specific subtext and, in Character mode, an examples
  list). Scene mode's old plain Character/Book Placement fields were
  replaced with a Scene Story hero (`Scene N` badge, scene title, book
  / page / layout placement line, participant chips, and -- when a
  published take already exists -- a "Generate New Version" CTA wired
  to the existing `handleGenerate`). Three new cards follow the
  Target card in scene mode only: **Creative Goal** (goal text + Mood
  / Purpose / Educational Focus), **Production Pipeline** (7-stage
  checklist: Scene Planned -> Creative Brief -> Generate -> Review ->
  Approve -> Publish -> Book Updates Automatically), and **Publishing
  Impact** (Book / Story Reel / Animation consumers, each flagged
  present/absent, with the "publishing a new take updates all
  published consumers" note).
- **`ArtworkStudio.tsx`** -- `ArtworkGenerationView()` simplified to a
  thin wrapper; the header it used to render now lives inside
  `ArtworkGenerationPanel` itself since the header content is mode-
  dependent and the panel already owns `mode`.
- **`ArtworkGenerationPanel.css`** -- new rules for the header, scene
  story hero, character chips, creative-goal definition list,
  pipeline stage pills (`.is-done` modifier), and impact list
  (`.is-present` modifier), all reusing the file's existing
  `--numeria-*` design tokens rather than introducing new ones.

### Verification

- `npx tsc -b --force` across the frontend: clean, zero errors.
- Real-data check against `NUM-SCN-000004` ("The First Clue of
  Change") / `NUM-SCPLAN-000004`: `resolveSceneCreativeContext()`
  correctly resolves `sequence: 4`, `narrativeBeat: "discovery"`,
  `mood: ["Focused", "Attentive"]`, `purpose` from the ScenePlan, and
  `educationalFocus` from `misconception_addressed`.
- Downstream chain confirmed against `NUM-BOOK-000001`: `Reel`
  `NUM-REEL-000001` points `book.id -> NUM-BOOK-000001`;
  `AnimationDirection` `NUM-ANIMDIR-000002` points
  `reel.id -> NUM-REEL-000001` -- `resolveDownstreamImpact()` resolves
  both hops correctly, matching the panel's existing single-hop Book
  Placement resolution pattern.
- No headless browser available in this sandbox; visual layout was
  verified by code review against the CSS rules added, consistent
  with how v1.9.2's deep-link actions were verified.
