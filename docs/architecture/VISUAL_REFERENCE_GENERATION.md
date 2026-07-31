# Visual Reference-Driven Scene Generation (v1.17.0)

v1.5.0 taught `CharacterReferenceSet` and the artwork provider
interface how to carry reference images -- but only Character Artwork
generation (`generate_take()`) ever used them. Scene Illustration
generation (`generate_scene_take()`) built its prompt from text alone:
Style Bible, Composition Bible, Appearance descriptors, and the Scene's
own governed fields, none of which is a real image. A Scene with two
named characters had no way to tell the provider what either of them
actually looks like beyond prose. This release closes that gap: when a
Scene's participants have published Character Artwork, that artwork
now travels with the generation request as an actual reference image,
not just a description.

```
A Scene names its participants (existing FEATURES_CHARACTER data).
Each participant's active CharacterReferenceSet is auto-discovered (v1.5.0's own resolver, unchanged).
Resolved references are woven into the scene prompt as an Identity Lock clause.
A reference-capable provider receives the actual reference images alongside the prompt.
The resulting ArtworkTake records exactly which reference sets anchored it.
```

## Identity Lock, extended to scenes

v1.16.0 defined Identity Lock for portraits: preserve face, eyes,
hair, skin tone, age, body proportions, signature accessories, and
default clothing silhouette, while pose/expression/camera/lighting/
background/object-interaction are free to vary. This release applies
the same KEEP/MAY-VARY split to Scene Illustration, worded into the
prompt as a single new clause (`_visual_reference_clause()`,
`numeria_forge/artwork/prompt.py`):

```
VISUAL REFERENCE -- ANCHORED. The published Character Artwork
referenced below is the visual baseline for every named character in
this scene. REFERENCE IMAGE SET for <Character>: N published reference
image(s) (<roles>)[; repeated per character]. Must preserve per
character: face, eyes, hair, skin tone, age, body proportions,
signature accessories, default clothing silhouette. May vary freely:
pose, expression, camera angle, lighting, background, object
interaction.
```

The clause only appears when at least one participant has a resolved
reference set -- a Scene where nobody has published artwork yet
produces the exact same prompt text as before this release (verified
below).

## Reuse, not rebuild

Nothing about reference resolution, checksumming, or provider dispatch
is new. `generate_scene_take()` (`artwork/pipeline.py`) now loops over
`scene_participant_ids` and calls the same `_resolve_optional_reference_set()`
helper `generate_take()` has used since v1.5.0 -- auto-discovery only,
same `ArtworkPipelineError` behavior when an auto-discovered set is
structurally broken (see Data Fix, below), same silent omission when a
Character genuinely has no reference set yet (Character Bootstrap,
v1.16.2). `build_scene_prompt()` gained one new parameter,
`character_references`, and flattens each resolved participant's
`ResolvedReferenceAsset` list into the prompt's existing `references`
tuple, role-prefixed as `f"{character.id}:{asset.role}"` so multiple
characters' assets coexist without any change to
`ResolvedReferenceAsset` itself or to the provider bridge that
consumes it. `PROMPT_BUILDER_VERSION_WITH_VISUAL_REFERENCE = "1.5"` is
selected whenever any reference resolved, otherwise the version ladder
falls through to whichever of Composition/Style/base applied before.

Provenance is recorded on the `ArtworkTake` the same way v1.5.0 records
it for portraits: `generation.character_references` (list of
`{character_id, character_name, reference_set_id, reference_version,
asset_count}`) and a new `creative_brief.character_reference_set_ids`
key. The pre-existing `creative_brief.reference_set_id` (singular,
portrait-only) key is untouched.

## Provider: `images.edit()` instead of `images.generate()`

`OpenAIArtworkProvider` (`generation/providers/openai_artwork.py`)
previously hardcoded `supports_reference_images = False` -- it accepted
reference assets on the request but never sent them anywhere. This
release adds an explicit allowlist,
`MODELS_SUPPORTING_REFERENCE_IMAGES = {"gpt-image-1",
"gpt-image-1-mini", "dall-e-2"}` (an allowlist, not a blocklist,
because reference-image support isn't guaranteed forward-compatible
across every future OpenAI image model), and wires `capabilities.
supports_reference_images` to check membership. When a request offers
reference assets *and* the configured model supports them, `generate()`
opens each asset's file and calls `client.images.edit(image=...)`
instead of `client.images.generate()` -- the real OpenAI SDK entry
point for reference-guided generation. Every opened file handle is
closed in a `finally` block regardless of success, failure, or
exception, and a missing/unreadable reference file now surfaces as a
`generation.reference-image-read-failed` diagnostic instead of an
unhandled `OSError`. Models outside the allowlist (e.g. `dall-e-3`)
route through the pre-existing `images.generate()` path unchanged, even
when reference assets are offered -- the capability gate, not the mere
presence of references, decides the endpoint.

## Studio: participant reference visibility

