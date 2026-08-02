# Character DNA Studio (v2.7.0)

## Vision

"Every portrait, animation, and story should be generated from the same Character DNA." Character DNA is the single authoritative identity record for a Character -- Canon Identity, Biological Identity, Clothing Identity, and Personality DNA -- that every downstream creative system (Artwork, Voice, and in future releases Animation and Story) reads from, ending the pattern where the same facts about a character (their species, their signature outfit, their speech style) had to be re-typed into every generation surface separately.

This release ships Character DNA as a new, standalone Canon entity type (`CharacterDna`, prefix `NUM-DNA`) with a full DRAFT -> CANON approval workflow, a ten-field Identity Lock Rule, a readiness/completeness engine, and real integration into the Artwork prompt builder and the Voice generation pipeline. It deliberately does **not** touch, fork, or duplicate `CharacterAppearance` (v1.2.0) -- Character DNA is a new, separate record that layers additional identity fields (species/gender/ethnicity/age, the full Clothing Identity section, Personality DNA) alongside Appearance's existing visual fields (hair/eyes/face shape/build/height/skin tone), never replacing them.

## Task 1 -- Character DNA Studio (Canon layer)

> "New 'Character DNA' section inside Character Studio... four sections: Canon Identity, Biological Identity, Clothing Identity, Personality DNA."

