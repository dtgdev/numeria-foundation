# Entity-First Search & Intelligent Resume Workflow (v8.1.0)

## What this is

A short, principles-only spec ("search should always land you on the
thing you searched for, not three clicks deeper") followed the same
"research -> scope -> implement -> verify -> docs -> commit/tag"
convention as every prior release. Research against the real
`intentResolver.ts` / `producerDecisionEngine.ts` / `producerConversation.ts`
stack (built up over v7.3.0 through v7.15.0) found three concrete,
scoped gaps rather than a wholesale rebuild. All three shipped.

## What shipped

### 1. Entity-first routing fix

Before this release, a single-match named-entity search (e.g.
"Vector") and a single-match named `CONTINUE` ("continue Vector")
both routed through `FrontDoorResultItem.targetSection` /
`targetEntityId` -- fields that, for a Character with active
unfinished Book work, pointed at that work's own deep task location
(an artwork or story section), not the Character's home Workspace.
A search for "Vector" could land you inside an illustration screen
instead of on Vector.

**Fix:** `FrontDoorResultItem` gained an `entityKind: "Character" |
"Book" | null` field, set honestly at every construction site:
`characterToItem`/`bookToItem` (the only two functions that build
results for genuine named-entity matches) always set it;
`workItemToResultItem` (used by `WHAT_TO_WORK_ON`/`BLOCKERS`/bare
`CONTINUE`) derives it from `item.entity.type` -- present, but
deliberately not trusted as a "this was a named search" signal.

`producerDecisionEngine.ts`'s single-match navigate branch now reads:

```ts
if (
  (intent.type === "ENTITY_LOOKUP" || (intent.type === "CONTINUE" && Boolean(intent.targetName))) &&
  resolved.items.length === 1
) {
  const item = resolved.items[0];
  const section: StudioSection = item.entityKind === "Book" ? "books" : "characters";
  return { kind: "navigate", section, entityId: item.id, openGallery: false, guidance: item.detail || null };
}
```

The gate is on `intent.type`/`intent.targetName`, not on `entityKind`
alone -- gating on `entityKind !== null` would have also caught bare
"what should I work on next" `CONTINUE` results (which carry an
honest but unrelated `entityKind`), silently reintroducing the same
bug for the wrong intent. Bare `CONTINUE` keeps its original deep-link
routing, unchanged.

### 2. Chapter-specific Character Workspace recommendation

`characterProductionLadder.ts`'s `book_illustrations` ladder step
always showed the generic label "Book Illustrations," even though
`heroWorkflow.ts`'s `resolveHeroWorkflow()` (v7.14.0) already knows,
for a Character with real unfinished production, exactly which
chapter needs illustrating ("Illustrate Chapter 4").

**Fix:** when `illustrationsState === "available"` (the step is
genuinely actionable -- story is done, illustration isn't published
yet), the ladder now calls `resolveHeroWorkflow()` and, only if its
`actionId === "book.illustrate"`, uses its `title`/`reason` for the
step's label/detail instead of the generic text:

```ts
const heroIllustrationRec =
  illustrationsState === "available" ? resolveHeroWorkflow(character, entities) : null;
const illustrationRecommendation =
  heroIllustrationRec?.actionId === "book.illustrate" ? heroIllustrationRec : null;
```

`"done"` and `"blocked"` states deliberately keep their original
generic text -- the enrichment only fires when it has something real
and actionable to say.

### 3. Grouped multi-match disambiguation

A search matching more than one entity ("Derivative" -- both the
Character "Detective Derivative" and the Book "The Adventures of
Detective Derivative") rendered a single flat list of chips with no
indication of what kind of thing each match was.

**Fix:** `ProducerMatchOption` gained a `groupLabel: "Character" |
"Book" | null` field carried straight from `entityKind`.
`producerConversation.ts` exports a new `groupMatchesByType()` helper
that partitions matches into contiguous same-type runs, and
`composeDisambiguation()` now orders results Characters-then-Books
before building match options. `FrontDoor.tsx` renders each group
under a `"Characters:"` / `"Books:"` header (shown only when there's
more than one group) instead of one flat chip list.

## Verification

`npx tsc -b --force` on the Studio frontend: clean, zero errors,
confirming the new required `entityKind`/`groupLabel` fields are
correctly threaded through every construction site.

Real-data traces (no automated frontend test framework exists in this
repo -- `package.json` only has `dev`/`build`/`lint`/`preview` -- so,
per this project's established convention, verification is a manual
trace of the real code against real Canon YAML):

- **Grouped disambiguation.** The real Canon data has a genuine
  Character/Book name collision: `NUM-CHR-000001` "Detective
  Derivative" and `NUM-BOOK-000001` "The Adventures of Detective
  Derivative," both matched by the substring query "Derivative" (no
  exact match exists for the bare string against either name/title,
  so `findEntitiesByNameAnyType`'s substring fallback fires and
  returns both). Traced `composeProducerConversation()`: `intent.type
  === "ENTITY_LOOKUP"` with 2 items skips the single-match branch and
  hits `composeDisambiguation(result.items)`, which now groups the
  Character result under "Characters:" and the Book result under
  "Books:" -- confirmed reachable and correct for this exact real
  case.
- **Single-match routing fix.** The query "Vector" is classified
  `ENTITY_LOOKUP` (the intent classifier's default fallback for any
  bare name that isn't a `CONTINUE`/`OPEN`/`WHO_IS` phrasing).
  `findEntitiesByNameAnyType` finds an *exact* match against Character
  `NUM-CHR-000012`'s `.name` ("Vector") -- and per the exact-match-
  wins-outright rule, the two Books titled "Vector: Finding the Way
  Home" (`NUM-BOOK-000005`/`NUM-BOOK-000006`, only substring matches)
  are never even considered. `resolved.items.length === 1`, so
  `producerDecisionEngine.ts`'s fixed branch fires:
  `item.entityKind === "Character"` -> `section: "characters"`,
  `entityId: NUM-CHR-000012`. A search for "Vector" lands on Vector's
  own Character Workspace, not inside whatever deep task his most
  active book currently has open.
- **Chapter-specific recommendation.** Character Vector
  (`NUM-CHR-000012`) is featured in two real Books both titled
  "Vector: Finding the Way Home" -- `NUM-BOOK-000005` (8 scenes,
  `NUM-SCN-000020`..`027`) and `NUM-BOOK-000006` (7 scenes,
  `NUM-SCN-000028`..`034`). Neither Book has a single `SceneArtwork`
  entity anywhere in Canon (0 illustrations total), while every scene
  carries a full authored `draft` (confirmed on `NUM-SCN-000020`, "The
  Boy Who Never Gets Lost" -- several paragraphs of real narrative
  prose, not a stub). This makes Vector's `book_illustrations` step
  `illustrationsState === "available"` (story done, nothing published
  yet), which is exactly the condition that triggers the new
  enrichment. `mostActiveBookFor()` finds both Books tied on
  `BOOK_ACTIVITY_RANK` (both resolve to `actionId: "book.illustrate"`)
  and breaks the tie with `a.book.id.localeCompare(b.book.id)`, which
  deterministically picks `NUM-BOOK-000005` over `-000006`.
  `resolveNextStep()` scans that Book's 8 chapters for the first with
  `artworkStatus !== "published"` -- all 8 qualify, so chapter 1
  (`NUM-SCN-000020`) wins, returning `{ kind: "illustrate", label:
  "Illustrate Chapter 1", chapterNumber: 1 }`. This flows through
  `resolveBookWorkflow()` and `resolveHeroWorkflow()` unchanged into
  `characterProductionLadder.ts`, so Vector's Mission Card now reads
  **"Illustrate Chapter 1"** instead of the generic "Book
  Illustrations," with the detail line naming the real book and the
  real "8 of 8 chapters await a published illustration" count.
- A genuine pre-existing data quirk was surfaced (not fixed, out of
  scope): `NUM-BOOK-000005` and `NUM-BOOK-000006` are two distinct
  Book entities with the identical title "Vector: Finding the Way
  Home" and the same `primary_characters: [NUM-CHR-000012]`, each with
  a disjoint 7-8 scene set. This looks like leftover duplicate content
  from an earlier authoring pass. It doesn't break this release's
  logic -- the deterministic id tie-break in `mostActiveBookFor()`
  handles it correctly -- but a future release should investigate
  whether one of the two is stale and should be retired.

## Declined (out of scope for this Core Release)

- **Scene/Artwork/Voice as searchable entities with their own
  Workspaces.** The spec's principle ("search lands you on the thing
  itself") is about named Characters and Books -- the two entity kinds
  `findEntitiesByNameAnyType` has ever searched (v7.3.0 onward).
  Scenes, Artwork, and Voice don't have standalone "home Workspaces"
  distinct from their parent Character/Book in this Studio; inventing
  three new top-level destinations was not needed to satisfy the
  routing-fix principle and is real, separate feature work.
- **"Show me all voices" / "show me all scenes" department commands.**
  `COLLECTION` intent (v7.12.0) already covers "show me all
  characters"/"show me all books." Extending it to Voice/Scene
  collections is a natural but separate follow-on, not part of the
  three concrete gaps this release targeted.
- **A literal unified global 9-level cross-department priority
  ladder.** The Producer Decision Engine (v7.15.0) and Truth Engine
  (v7.7.0) already resolve "what's next" per Character/Book without a
  hardcoded global rank table; introducing one now would duplicate
  that machinery under a new name.
- **No Duplicate Work Rule extended to Artwork/Voice.** The resume-
  before-create ranking (`mostActiveBookFor`, v7.14.0) is scoped to
  Book-level production. Extending the same "finish what's unfinished
  before offering something new" principle to Artwork/Voice
  generation queues is real, separate work with its own state model.
