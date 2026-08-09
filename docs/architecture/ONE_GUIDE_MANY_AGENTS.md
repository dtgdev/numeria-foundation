# One Guide, Many Agents (v7.1.0)

## What this is

The v7.1.0 PRD's central claim: "Internally, Numeria may use multiple
specialized AI agents. Externally, the creator should experience one
consistent guide." Read literally, the PRD's 30 sections describe a
real multi-agent LLM architecture -- Character Agent, Story Agent,
Art Director Agent, Voice Director Agent, Animation Director Agent,
Learning Agent, Publishing Agent, all coordinated by a Producer agent,
with agent-to-agent delegation, disagreement arbitration, and shared
conversational context.

That infrastructure does not exist anywhere in this repo, and this
release does not invent it. Before writing a line of code, this
release read `docs/architecture/AI_ARCHITECTURE.md` (the founding
vision doc, which names five *aspirational* AI roles that mostly
don't exist yet), `AI_ASSISTED_AUTHORING.md` (v0.31.0, the one real
AI surface this app has: `/api/ai/*`, backed by exactly one Anthropic
API call per request, reused across features), and the full Story
Co-Pilot family (`STORY_COPILOT.md`, `CONTEXTUAL_STORY_COPILOT.md`,
v4.0.0-v4.4.0) -- confirming there is no Character Agent process, no
Voice Director Agent process, nothing to route a request *to*. There
is one model, called contextually, with different prompts and Canon
grounding per feature.

What genuinely does exist, and already matches the PRD's own
"specialists collaborate, one guide presents" architecture diagram
more literally than a new AI system would, is the **Creative Workflow
Engine** (`docs/architecture/CREATIVE_WORKFLOW_ENGINE.md`, v4.29.0):
independent, domain-specialized *resolvers* (`bookWorkflow.ts`,
`heroWorkflow.ts`, `artworkWorkflow.ts`, `reelWorkflow.ts`, and the
richer `characterProductionLadder.ts` for Character, v6.0.0) each
reason deterministically over the same shared Canon state and produce
one recommendation, rendered through one shared surface
(`WhatsNextCard` / `ProductionMissionCard`). That system's own docs
already say it explicitly: "The engine is NOT AI... every
recommendation is a deterministic function of governed Canon state."
This release's real work is giving that already-real "many
specialists, one guide" system the PRD's persona and narrative
continuity -- not building a new one.

## What shipped

### `producerVoice.ts` -- the honest core of this release

A new pure module (`apps/studio/frontend/src/workflow/producerVoice.ts`)
with five small functions, none of which call an AI model or invent
new data:

- `PRODUCER_LABEL = "Your Producer"` -- the PRD's own persona name
  (§1), now the one consistent label shown everywhere a creator meets
  a recommendation.
- `specialistForActionId()` / `specialistForLadderStep()` -- pure
  lookup tables mapping the Workflow Engine's real, already-namespaced
  action ids (`book.illustrate`, `hero.portrait`, `artwork.animate`,
  ...) and the Character Ladder's real step keys (`portrait`, `voice`,
  `animation`, ...) to the PRD's §16 specialist framing ("Art
  Director", "Voice Director", "Animation Director", "Story Team",
  "Character Team", "Learning Team", "Publishing"). A label over an
  existing deterministic resolver's output -- never a routed call to
  anything.
