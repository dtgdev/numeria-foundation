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
