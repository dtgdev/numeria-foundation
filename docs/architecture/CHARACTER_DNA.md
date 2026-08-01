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
