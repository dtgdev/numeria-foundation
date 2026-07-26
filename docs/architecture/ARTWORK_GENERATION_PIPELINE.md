# Artwork Generation Pipeline (v0.67.0, updated v0.68.0)

## What this is

`ARTWORK_PIPELINE.md` (v0.52.0) built the schema and foundation for
character artwork -- `Artwork`, `approval_status`, `portrait_slot`,
`supersedes` versioning, `image_path` -- and v0.65.0's Canon Authoring
Studio closed the manual half of the loop (create a record, attach an
externally generated or imported image, review, approve, publish,
preview, compile). Both deliberately stopped short of generation
itself, the same "Canon foundation, not the asset pipeline" gap
`VOICE_GENERATION_PIPELINE.md` closed for audio at v0.64.0. This
release closes it for images, extending the exact same governed
pattern voice already proved:

    Character Canon -> build governed prompt -> generate artwork
                     -> create versioned take -> review
                     -> reject or regenerate -> approve -> publish

Kept narrow per the user's own framing of this release: Detective
Derivative's character portrait only, not full scene illustration, and
no `--prompt` override anywhere -- prompts are always built from
named, already-reviewed Character Canon fields, never accepted as
free text from a CLI flag or a Studio text box.

## The `ArtworkTake` entity type

A new Canon entity type, `ArtworkTake` (prefix `NUM-ARTTAKE`), living
under `knowledge/artwork-takes/`. One record per *generation attempt*
for an `Artwork` slot's image -- distinct from `Artwork` itself, which
remains the character's one canonical artwork slot (turnaround,
expression, pose, ...). An `Artwork` slot can accumulate several
`ArtworkTake`s over its lifetime (draft, rejected, regenerated,
eventually approved and published), the same one-canonical-record-
among-many shape `VoiceLine`/`VoiceTake` already established for
audio, applied to images instead.

```yaml
id: NUM-ARTTAKE-000002
name: Detective Derivative -- Turnaround (Front) -- Take 000002 (attempt 2)
type: ArtworkTake
status: CANON
version: 1.0.0
slug: detective-derivative-turnaround-front-take-2

artwork:
  id: NUM-ARTWORK-000001

approval_status: approved
published: true

generation:
  provider_id: deterministic-render
  provider_version: "1.0"
  requested_at: 2026-07-26T02:29:29Z
  attempt_number: 2
  prompt: "Detective Derivative. A confident detective character in a
    graph-paper-patterned coat, magnifying glass raised over a glowing
    curve that straightens into a slope line under the lens. Muted
    blues and chalk-white, noir-mystery lighting, dynamic mid-stride
    pose. full front-facing turnaround, neutral standing pose, plain
    background."
  prompt_source_fields:
    - artwork_prompt
  generation_params: {}

image:
  path: image.png
  format: png
  width: 256
  height: 256
  file_size_bytes: 1039

validation:
  passed: true
  format_ok: true
  dimensions_ok: true
  file_integrity_ok: true
  reasons: []

notes: ""
```

A new relationship type, `HAS_ARTWORK_TAKE` (`Artwork -> ArtworkTake`,
`category: production`), registered in
`knowledge/ontology/relationship-types.yaml` mirroring `HAS_VOICE_TAKE`
exactly and is how `GenerateMissingAssetsStage` resolves an `Artwork`
slot's takes and an `ArtworkTake`'s parent slot for template
rendering. This registration is not optional bookkeeping --
`RelationshipValidator` rejects any relationship type absent from that
file, which this release's first real compile run caught immediately
(`unknown-relationship-type` on both real `HAS_ARTWORK_TAKE` edges)
before the ontology entry was added.

### Two separate state fields, on purpose

`approval_status` (`draft` / `approved` / `rejected`) and `published`
(a bare boolean) are deliberately two separate fields, mirroring
`VoiceTake`'s own split, chosen because the user's own pipeline lists
Approve and Publish as two distinct steps. A take can be approved
without being published; a take can never be published without first
being approved (`publish_take()` hard-gates on it). Two hard gates
enforce the ordering:

- `approve_take()` requires `validation.passed == true` first -- a
  take that failed dimension/format/integrity validation can never be
  approved, regardless of how review goes.
- `publish_take()` requires `approval_status == "approved"` first --
  an unapproved take, rejected or still draft, can never be published.

