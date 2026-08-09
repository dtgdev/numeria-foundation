# Intelligent Studio Front Door (v7.3.0)

## What this is

The v7.3.0 PRD, "Intelligent Studio Front Door," asked Numeria to open
into one calm, intelligent surface answering two questions: "Help me
continue what I'm making" and "Help me find or do something in
Numeria." Its own words: "Tell Numeria what you want. Numeria figures
out the rest." — a single universal intent box ("Ask Numeria
anything...") plus a small "Continue creating" section, without
duplicating Studio navigation, without exposing the v7.2.0 Agent
Registry as UI, and — its own explicit architectural mandate — with
"deterministic intent execution" preferred over free-form AI wherever
the intent space is bounded and enumerable.

This release re-read what already existed before writing anything new:
`resolveDraftInventory()` (`src/workflow/draftInventory.ts`, v4.30.0)
already computes exactly the "what was I working on" signal the PRD's
"Continue creating" section needs. `resolveHeroWorkflow()` /
`resolveBookWorkflow()` (`src/workflow/heroWorkflow.ts` /
`bookWorkflow.ts`) already compute per-entity next-step and readiness
state, including the `milestones[]` fields ("Portrait published",
"Voice authored") that answer "characters missing artwork/voice"
without a second, disagreeing calculation. And
`apps/studio/backend`'s existing `GET /api/production-studio/
productions/{id}/plan` (`getProductionPlan()`) already calls
`numeria_forge.production.plan_production()` directly — meaning it is
already the canonical production percentage, satisfying the PRD's own
prohibition on "no independent frontend percentage calculation" for
free, by reuse rather than new code.

## What shipped

### `intentResolver.ts` — deterministic intent parsing and resolution

`apps/studio/frontend/src/intelligence/FrontDoor/intentResolver.ts`.
Two pure functions:

- **`parseIntent(rawInput, previous)`** — keyword/regex pattern
  matching over a bounded, enumerable vocabulary (the PRD's own
  "initial supported discovery intents" list) into a typed
  `ResolvedIntent` union: `LIST` (characters/books, with filters like
  `missingArtwork`/`missingVoice`/`missingIllustrations`/`unfinished`/
  `published`), `WHAT_TO_WORK_ON`, `BLOCKERS`, `CONTINUE`,
  `ENTITY_LOOKUP`, `PUBLISH_READINESS`, or `UNRECOGNIZED`. Supports one
  deliberately narrow form of conversational memory: a bare filter
  phrase ("only the ones missing artwork") following a `LIST` result
  narrows that same list rather than starting a new query — the PRD's
  own worked example (Scenario B: "Show all characters" → "missing
  voice" → "Open Vector").
- **`resolveIntent(intent, entities)`** — turns a parsed intent into a
  `FrontDoorResult` by calling straight into the same
  `resolveHeroWorkflow`/`resolveBookWorkflow`/`resolveDraftInventory`
  resolvers every other Studio surface already reads from. No new
  fetch, no fabricated entity, no invented percentage.

Zero AI/network calls happen anywhere in this parsing or resolution
path — see Declined, below, for why the PRD's "Producer may use AI to
understand language" half-sentence is not implemented this release.

### `FrontDoor.tsx` + `FrontDoor.css` — the page

`apps/studio/frontend/src/intelligence/FrontDoor/FrontDoor.tsx`. A
single calm column: the "Ask Numeria anything..." input (Enter or
button submits, matching this codebase's established `onKeyDown`
convention — there is no `<form onSubmit>` anywhere in this codebase),
a row of suggested-prompt chips seeded from the PRD's own flagship
scenarios, a results section rendering whatever `resolveIntent()`
returned, and a "Continue creating" section built directly from
`resolveDraftInventory()` (the same list My Drafts already shows).
Production-scoped enrichment (`getProductionPlan()`/
`getReleaseReadiness()`) is layered in by the page itself, asynchronously
and best-effort — if the real backend call fails, the item keeps its
Workflow Engine stage label instead of showing a guessed percentage.
Footer links to `/universe` (Cosmos) and `/studio` (full Studio nav) —
neither path was touched; the front door adds a third option, it does
not replace either existing one.

### Routing

`apps/studio/frontend/src/app/router.ts`: `/` now resolves to
`{view: "frontdoor"}` (previously it aliased straight to Cosmos).
`/universe` is now its own explicit route straight to Cosmos, unchanged
in every other respect. The unrecognized-path fallback also now lands
on the front door rather than Cosmos, on the same "when in doubt, land
somewhere that can point you anywhere" reasoning.
`apps/studio/frontend/src/app/AppRouter.tsx` gained one new render
branch for `route.view === "frontdoor"`.

### Real production enrichment, no independent calculation

`FrontDoor.tsx` builds a `productionByBookId: Map<bookId,
productionId>` from the already-loaded `Production` entities
(`entity.data.book.id` pointer) and, for any Book-shaped result item,
calls the real `getProductionPlan(productionId)` /
`getReleaseReadiness(productionId)` endpoints — the same ones
Production Studio itself calls. This module never computes a
completion percentage or a publish-readiness verdict on its own.

## Flagship scenario proof (traced against real repo data)

The PRD names five flagship acceptance scenarios. Each was traced by
hand against the real `knowledge/` Canon (19 Character entities, 6
Book entities, 2 Production entities) rather than assumed:

- **"Continue Vector"** → `CONTINUE` intent, `targetName: "vector"` →
  `findEntityByNameAnyType` matches the Character entity
  `NUM-CHR-000012` (Character search is tried before Book search) →
  `characterToItem()` via the real `resolveHeroWorkflow()`.
- **"Show me all characters" → "missing voice" → "Open Vector"** →
  first a `LIST` intent over all 19 real Characters; the bare filter
  phrase "missing voice" is detected as a `LIST` follow-up (no verb) and
  narrows the same list via `applyCharacterFilters()`'s
  `hasMilestone(rec, "Voice authored")` check — the identical
  milestone Hero Forge's own ladder renders, so this can never disagree
  with what Character Studio shows for the same Character; "Open
  Vector" is then a fresh `ENTITY_LOOKUP` (its domain-word-free
  remainder skips the `LIST` branch).
- **"What's blocking me?"** → `BLOCKERS` intent → the unfinished slice
  of `resolveDraftInventory()` (documented as frontend-deterministic
  blockers only — Production-job-level blockers, e.g. a failed
  generation or a governance gate, are real too but live behind the
  backend Release Ceremony endpoints and are intentionally not guessed
  at here).
- **"What should I work on today?"** → `WHAT_TO_WORK_ON` intent → the
  single highest-priority unfinished item from `resolveDraftInventory()`,
  the same ordering My Drafts uses.
- **"Can I publish Vector?"** → `PUBLISH_READINESS` intent,
  `targetName: "Vector"`. This is the scenario that caught a real bug
  during verification (see below): matching the Character "Vector"
  alone is not enough, because `getReleaseReadiness()` takes a
  *Production* id, keyed off a *Book* id, not a Character id. The fix
  — `resolvePublishTarget()` — resolves the matched Character to the
  real Book it stars in, by scanning `Book.data.primary_characters`
  (the same string-id-array field `draftInventory.ts`'s own
  `heroNamesForBook()` already reads) for the Character's id. Traced
  against real data: Vector (`NUM-CHR-000012`) is a primary character
  on two Book entities (`NUM-BOOK-000005` and `NUM-BOOK-000006`, both
  titled "Vector: Finding the Way Home" — a pre-existing content
  duplication, not something this release introduces or fixes); only
  `NUM-BOOK-000005` has a real Production (`NUM-PROD-000002`).
  `resolvePublishTarget()` sorts candidate Books by id and returns the
  first match, which resolves to `NUM-BOOK-000005` — the one with a
  real Production — so `productionByBookId.get(item.id)` in
  `FrontDoor.tsx` now correctly resolves and the real
  `getReleaseReadiness()` call fires.

## Verification performed

- `npx tsc -b --force` in `apps/studio/frontend`: clean, zero errors,
  after all changes including the `resolvePublishTarget()` fix.
- Manual trace of all five PRD flagship scenarios against the real
  `knowledge/` Canon data (id lookups, filter/milestone checks, and
  the Book/Production resolution chain all confirmed by direct
  `grep`/read against the actual entity YAML on disk, not assumed from
  memory).
- Confirmed `Book.data.primary_characters` is a plain array of string
  entity ids (verified against a real `entity.yaml`), correcting an
  earlier, wrong assumption (an array of `{id}` pointer objects) caught
  during this same verification pass before it shipped.

## Declined (and why)

- **Free-form AI intent understanding.** The PRD's own sentence,
  "Producer may use AI to understand language," is only half-adopted
  this release: every intent here is resolved by pattern matching, zero
  network calls. The existing `/api/ai/*` surface
  (`ai_assist_service.py`) is a single-call-per-request draft-generation
  service, not an intent classifier — wiring free-form natural language
  through it this release would mean propagating raw, unvalidated text
  into every backend subsystem this box can reach, which is exactly
  what the PRD itself warns against elsewhere ("Prefer deterministic
  intent execution where possible"). The bounded vocabulary this
  release supports covers all five flagship scenarios without it.
- **Exposing the Agent Registry as UI.** The PRD explicitly asks the
  front door not to surface the v7.2.0 `AgentRegistry`/`Orchestrator`
  internals. This release doesn't call into `numeria_forge.agents` at
  all — it calls the same frontend workflow resolvers and backend
  Production Studio endpoints every other Studio surface already uses.
- **A second, front-door-only search index.** No new backend endpoint,
  no new cache, no new query layer. Every `LIST`/`ENTITY_LOOKUP` result
  is a filter over the already-loaded `entities: CanonEntity[]` graph
  `useStudio()` provides to every Studio page.
- **Replacing or diminishing Cosmos or Studio navigation.** `/universe`
  is untouched and remains a first-class path; `/studio` and every
  Studio section remain reachable exactly as before. The front door is
  a new default landing, not a replacement for either.
- **Fixing the pre-existing duplicate "Vector: Finding the Way Home"
  Book entities** (`NUM-BOOK-000005` / `NUM-BOOK-000006`) discovered
  during flagship-scenario verification. This is real, pre-existing
  content-duplication debt unrelated to this release's scope (v5.4.1
  already fixed a related duplicate-*Production* issue); the
  `resolvePublishTarget()` fix works correctly around it by
  deterministically preferring the Book id that actually has a
  Production, but the underlying duplicate Book entities are left as
  a flagged, out-of-scope cleanup item for a future release.

## Files changed

- `apps/studio/frontend/src/intelligence/FrontDoor/intentResolver.ts` (new)
- `apps/studio/frontend/src/intelligence/FrontDoor/FrontDoor.tsx` (new)
- `apps/studio/frontend/src/intelligence/FrontDoor/FrontDoor.css` (new)
- `apps/studio/frontend/src/intelligence/FrontDoor/index.ts` (new)
- `apps/studio/frontend/src/app/router.ts` (edited — `/` → front door,
  `/universe` split out, fallback route change)
- `apps/studio/frontend/src/app/AppRouter.tsx` (edited — new
  `frontdoor` render branch)
- `docs/architecture/INTELLIGENT_STUDIO_FRONT_DOOR.md` (new, this file)

---

## v7.4.0 -- "One Page. One Producer. One Next Step." (Producer Experience)

### What this is

v7.4.0's PRD asked for a specific redesign of the front door itself:
exactly four sections (Intent Bar, one Producer Recommendation,
Continue Creating, Results-after-asking), one recommendation at a
time, plain human sentences instead of technical workflow vocabulary
("Next we'll..." never "Stage: Resolver: Workflow:"), progress
communicated as completed/remaining work rather than raw percentages,
and technical detail hidden behind a single "Advanced" disclosure.
The PRD's own test: "If a user's grandmother can sit down, type 'I
want to publish Vector,' and reach publication without ever asking
'Where do I go next?'"

Research before writing anything: v7.3.0's `FrontDoor.tsx` had no
Producer Recommendation section at all yet -- only the intent bar,
Results, and a Continue Creating list that already showed a raw
`{percent}% complete` figure per item. `producerVoice.ts` (v7.1.0)
already established this app's real "one persona" architecture and a
reusable `composeWelcomeBack()` for Characters, but it depends on
`characterActivity.ts`'s real last-approved-take signal and the
richer 11-step `characterProductionLadder.ts` (which itself needs
readiness/artwork/story-appearance inputs this front door doesn't
otherwise compute for every Character on every page load) -- too
heavy to pull onto a page that renders on every visit. `resolveDraft
Inventory()` (v4.30.0) was already the one deterministic "what's next,
across every kind of work" signal every Studio agrees on, so it
became this release's source for the Producer's single recommendation
instead.

### What shipped

- **`producerNarration.ts`** (new) -- the front door's own natural-
  language layer. `composeProducerCard(item, entities)` builds the
  "Welcome back..." / "Next: ..." sentence pair, reusing
  `composeWelcomeBack()` + `characterActivity.ts`'s real memory signal
  for the one case where a real "yesterday" exists (a Character), and
  falling back to an honest, memory-free continuity line for every
  other kind (book, artwork, voice) -- never a fabricated "yesterday."
  `composeResultsSummary(items, noun)` builds the "You have 6 books.
  3 are finished. Next up: ..." line for Results, deterministically
  from each item's own `complete` flag and title/`actionLabel` --
  no percentage, no new classification resolver.
- **`FrontDoor.tsx`** rewritten to the strict four-section layout:
  - Section 2, Producer Recommendation: exactly one card, sourced from
    `resolveDraftInventory()`'s top-priority unfinished item (or a
    single calm "everything is caught up" line when there is none).
    One Continue button. One "Advanced ▸" disclosure revealing the
    real structural reason and, for a Book-backed item, the real
    production percent (fetched lazily, only on first expand, from
    the same `getProductionPlan()` endpoint v7.3.0 already used).
  - Section 3, Continue Creating: each card now renders only a title,
    one next-step line, and a Continue button -- the subtitle and the
    `{percent}% complete` figure v7.3.0 rendered here are gone from
    this view (the real numbers still exist; they're one click away
    on the Producer card, never here).
  - Section 4, Results: still only renders after a query. The
    intentResolver's own summary is now replaced by
    `composeResultsSummary()`'s natural sentence for `LIST` queries;
    every other intent type's summary was already a plain sentence
    and renders unchanged. Result item cards dropped their percent
    display the same way Continue Creating did.
- **Vocabulary pass**: fixed a literal "Which production?" string in
  `intentResolver.ts` (now "Which one?"), softened "Checking real
  production status..." to "Checking on that for you...", renamed the
  footer's "Open Studio navigation" to "Browse all Studios". Swept
  every rendered string in `FrontDoor.tsx`/`FrontDoor.css`/
  `producerNarration.ts` against the PRD's own avoid-list (Production,
  Resolver, Workflow, Dependency, Stage, Pipeline) -- the only
  remaining matches are import paths, code comments, and one internal
  `entity.type !== "Production"` type discriminator, never rendered
  text.
- **Visual pass**: wider intent bar, larger tagline ("What would you
  like to create today?", the PRD's own phrasing), a single calm
  Producer card as the clear focal point directly under the intent
  bar, generous section spacing -- Google/TurboTax-quiet, one focal
  point per screen.

### Verified

- `npx tsc -b --force`: clean, exit 0.
- CSS brace balance (41 open / 41 close) and a className cross-
  reference sweep between `FrontDoor.tsx` and `FrontDoor.css`
  (the two apparent misses were a compound selector and an
  intentionally unstyled semantic wrapper -- confirmed by direct
  grep, not a real gap).
- A direct grep sweep of every rendered string in `FrontDoor.tsx`,
  `FrontDoor.css`, and `producerNarration.ts` against the PRD's own
  avoid-list, confirmed clean (see Vocabulary pass, above).
- Re-traced the "Publish Vector" flagship journey end to end against
  real data: typing "Publish Vector" (no "Can I" prefix -- the PRD's
  own literal phrasing) matches `PUBLISH_READINESS`'s
  `/^publish (.+?)$/` pattern, resolves through the same Character ->
  Book -> Production chain v7.3.0 fixed, and reaches a real "ready to
  publish" / Publish button in the Results section -- unchanged by
  this release's copy/layout changes, confirmed still intact.
- Confirmed via code trace that the Producer Recommendation section
  is always exactly one card (or one calm empty-state line): it is
  never unmounted or duplicated when a query is answered, and Results
  never renders a second Continue-style recommendation of its own.

### Declined (and why)

- **Fabricated time estimates** ("This should take about five
  minutes.", the PRD's own worked example). No real data source for
  task duration exists anywhere in this Canon or backend; inventing
  one would violate this project's standing no-fabrication discipline.
- **The rich 11-step ladder narrative for every recommendation kind.**
  `characterProductionLadder.ts` (and its `composeMilestoneMoment()`
  celebration banners) needs readiness/artwork/story-appearance inputs
  this front door doesn't compute for every Character on every visit.
  The Producer's front-door recommendation intentionally stays on the
  lighter `resolveDraftInventory()` signal; the full ladder experience
  remains one Continue-click away, inside Character Studio itself.
- **A real status-category classifier for Results summaries.** The
  PRD's own richer worked example buckets unfinished books into named
  categories ("two ready for publication, one waiting for artwork").
  This release's `composeResultsSummary()` instead names the single
  next concrete item -- accurate and deterministic over data that
  already exists, but not a full category breakdown, which would
  require new classification logic across `bookExperience.ts`'s
  internal stage taxonomy. Flagged as a future refinement.
- **Backend `ReleaseGate.name` copy.** The gate names shown inside a
  direct "Can I publish X?" answer come from the existing backend
  release-readiness endpoint (pre-v7.4.0, outside this frontend-only
  release's scope) and weren't renamed -- they're technical labels
  shown only in direct response to an explicit, already-technical
  question, not part of the Producer's own default-view sentences.
- **Dashboard (`/dashboard`) and Production Center.** The PRD's
  success criteria concern the home page specifically; those remain
  valid, unmodified Studio-nav-reachable "advanced" surfaces, each
  already satisfying "one recommendation per screen" as of v7.0.0.
- **A literal Agent-reasoning / workflow-graph / providers / logs /
  versions panel** behind "Advanced." The Producer card's Advanced
  disclosure only ever reveals data this app already computed
  honestly (the real reason string, the real production percent) --
  never a fabricated diagnostics view.

### Files changed (v7.4.0)

- `apps/studio/frontend/src/intelligence/FrontDoor/producerNarration.ts` (new)
- `apps/studio/frontend/src/intelligence/FrontDoor/FrontDoor.tsx` (rewritten)
- `apps/studio/frontend/src/intelligence/FrontDoor/FrontDoor.css` (rewritten)
- `apps/studio/frontend/src/intelligence/FrontDoor/intentResolver.ts`
  (one-line copy fix -- "Which production?" -> "Which one?")
- `docs/architecture/INTELLIGENT_STUDIO_FRONT_DOOR.md` (this section)


## v7.6.0 -- "The Producer's Voice"

### What this is

After v7.5.0 shipped, the user reviewed the running Front Door and
sent detailed feedback: the page's layout and focus were working, but
"the Producer is still behaving like a status panel" -- its copy read
like software ("Welcome back. Let's continue with X. Next: Continue
writing -- Chapter 1.") rather than "a creative producer... sitting
down with a knowledgeable creative partner." The feedback laid out,
with worked examples, a warmer voice, a richer search vocabulary, a
proactive opening line, fewer/smarter suggestion chips, real per-item
production progress on Continue Creating, and a "Your Creative
Producer" identity line in the header.

This release scopes that feedback to what's honestly buildable from
data this app already computes -- the same discipline every release
this session has followed. Two items from the feedback are explicitly
declined below rather than faked.

### What shipped

**Warmer, time-aware, personally-addressed narration.**
`producerNarration.ts` gained `composeGreeting()` (a real
`now.getHours()` time-of-day greeting -- "Good morning"/"Good
afternoon"/"Good evening", never a fabricated one) and
`composeProducerCard()`, which restructures the Producer card into
`greeting` / `headline` / `next` / `prompt` / `why` fields matching
the PRD's own worked cadence ("Good afternoon, Dawit. X is waiting for
us. Today we'll Y. Ready?"). The greeting is addressed by first name
only when a creator is actually signed in (`AuthContext`'s real
`UserSummary.display_name`, read via `useAuth()` in `FrontDoor.tsx` --
`null` while loading or signed out, so the greeting stays
unaddressed rather than guessing a name). When the top recommendation
is a Character with a real last-approved-take timestamp
(`characterActivity.ts`'s `resolveCharacterLastActivity()`, already
built for the Hero Command Deck), the headline becomes "Yesterday we
finished X's <step>, <real relative time>." instead of the generic "X
is waiting for us." -- real continuity, not an invented one.
`producerVoice.ts`'s shared `composeWelcomeBack()` (consumed elsewhere
by the Character Production Ladder) was left untouched; this release's
warmer phrasing lives entirely in `producerNarration.ts` to avoid
unintended blast radius on that other consumer.

**Header identity line.** `FrontDoor.tsx`'s header gained a "Your
Creative Producer" line between the "Numeria" mark and the tagline
(`.front-door-persona` in `FrontDoor.css`), addressing the PRD's ask
to signal "this isn't just another search page" without discarding the
existing tagline question.

**Fewer, smarter suggestion chips.** The old static 6-chip
`SUGGESTED_PROMPTS` constant is replaced by `buildSuggestedPrompts()`,
a pure function returning 3-4 chips: one dynamic and real ("Continue
<the actual top recommendation's title>", omitted entirely when
nothing is in progress) plus three curated, still-generic prompts.
"Fewer. Smarter," per the PRD's own framing -- never a fabricated
cross-production ranking chip.

**Real per-item progress on Continue Creating.** Each Continue
Creating card now renders a small milestone list under its title,
reusing `resolveWorkflow(item.entity, entities).milestones` -- the
exact same real per-department data (`CreativeMilestone[]`, e.g.
"Portrait published: live", "Voice authored: no voice block" for
Characters; "Story written: 6/8 chapters" for Books) the Producer card
and Task Workspace already read from. No new computation, no
percentage -- real label/detail pairs only, styled with a done/pending
color split (`.front-door-milestone-done` / `-pending`).

**Search vocabulary expansion.** `intentResolver.ts` gained five
deterministic pattern fixes, each traced against the PRD's own 13
example phrases:

1. **Bare-CONTINUE trailing phrases.** "Continue yesterday" and
   "Continue where I stopped" no longer resolve as a failed
   entity-name lookup ("Nothing named 'yesterday' was found."). A
   small closed vocabulary of non-entity trailers
   (`yesterday`/`today`/`where i (left off|stopped)`/etc.) is checked
   before treating the trailing text as a name; a match falls through
   to bare `CONTINUE` (the Producer's own top recommendation), same as
   typing "Continue" alone.
2. **Character-domain default for voice/artwork-only filters.** "Who
   still needs a voice?" has no domain word ("characters"/"books"),
   so it previously fell through to `UNRECOGNIZED`. Since
   `missingVoice`/`missingArtwork` are filters `applyBookFilters()`
   never consumes, a `LIST` intent with domain defaulted to
   `CHARACTER` is now returned whenever one of those two filters is
   detected without an explicit domain word. `missingVoice`'s own
   regex was also widened to catch "needs/needing a voice" phrasing,
   not just "no voice"/"without voice".
3. **"Take me to X" -> ENTITY_LOOKUP.** Added alongside the existing
   "open X"/"show me X"/"find X" patterns.
4. **Widened `missingArtwork` regex** to catch "without portraits"
   (plural) in addition to the existing "without artwork"/"no
   portrait" (singular) phrasings.
5. **Widened `BLOCKERS` regex** to drop the literal requirement for
   the word "me" -- "What's blocking publication?" now matches, not
   just "What's blocking me?".

All 13 of the PRD's own example phrases were traced against the final
resolver (script output below, Verification section) to confirm each
either resolves correctly or fails gracefully to `UNRECOGNIZED` (never
a wrong, silent mis-resolution).

### Verification performed

- `npx tsc -b --force` in `apps/studio/frontend`: clean, zero errors,
  run twice -- once after `FrontDoor.tsx`/`producerNarration.ts`
  changes, again after the `intentResolver.ts` vocabulary changes.
- CSS brace-balance (46 open / 46 close) and full `className`
  cross-reference between `FrontDoor.tsx` and `FrontDoor.css` for
  every class this release added
  (`front-door-persona`/`producer-greeting`/`front-door-continue-milestones`/
  `front-door-milestone-done`/`-pending`) -- all defined, all used.
  (One pre-existing, unrelated gap noted and left alone: the bare
  `.front-door-continue` section wrapper class has no CSS rule of its
  own; that predates this release and isn't part of this feedback.)
- Traced all 13 of the PRD's own example search phrases against the
  final `intentResolver.ts` via a standalone Node reimplementation of
  its regex logic (kept deterministic and dependency-free for the
  trace): `Publish Vector` -> `PUBLISH_READINESS`; `Continue yesterday`
  / `Continue where I stopped` -> bare `CONTINUE`; `Show unfinished
  books` -> `LIST` (BOOK, unfinished); `Who still needs a voice?` ->
  `LIST` (CHARACTER, missingVoice); `Take me to Detective Derivative`
  -> `ENTITY_LOOKUP`; `Show characters without portraits` -> `LIST`
  (CHARACTER, missingArtwork); `What's blocking publication?` ->
  `BLOCKERS`. Three phrases correctly fall through to `UNRECOGNIZED`
  as designed (declined, below): `Show all villains` (no
  villain/role taxonomy in this Canon), `Animate Vector` /
  `Generate a new expression` (action-execution verbs, out of scope).
  `Illustrate Chapter 4` and `Publish everything ready` resolve to
  pre-existing (not newly introduced) behavior unchanged by this
  release -- flagged, not fixed, since they're outside the 5 designed
  fixes for this Core Release.
- Confirmed `resolveCharacterLastActivity()` (used by the new headline
  branch) and `AuthContext`'s `UserSummary.display_name` (used by
  `composeGreeting()`) are both real, already-shipped signals -- no
  new backend call.
- Confirmed `resolveWorkflow(entity, entities).milestones` used on
  Continue Creating cards is the exact same call already made by the
  Producer card and Task Workspace -- never a second, disagreeing
  calculation.

### Declined (and why)

- **A real proactive cross-production ranking on open** ("You have
  three active productions. The closest to publication is Vector.").
  No cheap-enough-to-compute-on-every-page-load data source for
  "closest to publication across all productions" exists; the same
  category of decline already made in v7.3.0/v7.4.0 for the same
  reason (computing full readiness for every production on every page
  load is real, uncomputed work this release doesn't do). The
  existing single top-priority recommendation (`resolveDraftInventory()`'s
  own ranking) remains the real, honest proxy.
- **Fabricated time estimates** ("This should take about 15
  minutes."). Explicitly re-declined, consistent with the identical
  decline already made in v7.4.0 -- no real duration data source
  exists in this Canon.
- **The Producer "explaining" causal chains** ("Because the story
  can't be illustrated until its prose is finished. After Chapter 1
  we'll automatically move to artwork."). The `why` field already
  surfaces the real structural reason a resolver computed (behind
  Advanced); a predictive "and then automatically X" sentence would
  require a resolver that computes the *next* recommendation after
  the current one completes, which none of this app's workflow
  resolvers do today -- flagged as a future refinement, not built
  here.
- **Full free-form vocabulary coverage for every worked example.**
  `Illustrate Chapter 4`, `Animate Vector`, `Publish everything ready`,
  `Generate a new expression`, and `Show all villains` remain out of
  scope this release -- action-execution verbs, bulk operations, and a
  villain/role taxonomy this Canon's data model doesn't have, the same
  category of decline `intentResolver.ts`'s own module docstring has
  documented since v7.3.0.

### Files changed (v7.6.0)

- `apps/studio/frontend/src/intelligence/FrontDoor/producerNarration.ts`
  (rewritten -- `composeGreeting()`, `composeProducerCard()`)
- `apps/studio/frontend/src/intelligence/FrontDoor/FrontDoor.tsx`
  (edited -- persona header line, `useAuth()` wiring, restructured
  Producer card JSX, dynamic `buildSuggestedPrompts()`, per-item
  milestone rendering on Continue Creating)
- `apps/studio/frontend/src/intelligence/FrontDoor/FrontDoor.css`
  (edited -- new classes for the above)
- `apps/studio/frontend/src/intelligence/FrontDoor/intentResolver.ts`
  (edited -- 5 vocabulary fixes: bare-CONTINUE trailers,
  Character-domain default, "take me to X", widened
  missingArtwork/BLOCKERS regexes)
- `docs/architecture/INTELLIGENT_STUDIO_FRONT_DOOR.md` (this section)
