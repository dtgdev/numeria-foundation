# Character Voice Canon (v0.61.0)

## What this is

Every real Character in the Canon has always described *what they look
like* (`visual_design`, `symbol`, and now `artwork_prompt`/`Artwork`)
and *what they say* as isolated lines (`catchphrases`,
`signature_quote`), but nothing has ever recorded *how they sound* --
archetype, pacing, warmth, a genuine signature line, or a place for a
prerecorded/generated audio asset to eventually live. This release
adds that structure ahead of any open-ended AI conversation feature,
following the exact "Canon-first discipline" `ARTWORK_PIPELINE.md`
established: a schema and a foundation, not generation itself.

Two pieces, deliberately different shapes:

- A `voice:` block directly on `Character` -- static identity
  (archetype, pacing, warmth, a signature line, a sample script).
  Always-present metadata, not a growable list, so it lives inline
  rather than as its own entity type.
- A new `VoiceLine` entity type -- one record per recorded/generated
  audio line, mirroring `Artwork`'s exact shape (approval status,
  provenance, versioning, a live-slot flag) because audio assets, like
  art assets, are a growable, independently-approvable collection, not
  a single field.

## The `voice:` block on `Character`

```yaml
voice:
  archetype: curious noir detective
  age_impression: young adult
  energy: focused and quick
  pace: clipped with deliberate pauses
  warmth: encouraging
  signature_line: Every change leaves a slope behind.
  pronunciation_notes: []
  sample_script: >
    Every change leaves a slope behind.
    Zoom in close enough, and the truth goes straight.
```

Not a new required field on `Character` -- adding it wouldn't be safe
against the 18 other real characters that don't have one yet, the same
reasoning `artwork_prompt` and every other optional Character field
already follows. `VoiceValidator` (below) flags a `voice:` block that's
present but missing its `signature_line`, the one field the Hero
control actually depends on, without making the whole block mandatory.

`signature_line` deliberately reuses the same text as Detective
Derivative's `signature_quote` (already corrected to "Every change
leaves a slope behind." in v0.60.1) and the first entry in his
`catchphrases` list. That's not an accident to reconcile later: the
Hero's blockquote, the "Hear" control's fallback text, and this
character's own catchphrase catalogue are three different surfaces
converging on the same one true line, which is exactly the point of
calling it *signature*.

## The `VoiceLine` entity type

One record per audio line. Fields:

- `character` -- pointer to the Character this line belongs to, same
  lightweight `{id: ...}` shape `Artwork.character` uses.
- `approval_status` -- `draft` or `approved`. Same separation from the
  Canon-lifecycle `status` field that `Artwork.approval_status` has --
  tracks whether *this line* is ready to be treated as the
  character's live voice line, not whether the record itself is
  canon.
- `line_slot` (bool, optional, default false) -- marks this record as
  the character's current, presentable "Hear {name}" line. Same
  independence from any category axis that `Artwork.portrait_slot`
  has.
- `script` -- the full line text, what would be read aloud if this
  were recorded/generated today.
- `fallback_text` -- the short text shown in Studio when no audio
  exists yet. Deliberately separate from `script`: a fallback caption
  can be shorter/punchier than the full recorded line.
- `provenance` (dict) -- `source` (`generated` or `recorded`),
  `generator`, `recorded_by`. Mirrors `Artwork.generation_metadata`'s
  "empty for every real record today, honestly" posture -- this
  release is the Canon foundation, not audio generation, so the one
  proof-of-concept record below is entirely hand-authored text with no
  real generator behind it.
- `supersedes` (optional `{id: ...}` pointer to another VoiceLine) --
  version/provenance chaining, identical in shape to `Artwork`'s.
- `audio_path`, `notes` -- optional. `audio_path` is empty for the one
  real record today, the same honest gap `Artwork.image_path` has.

Required: `id`, `name`, `type`, `status`, `version`, `slug`,
`character`, `approval_status`. Same "brand-new type requires `slug`
from day one" precedent `Artwork` set.

Registered in `packages/numeria-forge/src/numeria_forge/domain/canon/
prefixes.py`: prefix `NUM-VOICE`.

## `HAS_VOICE_LINE`

Registered in `knowledge/ontology/relationship-types.yaml`:
`Character -> VoiceLine`, category `production` -- same category
`HAS_ARTWORK` uses. Dual-modeled exactly like `HAS_ARTWORK`: the
embedded `character` pointer on `VoiceLine` *and* a separate
`HAS_VOICE_LINE` relationship entity for graph traversal. Every real
consumer (compiler's `_entity_view`, Character Studio's Hero control)
walks the graph edge, not the embedded field directly.

## `VoiceValidator`

`packages/numeria-forge/src/numeria_forge/domain/canon/validation/
voice.py`, following `ArtworkValidator`'s exact shape. Four checks:

1. **Orphan check.** A VoiceLine with a `character` field but no
   `HAS_VOICE_LINE` edge behind it -- same dual-model gap
   `ArtworkValidator`'s orphan check closes.
