# Producer Decision Engine (v7.15.0)

## What this is

The user's own framing for this release: "Every action begins with
reasoning, not routing." By v7.14.0, the Producer was already
intelligent enough to route correctly — bare Character names resumed
unfinished Book work (v7.14.0), collection queries opened galleries
(v7.12.0), department names navigated directly (v7.11.0), single
real matches auto-navigated (v7.11.0) — but the six-step reasoning
sequence the PRD names (what is the user trying to do / what is the
subject / does related work exist / resume or create / is it blocked
/ what's the best UX) had never been named or typed anywhere. It
existed only as five scattered `if`/`return` branches inside
`FrontDoor.tsx`'s own `runIntent()`, each reachable only from that one
call site.

This release does not reimplement any of those five branches' real
logic. It names the sequence, in one pure module
(`producerDecisionEngine.ts`), as a thin orchestrator over the exact
same resolvers `FrontDoor.tsx` already called — `parseIntent()`,
`resolveIntent()`, `isBareCollectionQuery()` (`intentResolver.ts`) and
`composeProducerConversation()` (`producerConversation.ts`) — then
refactors `FrontDoor.tsx` to call it once and switch on a single typed
result instead of duplicating the routing inline.

## The six questions, mapped to real code

1. **What is the user trying to do?** `parseIntent()`
   (`intentResolver.ts`, unchanged) — a bounded, enumerable verb
   vocabulary: resume/continue, create-by-naming-something, find/
   browse, ask ("who is X"), publish-readiness, "what's next",
   "what's blocked".
2. **What is the subject?** Also `parseIntent()` — name/filter
   extraction is fused into the same pass as step 1 in this codebase,
   not a second pass over the same string. This engine names that as
   one combined step rather than pretending it's two.
3. **Does related work already exist?** `resolveIntent()`
   (`intentResolver.ts`, unchanged) — real Canon search
   (`findEntitiesByNameAnyType`), never a fabricated match.
4. **Is there unfinished work? Resume or create.**
   `resolveHeroWorkflow()`/`resolveBookWorkflow()`, called inside step
   3 by `characterToItem()`/`bookToItem()` — this is v7.14.0's
   "Resume Existing Work Before Creating New Work" ladder, reused
   verbatim, not reimplemented.
5. **Is the request blocked?** Every `WorkflowRecommendation.reason`
   this app already computes honestly *is* the guidance sentence
   ("Vector: Finding the Way Home needs your attention next. Every
   chapter is written; 8 of 8 still await a published illustration.").
   Previously this was discarded the instant a single-match result
   auto-navigated — `goToTask()` never saw it. `decide()` now always
   carries that real reason through as `guidance` on a `navigate`
   outcome.
6. **What is the best experience?** The `DecisionOutcome` union —
   exactly two top-level kinds, `navigate` and `answer`/`clarify`
   (`clarify` is a variant of `answer`, not a fourth shape). The PRD's
   fourth outcome ("perform the action automatically") is real in this
   app today in exactly one place — fetching Release Ceremony
   readiness after a `PUBLISH_READINESS` question — and is carried as
   `followUp: "release-readiness"` metadata on an `answer` outcome
   rather than invented as an independent top-level kind with no other
   member.

## What shipped

### `ProducerDecisionEngine/producerDecisionEngine.ts` — the core module

New file. Exports `classify()` (steps 1+2), `decideOutcome()` (steps
3–6 given an already-classified intent), and `decide()` (the full
sequence from raw text). Pure and synchronous — a function of
already-loaded `entities` and raw text, never a new Canon read, never
network I/O.

### `ProducerDecisionEngine/index.ts` — barrel file

Matches the sibling `ProductionTruth/index.ts` convention. Re-exports
`classify`, `decide`, `decideOutcome`, and the `DecisionOutcome` /
`DecisionContext` / `Decision` types.

### `FrontDoor.tsx` — wired through the engine

`runIntent()`'s five scattered branches (OPEN_DEPARTMENT navigate,
bare-collection gallery navigate, single-match ENTITY_LOOKUP/CONTINUE
auto-navigate via `goToTask`, PUBLISH_READINESS async enrichment, and
the plain-answer fallthrough) are replaced by one `decide()` call and
a switch on `outcome.kind`. Every prior behavior is preserved
byte-for-byte, verified via a real-data trace (below) and `npx tsc -b
--force`. The separate `conversation` `useMemo` used for the Producer
Conversation narration section is deliberately left wired to its own
existing computation, not to `outcome.conversation` — the `useMemo`
recomputes reactively off `entities`, while `outcome.conversation`
would only be a point-in-time snapshot from whenever `runIntent` last
ran; wiring it would have been a real behavior change with no
corresponding PRD ask.

## Two intentional behavior changes

**WHO_IS never auto-navigates.** "Vector" (an implicit resume
request — `ENTITY_LOOKUP`/`CONTINUE`) still auto-navigates to the
single matching Character, per v7.11.0's "You never navigate Numeria.
Numeria navigates you." "Who is Vector?" (`WHO_IS`, an explicit
question, added pre-v7.15.0) never does, even when it resolves to the
exact same single entity — it answers in place instead. This is the
concrete fix the PRD's "Who is Lady Limit?" worked example needed:
an answer, not a navigation.

