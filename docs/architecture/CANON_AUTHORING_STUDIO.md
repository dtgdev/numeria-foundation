# Canon Authoring Studio (v0.65.0)

## What this is

`CANON_AUTHORING.md` (v0.30.0) gave Studio create-flows for Character,
Relationship, Concept, and Scene. `ARTWORK_PIPELINE.md` (v0.52.0) and
`VOICE_CANON.md` (v0.61.0) gave the Canon a schema for image and audio
assets. `VOICE_GENERATION_PIPELINE.md` (v0.64.0) closed the audio
production loop -- but only at the CLI (`forge voice`). This release
closes the last gap the user named directly: build Studio authoring
*immediately* on top of that generation pipeline, starting narrowly
with the two entity types whose schemas and workflows were already
mature -- Voice and Artwork -- rather than a giant all-entity editor.

The loop this completes:

    Author -> Generate -> Review -> Approve -> Compile -> Experience

Every stage now has a real UI surface: author a VoiceLine's script or
a Character's `voice:` block, generate a candidate take, review it,
approve or reject it, publish it, then `forge compile` renders the
result and the Hero (eventually) plays it. Artwork gets the same loop
minus generation itself -- "attach generated or imported assets" is a
real file upload, not an AI image call (see "Why no image generation"
below).

## Backend: two new authoring surfaces, no shared base class

`voice_authoring_service.py` / `/api/voice-authoring` and
`artwork_authoring_service.py` / `/api/artwork-authoring` are separate
modules, not a shared "AuthoringService" abstraction -- their write
shapes are different enough (Voice has a real production pipeline
underneath; Artwork's "review versions" is just editing `Artwork`
records directly) that a forced shared base would abstract over a
difference that matters, the same reasoning that's kept
`character_creator_service.py`/`concept_creator_service.py`/
`scene_creator_service.py` as separate files since v0.30.0 rather than
one generic creator.

**Voice** (`/api/voice-authoring`):

```
GET   /characters/{id}/voice          -- read the Character's voice: block
PUT   /characters/{id}/voice          -- replace it
POST  /voice-lines                    -- create a VoiceLine
GET   /voice-lines/{id}               -- detail: fields + every take + provenance
PATCH /voice-lines/{id}               -- edit script/fallback_text/notes/line_slot
POST  /voice-lines/{id}/generate      -- generate a new take
POST  /takes/{id}/approve             -- approve (hard-gated on validation.passed)
POST  /takes/{id}/reject
POST  /takes/{id}/publish             -- publish (hard-gated on approval_status)
```

Generation and the approve/reject/publish actions are not
reimplemented here -- every one of those calls straight into
`numeria_forge.voice.pipeline`, the exact module `forge voice` itself
wraps. Studio and the CLI can never disagree about what "approved" or
"published" means, or which hard gates apply, because they're calling
the same four functions.

Editing a Character's `voice:` block or an existing `VoiceLine`'s
fields is a direct `yaml.safe_load` -> mutate dict -> `yaml.safe_dump`
read-modify-write against that entity's own `entity.yaml`, the same
shape `numeria_forge.voice.pipeline._rewrite_take` established for
VoiceTake records, applied one level up. Selecting a VoiceLine's
`line_slot` unselects any other VoiceLine of the same Character that
previously held it -- the same auto-exclusivity `publish_take()`
already enforces for takes, applied one level up, so at most one
VoiceLine is ever a Character's live line slot.

**Artwork** (`/api/artwork-authoring`):

```
POST /artwork                          -- create a record
GET  /artwork/{id}                     -- detail
PATCH /artwork/{id}                    -- edit category/source_prompt/metadata/notes
POST /artwork/{id}/asset               -- attach a file (multipart upload)
POST /artwork/{id}/approve
POST /artwork/{id}/reject
POST /artwork/{id}/portrait-slot       -- {enabled: bool}
```

Unlike Voice, there's no separate "take" entity to wrap a pipeline
around -- `Artwork` itself already *is* the one-record-per-version
shape (`approval_status` + `portrait_slot`, chained by `supersedes`),
so "review and approve versions" means operating directly on
`Artwork` records, and "create a new version" (exposed in the frontend
as "+ New Version") means creating a fresh `Artwork` record with
`supersedes` pointing at the one it replaces. `portrait_slot`
selection mirrors Voice's `line_slot` exclusivity exactly: selecting
one Artwork as a Character's portrait unselects any other Artwork of
that Character that previously held it, and is hard-gated on
`approval_status == "approved"` first (an unapproved record can never
become the portrait).

### Why no image generation

The user's own Artwork bullet list says "attach generated *or
imported* assets," not "generate assets" as its own stage the way
Voice's list explicitly named "generate audio." That wording is
followed literally: `attach_asset()` is a real file upload (saved as
`image.<ext>` in the record's own directory, the same deterministic-
naming convention `numeria_forge.voice.pipeline` established for
`audio.<format>`), not an image-generation API call. This also
correctly avoids needing a network-dependent image-generation service
this sandbox could never verify -- the same reasoning
`LocalToneSynthesizerProvider` documents for why Voice's one provider
is a fully offline synthesizer rather than a cloud TTS adapter.