2. **Unapproved line slot.** `line_slot: true` on a non-`approved`
   record is flagged -- a character's live "Hear" line should be
   reviewed, not an unreviewed draft.
3. **Ambiguous line slot.** More than one `approved` +
   `line_slot: true` record for the same character is flagged --
   exactly one should resolve as "the" primary voice line.
4. **Incomplete voice block.** A Character with a `voice:` block that
   has no (or a blank) `signature_line` is flagged -- the one field
   every other check in this validator, and the Hero control itself,
   assumes is present once a `voice:` block exists at all.

All four are `WARNING`, registered `default_enabled=False` in
`CanonValidatorRegistry` -- the same opt-in-until-content-matures
precedent every new content-type validator in this project has
followed. Today only 1 of 19 real characters has any voice content at
all.

## Compiler wiring

`GenerateMissingAssetsStage` (`compiler/stages/
generate_missing_assets.py`):

- `VoiceLine` stays in the default `"canon"` bucket, same as
  `Artwork` -- `canon/voice/<id>-<slug>/` is already clean.
- A new `voice_line_record` artifact (`VOICE_LINE_RECORD.md.j2`,
  registered in `domain/artifacts/builtin.py`, present in both the
  packaged and runtime `templates/` copies) renders each VoiceLine's
  identity, resolved Character, script, fallback text, provenance, and
  version history.
- `_entity_view`'s Character branch gained `voice` (the raw `voice:`
  block, or `{}` if absent) and a resolved `voice_lines` tuple (via
  `query.related(entity.id, "HAS_VOICE_LINE")`, sorted by id, same
  pattern `artworks` uses). `CHARACTER_CARD.md.j2` gained a
  conditionally-rendered "Voice Identity" section (archetype, age
  impression, energy, pace, warmth, signature line, pronunciation
  notes, sample script -- only rendered when a `voice:` block exists)
  and an always-rendered "Voice Lines" section listing each resolved
  record with a ★ marker for the line slot, or an honest empty-state
  fallback pointing back at Voice Identity when none exist.

## Proof-of-concept content

One character, one line -- Detective Derivative, the protagonist with
the richest existing data and the character the release brief's
example `voice:` block was written for:

- `knowledge/characters/NUM-CHR-000001-detective-derivative/
  entity.yaml` gained the `voice:` block above.
- `knowledge/voice/NUM-VOICE-000001-detective-derivative-signature-
  line/entity.yaml` -- `approval_status: approved`, `line_slot: true`,
  `script` is the two-line noir delivery from the release brief,
  `fallback_text` is just the signature line, `provenance.source:
  generated` with empty `generator`/`recorded_by` (honestly: no real
  generator exists yet), `audio_path: ""`.
- `knowledge/relationships/NUM-REL-000588-has_voice_line-num-chr-
  000001-num-voice-000001/entity.yaml` -- the graph edge, mirroring a
  real `HAS_ARTWORK` relationship entity's exact shape.

`approval_status: approved` here means the script and provenance have
been reviewed and this record is ready to be treated as the
character's live voice line -- not that audio exists. Audio absence is
the expected, honest gap `fallback_text` exists to cover, the same
"Canon foundation, not generation itself" gap `Artwork.image_path`
documented at v0.52.0. The other 18 characters deliberately have no
voice content at all, proving the "hide the control entirely" path
(below) against real data.

## Character Studio wiring: the "Hear {name}" control