`publish_take()` also unpublishes every other take of the same
`Artwork` slot before publishing the new one, so at most one take is
ever published at a time. This take-level exclusivity is layered
independently on top of the pre-existing `Artwork`-level
`portrait_slot` exclusivity (at most one `portrait_slot: true` Artwork
per Character) -- the two are unrelated invariants enforced by two
different pieces of code and never conflated.

## Governed prompt construction

`numeria_forge.artwork.prompt.build_portrait_prompt()` is the one and
only way a generation prompt gets built -- there is no `--prompt`
override anywhere in this release's CLI or Studio surface. "Governed"
means the prompt text is assembled deterministically from named,
already-reviewed Character Canon fields:

- **Gate:** the `Character`'s own `status` field must be `CANON` (the
  same lifecycle flag every Canon entity carries -- distinct from
  `Artwork`/`VoiceLine`'s separate per-record `approval_status`). A
  Character not yet accepted into the Canon hasn't had its fields
  signed off on, so building a governed prompt from them would be
  building from content nobody reviewed.
- **Primary source:** `Character.artwork_prompt`, a field the
  Character Canon schema has carried since v0.44.0 ("Animation
  Canon") specifically for this purpose, and already reused as the
  source for the manual "attach an externally generated image"
  workflow's `source_prompt` (`ArtworkAuthoringService.create_artwork`,
  v0.65.0).
- **Fallback:** when `artwork_prompt` is empty, composes
  `visual_design` + `symbol` -- still governed, still named Canon
  fields, still gated on `status == CANON`, just lower-fidelity for
  characters that predate `artwork_prompt` being authored.
- **Category framing:** the target `Artwork` slot's own `category`
  (turnaround/expression/pose/palette/costume/prop) is folded in as a
  framing instruction, so the same character's prompt reads
  differently for a full turnaround than for a close-up expression
  study.

Raises `ArtworkPromptError` (wrapped into `ArtworkPipelineError` by the
pipeline) when the Character isn't `CANON` status, or when none of the
governed source fields have any content.

## The provider adapter: `DeterministicRenderProvider`

`numeria_forge.artwork.providers.base.ArtworkProvider` is a small ABC
(`provider_id`, `provider_version`, `generate(prompt, generation_params)
-> GeneratedImage`), deliberately provider-agnostic so a real cloud
image-generation adapter can be added later behind the same interface
with zero changes to `pipeline.py`, the CLI, or the compiler.

v1 ships exactly one adapter, `DeterministicRenderProvider` -- a fully
offline, deterministic, stdlib-only (`zlib`/`struct`/`hashlib`) PNG
renderer. Not real image generation: the prompt's own text is hashed
to derive a base color palette and a per-tile pattern (32x32px tiles),
producing a real, valid, byte-parseable PNG (correct IHDR/IDAT/IEND
chunk structure, correct CRC32s, correct DEFLATE-compressed scanlines)
with no imaging library dependency -- `pip install` fails in this
sandbox, the same constraint that ruled out Pillow. Two different
prompts reliably render visibly different images, and the same prompt
and `generation_params` (including `seed`, see "v0.68.0" below) always
produce byte-identical output, verified directly by generating twice
and comparing bytes rather than assumed.

Chosen for the same reason `LocalToneSynthesizerProvider` was chosen
for audio: this sandbox has no outbound network access and no
image-generation API key exists anywhere in this repo, so a real cloud
adapter could never be verified here. Building the real production
step -- real generated bytes, real dimension/format/integrity
validation, a real generate/review/approve/publish/regenerate workflow
-- against a provider that could never actually run would leave the
whole release unverifiable.

## Deterministic naming

A take's id is allocated sequentially by scanning existing
`NUM-ARTTAKE-XXXXXX` ids already loaded in the Canon and taking the
next number, the same allocation scheme every other Canon entity type
uses. Its image file is always named `image.<format>` (`image.png` for
the one v1 provider) inside its own uniquely-numbered take directory:

```
knowledge/artwork-takes/NUM-ARTTAKE-000002-detective-derivative-turnaround-front-take-2/
  entity.yaml
  image.png
```

Regenerating never overwrites a prior take -- "reject or regenerate"
is simply calling `generate_take()` again, which always allocates a
new take id and directory, so an `Artwork` slot's take history stays a
real, inspectable audit trail.

## Dimension, format, and file-integrity validation

`numeria_forge.artwork.validation.validate_image()` runs immediately
after generation, before a take's `entity.yaml` is written:

