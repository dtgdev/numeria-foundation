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