`characterProfile.ts` gained `readVoiceProfile` (normalizes the raw
`voice:` block, or `null` if absent), `getCharacterVoiceLines`
(resolves `HAS_VOICE_LINE` from the character's own 1-hop
`neighborData`, the same shape `getCharacterArtworks` uses for
`HAS_ARTWORK`), and `resolvePrimaryVoiceLine` (the one
`approved` + `line_slot: true` record, if any -- mirrors
`resolvePortraitArtwork`'s exact reasoning, including the "first by
sorted id wins" fallback if validation was ever skipped).

`HeroBanner.tsx`: a small, neutral pill control -- a play glyph plus
"Hear {name}" -- rendered directly beneath the signature-quote
blockquote. Three states:

1. **Real audio.** If the primary VoiceLine has a non-empty
   `audio_path`, clicking plays a real `<audio>` element.
2. **Text fallback.** If there's voice content but no audio yet
   (today's real state for Detective Derivative, and the state every
   character will be in until audio generation/recording is wired up
   in a later round), clicking reveals the VoiceLine's `fallback_text`
   (or, if no VoiceLine record exists yet, the Character's own
   `voice.signature_line`) as italic text beneath the control.
3. **Hidden.** If the character has neither an approved voice line nor
   a `voice:` block at all, the control doesn't render -- unlike the
   Artwork Gallery card (which always renders, even at zero records,
   because it's a whole section with its own empty-state copy), a
   single small Hero control has no honest "0 records" state worth
   taking up space for.

Styling follows the "whisper, not a block of color" precedent v0.56
set for the nav active-indicator: a hairline border, muted secondary
text, and the character accent shows up only as a small tint on the
play glyph itself and the border on hover -- never as a filled
background.

## Verification

Same sandbox constraints as every round this session: no network,
`.venv` unusable, `numeria_forge` runs directly via
`PYTHONPATH=src` against the system Python. What was verified
directly:

- **`VoiceValidator` run directly against the real Canon** (via
  `CanonLoader().load()` against the actual `knowledge/` tree, not
  synthetic data): 0 load errors, 0 diagnostics -- the real
  `voice:` block, `VoiceLine` record, and `HAS_VOICE_LINE` edge are
  all correctly parented and internally consistent.
- **A standalone script exercising all five `VoiceValidator`
  scenarios** against synthetic Canon fixtures (clean, orphaned
  VoiceLine, unapproved line slot, ambiguous line slot, incomplete
  voice block) -- all five produced exactly the expected diagnostics.
- **A standalone script exercising `_entity_view`'s merge logic**
  with a fake `query.related()` -- `view["voice"]["signature_line"]`
  and `view["voice_lines"][0]["id"]` both resolved correctly.
- **Both `VOICE_LINE_RECORD.md.j2` and the extended
  `CHARACTER_CARD.md.j2`** rendered directly via Jinja2 with
  `StrictUndefined` against both full-content and empty/minimal
  dictionaries -- no undefined-variable errors either way, including
  the voice-absent branch of `CHARACTER_CARD.md.j2`.
- **`tsc -b` (this project's own typecheck step) passes clean, exit
  0** against the real project `tsconfig` -- `characterProfile.ts`'s
  new exports, `HeroBanner.tsx`'s new props/state/control, the new
  `"play"` icon, and `CharacterStudio.tsx`'s new wiring all typecheck
  together. (`vite build`/`oxlint` remain blocked on the same
  pre-existing, unrelated native-binary sandbox issue documented since
  v0.29.0; `pytest` isn't installed in this sandbox, so `VoiceValidator`
  and the templates were verified via standalone `assert`-based
  scripts instead, the same substitute this session's earlier
  Python-side work established.)

## What's deferred

- **Actual audio generation or recording.** Explicitly out of scope
  per the release brief ("do not build open-ended AI chat yet").
  `provenance`/`audio_path` exist on the schema and are exercised by
  nothing real yet.
- **Populating voice content for the other 18 characters.** Real,
  separate content-authoring work, same "scoped core first" precedent
  every prior round has followed.
- **Open-ended AI conversation.** The explicit non-goal named in the
  release brief. This release is structured identity data a future
  conversation feature could read from -- not a conversation feature
  itself.


## Coverage completion (content-only, no version tag)

The "Populating voice content for the other 18 characters" item above
is closed. All 19 real characters now carry a `voice:` block and an
`approval_status: approved`, `line_slot: true` `VoiceLine` record --
`resolvePrimaryVoiceLine`'s "exactly one qualifying record per
character" assumption is confirmed true for every character, not just
Detective Derivative.

Each character's `signature_line` reuses their own already-authored
first `catchphrases` entry (the same convention Derivative's own
block established), and `sample_script` combines that line with their
second catchphrase -- no invented dialogue, only real Canon prose
already sitting on each character's profile, recombined into the
voice shape. `archetype`/`age_impression`/`energy`/`pace`/`warmth`
were judged individually per character against their existing
`personality`/`role`/`summary` fields (a stern commander reads
differently from a playful pair of twins), not templated from a
single pattern. Four characters (Delta, Function, Variable, Constant)
had no `symbol`/`visual_design`/`artwork_prompt` at all before this
pass -- the four "pre-Character-Canon-epic" characters this doc's own
`getEntityAccent` comment already flagged as missing that content --
so those were authored fresh, grounded in each character's existing
summary and the real story scenes they appear in (Delta's pendant, for
instance, is the literal Silver Delta from Book 1's second scene).

Pure content authoring: no schema change, no new validator, no
compiler change. Not tagged as a version release, matching the
"Character Canon" content epic's own precedent (plain descriptive
commit, no `vX.Y.0` tag) rather than the feature-release convention
every `vX.Y.0` entry in this doc otherwise follows.

## The production step this foundation was waiting for (v0.64.0)

The gap this doc's "What this is" section named -- "a schema and a
foundation, not generation itself" -- is closed. v0.64.0 ("Voice
Generation Pipeline") adds the actual production step: `VoiceLine ->
generate audio -> save candidate -> review -> approve -> publish`, via
a new `VoiceTake` entity type, one offline deterministic provider
adapter, duration/format validation, a `forge voice` CLI, compiler
inclusion of published-only audio, and an opt-in
`VoiceGenerationValidator`. See `VOICE_GENERATION_PIPELINE.md` for the
full design. `audio_path` on `VoiceLine` itself remains empty by
convention (superseded by the resolved `published_take`, not
backfilled), the same way this doc's own proof-of-concept content
always left it.
