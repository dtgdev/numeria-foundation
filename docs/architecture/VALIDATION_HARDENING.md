# Validation Hardening (v0.33.0)

## Where this fits

The user's "Forge Compiler Maturity" roadmap (marked highest priority)
lists four workstreams: Validation, Incremental compilation,
Diagnostics, Build reports. Each becomes its own version --
v0.33.0 (this one) through v0.36.0 -- with parallel compilation
deferred to a later, separately-scoped version given its risk against
Compiler Law #1 (determinism). This document covers v0.33.0's slice:
the seven-item Validation list.

Of those seven, three were already fully shipped before this version
started, confirmed by reading the actual validator code rather than
assuming from the bullet's name:

- **Relationship integrity validation** -- `RelationshipValidator`
  (v0.14.0) already checks every relationship's `type` is known to
  the ontology and its `source`/`target` both exist and match their
  declared type.
- **Circular dependency detection** -- `DependencyGraphValidator`
  (v0.15.0/v0.21.0) already does 3-color DFS cycle detection over
  every ontology-declared `acyclic: true` relationship type.
- A naive **status-vocabulary** reading of "character lifecycle
  validation" -- `SemanticValidator` (v0.14.0) already ERRORs on any
  entity whose `status` isn't `CANON`, and the real Canon has no
  draft/retired vocabulary to check against anyway (all 123 real
  `entity.yaml` files are `status: CANON`; see "What was ruled out"
  below).

That left four genuinely new pieces of work, plus one existing
validator to extend. All five were designed against the real Canon
before any code was written -- not against a hypothetical schema --
so several of them ended up with different, more specific scopes than
their roadmap bullet names alone would suggest.

## What was ruled out

**A single `status: canonical` (lowercase) value** was found early via
a broad `grep -rh "^status:" knowledge/`, and looked at first like a
live Canon bug worth a validator. It isn't: that value lives in
`knowledge/concepts/derivative/concept.yaml`, a legacy file not named
`entity.yaml`, and `CanonLoader` only `rglob`s files literally named
`entity.yaml` -- confirmed by reading `loader.py` directly. The real,
loaded Canon (123 `entity.yaml` files) has zero status anomalies. This
is why "character lifecycle" below is scoped to something else
entirely.

## The five validators

### 1. `CrossReferenceIntegrityValidator` (new, structural)