### id allocation, directory layout, relationship creation

Both `create_voice_line()` and `create_artwork()` follow the exact
ceremony every other Canon-writing service in this project follows:
scan existing ids for the type, take the next number, create a
`<PREFIX>-<slug>` directory under the type's `knowledge/` bucket,
write `entity.yaml`, then write a matching relationship
(`HAS_VOICE_LINE` / `HAS_ARTWORK`) under `knowledge/relationships/` --
the same shape `character_creator_service.py`'s `publish()` and
`numeria_forge.voice.pipeline.generate_take()` both already use. Every
write ends with `graph_service.refresh()` so the generic `/api/graph/*`
read endpoints (and every Studio surface built on `useStudio()`) see
the change immediately.

## Frontend: two panels, opt-in

`components/authoring/VoiceAuthoringPanel/` mounts inside
`CharacterStudio.tsx`, behind an "Author Voice" toggle on a new
"Author Voice" Card next to the existing Profile Completeness card.
`components/authoring/ArtworkAuthoringPanel/` mounts inside
`ArtworkStudio.tsx`'s existing detail panel, behind an "Author" button
next to the record's approval/portrait badges. Both default to
closed -- the read-only experience each Studio already had (Hero,
completeness, bonds for Character Studio; the gallery/detail browser
for Artwork Studio) stays the default view for a visitor just
browsing, matching this project's own precedent that every creator
flow (v0.30.0) was added well after its read-only display already
existed, never replacing it.

Every mutation calls the new `api/voice-authoring.ts` /
`api/artwork-authoring.ts` clients (mirroring `api/concepts.ts`'s
`postJson` fetch-wrapper convention) and then `refreshStudio()` +
`refreshNeighbors(characterId)` from `useStudio()`, the same
refresh-after-write convention `CharacterCreatorDialog` and friends
already established via their own `onPublished` callback.

`VoiceAuthoringPanel` shows: the Character's `voice:` block as an
editable form; every VoiceLine as a chip row; the selected line's
script/fallback_text/notes (editable), its `line_slot` toggle, a
"Generate Audio" button, its provenance block (read-only), and every
generated take with Approve/Reject/Publish buttons gated the same way
the backend gates them (a Publish button is disabled unless the take
is already approved and not already published). `ArtworkAuthoringPanel`
shows: category/source_prompt/notes as an editable form, a file input
for attaching an asset, Approve/Reject buttons, a portrait-slot
toggle (disabled until approved), and a "+ New Version" button.

## v0.68.0 -- Artwork Studio redesign + reproducibility fields

User feedback on the panel described above (scored 7.5/10 visual
design, 5/10 "emotional appeal") asked for two things: surface full
generation provenance (provider, seed, model, generation date, prompt
version -- see `ARTWORK_GENERATION_PIPELINE.md`'s own v0.68.0 section
for the pipeline side of this), and restructure the layout so the
artwork image itself, not the surrounding form, is the dominant visual
element -- explicitly citing Pixar/Imagineering/Unreal/Figma as the
bar.

`ArtworkAuthoringPanel.tsx`'s render was restructured (every handler
and all backend/API call sites are unchanged) into three tiers:

- **Hero** -- the published/latest image, large and centered, with the
  Artwork's name, status/published/portrait-slot/version badges, and
  the primary actions (Generate, Approve, Reject, Portrait Slot, +New
  Version, Compare) directly beneath it.
- **Prompt & Metadata** -- the same editable category/prompt/notes/
  attach-asset form as before, visually secondary to the hero.
- **Generation History** -- what was a flat, id-first list of takes
  (`NUM-ARTTAKE-000001 -- Rejected -- 256x256`) is now a thumbnail-first
  card grid: each take's own generated image leads the card, with a
  `v1`/`v2`/`v3` version label (position in the slot's own take
  history) and status/published badges directly under it, a single
  compact provenance line (provider + version, generation date, seed,
  prompt version -- reading straight off the take's `generation`
  block, so no backend/type changes were needed to surface the new
  fields), and inline Approve/Reject/Publish actions. The take's real
  id stays available via the card's `title` attribute for anyone who
  needs it -- per the feedback, "humans recognize images much faster
  than IDs."

Also relabeled three nav entries to creative-discipline language,
scoped to a label-only change per the user's own choice (`title` only;
each `StudioSection` routing `id` -- `"world"`, `"artwork"`, `"build"`
-- is unchanged, since it's referenced elsewhere in
`StudioApplication.tsx`/`StudioContext.tsx`): World -> Worlds,
Artwork -> Art, Build -> Compiler. Voice/Animation/Publishing were
deliberately **not** added as new nav entries -- they don't correspond
to any existing standalone Studio page today, and building one was out
of scope for a relabel pass.

Verified: `npx tsc -b` clean (exit 0). A real take was generated,
approved, and published against the live Canon
(`NUM-ARTTAKE-000003`, see `ARTWORK_GENERATION_PIPELINE.md`) so the
redesigned card grid has three genuinely different-looking takes to
render rather than two visually-identical pre-fix ones.