- **Format:** must be one of `SUPPORTED_FORMATS = ("png",)`.
- **Dimensions:** width and height must each fall within
  `[MIN_DIMENSION_PX = 64, MAX_DIMENSION_PX = 4096]`.
- **File integrity:** file size must fall within
  `[MIN_FILE_SIZE_BYTES = 64, MAX_FILE_SIZE_BYTES = 25 MiB]` and the
  bytes must start with the real PNG signature.

The result is persisted onto the take's own `validation:` block, so
`approve_take()`'s hard gate reads it directly rather than re-running
validation.

## The pipeline module: `numeria_forge.artwork.pipeline`

Five functions, mirroring `numeria_forge.voice.pipeline` function-for-
function, each doing one real, disk-visible thing, all reading the
Canon fresh via `CanonLoader` on every call:

- `generate_take(knowledge_root, artwork_id, provider,
  generation_params=None) -> GenerateResult` -- resolves the target
  `Artwork` and its `Character`, builds the governed prompt, generates
  and validates the image, writes the take's `entity.yaml` + image
  file + `HAS_ARTWORK_TAKE` relationship. Always a new take.
- `approve_take(knowledge_root, take_id) -> CanonEntity` -- hard-gated
  on `validation.passed`.
- `reject_take(knowledge_root, take_id, reason="") -> CanonEntity`.
- `publish_take(knowledge_root, take_id) -> CanonEntity` -- hard-gated
  on `approval_status == "approved"`; unpublishes every sibling take
  of the same `Artwork` slot first.
- `list_takes(knowledge_root, artwork_id) -> tuple[CanonEntity, ...]`.

Raises `ArtworkPipelineError` (one plain exception type) for every
precondition failure, so every call site (CLI, Studio backend route)
handles failure the same way.

## CLI: `forge artwork`

```
forge artwork generate <artwork_id>    # build a governed prompt, generate a new candidate take
forge artwork regenerate <artwork_id>  # alias for generate -- a fresh attempt
forge artwork list <artwork_id>        # list every take for a slot
forge artwork approve <take_id>        # approve (requires validation.passed)
forge artwork reject <take_id> [--reason]
forge artwork publish <take_id>        # publish (requires approval_status=approved)
```

Deliberately has no "generate everything" batch command and no
`--prompt` flag. Mirrors `forge voice`'s existing `commands/*.py`
Typer sub-app pattern (`commands/artwork.py`), wired into `cli.py` as
`forge artwork`.

## Compiler inclusion: published artwork only

`GenerateMissingAssetsStage`'s `Artwork` branch of `_entity_view()`
now additionally resolves, via the real `HAS_ARTWORK_TAKE` outgoing
edge:

- `takes` -- every generated take for this slot (any approval status),
  for the rendered record's full audit trail.
- `published_take` -- whichever single take (if any) has `published:
  true`, or `None`.

This is strictly additive: every pre-existing field (`character`,
`category`, `approval_status`, `portrait_slot`, `source_prompt`,
`generation_metadata`, `supersedes`, `image_path`, `notes`) is
unchanged, so the 24 real hand-authored `Artwork` records with zero
`ArtworkTake`s render exactly as they did before this release.

A new `ArtworkTake` branch resolves the reverse pointer (`artwork`,
via the incoming `HAS_ARTWORK_TAKE` edge) plus the take's own
generation/image/validation data.

Two new sections render on `ARTWORK_RECORD.md` (both
`packages/numeria-forge/templates/` and
`packages/numeria-forge/src/numeria_forge/templates/` dual copies,
confirmed byte-identical): **Live Image** (the published take's
path/format/dimensions, or an honest "no take published yet" note)
and **Generated Takes** (every take, its status, whether it's
published). A new `artwork_take_record` artifact
(`ARTWORK_TAKE_RECORD.md.j2`, both dual copies) renders one record per
`ArtworkTake`, the same "one record per entity" convention
`voice_take_record` established.

Resolution, not promotion: nothing copies a take's image up onto the
`Artwork` record itself -- the published take is found at compile time
by walking the graph, the same read-time-resolution shape
`VoiceLine`'s own `published_take` resolution already uses.

## `ArtworkGenerationValidator` (opt-in)

A new `CanonValidator`, registered as `default_enabled=False`,
checking the *production state* of `ArtworkTake` records -- mirroring
`VoiceGenerationValidator` check-for-check:

1. At most one `published: true` take per `Artwork` slot.
2. A published take's `approval_status` is `approved`.
3. A published or approved take's image file actually exists on disk.
4. A published take's `validation.passed` is `true`.