- `composeWelcomeBack()` -- stitches `characterActivity.ts`'s real
  last-approved-take signal (v7.0.0) and the ladder's current step
  into one continuous sentence (PRD §5's own worked example: "Welcome
  back. Vector's expressions are finished. Next we'll work on the
  voice."). Returns `null` -- an honest silence -- when there's no
  real activity to report yet.
- `composeMilestoneMoment()` -- PRD §20's celebration banners
  ("Vector's character foundation is complete.", "All of Vector's
  core artwork is finished.", "Everything is ready. Publish Vector?"),
  computed purely from the ladder's own current step states so every
  banner is an accurate statement of present fact, never a claim
  about something that "just happened" (this app has no session log
  to know that from).

Real-data check (Node, `producerVoice.ts` executed directly via
`--experimental-strip-types`, not a synthetic unit-test double):
`specialistForActionId`/`specialistForLadderStep` produce the right
label for every domain; `composeWelcomeBack` produces the PRD's exact
worked-example shape from a real `CharacterLastActivity` object and
correctly returns `null` for `lastActivity: null`; `composeMilestoneMoment`
correctly identifies "artwork finished" from a representative
step-state array without false-triggering "ready to publish".

### `ProductionMissionCard.tsx` -- the flagship "Your Producer" surface

Character Studio's Hero Command Deck card (the PRD's own worked
example is entirely Character/Vector-based -- §23, §25, §26) gained:

- A `"Your Producer"` kicker (§1) above the mission label.
- The welcome-back sentence replaces the old two-line "last worked
  on" + bare "Continue" pairing (§5).
- A milestone banner when a real step-group is complete (§20).
- A specialist credit line above the primary action -- "Art
  Director's recommendation" (§16) -- using the real target step's
  key, not the blocked one, so the credit always matches who a
  creator would actually be handed off to.
- A "Why this next? ▸" disclosure (§12) that reveals the current
  step's own real `detail` field -- previously only visible as a
  hover tooltip buried in the collapsed full-plan list.
- A second-level "Advanced ▸" disclosure inside the (already
  collapsed) full plan, showing each step's specialist label and its
  real `blockedByStepKey` dependency (§22) -- still gated behind two
  clicks, still off by default.

### `WhatsNextCard.tsx` -- the same persona, everywhere else

The one shared recommendation card every other Studio (Book,
Animation, Artwork, Reel) already mounts gained the same `"Your
Producer"` kicker and a specialist credit line
(`specialistForActionId(recommendation.actionId)`), so the guide's
identity feels continuous across Studios rather than being a
Character-Studio-only redesign. The existing `reason` line already
answered "why is this next" in plain sight (never hidden behind a
click) -- confirmed by re-reading the component, not assumed --
so no separate disclosure was needed here.

### Story Co-Pilot family -- specialist credit lines, not new agents

`FieldCoPilot.tsx` (the shared trigger+panel every field-level
Co-Pilot -- Title, Opening, Dialogue, Refine, Book Summary -- already
renders through) gained an optional `specialistLabel` prop, rendered
as a small kicker in the panel header next to the existing "Grounded
in: ..." line. All five real call sites now pass `"Story Team"`.
`VoiceCoPilotPanel.tsx` (a bespoke overlay, not `FieldCoPilot`, per
its own v4.4.0 header comment) gained the same optional prop
independently, passed `"Voice Director"` since Voice is its own real
ladder step with its own specialist label in `producerVoice.ts`.
Every one of these calls the same single `/api/ai/*` backend that
existed before this release -- the label changes what a creator is
told about the suggestion's origin, not what actually generates it.

## Declined (and why)

- **Real separate agent processes** (Character Agent, Story Agent,
  Art Director Agent, Voice Director Agent, Animation Director Agent,
  Learning Agent, Publishing Agent as independent LLM-backed
  services). No such infrastructure exists; building it would be a
  ground-up backend project the PRD's own "Core Release" framing
  doesn't ask for on its own, and doing it just to make the specialist
  *labels* "real" would be worse than being honest that they're
  labels over a deterministic system. This is the single biggest
  decline in this release, and it's the reason the release is scoped
  the way it is.
- **Agent-to-agent delegation / disagreement arbitration** (§7, §14).
  There is exactly one resolver selected per entity/surface
  (`resolveWorkflow()`'s "first registered resolver that supports the
  entity wins", `characterProductionLadder.ts`'s single ladder) --
  never multiple competing recommendations to reconcile. "Arbitration"
  doesn't apply to a system that never produces more than one
  candidate in the first place; this is already satisfied by
  construction, not something built here.
- **Shared production context across agents** (§6). Already true, and
  already documented as true in `CREATIVE_WORKFLOW_ENGINE.md`: every
  resolver reads the same in-memory `entities` array, the same Canon.
  There was nothing to build.
- **Canon truth consistency across agents** (§9). Same reasoning --
  one Canon, one compiled `entities` list, no per-agent local state
  that could diverge. Structurally guaranteed already.
- **Cross-device continuity** (§19). No session/device-sync
  infrastructure exists anywhere in this app. Out of scope.
- **A literal chat/conversation interface** ("Help me finish Vector"
  as free text). The PRD's own worked examples (§23-26) are all
  card-and-button flows, not open text input -- the deterministic
  ladder already answers "what's next" without needing a creator to
  type a request. A real chat surface would need the AI backend to
  reason over live production state, which is a materially bigger
  feature than this release's honest scope. Declined; every existing
  card-based "Continue" flow already satisfies the PRD's underlying
  ask ("the creator shouldn't need to know which agent to talk to")
  without a chat box.
- **Producer AI digest / natural-language status summary.** Still not
  built (same decline v6.0.0 and v7.0.0 both already made, for the
  same reason: the PRD's own "(Future)" framing, no real telemetry to
  ground it in).

## Files changed

- `apps/studio/frontend/src/workflow/producerVoice.ts` (new)
- `apps/studio/frontend/src/workflow/index.ts` (export the five new functions)
- `apps/studio/frontend/src/components/workflow/WhatsNextCard/WhatsNextCard.tsx` (Producer kicker + specialist credit line)
- `apps/studio/frontend/src/components/workflow/WhatsNextCard/WhatsNextCard.css` (new `.whats-next-specialist` class)
- `apps/studio/frontend/src/studios/CharacterStudio/components/ProductionMissionCard/ProductionMissionCard.tsx` (Producer kicker, welcome-back sentence, milestone banner, specialist credit, Why disclosure, Advanced disclosure)
- `apps/studio/frontend/src/studios/CharacterStudio/components/ProductionMissionCard/ProductionMissionCard.css` (new classes for the above)
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/FieldCoPilot/FieldCoPilot.tsx` (`specialistLabel` prop)
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/FieldCoPilot/FieldCoPilot.css` (new `.field-copilot-panel-specialist` class)
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/VoiceCoPilotPanel/VoiceCoPilotPanel.tsx` (`specialistLabel` prop)
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/VoiceCoPilotPanel/VoiceCoPilotPanel.css` (new `.voice-copilot-specialist` class)
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/LivingStoryCanvas.tsx` (wire `specialistLabel` into Title/Opening/Dialogue/Refine/Voice)
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/BookSummaryCoPilot/BookSummaryCoPilot.tsx` (wire `specialistLabel`)
- `docs/architecture/ONE_GUIDE_MANY_AGENTS.md` (new, this file)

## Verification performed

- `npx tsc -b --force` from `apps/studio/frontend`: clean, zero
  errors, exit code 0, across all new and edited files.
- `bash scripts/run-workflow-tests.sh`: all 40 pre-existing Creative
  Workflow Engine determinism tests (book/hero/artwork/reel/inventory/
  atlas/scene/codex/writing resolvers) still pass unchanged --
  confirms this release's `WhatsNextCard`/`producerVoice.ts` changes
  are purely additive display logic and didn't touch resolver
  behavior.
- Real-data logic check: `producerVoice.ts` executed directly under
  `node --experimental-strip-types` (not a mocked/synthetic test
  double) -- `specialistForActionId`/`specialistForLadderStep`
  produce correct labels for every real domain; `composeWelcomeBack`
  produces the PRD's exact worked-example sentence shape from a real
  `CharacterLastActivity`-shaped object and returns `null` for no
  activity; `composeMilestoneMoment` correctly identifies "core
  artwork finished" from a representative ladder step-state array
  without false-triggering the "ready to publish" banner.
- CSS brace-balance check on all four touched stylesheets: matched.