`IdOnlyReferenceValidator` (Canon Law #3, v0.14.0) only recognizes
`{id, type}`-shaped reference mappings -- the shape relationship
`source`/`target` use. Reading every real entity type turned up a
second, equally pervasive reference shape it does not cover: a bare ID
string sitting directly in a field or list, with no `type` alongside
it -- `represents: {concept: NUM-CON-000001}`,
`first_appearance: {work_id: NUM-BOOK-000002}`,
`primary_characters: [NUM-CHR-000001, ...]`, `book: {id: ...}` (no
`type` key), and so on, across Character, Book, Scene, Artifact, and
Concept entities alike.

This validator closes that gap generically: it walks every entity's
raw data, and any string value that *in its entirety* (`re.fullmatch`,
never a substring match -- prose that merely mentions an ID inline
must not trigger a false positive) matches a canonical ID pattern
(`NUM-<REGISTERED-PREFIX>-######`, built from `PREFIX_BY_TYPE` so a
future entity type is covered automatically) must resolve to a real
entity in the Canon. A reference that resolves but to an entity whose
actual `type` disagrees with what its own ID prefix promises is also
flagged, cheaply and deterministically.

Run against the real Canon, this single validator directly satisfies
the roadmap's separate **"Missing artifact detection"** bullet as one
case among many (any `NUM-ART-*` reference that doesn't resolve) --
building a second, narrower validator that just re-solved the
identical problem for one prefix would have been pure duplication, so
that bullet is answered here rather than with its own file.

**Real findings**, not hypothetical: 13 dangling references.
- 12 are `NUM-BOOK-*` references (6 Characters' `first_appearance.work_id`
  + 6 Concepts' `introduced_in.work_id`) pointing at `NUM-BOOK-000002`
  through `NUM-BOOK-000004` -- Books that have never actually been
  authored (only `NUM-BOOK-000001` exists today). This is expected,
  ongoing-authoring noise, not a defect to "fix" as part of this
  version -- it's exactly the kind of thing this validator exists to
  surface as ERROR severity once those Books eventually need to
  exist.
- 1 is `NUM-ART-000002`'s `related_locations[0]`, pointing at
  `NUM-LOC-000002`, which was never authored either -- a genuine,
  previously invisible content gap this validator surfaces for the
  first time.

Zero false positives against the rest of the real Canon, including the
one genuine self-reference oddity found during design
(`NUM-CON-000001` declares `represents.concept: NUM-CON-000001` --
itself; it resolves, so it is correctly not flagged as broken, even
though it's still a strange thing to declare).

### 2. `CrossBookConsistencyValidator` (new, structural)

A `Book` declares its own cast/setting up front
(`primary_characters`, `primary_location`), separate from what its
`Scene`s actually contain (`participants`, `location`). Nothing
previously checked the two agree.
`CrossReferenceIntegrityValidator` (above) checks a `Book`'s declared
IDs *exist*; this validator checks the next thing: that they're
actually *used* somewhere in that Book's own Scenes, not a stale or
aspirational list. WARNING severity, matching `StoryValidator`'s and
`OrphanedEntityValidator`'s reasoning that a Canon genuinely still
being authored shouldn't hard-fail on this.

Named "cross-book" after the roadmap bullet, but scoped in practice to
a single Book's *internal* consistency (declaration vs. its own
scenes) -- the real Canon has only ever had one authored Book, so
there is no second book to compare against yet. Nothing here assumes a
single-book Canon; it is ready for a real second Book the moment one
exists.

Verified clean against the real Canon: `NUM-BOOK-000001`'s declared
cast and setting are both fully used across its six real Scenes.

### 3. `CharacterLifecycleValidator` (new, creative)

Scoped down after "flag non-standard status values" was ruled out (see
above). What's real and checkable instead: seven of the nine real
Characters declare a first appearance, in one of two shapes --
`first_appearance: {work_id: NUM-BOOK-######}` (current convention,
six characters) or the legacy `firstAppearance: {project: "..."}`
(one character, naming a project string, not a Canon Book).
`CrossReferenceIntegrityValidator` already flags a `work_id` that
doesn't resolve at all (true for six of these seven today). This
validator adds the next, distinct check once a `work_id` *does*
resolve: reciprocity -- if Character X claims Book Y as its first
appearance, Book Y's own `primary_characters` should list X back.
WARNING severity.

Verified against the real Canon: the one real `work_id` that resolves
(`NUM-CHR-000002` -> `NUM-BOOK-000001`) is reciprocated, clean. The
other five real `work_id`-bearing characters currently target
unauthored Books, so reciprocity has nothing to evaluate for them yet
-- this validator will start doing real additional work the moment
Books 2-4 are authored.

### 4. `StoryValidator` extension (existing file, creative)

`StoryValidator` (v0.19.0/v0.21.0) already checks that every
story-traversal-connected component of Scenes has exactly one
beginning and one ending. Its own docstring honestly deferred "every
character is reachable" and "required artifacts exist," citing that
the Canon has no first-class "story membership" concept --
`FOLLOWS_SCENE` only expresses pairwise order, not story boundaries.

v0.33.0 adds one check that genuinely *is* answerable today without
inventing that missing concept: a Book's own Scenes (matched via each
Scene's existing `book` field -- itself already a first-class,
already-authored piece of story membership, just not the general one
the original docstring meant) should all lie in the same
`FOLLOWS_SCENE`-connected component as each other. Two Scenes
belonging to the same Book but reachable only from disconnected
chains -- or one of them touched by no `FOLLOWS_SCENE` edge at all --
is a real continuity break: a reader has no path from one to the
other.

Verified against the real Canon: all six real Scenes belonging to
`NUM-BOOK-000001` form exactly one connected chain via five real
`FOLLOWS_SCENE` relationships. Clean today, ready to catch a future
Scene added to a Book without being wired into its sequence.

### 5. `DuplicateConceptValidator` (new, creative)

Deliberately dependency-free: no embeddings, no LLM call, no network.
A compiler validator that ran non-deterministically, or depended on an
external model, would conflict with Compiler Law #1 -- the same reason
"parallel compilation" was deferred to its own version rather than
folded in here. "Semantic near-duplicate detection" is scoped to what
a deterministic heuristic can honestly claim:

1. **Exact identity duplication** (ERROR) -- two Concepts sharing the
   same name once whitespace/case-normalized.
2. **Near-duplicate content** (WARNING) -- two Concepts whose combined
   `summary` + `kid_friendly_definition` text has Jaccard word-overlap
   similarity at or above 0.6. Pure token-set overlap, not semantic
   understanding: it will not catch two differently-worded concepts
   that mean the same thing, but it will catch genuine
   copy-paste-and-lightly-edit duplication, the realistic failure mode
   for a hand-authored Canon.

The 0.6 threshold was checked against every real pair among the eight
real Concepts and produces zero false positives -- including
topically-adjacent-but-distinct pairs like Limit and Tangent (both
about instantaneous/local behavior).

`NUM-CON-000001` -- found during design to be missing `summary`/
`kid_friendly_definition` entirely, its content instead resembling a
copy-pasted Character entity (`guild`, `mathematicalDomain`, `role`,
`firstAppearance.project` -- fields no other real Concept has) -- is
not flagged by either check: it shares no normalized name with another
Concept, and with no descriptive text at all it trivially scores zero
similarity against everything. That is a real, observed data-quality
issue, but it is a required-field/schema-conformance concern (and per
`EntitySchemaValidator`'s own `REQUIRED_FIELDS_BY_TYPE`, `summary`
isn't actually required for `Concept` today, so it isn't even a schema
violation) -- distinct from "is this a duplicate of another concept,"
which is what this validator answers. See "What's deferred" below.

## Registry wiring

All four new validators (`CrossReferenceIntegrityValidator`,
`CrossBookConsistencyValidator` -> structural;
`CharacterLifecycleValidator`, `DuplicateConceptValidator` -> creative)
are registered in `build_default_registry()` alongside the existing
sixteen, all `default_enabled=True`, bringing the default set to
twenty. `create_default_canon_validators()` -- the same
backward-compatible entry point every caller (`forge validate`,
`ValidateCanonStage`) already uses -- picks them up automatically; no
call site changed.

## Full real-Canon run (all twenty validators)

| validator | errors | warnings |
|---|---|---|
| the sixteen pre-existing validators | 0 | 12 (unchanged from before this version -- 4 orphaned-entity, 8 illustration) |
| `canon.cross-reference-integrity` | 13 | 0 |
| `canon.cross-book-consistency` | 0 | 0 |
| `canon.character-lifecycle` | 0 | 0 |
| `canon.duplicate-concept` | 0 | 0 |

The thirteen new errors are real, previously-invisible dangling
references (see validator 1 above) -- not noise, and not a regression
in anything this version touched (every pre-existing validator's
output is byte-identical to before).

## What's deferred

- **`NUM-CON-000001`'s malformed content** (missing `summary`/
  `kid_friendly_definition`, resembling a copy-pasted Character
  entity). Real, but a required-field/schema-conformance question, not
  a duplicate-detection or reference-integrity one -- a natural future
  addition to `EntitySchemaValidator` or a new type-specific schema
  validator, not attempted here.
- **True cross-book comparison** for `CrossBookConsistencyValidator`
  (e.g. the same Character declared `primary` in two different Books
  in a way that's inconsistent). Architecturally ready -- nothing
  assumes a single-book Canon -- but there is only one real Book to
  exercise it against today.
- **Embedding/LLM-based semantic duplicate detection.** Ruled out
  deliberately for determinism (Compiler Law #1), not just left for
  later -- a future opt-in, explicitly non-default validator that
  accepts non-determinism as a tradeoff is a different, separate
  design decision from this version's default-pipeline additions.
- **The other three roadmap workstreams** (Incremental compilation
  completion, Diagnostics richness, Build reports completeness) --
  their own versions, v0.34.0-v0.36.0, per the user-confirmed scoping.
  Parallel compilation deferred further still, to its own
  carefully-designed version given the Compiler Law #1 risk.

## Tests and verification

Same sandbox limitation as every version since v0.29.0 (no network,
no working `pytest` binary) -- worked around the same way: every new
test file (`test_cross_reference_integrity.py`,
`test_cross_book_consistency.py`, `test_character_lifecycle.py`,
`test_duplicate_concept.py`, plus five new tests appended to the
existing `test_story_validator.py`, plus updated count assertions in
`test_registry.py` and `test_runner.py`) was written in the real
project's pytest conventions, then actually *executed* -- not just
written -- via a minimal stand-in `pytest` module (only `fixture`,
`MonkeyPatch`, `raises`) plus a harness that imports each real test
module and calls every `test_*` function directly, supplying
`tmp_path`/`monkeypatch`/`empty_canon` where each signature asks for
it. All 109 tests across the entire
`tests/domain/canon/validation/` suite plus `tests/semantics/test_story_validator.py`
pass this way, including every pre-existing test untouched by this
version -- confirming no regression, not just asserting one.

Beyond the permanent test suite, a standalone script
(`test_v033_validators_bypass.py`, not part of the repo) additionally
ran all five validators against the real, fully-loaded Canon (123 real
`entity.yaml` files, loaded via `numeria_forge.domain.canon.canon.Canon`
and `CanonEntity`, both confirmed to have no `pydantic` dependency) and
against fixture-injected genuine violations (an unreciprocated
first-appearance, an unused declared cast member, an exact-name and a
near-duplicate Concept) to prove each validator actually *fires* on
real bad data, not just stays silent on real good data. It also ran
every new validator twice against the same input and asserted
byte-identical results (Compiler Law #1).

`packages/numeria-forge`'s `pyproject.toml` still requires
`pydantic>=2.7`, so the full package (including the `forge validate`
CLI entry point end-to-end) could not be executed in this sandbox --
consistent with every prior version's documented limitation.