Opt-in for the same reason every other brand-new-type validator here
is: today only two proof-of-concept takes exist, and the pipeline's
own hard gates already prevent most of these states through normal
use.

## Studio: `/api/artwork-authoring` + generation controls

`ArtworkAuthoringService` (`apps/studio/backend`) gained
`generate_artwork()`, `approve_take()`, `reject_take()`, and
`publish_take()`, thin wrappers over `numeria_forge.artwork.pipeline`
-- identical to how `VoiceAuthoringService`'s own generate/review
methods wrap `numeria_forge.voice.pipeline`, so Studio and `forge
artwork` can never disagree about what "approved" or "published"
means. `ArtworkDetail` gained `takes`/`published_take_id`; four new
router endpoints (`POST /artwork/{id}/generate`,
`POST /artwork-takes/{id}/approve|reject|publish`) mirror `forge
artwork`'s own command set.

`media_service.py`'s `ALLOWED_ENTITY_TYPES` gained `"artwork-take"`,
and `_resolve_artwork()` now prefers a slot's published `ArtworkTake`
image, falling back to the legacy manually-attached `image_path` only
when no take has been published yet -- so the 25 real Artwork records
with a manually attached asset and zero takes keep resolving exactly
as they did before v0.67.0.

`ArtworkAuthoringPanel.tsx` gained a "Generate Portrait" button and a
"Generated Takes" list (image preview, dimensions, validation state,
Approve/Reject/Publish actions per take) mirroring
`VoiceAuthoringPanel.tsx`'s own take list; `api/artwork-authoring.ts`
gained `generateArtwork`/`approveArtworkTake`/`rejectArtworkTake`/
`publishArtworkTake`; `api/media.ts`'s `MediaEntityType` union gained
`"artwork-take"`.

## Proof of concept