## v0.69.0 -- Artwork Studio polish pass

Follow-up user feedback on the v0.68.0 redesign rated it "A" from a
product-design perspective and named four items as ready-now polish
(deferring hover-preview and a real Compare workflow to a later
release, since those are new interaction patterns rather than layout
fixes):

- **A much larger hero image** -- the user's own "biggest
  recommendation." `.artwork-authoring-hero-image`'s cap went from
  360px to 720px, closer to the Figma/Midjourney/Firefly scale they
  asked for and consistent with the detail pane's own real width
  (`.artwork-studio-detail` is `minmax(0, 1fr)`, not a fixed narrow
  column).
- **One unmistakable LIVE indicator** -- "you should never wonder
  which artwork the compiler will publish." The previous hero badges
  had two overlapping ways of saying "published" (`Published / Live`
  and `v2 Published`); both are now one `★ LIVE -- v{n}` badge with
  a stronger visual treatment (border + glow, not just a tone color)
  on both the hero and each take card.
- **A fuller provenance line** -- `formatProvenance()` now includes
  the take's real dimensions and format (`256×256 · PNG`), pulled
  from `take.image`, which the backend already sent -- no schema
  change needed. A per-take render-time figure was explicitly *not*
  added: nothing in the pipeline tracks it, and fabricating one would
  violate this project's own "prove it for real" discipline.
- **Consistent semantic badge colors** -- adopted the user's own
  scheme (green=Published/LIVE, yellow=Approved, blue=Generated/draft,
  red=Rejected). This is a real reassignment, not just a new color:
  v0.65.0-v0.68.0 used green for `approved` and blue for `Published`;
  now green is reserved exclusively for the one take that's actually
  live, and `statusTone()` gained a matching `statusLabel()` helper so
  a `draft` take reads as "Generated" rather than the raw internal
  enum value. Portrait Slot (a flag, not a status) moved off blue --
  now `creative` (violet) -- so it doesn't collide with the 4-color
  status scheme.

CSS/JSX-only changes -- no backend, pipeline, or schema touched this
round. Verified: `npx tsc -b` clean; every `className` in
`ArtworkAuthoringPanel.tsx` cross-checked against
`ArtworkAuthoringPanel.css` in both directions.

Deferred to a later release per the user's own scoping choice: an
independently-scrolling Generation History region (matters once a
slot accumulates many takes -- today's real data only has 3), hover-
to-preview on a take card, and a real Compare (split/swipe/fade)
workflow. The "reusable studio shell" (Hero / Actions / Metadata /
History / Inspector) the user described as a longer-term vision for
every creative asset type (Voice, Animation, Story illustrations, ...)
remains a real architectural direction worth pursuing, not something
this narrowly-scoped polish pass attempted.

## What this deliberately doesn't do

- No shared generic entity editor across every Canon type -- the user
  explicitly asked to "start narrowly" with Voice and Artwork because
  their schemas and workflows are already mature; a giant all-entity
  editor is a different, larger release.
- No image generation -- see "Why no image generation" above.
- No real-time Canon validation on every keystroke the way
  `canon_validation.py`'s `validate_draft()` gives the v0.30.0 creator
  dialogs -- editing an *existing* record's fields (VoiceLine script,
  Artwork prompt) is a narrower operation than authoring a brand-new
  Character from scratch, and every hard invariant that actually
  matters (validation-gated approval, approval-gated publish/portrait-
  slot, at-most-one-slot exclusivity) is enforced directly in the
  service layer rather than deferred to a separate validation pass.
  The opt-in `VoiceValidator`/`ArtworkValidator`/
  `VoiceGenerationValidator` still exist and still catch anything that
  slips through on a real `forge validate` run.

## Verification

`tsc -b` clean (exit 0) across the whole frontend project. The
backend's `fastapi`/`pydantic` cannot be imported in this sandbox (the
`.venv`'s python symlink is broken, and the FUSE-mounted filesystem
hits `OSError: [Errno 35] Resource deadlock avoided` on module import
even via a raw `PYTHONPATH` pointed at the venv's site-packages) --
the same limitation that already blocked live `forge`/`typer` CLI
verification at v0.64.0. Every new backend `.py` file was AST-parsed
for syntax correctness. More substantively: the exact mutation
algorithms every service method implements (id allocation, directory/
relationship creation, `line_slot`/`portrait_slot` exclusivity, the
voice-block and VoiceLine field read-modify-write) were run directly
against a scratch copy of the real Canon as standalone Python (no
FastAPI/Pydantic involved, since the logic itself doesn't depend on
either), then handed to the real, already-tested
`VoiceValidator`/`ArtworkValidator`/`CanonValidationRunner` -- zero
diagnostics, zero `ERROR`-severity findings, entity count grew by
exactly the expected 4 records. A real `FoundationCompiler().compile()`
run against that same scratch Canon succeeded and rendered both newly
authored records (`NUM-VOICE-000020`, `NUM-ARTWORK-000025`) through
the real `VOICE_LINE_RECORD.md`/`ARTWORK_RECORD.md` templates.