`SceneParticipant` (both the backend Pydantic model,
`app/models/artwork_authoring.py`, and the frontend TypeScript type,
`api/artwork-authoring.ts`) gained three new optional fields:
`reference_set_id`, `reference_take_id` (one representative published
take, for a thumbnail), and `reference_role` (that asset's role
label). `_scene_participants()` resolves them per-participant via the
same v1.5.0 resolver, wrapped in a per-participant
`try/except ReferenceResolutionError: pass` so one Character's
broken or absent reference set never breaks the whole picker list --
this stays a read-only preview, exactly as before.

`ArtworkGenerationPanel.tsx`'s Scene Story character chips now show a
small circular thumbnail (via the existing `mediaUrl("artwork-take",
...)` helper) and a link-badge for any participant with a resolved
reference set, with a title tooltip explaining what's anchored; a
one-line note appears under the chip row when at least one participant
has visual reference. Characters with no reference set yet (Character
Bootstrap) render exactly as before -- the plain silhouette glyph, no
badge, no note.

## Real-data proof

Ran `generate_scene_take(scene_artwork_id="NUM-SCNART-000001", ...)`
against the real "Derivative Meets Delta" scene (`NUM-SCN-000001`,
Detective Derivative + Delta). Produced `NUM-ARTTAKE-000065` with:

```
generation.prompt_version: "1.5"
generation.prompt contains: "VISUAL REFERENCE -- ANCHORED. ... REFERENCE
  IMAGE SET for Detective Derivative: 1 published reference image(s)
  (front_portrait). Must preserve per character: face, eyes, hair,
  skin tone, age, body proportions, signature accessories, default
  clothing silhouette. May vary freely: pose, expression, camera
  angle, lighting, background, object interaction."
generation.character_references: [{
  character_id: "NUM-CHR-000001", character_name: "Detective Derivative",
  reference_set_id: "NUM-CHARREF-000001", reference_version: "1.0",
  asset_count: 1
}]
generation.creative_brief.character_reference_set_ids: [{
  character_id: "NUM-CHR-000001", reference_set_id: "NUM-CHARREF-000001"
}]
```

Delta (`NUM-CHR-000002`) is correctly omitted from all of the above --
she has no `CharacterReferenceSet` authored yet, proving the
silent-omission-when-genuinely-absent path still works alongside the
hard-fail-when-broken path.

## Data fix: stale reference pointer

`NUM-CHARREF-000001`'s `front_portrait` role pointed at
`NUM-ARTTAKE-000016` (`approval_status: approved`, but
`published: False`) -- a pre-existing defect already flagged as a
`WARNING` by `CharacterReferenceSetValidator` before this release
(first surfaced in the v1.16.2 real-data proof). Without a fix, every
reference-set auto-discovery for Derivative would hard-fail per
`_resolve_optional_reference_set()`'s existing (and correct)
error-propagation behavior, making this release's core feature
undemonstrable. Repointed to `NUM-ARTTAKE-000022`, the actually
published take for the same Artwork slot (`NUM-ARTWORK-000001`). A
full governance validator sweep after the fix (`build_default_registry
().active_pipeline()`) shows 0 errors, 83 warnings, none of them the
previously-flagged one -- the fix resolves cleanly and introduces
nothing new.

## Verification

- `ast.parse` on every changed Python file (prompt.py, pipeline.py,
  openai_artwork.py, test file, both backend files).
- Manual functional replication of `build_scene_prompt()` with mocked
  reference sets: correct prompt text, `version == "1.5"`,
  role-prefixed `references`, correct `scene_reference_sets`
  provenance, and byte-identical no-reference output/version versus
  pre-release behavior.
- Manual functional replication of all 4 new/changed
  `OpenAIArtworkProvider` tests (edit-endpoint dispatch, generate-
  endpoint fallback for unsupported models, missing-file diagnostic,
  missing-file-never-reaches-network) plus all 7 pre-existing
  exception-mapping tests, confirming zero regression.
- Manual functional replication of `_scene_participants()`'s
  resolution logic against real Canon, both before and after the data
  fix.
- Full real pipeline run producing `NUM-ARTTAKE-000065` (above).
- Full governance validator sweep: 0 errors, 83 warnings, the
  previously-flagged `NUM-CHARREF-000001` warning now absent.
- `npx tsc -b --force` in `apps/studio/frontend`: clean.

Full pytest execution remained unavailable in this sandbox (broken
`.venv` symlinks pointing at a macOS-only Python, plus a persistent
`EDEADLK` on `pydantic/__init__.py` when importing the full Studio
backend) -- consistent with this release's manual-replication
verification pattern used throughout the session. OpenAI network calls
themselves remain verified only via mocking, per that provider's own
long-standing docstring caveat.

## Scope

Scene Illustration only -- Character Artwork/Turnaround generation
already had reference-image support since v1.5.0 and is unchanged by
this release. No new Canon entity type, no new relationship, no new
validator: this release is prompt-builder, pipeline, and provider
wiring on top of infrastructure v1.5.0 and v1.16.0 already built.