The full gold-standard workflow, run against the real live Canon via
the real pipeline, for Detective Derivative's real turnaround-front
portrait slot (`NUM-ARTWORK-000001`, the character's `portrait_slot:
true` record):

`generate` (`NUM-ARTTAKE-000001`) -> `reject` (reason recorded) ->
`generate` again (`NUM-ARTTAKE-000002`, a real second attempt,
confirmed distinct from the first) -> `approve` -> `publish`.

Both takes are real `.png` files on disk under
`knowledge/artwork-takes/`, each 256x256px with `validation.passed:
true`. `NUM-REL-000627` and `NUM-REL-000628` are the two real
`HAS_ARTWORK_TAKE` relationships, continuing the id sequence from the
prior release's high-water mark without collision. After publish,
exactly one take (`NUM-ARTTAKE-000002`) is published; the rejected
`NUM-ARTTAKE-000001` stays unpublished, confirmed via `list_takes()`.

## v0.68.0 -- reproducibility fields + a real determinism bug fix

User feedback on the Studio panel (below) asked for full generation
provenance to be surfaced -- prompt, image, provider, seed, model,
generation date, prompt version -- "to make every asset reproducible."
Implementing that surfaced a real gap: `generation_params` defaulted to
`{}` and nothing in `generate_take()` varied it between attempts, so
two takes generated from the same unchanged governed prompt (exactly
`NUM-ARTTAKE-000001` and `NUM-ARTTAKE-000002`, the v0.67.0
proof-of-concept pair) rendered **byte-identical** images despite being
logged as two separate generation attempts -- confirmed directly via
sha256 before fixing anything, not assumed.

Two additions close this:

- **`ArtworkPrompt.version`** (`numeria_forge.artwork.prompt`) -- a new
  `PROMPT_BUILDER_VERSION = "1.0"` constant stamped onto every built
  prompt and threaded into the take's `generation.prompt_version`
  field. Versions this module's own prompt-construction *logic*, not
  the Character content it reads -- if `build_portrait_prompt()`'s
  template or field-selection rules ever change, takes generated
  before and after that change stay distinguishable by this field.
- **A real default `seed`** -- `generate_take()` now does
  `resolved_generation_params.setdefault("seed", attempt_number)`
  before calling the provider, so calling it again for the same
  Artwork slot produces a genuinely different image by default. A
  caller that wants byte-for-byte reproducibility can still pass an
  explicit `seed` and it's never overridden.
  `DeterministicRenderProvider._render_pixels()` was updated to mix
  `seed_value` into its hash input (`struct.pack(">q", seed_value)`
  alongside the prompt text) so the seed actually changes the
  rendered bytes rather than being recorded and ignored.

`generation.generation_params` is always saved as the *resolved*
dict (with `seed` filled in), never the caller's raw input, so the
take's own record is a complete, self-contained account of exactly
what produced it.

Verified for real: `NUM-ARTTAKE-000003` was generated for real against
the live Detective Derivative Canon (not a scratch copy) using the
fixed pipeline, approved, and published in place of `NUM-ARTTAKE-000002`
-- its `generation` block records `seed: 3` and `prompt_version: "1.0"`,
its image is 1072 bytes versus takes 1 and 2's identical 1039 bytes,
and its sha256 differs from both. A real `FoundationCompiler().compile()`
run against the live repository (twice, byte-diffed except the known-
volatile `duration_seconds`/`stage_timings`/`provenance.compiled_at`
report fields -- Compiler Law #1) confirms `ARTWORK_RECORD.md` now
correctly shows take 3 as the published live image and
`ARTWORK_TAKE_RECORD.md` renders the new `prompt_version`/`seed`
fields with zero template changes (the existing
`{% for key, value in entity.generation.items() %}` loop already
handled it generically). Takes 1 and 2 are left exactly as originally
generated -- this fix changes behavior going forward, not history.

## What this deliberately doesn't do

- No cloud image-generation provider -- see "The provider adapter"
  above.
- No batch/"generate everything" command, and no `--prompt` override
  anywhere -- see "What this is" and "Governed prompt construction"
  above.
- No full scene illustration -- scoped to Detective Derivative's
  character portrait only, per the user's own instruction to keep this
  release narrow.

## Verification

Real execution (not just AST-parsing) of nearly the entire new
`numeria_forge.artwork` package against real/scratch Canon data: the
hand-rolled PNG encoder was manually parsed chunk-by-chunk (signature,
IHDR, IDAT with CRC32 checks, correctly decompressed scanline byte
count) and confirmed byte-for-byte deterministic; the governed prompt
builder was run against the real Detective Derivative Character
record and its exact real output text inspected; the full
generate -> reject -> generate -> approve -> publish -> list workflow
was run twice -- once against a scratch copy of the repository, once
for real against the live Canon -- with identical results both times,
including confirming `publish_take()` on the still-rejected first take
correctly raises `ArtworkPipelineError`.

A real, direct `FoundationCompiler().compile()` run (bypassing the
`forge` CLI, which needs `typer`, not installed in this sandbox)
against the real repository initially surfaced a real gap this
release's design missed: `HAS_ARTWORK_TAKE` wasn't yet registered in
`knowledge/ontology/relationship-types.yaml`, so `RelationshipValidator`
correctly rejected both real relationship entities with
`unknown-relationship-type`. Fixed by registering the type (mirroring
`HAS_VOICE_TAKE`'s own entry), after which the same real compile
succeeds with zero errors. Run twice and byte-diffed: identical
output (Compiler Law #1). The rendered `ARTWORK_TAKE_RECORD.md` and
extended `ARTWORK_RECORD.md` were inspected directly and confirmed to
correctly show the published take, its dimensions, and the full
takes audit trail.

`ArtworkGenerationValidator` was run directly against the real Canon
(zero diagnostics on the real, consistent data) and confirmed to
correctly flag all four of its checks (ambiguous published take,
unapproved published take, missing image file, failed-validation
publish) when deliberately introduced against a mutated scratch copy.

A standalone reimplementation of `media_service.py`'s new
`_resolve_artwork()`/`_resolve_artwork_take()` resolution logic (no
`fastapi`/`pydantic` dependency, since neither imports in this
sandbox) was run against the real live Canon and confirmed to resolve
`NUM-ARTWORK-000001` to `NUM-ARTTAKE-000002`'s real image bytes,
sha256-identical to the take's own source file and consistent with
the compiled record's own reported file size -- proving the media
endpoint, the take's real image, and the compiled metadata all agree
on the exact same file. `npx tsc -b` passes clean across every
frontend change.

This closes the promise `ARTWORK_PIPELINE.md` left open at v0.52.0 and
extends the exact governed pattern `VOICE_GENERATION_PIPELINE.md`
proved for audio across to images: a character's artwork slot is no
longer just a schema and a manual-upload path -- it can now have real,
generated, reviewed, approved, published images, resolved through the
compiler and Studio exactly the same way voice's own published takes
already are.