Shipped as a new Canon entity type rather than a Studio tab this release (see "Declined, with reasons" below for the Studio UI scope-down). `CharacterDna` is registered in `packages/numeria-forge/src/numeria_forge/domain/canon/prefixes.py` (`PREFIX_BY_TYPE["CharacterDna"] = "NUM-DNA"`), with the flat entity-load-time required fields `(id, name, type, status, version, slug, character)` -- nested governed content (`identity`/`biology`/`appearance`/`clothing`/`personality` blocks, matching the PRD's four sections field-for-field) is deferred to `resolve_character_dna()` (structural gate) and `character_dna.workflow.validate_for_approval()`/`CharacterDnaValidator` (semantic diagnostics), the same two-tier "governed floor at load-time, everything else enrichment" split every Bible-pattern type in this codebase already follows.

`packages/numeria-forge/src/numeria_forge/character_dna/` is the new package:

- `resolver.py` -- `ResolvedCharacterDna` (frozen dataclass, ~35 flattened fields across all four sections) and `resolve_character_dna(dna_id, *, canon)` (raises `DnaResolutionError` on a structural problem: missing entity, non-CANON status, or an empty governed field). `find_dna_for_character(character_id, *, canon)` mirrors `appearance.resolver.find_appearance_for_character()`'s exact two-tier `is_default`/single-CANON-candidate lookup.
- `vocabulary.py` -- `SPECIES_OPTIONS`, `GENDER_OPTIONS`, `ETHNICITY_OPTIONS`, `AGE_CATEGORY_OPTIONS` (the PRD's own closed option lists) and `REQUIRED_GOVERNED_FIELDS`.
- `readiness.py` -- `compute_dna_readiness(data)` -> `DnaReadiness` (Identity/Appearance/Clothing/Personality percentages, Voice Defaults status string, `generation_ready_pct`, and a `missing` tuple of human-readable messages -- see Task 4 below).

## Task 2 -- Identity Lock and Canon Governance

> "Once artwork or stories are published... [ten fields] become identity-locked... 'This Character DNA is part of published Canon. Changing it requires a Character DNA Revision.'"

`character_dna/identity_lock.py` defines `LOCKED_FIELDS` as the exact ten `(block, field)` pairs the PRD lists (species, gender, ethnicity, age_category, approximate_age, skin_tone, height, mathematical_symbol, galaxy, constellation), plus `identity_snapshot()`/`compute_identity_checksum()` (sha256 over a sorted-key canonical JSON snapshot, mirroring `appearance.identity_lock`'s own mechanism) and a new `locked_field_changed(before, after)` helper that returns exactly which locked fields would change between two data dicts.

`character_dna/workflow.py` provides the DRAFT -> CANON lifecycle: `validate_for_approval()` (read-only diagnostics), `approve_dna()` (the only DRAFT -> CANON transition; writes an `approval` audit block and resolves `is_default` tri-state exactly like `appearance.approve_appearance()`), `create_revision()` (writes a new DRAFT seeded from a CANON original, with a `previous_revision_id` pointer), and `revision_history()`.

**Deliberate deviation from the PRD's locking trigger, documented here per the standing "declined, with reasons" convention:** the PRD describes locking as triggered by "once a character has approved artwork or published stories" -- cross-referencing `ArtworkTake`/`Book` publish state. No other workflow module in this codebase does that kind of cross-entity-type publish-state lookup from inside its own approval gate, and doing so here would mean `character_dna.workflow` importing `numeria_forge.artwork`/`numeria_forge.books`, inverting this package's own dependency direction (Artwork already imports `character_dna`, not the other way around). Locking instead fires off the `CharacterDna` record's own CANON status, mirroring exactly how `CharacterAppearance`'s Identity Lock Rule (v1.6.8/v1.9.0) already scopes locking to the Appearance record's own status, not the Character's overall publish state. Partial mutability (locked fields require a revision, everything else -- all of Clothing Identity, Personality DNA, Biography-style fields -- can be edited in place on a CANON record) is implemented via `locked_field_changed()`, ready for a Studio service's `update_character_dna()` to call; that service does not exist yet this release (see below).

## Task 3 -- DNA Integration Across Numeria

> "Artwork Studio auto-inherits... Voice Studio derives... Story Forge references... all future AI generation requests receive DNA automatically."

Two real, wired integrations ship this release:

**Artwork.** `artwork/prompt.py` adds `PROMPT_BUILDER_VERSION_WITH_DNA = "1.6"`, a `dna: ResolvedCharacterDna | None` parameter on `build_portrait_prompt()`, and `_dna_clause()` -- a deterministic sentence built from species/ethnicity/gender/age-category/distinctive-features and the full Clothing Identity block (signature outfit, colors, accessories, symbols, jewelry, cape, hat, weapons, mathematical artifact), folded in **alongside** (never replacing) `_appearance_clause()`'s existing contribution. `ArtworkPrompt` gained `dna_id`/`dna_version` provenance fields. `artwork/pipeline.py` auto-resolves DNA the same way it already auto-resolves Appearance: `_resolve_optional_dna()` mirrors `_resolve_optional_appearance()` exactly (explicit id wins; otherwise the one unambiguous CANON `CharacterDna` for the Character; `None` if none/ambiguous), and a generated take's `generation:` block gains `dna_id`/`dna_version` keys only when DNA actually resolved -- a take generated before this release, or for a Character with no DNA record, produces a byte-identical `generation:` block to before.

**Voice.** `voice/pipeline.py generate_take()` resolves the `VoiceLine.character.id` -> DNA -> `character_dna.defaults.resolve_voice_defaults_from_dna()` (gender, approximate_age, speech_style, energy/emotional_tone, personality), merging those in **underneath** whatever `voice_params` the caller already supplied (an explicit caller value always wins). Best-effort and fully defensive -- any resolution failure is swallowed and generation proceeds with whatever `voice_params` the caller passed, exactly as before this release.

`character_dna/defaults.py` also ships `resolve_animation_identity_defaults_from_dna()` and `resolve_story_defaults_from_dna()` as real, working pure functions -- not wired into `animation.resolver`/any Story pipeline this release (see "Declined, with reasons").

## Task 4 -- Character DNA Dashboard (readiness engine)

> "DNA Readiness... DNA Timeline... DNA Validation... generation readiness must decrease appropriately until completed."

`character_dna/readiness.py`'s `compute_dna_readiness(data)` reads a `CharacterDna` entity's raw data (not `ResolvedCharacterDna`, since a DRAFT mid-authoring -- the dashboard's primary subject -- won't pass `resolve_character_dna()`'s stricter structural gate yet) and returns a `DnaReadiness`: per-section percentages for Identity/Appearance/Clothing/Personality, a Voice Defaults status string ("Ready" / "Not started" / "Missing X"), `generation_ready_pct` (the four-section average), and a `missing` tuple of human-readable messages using the PRD's own literal phrasing where it gave one ("Missing age category.", "Skin tone undefined.", "No signature outfit.", "Height not specified.", "Hair color missing."). Verified against a real record: an empty `CharacterDna` scores 0% across every section; a partially-authored one (Detective Derivative's real POC record before this doc was written) scored `identity=100, appearance=100, clothing=82, personality=100, generation_ready=96` with two remaining `missing` messages ("Cape missing.", "Weapons missing.") -- confirming readiness moves in the right direction as fields are filled in.

No Studio-rendered Dashboard UI ships this release (the readiness *engine* is real and tested; the visual Dashboard from the PRD's mockup is not built) -- see "Declined, with reasons."

## Declined, with reasons

- **Studio frontend (the "🧬 Character DNA" tab in Character Studio, Task 1's own UI, and Task 4's visual Dashboard).** Not built this release. The governed Canon layer, workflow, validator, and both real cross-system integrations (Artwork, Voice) are complete and verified end-to-end via a scripted proof-of-concept (create DRAFT -> validate -> approve to CANON -> resolve -> compute readiness -> build a governed portrait prompt -> resolve voice defaults), but no backend Studio router/service or frontend component was written. This mirrors the project's own recurring "scope a large spec to a shippable Core Release pass, ship the governed layer and real integrations first, Studio UI in a follow-up" pattern (see v1.16.0, v1.25.0, v1.26.0 among others). A Studio author today would create/approve/revise `CharacterDna` records the same way early releases of other Bible-pattern types were authored before their own Studio UI shipped: directly as governed YAML, validated by `forge` and `CharacterDnaValidator`.
- **Animation Studio and Story Forge integration.** `resolve_animation_identity_defaults_from_dna()` and `resolve_story_defaults_from_dna()` are real, tested pure functions, but not wired into `numeria_forge.animation.resolver`/any Story-facing compiler stage. `resolve_animation()` resolves an already-compiled Reel's manifest, not a single owning Character, and no Story-facing compiler stage reads Character-level fields at all today -- both would need real new plumbing, not just a merge point, to consume this. Declined-for-this-release; the functions are ready to wire in once that plumbing exists.
- **Cosmos manifestations (canonical portrait/mathematical symbol/signature colors/hero title).** Cosmos's galaxy/constellation assignment (`universeProfile.ts`) is a hardcoded frontend lookup table today, not Canon at all (confirmed during research) -- wiring Cosmos to read from Character DNA would mean migrating that table to Canon first, out of scope for this release. `identity.galaxy`/`identity.constellation` exist as optional DNA fields today so a future release can make that connection.
- **Locking trigger simplification.** See Task 2 above -- locking fires off the `CharacterDna` record's own CANON status rather than cross-referencing published Artwork/Story state, to avoid an inverted package-dependency direction.

## Verification

- `ast.parse` clean on all eight new `character_dna/` package files, the new `CharacterDnaValidator`, and every patched file (`prefixes.py`, `registry.py`, `artwork/prompt.py`, `artwork/pipeline.py`, `voice/pipeline.py`).
- `build_default_registry()` builds successfully with `CharacterDnaValidator` registered opt-in (`default_enabled=False`); the default 22-validator pipeline is unaffected.
- Real `CanonLoader().load(knowledge/)` against the full 1,260-entity Foundation (including the new `CharacterDna` proof-of-concept record) succeeds; the full default validator pipeline reports zero errors (84 pre-existing warnings, unrelated to this release).
- `CharacterDnaValidator` run explicitly against the real Foundation: zero diagnostics.
- End-to-end scripted proof of concept for Detective Derivative (`NUM-CHR-000001`): wrote a DRAFT `CharacterDna` -> `validate_for_approval()` returned zero diagnostics -> `approve_dna(make_default=True)` promoted it to CANON -> `find_dna_for_character()` resolved it -> `resolve_character_dna()` produced a full `ResolvedCharacterDna` -> `compute_dna_readiness()` scored it 96% generation-ready -> `build_portrait_prompt(dna=resolved)` produced prompt version `1.6` with a real `Character DNA: ...` clause and correct `dna_id` provenance -> `resolve_voice_defaults_from_dna()` produced correct gender/age/speech-style/energy/personality defaults.
- `FoundationCompiler().compile()`'s book-PDF stage fails in this sandbox on a pre-existing PNG-filter-type issue in `books/pdf.py` (a file this release never touches) -- unrelated to Character DNA; verification for this release instead used `CanonLoader` + the validator registry directly, both of which succeeded.

## Files

**New:**
- `packages/numeria-forge/src/numeria_forge/character_dna/__init__.py`
- `packages/numeria-forge/src/numeria_forge/character_dna/vocabulary.py`
- `packages/numeria-forge/src/numeria_forge/character_dna/resolver.py`
- `packages/numeria-forge/src/numeria_forge/character_dna/identity_lock.py`
- `packages/numeria-forge/src/numeria_forge/character_dna/workflow.py`
- `packages/numeria-forge/src/numeria_forge/character_dna/readiness.py`
- `packages/numeria-forge/src/numeria_forge/character_dna/defaults.py`
- `packages/numeria-forge/src/numeria_forge/domain/canon/validation/character_dna.py`
- `knowledge/character-dna/NUM-DNA-000001-detective-derivative-character-dna/entity.yaml`
- `docs/architecture/CHARACTER_DNA.md` (this file)

**Modified:**
- `packages/numeria-forge/src/numeria_forge/domain/canon/prefixes.py` -- `CharacterDna` registration
- `packages/numeria-forge/src/numeria_forge/domain/canon/validation/registry.py` -- `CharacterDnaValidator` registration
- `packages/numeria-forge/src/numeria_forge/artwork/prompt.py` -- `dna=` param, `_dna_clause()`, `PROMPT_BUILDER_VERSION_WITH_DNA`
- `packages/numeria-forge/src/numeria_forge/artwork/pipeline.py` -- auto-resolution + provenance recording
- `packages/numeria-forge/src/numeria_forge/voice/pipeline.py` -- voice defaults merge

## v2.7.1 -- "Character DNA Studio UI"

A focused Studio UI release on top of v2.7.0's backend. Does not reopen the
Canon architecture: every value this release renders traces to a real call
into `numeria_forge.character_dna` (resolver/workflow/readiness/
identity_lock), never a second frontend-only model of DNA, locking, or
readiness.

### Task 1 -- Character DNA tab

A new `Character DNA` tab in Character Studio's navigation
(`characterProfile.ts`'s `CharacterTabKey`, `CharacterStudio.tsx`'s
`TAB_ORDER`), placed right after Overview. Selecting it does not navigate
away from the hero -- it's local `activeTab` state exactly like every other
tab (Voice, Artwork, Animation). `CharacterDnaPanel` is self-contained
(mirrors `ArtworkTakeStudioPanel`'s own "dumb view / smart container"
pattern): on mount it calls `GET /api/character-dna/for-character/{id}`,
shows a loading state while that's in flight, and renders an empty state
with a "Create Character DNA" button when the response is `null`. Creation
calls `POST /api/character-dna`, which goes through
`character_dna_service.create_character_dna()` -- the same
`next_entity_id`/`slugify`/`write_entity` primitives every other Canon
creator uses, never hand-built YAML in the browser. That method also
refuses (409) if the Character already has any `CharacterDna` record at
all, DRAFT or CANON, so a double-click or a race can't create a duplicate.

### Task 2 -- Character DNA editor

Four sections matching the PRD's own split (Canon Identity; Biological &
Visual Identity, combining the `biology`/`appearance` YAML blocks into one
editor section; Clothing Identity; Personality DNA), rendering every field
`ResolvedCharacterDna` and the raw governed YAML actually carry -- no
invented fields. Governed enum fields (species/gender/ethnicity/age
category) render as `<select>` pickers sourced from
`GET /api/character-dna/vocabulary` (the real
`SPECIES_OPTIONS`/`GENDER_OPTIONS`/`ETHNICITY_OPTIONS`/`AGE_CATEGORY_OPTIONS`
tuples); list fields (distinctive features, colors, accessories, symbols,
jewelry, weapons, strengths, weaknesses) render as one-item-per-line
textareas. `Save Draft` calls `PATCH /api/character-dna/{id}`, which never
approves or publishes -- only `update_character_dna()`'s own write path.

### Task 3 -- Identity governance and revisions

The governance header renders `status` (Draft/Approved), `revision`,
`is_default`, and `identity_locked` directly off `CharacterDnaDetail` --
no frontend-computed lifecycle state. Locked fields (the ten
`LOCKED_FIELDS` from `identity_lock.py`) render read-only with a "Locked"
badge and an explanation once `identity_locked` is true; every other field
stays editable in place, matching `character_dna.workflow`'s own
"partially locked, not fully immutable" CANON model. The one place this is
actually *enforced*, not just displayed, is
`CharacterDnaService.update_character_dna()`: it always allows the write
unless the diff (computed via the real `locked_field_changed()`) touches a
locked field on an already-CANON record, in which case it raises
`CharacterDnaLockedFieldError` (HTTP 409) -- verified directly against the
real CANON record for Detective Derivative (`NUM-DNA-000001`): a
Clothing-only edit reports zero locked fields touched; a `species` edit
reports exactly `('biology.species',)`.

Approve (validates via `validate_for_approval()` first, then calls the
real `approve_dna()`, with a default-conflict warning sourced from
`existing_default_conflict()` when relevant) and Create Revision (calls
`create_revision()`, which writes a new DRAFT and leaves the CANON
original untouched) are the two lifecycle actions this release exposes --
matching exactly what the v2.7.0 backend supports. A separate "Publish"
button and a standalone "Set as Default" action are declined this release
(see below): the backend's `approve_dna()` already treats CANON as
published and resolves default-designation as part of approval itself,
so a second "Publish" step or a default toggle independent of approval
would be frontend-invented lifecycle state the backend doesn't actually
have.

### Task 4 -- Readiness and downstream integration

The readiness card renders `DnaReadinessModel` fields exactly as
`compute_dna_readiness()` computes them -- per-section percentages,
`voice_defaults_status`, `generation_ready_pct`, and every `missing`
message, with `next_action` set deterministically to the first `missing`
entry (or a "fully ready" message when empty). No second score is
computed in React. The Downstream Integration panel's five rows
(Artwork/Voice/Animation/Story/Cosmos) are backend-computed facts about
actual current wiring (`_DOWNSTREAM_INTEGRATION` in
`character_dna_service.py`, matching v2.7.0's own "Declined, with
reasons" section) -- Artwork is `Active`, Voice is `Partial` (only four
fields merge), Animation/Story/Cosmos are `Not connected`, since none of
those integrations exist yet regardless of this UI release. "View Canon
Record" expands a JSON preview of `CharacterDnaDetail.raw_data`, served
from the backend rather than depending on any local filesystem path.

### Declined, with reasons

- **Separate "Publish" and "Set as Default" lifecycle buttons.** The
  backend has no such transitions distinct from `approve_dna()` (which
  already produces CANON = published, and resolves default-designation as
  part of approving). Adding them would mean inventing frontend lifecycle
  rules the PRD itself says not to do.
- **"X of 24 required dimensions ready" summary framing.** The backend's
  readiness engine computes four section percentages plus a voice-defaults
  status string, not a single dimension count. The readiness card shows
  the real per-section percentages and `generation_ready_pct` instead of
  a fabricated aggregate count.
- **Separate "Biological Identity" and "Visual Identity" readiness rows.**
  `compute_dna_readiness()` computes one combined `appearance_pct` for
  both; splitting it in the UI would mean computing a second score the
  backend doesn't provide.
- **Effective date / approval metadata fields on Create Revision.**
  `create_revision()` doesn't accept or store either; the revision dialog
  only collects what the real workflow function takes (`reason`,
  `approved_by`).

### Verification

- Backend: `ast.parse` clean on all three new backend files
  (`app/models/character_dna.py`, `app/services/character_dna_service.py`,
  `app/routers/character_dna.py`) and the patched `main.py`. FastAPI/
  Pydantic aren't installable in this sandbox (no network, matching
  v2.7.0's own documented constraint), so the service's core enforcement
  logic was verified directly against `numeria_forge.character_dna`
  instead: `CanonLoader` reloads 1,262 entities cleanly, the full default
  validator pipeline reports 0 errors (84 pre-existing warnings, same
  baseline as v2.7.0), and `locked_field_changed()` -- the exact function
  `update_character_dna()` calls -- correctly distinguishes a
  Clothing-only edit (zero locked fields touched) from a `species` edit
  (`('biology.species',)`) against the real CANON `NUM-DNA-000001` record.
- Frontend: `tsc -b --force` passes cleanly with the new `Character DNA`
  tab, panel, and api client wired in.
- No regression: `CharacterAppearanceStudio`, Artwork Studio, and every
  pre-existing Studio route are untouched by this release's changes.

### Files

**New:**
- `apps/studio/backend/app/models/character_dna.py`
- `apps/studio/backend/app/services/character_dna_service.py`
- `apps/studio/backend/app/routers/character_dna.py`
- `apps/studio/frontend/src/api/characterDna.ts`
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterDnaPanel/CharacterDnaPanel.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterDnaPanel/CharacterDnaPanel.css`

**Modified:**
- `apps/studio/backend/app/main.py` -- router registration
- `apps/studio/frontend/src/studios/CharacterStudio/characterProfile.ts` -- `"dna"` added to `CharacterTabKey`
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.tsx` -- tab entry + render block

## v2.8.0 -- "Character DNA Structured Authoring"

A UX response to real feedback on v2.7.1: the editor was "a long
government form" -- most of Biological & Visual, Clothing, and
Personality were free-text boxes, when the actual real-world variety
of most of those fields is small enough to pick from. This release
redesigns authoring around structured choices first, storytelling
second, without touching the v2.7.0 Canon schema or `resolve_
character_dna()`'s own resolution contract.

### Structured pickers, not new required fields

`numeria_forge.character_dna.vocabulary` gains nine more option
tuples (`BODY_BUILD_OPTIONS`, `SKIN_TONE_OPTIONS` -- reusing
`appearance.vocabulary`'s own seven-band scale rather than inventing
a second one, `EYE_COLOR_OPTIONS`, `HAIR_COLOR_OPTIONS`,
`HAIR_STYLE_OPTIONS`, `CLOTHING_ARCHETYPE_OPTIONS`,
`LEADERSHIP_STYLE_OPTIONS`, `SPEECH_STYLE_OPTIONS`,
`HUMOR_LEVEL_OPTIONS`), exposed through `GET /api/character-dna/
vocabulary`'s now-13-field response. Every field these back stays a
plain freeform string in the Canon YAML and in `ResolvedCharacterDna`
-- picking a chip just writes that chip's own label into the same
field `resolve_character_dna()` already reads. A new shared
`ChipPicker` component (single-select chip row + a "Custom…" text
fallback) is the new default control for Species/Gender/Ethnicity/
Age Category (already governed since v2.7.0) plus Body Build/Skin
Tone/Eye Color/Hair Color/Hair Style. If an existing value doesn't
match any option -- true for essentially every pre-v2.8.0 record --
the picker renders in Custom mode with that exact text preserved and
still editable, never silently rewritten.

Clothing's `signature_outfit` becomes a wardrobe archetype picker
(Traditional/Explorer/Royal/Scientist/Captain/Detective/Scholar/
Guide/Warrior/Inventor + Custom) using the same `ChipPicker` --
selecting an archetype writes the archetype name itself into the
existing `signature_outfit` string field, so a pre-existing value
like "Ethiopian Traditional cloth" still round-trips as a Custom
outfit. Personality's `leadership_style`/`speech_style` get the same
treatment; `humor` becomes a new `LevelSlider` component -- an
ordered range control snapped to `HUMOR_LEVEL_OPTIONS` ("None" through
"Chaotic"), with its own Custom fallback for any value outside the
scale.

Every repeatable list field (Primary/Secondary Colors, Accessories,
Symbols, Jewelry, Weapons, Distinctive Features, Strengths,
Weaknesses) moves from a "one item per line" textarea to a new
`TagChipList` component -- type-and-press-Enter tag editing, with a
small color-swatch dot on Primary/Secondary Colors (a plain CSS
`background-color` read from the tag's own text; an unrecognized
color word just renders a transparent dot, never an error). Still
stores exactly `string[]` -- no backend shape change.

Free text stays free text only where the v2.8.0 feedback said it
should: Core Mission, Core Personality, Motivation, Fear, Greatest
Goal, Distinctive Features (list content), Emotional Tone, and every
short single-line field with no natural closed set (Approximate Age,
Height, Facial Hair, Footwear, Cape, Hat, Mathematical Artifact,
Alias, Hero Title).

### Cards instead of one long form

Each of the four sections (Canon Identity, Biological & Visual,
Clothing, Personality) now renders as a compact summary card --
three to six plain-language lines built by `characterDnaProfile.ts`'s
`summarize*()` helpers straight off the current draft fields -- with
an "✏ Edit" button that swaps the card's body for the full field
editor in place. No second field-editing surface: the summary and
the editor read and write the exact same `fields` state the Save
Draft button already saves.

### Encouraging checklist, not an upfront wall of missing fields

The old readiness card led with a list of everything not yet filled
in, even on a record two seconds old. It's now a compact checklist
(Canon Identity / Biology & Visual / Clothing / Personality /
Governance, each ✓ Ready / ○ In progress / — Not started) plus a
`ProgressRing` showing the real `generation_ready_pct` -- both derived
entirely from the existing `DnaReadinessModel` the backend readiness
engine already computes (`identity_pct`/`appearance_pct`/
`clothing_pct`/`personality_pct`/`generation_ready_pct`), no second
score. The detailed missing-field list, Next Recommended Action,
Downstream Integration panel, and raw Canon Record JSON preview are
all still present, just tucked behind a "Show details" toggle that
starts collapsed.

### Generate Suggested DNA (rule-based, not generative AI)

A new "✨ Generate Suggested DNA" action fills every still-empty
structured field (biology defaults, clothing archetype, leadership/
speech style, humor, and the four Personality prose fields) from a
small deterministic keyword→preset table in `characterDnaProfile.ts`,
matched against whatever the author has already typed into Role /
Archetype / Mathematical Domain / Core Mission. It never overwrites a
field the author already filled in -- the author becomes an editor of
a first draft, never has anything silently replaced. See "Declined,
with reasons" below for why this is rule-based rather than a live
generative call.

### Guided Setup wizard

A five-step wizard (Who are they? → What do they look like? → How do
they dress? → How do they behave? → Review) walks a freshly-created,
still-empty DRAFT record through the same four section editors one at
a time, ending on a review screen with the same summary cards used
everywhere else plus the Save Draft button. It opens automatically
right after `Create Character DNA` (when every section is still
empty) and is always reachable afterward via a "Guided Setup" header
button; "Skip to full editor" exits it at any step without losing any
already-typed field.

### Declined, with reasons

- **Live generative-AI-authored suggestions.** The feedback's "favorite
  improvement" asked for an assistant that proposes a full draft from
  Role/Galaxy/Symbol. This sandbox has no verifiable network path to a
  live LLM provider (the same constraint every earlier release's
  OpenAI-provider work hit), so shipping that honestly would mean an
  unverified code path. v2.8.0 instead ships a deterministic,
  transparent, keyword→preset generator -- the same rule-based spirit
  as v1.20.0's Director's Notes -- behind the same "Generate Suggested
  DNA" contract a future release could swap for a real
  `numeria_forge.generation`-backed provider without changing the UI
  at all.
- **WARNING-level validator checks for the nine new vocab lists.**
  `appearance.vocabulary.SUPPORTED_SKIN_TONE_CATEGORIES` is wired into
  `CharacterAppearanceValidator` as an advisory check; the nine new
  `character_dna.vocabulary` lists this release adds are not (yet)
  wired into `CharacterDnaValidator`. The picker's own "Custom…"
  escape hatch already keeps every one of these fields non-blocking,
  and nine new advisory diagnostics is validator-hardening scope, not
  authoring-UX scope -- a natural, small follow-up.
- **A `signature_quote` field.** The feedback's free-text keep-list
  named "Signature Quote" alongside Core Mission/Motivation/Fear --
  but `ResolvedCharacterDna` has no such field today. Adding a new
  Canon field is a schema-evolution decision, not something this
  UI-focused authoring release should smuggle in unasked.
- **Wardrobe outfit image preview.** The feedback's own "later, this
  could even preview the outfit" -- correctly scoped as a future idea,
  not this release; there is no art-generation trigger wired to the
  Clothing Identity section.

### Verification

- Backend: `ast.parse` clean on `character_dna/vocabulary.py` and the
  three patched Studio backend files. The nine new option tuples were
  read directly off the real module (no fastapi/pydantic needed for
  this check, matching every earlier release's sandbox constraint) and
  cross-checked against `get_vocabulary()`'s field list.
- Frontend: `tsc -b --force` passes cleanly with three new shared UI
  components (`ChipPicker`, `TagChipList`, `LevelSlider`), the new
  `characterDnaProfile.ts` helper module, and the rebuilt
  `CharacterDnaPanel.tsx`.
- No regression: the panel still reads/writes the exact same
  `CharacterDnaGovernedFields` shape and the exact same `/api/
  character-dna/*` endpoints as v2.7.1 -- Save Draft, Approve, Create
  Revision, and locked-field enforcement are untouched.

### Files

**New:**
- `apps/studio/frontend/src/components/ui/ChipPicker/{ChipPicker.tsx,.css}`
- `apps/studio/frontend/src/components/ui/TagChipList/{TagChipList.tsx,.css}`
- `apps/studio/frontend/src/components/ui/LevelSlider/{LevelSlider.tsx,.css}`
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterDnaPanel/characterDnaProfile.ts`

**Modified:**
- `packages/numeria-forge/src/numeria_forge/character_dna/vocabulary.py` -- nine new option tuples
- `apps/studio/backend/app/models/character_dna.py` -- `CharacterDnaVocabulary` extended
- `apps/studio/backend/app/services/character_dna_service.py` -- `get_vocabulary()` extended
- `apps/studio/frontend/src/api/characterDna.ts` -- `CharacterDnaVocabulary` interface extended
- `apps/studio/frontend/src/components/ui/index.ts` -- three new exports
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterDnaPanel/CharacterDnaPanel.tsx` -- rebuilt
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterDnaPanel/CharacterDnaPanel.css` -- extended

## v2.8.1 -- "Character DNA Canon-Seeded Identity"

Follow-up to v2.8.0's Generate Suggested DNA: after confirming it worked
well for Biological/Clothing/Personality, the natural next question was
whether Canon Identity (page 1 of the Guided Setup wizard -- Canonical
Name, Alias, Hero Title, Role, Mathematical Domain, Galaxy,
Constellation, Mathematical Symbol, Archetype, Core Mission) could be
suggested too. It now is, split across two sources depending on
whether the data already exists as real Canon or has to be created.

### Canon-seeded fields (backend, at DNA-creation time)

`character_dna_service.create_character_dna()` now seeds
`identity.canonical_name` (always, from the real `Character` entity's
own `name`), `identity.role`, and `identity.mathematical_domain` (each
only if the source `Character` record actually has a non-empty value)
directly off the real Canon `Character` this DNA belongs to. This is
not a suggestion or a guess -- `role`/`mathematicalDomain` already
exist as approved Canon on the Character entity itself, so copying them
onto a brand-new DNA draft is just carrying real data forward, the same
way `character_name` already did before this release. A Character
missing `mathematicalDomain` (several of the early "Guardian of..."
characters have no domain recorded) simply gets no `mathematical_domain`
seed -- never a fabricated one.

### Generated-suggestion fields (frontend, via Generate Suggested DNA)

`characterDnaProfile.ts`'s `suggestCharacterDnaFields()` now also fills
four Identity fields that have no direct Character-entity source and
are genuinely creative/derived, using the exact same never-overwrite
`fillIfEmpty()` contract as every other suggested field:

- `identity.galaxy` -- `"${mathematical_domain} Galaxy"`, matching the
  convention every real authored DNA record already uses (e.g.
  Detective Derivative's own "Calculus Galaxy"). Only fires once a
  Mathematical Domain is present (typically already seeded by the
  backend above).
- `identity.constellation` -- an archetype-flavored possessive phrase
  per preset (e.g. "The Detective's Lens" for the Detective preset,
  "The Captain's Watch" for Captain, etc.), added as a new field on
  each entry in `KEYWORD_PRESETS` and `DEFAULT_PRESET`.
- `identity.mathematical_symbol` -- a short literal notation looked up
  from a new `DOMAIN_SYMBOLS` table keyed by Mathematical Domain
  (Calculus -> "d/dx", Algebra -> "x", Geometry -> "∠", Trigonometry ->
  "sin θ", Statistics -> "σ", Probability -> "P(A)", Linear Algebra ->
  "[M]", Number Theory -> "ℕ", Logic -> "∀", Differential Equations ->
  "dy/dx", Fractions -> "a/b", Decimals -> "0.1", Arithmetic -> "+").
  An unrecognized domain contributes no suggestion at all, rather than
  guessing at notation the table doesn't know -- this stays distinct
  from the Character entity's own long-form `symbol` sentence field,
  which is never touched.
- `identity.core_mission` -- one generic sentence per preset (e.g. "Help
  learners uncover the truth hidden inside every changing quantity."
  for Detective), mirroring the pattern of Detective Derivative's own
  real, approved Core Mission.

`hero_title` and `alias` remain unsuggested -- both are meant to be a
specific creative choice for the character (Detective Derivative's own
"The Instant Detective" / "Derivative" aren't derivable from Role or
Domain), so leaving them for the author to write stays truer to
v2.8.0's own "never fabricate" principle than guessing a generic title
would be.

### Verification

- Backend: `ast.parse` clean on the patched
  `character_dna_service.py`. Functional dry-run of the new seeding
  logic against the first five real `knowledge/characters/*/entity.yaml`
  records confirms `NUM-CHR-000001` (Detective Derivative, which has
  both `role` and `mathematicalDomain`) seeds all three fields exactly
  matching the real, approved `NUM-DNA-000001` identity block, while
  characters missing `mathematicalDomain` correctly seed only
  `canonical_name`/`role` with no fabricated domain.
- Frontend: `tsc -b --force` passes cleanly with the extended
  `SuggestionPreset` interface, the new `DOMAIN_SYMBOLS` table, and the
  updated `suggestCharacterDnaFields()`.
- No regression: `identity.hero_title`, `identity.alias`, and every
  Biological/Clothing/Personality suggestion from v2.8.0 are unchanged.

### Files

**Modified:**
- `apps/studio/backend/app/services/character_dna_service.py` -- `create_character_dna()` seeds identity from real Character Canon
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterDnaPanel/characterDnaProfile.ts` -- galaxy/constellation/mathematical_symbol/core_mission suggestions
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterDnaPanel/CharacterDnaPanel.tsx` -- wizard hint text updated
- `docs/architecture/CHARACTER_DNA.md` -- this section

## v2.8.2 -- "Character DNA Studio Load Fix"

A live bug found by hand: opening the Character DNA tab for Captain
Chain Rule (`NUM-CHR-000009`) showed the empty "no DNA yet" state and
a "Create" button, even though the Character already had a DNA record
(`NUM-DNA-000002`, status DRAFT). Clicking Create then failed with a
409 Conflict -- `create_character_dna()`'s own duplicate guard
correctly refused, since a record already existed. The result: a
Character whose only DNA record happened to still be a DRAFT was
completely locked out of its own Character DNA tab.

### Root cause

`CharacterDnaService.get_dna_for_character()` -- the query the Studio
tab uses to decide "does a DNA record exist for this Character, and
if so which one" -- was reusing `numeria_forge.character_dna.resolver.
find_dna_for_character()`, which only ever considers `status ==
"CANON"` entities by design (it's the *downstream generation*
resolver: "what CANON DNA should artwork/prompt building read for
this Character"). A brand-new DRAFT has no CANON sibling yet, so that
resolver correctly returns `None` for it -- but the Studio reused the
same `None` as its own "nothing exists, show Create" signal, which is
a different question with a different correct answer.

### Fix

Added `_find_studio_dna_id()`, a Studio-only lookup that mirrors
`create_character_dna()`'s own duplicate-detection query exactly
(every `CharacterDna` whose `character.id` matches, regardless of
status) rather than the CANON-only resolver:

- Zero matches -> `None` (the empty state is still correct for a
  Character that truly has no DNA record at all).
- Exactly one match -> that record, whatever its status. This is the
  fix for the reported bug.
- More than one match only happens mid-revision --
  `create_dna_revision()` intentionally leaves the original CANON
  record untouched while authoring a new DRAFT (see its own
  docstring). In that case the newest DRAFT (highest `revision`) is
  shown, since that's the one the author is actively working on;
  falls back to the CANON resolver only if none of the matches is
  currently a DRAFT.

This keeps "the Studio can load a record" and "creating a second one
is blocked" always in agreement -- exactly the case that was broken.

### Verification

- `ast.parse` clean on the patched service file.
- Functional check against real Canon data (`CanonLoader` +
  `find_dna_for_character` run directly, no FastAPI needed):
  `NUM-CHR-000001` (CANON DNA) still resolves `NUM-DNA-000001`
  unchanged; `NUM-CHR-000009` (DRAFT-only DNA, the reported bug) now
  correctly resolves `NUM-DNA-000002` instead of `None`;
  `NUM-CHR-000002` (genuinely no DNA record) still correctly resolves
  `None`.
- No regression: `find_dna_for_character()` itself, and every other
  caller of it (downstream generation resolution), is untouched.

### Files

**Modified:**
- `apps/studio/backend/app/services/character_dna_service.py` -- `_find_studio_dna_id()` + `get_dna_for_character()` fix
- `docs/architecture/CHARACTER_DNA.md` -- this section

## v3.6.0 -- "Hero Wardrobe"

Real feedback on v2.8.0's Clothing Identity editor: "you've reached the point where the UI should feel like you're designing a Pixar character, not completing a form." Eight concrete asks -- an outfit picker that feels like dressing a hero, a featured Artifact card, color swatches instead of typed text, consolidated Equipment, a live preview, an Artifact Library, "why does the hero wear it" story prompts, and progressive disclosure for rarely-used fields -- plus a rename from "Clothing Identity" to "Hero Wardrobe." Entirely frontend: no `numeria_forge.character_dna` schema change, no backend endpoint change, `resolve_character_dna()`'s contract untouched. Every field still writes to the exact same `clothing.*` Canon block v2.7.0 defined.

### What changed

1. **Signature Outfit is a vertical archetype picker, not a chip row.** New `WardrobeArchetypePicker` -- same single-select-plus-"Custom…"-fallback contract as `ChipPicker`, radio-bulleted with an emoji per archetype (`archetypeIcon()` in `characterDnaProfile.ts`).
2. **Cape / Hat / Footwear / Accessories / Symbols consolidated into one "🎒 Equipment" section**, each row collapsed to a `+ Add` button until the author opts in (or the field already has a value, in which case it shows inline with an `Edit` action). New `equipmentRow()`/`equipmentTagRow()` helpers in `CharacterDnaPanel.tsx`, backed by an `expandedEquipment: Set<string>` piece of state.
3. **Colors are click-to-toggle swatches.** New generic `ColorSwatchPicker` (`components/ui`), fed a curated 12-color palette (`WARDROBE_COLOR_PALETTE`) of real CSS color keywords -- a swatch click still writes exactly the same plain string `primary_colors`/`secondary_colors` always stored, the same trick `TagChipList`'s `colorSwatch` dot already relied on for typed values.
4. **Mathematical Artifact is a featured `Card` (`emphasis="featured"`)** with a 12-archetype "Artifact Library" (`ARTIFACT_LIBRARY` -- Compass, Staff, Crystal, Book, Shield, Scroll, Lantern, Telescope, Crown, Orb, Key, Sword) above the text field; clicking one seeds a real starter sentence into the field only if it's still empty.
5. **Live Character Preview.** New `WardrobePreview` -- a deterministic inline-SVG silhouette reading the same in-progress `fields.clothing` React state the form writes to, repainting on every keystroke: body/cape color from the chosen swatches, a chest emblem from the archetype icon, a hat shape when Hat is filled in, the artifact's glyph near the hand, a sparkle per accessory. No save, no network round trip -- "even if it starts as layered placeholder artwork" is exactly what this is.
6. **Advanced Details.** Jewelry and Weapons move behind a `▼ Show More` toggle (`advancedOpen` state) -- unchanged fields, just deferred.
7. **Renamed "Clothing Identity" -> "Hero Wardrobe"** everywhere a learner-facing label appears (wizard step subtitle, both summary-card titles); the internal `SectionKey` value (`"clothing"`) and the Canon block key (`clothing:`) are untouched.

### Declined, with reasons

- **Splitting the Mathematical Artifact into Name / Description / Power / History sub-fields.** The PRD's mock showed four labeled sections; `clothing.mathematical_artifact` has been one free-text string since v2.7.0, read as one clause by `artwork/prompt.py`'s `_dna_clause()`. Splitting it into four Canon sub-fields is a real schema change (`resolve_character_dna()`'s dataclass, the pydantic governed-fields model, the prompt builder) for a release whose other seven items are honestly frontend-only. Shipped instead: one prose field, prompted by the same four questions ("Name it. What does it look like? What power does it hold? Where did it come from?") as the field's own label -- the author writes one paragraph instead of four boxes, and the backend needs zero changes.
- **A new "why does the hero wear it" Canon field.** Same reasoning: `equipmentRow()`'s `storyHint` parameter surfaces the question as the field's own description/placeholder text on Cape and Hat (with the PRD's own Vector example verbatim) rather than adding a second `cape_story`/`hat_story` field pair to the schema -- the prompt does the narrative work `TextInput`'s single string already supports.
- **A dynamically-posing character** ("Switch to Guide -> the pose changes slightly") is out of scope for this pass: `WardrobePreview`'s silhouette is one fixed pose with color/shape/glyph layers, not a per-archetype pose library. The chest-emblem glyph already reads the archetype at a glance; a real posed illustration is future-Artwork-pipeline territory (`ArtworkTakeStudioPanel`'s real generation), not a same-render-frame SVG sketch.

### Files

**New:**
- `apps/studio/frontend/src/components/ui/ColorSwatchPicker/ColorSwatchPicker.{tsx,css}`
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterDnaPanel/WardrobeArchetypePicker.{tsx,css}`
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterDnaPanel/WardrobePreview.{tsx,css}`

**Modified:**
- `apps/studio/frontend/src/components/ui/index.ts` -- export `ColorSwatchPicker`
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterDnaPanel/CharacterDnaPanel.tsx` -- redesigned `clothingEditor`, `equipmentRow`/`equipmentTagRow` helpers, `expandedEquipment`/`advancedOpen` state, `characterAccent` prop, renamed summary-card titles
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterDnaPanel/characterDnaProfile.ts` -- `archetypeIcon()`, `ARTIFACT_LIBRARY`/`artifactIconFor()`, `WARDROBE_COLOR_PALETTE`
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.tsx` -- passes `characterAccent={getEntityAccent(selectedCharacter)}` into `CharacterDnaPanel`
- `docs/architecture/CHARACTER_DNA.md` -- this section

### Verification

- `tsc -b --force` in `apps/studio/frontend` -- clean, exit code 0.
- Brace-balance check on all four touched/new CSS files -- equal open/close counts.
- `git status`/`git diff --stat` scoped to exactly the 5 modified + 3 new files listed above (plus this doc).