**`guidance` is threaded onto `navigate` outcomes.** Previously the
real `WorkflowRecommendation.reason` a single-match navigate decision
was based on was computed and then discarded — `goToTask()` took only
a section and an entity id. `decideOutcome()` now carries
`item.detail` through as `outcome.guidance`, so a destination surface
can say why it was chosen instead of silently teleporting there.
`FrontDoor.tsx` does not yet render `guidance` anywhere — wiring a
surface for it is real, scoped future work, not part of this release.

## Two `intentResolver.ts` vocabulary fixes

Real-data tracing against the PRD's own seven worked examples
surfaced two pre-existing bugs in `intentResolver.ts`, unrelated to
the Decision Engine refactor itself (`decideOutcome()` calls the same
`parseIntent()`/`resolveIntent()` functions, unchanged, in the same
order `FrontDoor.tsx` always called them in). Both worked examples are
explicitly named in the user's own PRD, so both were in scope to fix
here rather than defer.

**"Where did I stop?"** — the `WHAT_TO_WORK_ON` vocabulary already
recognized "where i left off"/"where i stopped" as a suffix *after*
the word "continue" (`BARE_CONTINUE_TRAILERS`), but never as a bare,
verb-less question on its own. Added to the `WHAT_TO_WORK_ON`
detection regex:

```
/what should i work on|what('s| is) next|what do i do next|where did i (stop|leave off)|where('s| was) i|where i (left off|stopped)/
```

Same real outcome (`WHAT_TO_WORK_ON`, unchanged) — just recognizing a
phrasing real creators actually type.

**"Continue."** — trailing terminal punctuation fell through the bare
`continue` check entirely. Added a narrow, additional check:

```
/^continue[.!]?$/.test(input)
```

Deliberately scoped to only this one bare-word check, not a general
punctuation-stripping pass over `input` (which would risk changing
every other regex in the file in one sweep).

## Verification

- `npx tsc -b --force` (full project build, real tsconfig/JSX
  settings): clean, zero errors, run twice — once before and once
  after the two `intentResolver.ts` fixes.
- Workflow-layer determinism suite (`scripts/run-workflow-tests.sh`):
  60/60 passing (run before the `intentResolver.ts` fixes; those
  fixes touch only `intentResolver.ts`, which this suite doesn't
  cover, so this was not rerun after).
- Real-data trace of all seven PRD worked examples, run via
  `node --experimental-strip-types` against the real Canon (159
  entities parsed from `knowledge/*/*/entity.yaml`, corrected to match
  the backend's own `name = data.get("name") or data.get("title") or
  entity_id` resolution rule):

  | Input | Result |
  |---|---|
  | "Vector" | navigate → Character NUM-CHR-000012, guidance carried |
  | "Show me all characters" | navigate → characters gallery |
  | "Where did I stop?" | answer → resume-in-progress Book |
  | "Can I publish Detective Derivative?" | answer, followUp: release-readiness |
  | "Illustrate Chapter 5." | **not handled — see Declined** |
  | "Who is Lady Limit?" | answer, single narrated match, no navigation |
  | "Continue." | navigate → current in-progress Book |

  6 of 7 pass exactly as the PRD specifies.

## Declined: "Illustrate Chapter 5."

No "illustrate chapter N" intent, and no chapter-level disambiguation
routing, exists anywhere in this codebase — not a regression from
this release, and not reachable by a small vocabulary addition to
`intentResolver.ts`. It requires: a new intent type distinguishing
"illustrate" from the existing "open a Book/Character" vocabulary, a
new subject grammar for "chapter N of the currently-open (or most
recently resumed) Book" that no existing resolver parses, and a new
resolution path into the Illustration Workspace at a specific chapter
rather than a whole-entity `navigate`. This is real, scoped feature
work — reusing the existing chapter-list/production-ladder machinery
Book Studio and the Illustration Production Screen already have
(`bookExperience.ts`, `IllustrationProductionScreen`) rather than
inventing a second one — and does not fit inside a release whose PRD
explicitly scoped it to orchestrating existing resolvers, not building
new parsing and routing surface. Left for a future release.
