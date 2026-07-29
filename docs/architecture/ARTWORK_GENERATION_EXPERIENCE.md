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
