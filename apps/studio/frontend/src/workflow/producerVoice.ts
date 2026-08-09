import type { CharacterLadderStepKey } from "../studios/CharacterStudio/characterProductionLadder";
import type { CharacterLastActivity } from "../studios/CharacterStudio/characterActivity";
import type { CharacterProductionLadder } from "../studios/CharacterStudio/characterProductionLadder";

/**
 * v7.1.0 -- "One Guide, Many Agents". This module is the honest
 * answer to the PRD's central claim: "Internally, Numeria may use
 * multiple specialized AI agents. Externally, the creator should
 * experience one consistent guide."
 *
 * Read literally, the PRD asks for real separate LLM agent
 * processes (Character Agent, Story Agent, Art Director Agent, ...)
 * coordinated by a Producer agent. That infrastructure does not
 * exist anywhere in this repo and this release does not invent it.
 * `docs/architecture/AI_ASSISTED_AUTHORING.md` (v0.31.0) and the
 * Story Co-Pilot family (v4.0.0-v4.4.0) already established the real
 * shape of AI in this app: exactly one backend AI surface
 * (`/api/ai/*`, `ai_assist_service.py`, a single Anthropic API call
 * per request), reused with different prompts/context per feature.
 * There is no Character Agent or Voice Director Agent process to
 * route a request to -- there is one model, called contextually.
 *
 * What genuinely already exists, and already matches the PRD's own
 * "Agents collaborate behind the scenes" architecture diagram far
 * more literally than a new AI system would, is the Creative
 * Workflow Engine (`docs/architecture/CREATIVE_WORKFLOW_ENGINE.md`,
 * v4.29.0): multiple independent, domain-specialized *resolvers*
 * (`bookWorkflow.ts`, `heroWorkflow.ts`, `artworkWorkflow.ts`,
 * `reelWorkflow.ts`, and `characterProductionLadder.ts` for the
 * richer Character case) each reason over the same shared Canon
 * state and produce one recommendation, rendered through one shared
 * surface (`WhatsNextCard` / `ProductionMissionCard`). That -- not a
 * new LLM system -- is this release's real "many specialists, one
 * guide" architecture, and it was already deterministic, explainable,
 * and grounded in shared Canon truth (PRD §6, §9, §17) before this
 * release touched it.
 *
 * This release's actual work: give that existing architecture the
 * single consistent persona and narrative continuity the PRD asks
 * for (§1, §5, §16, §20), and answer "why are we doing this next"
 * (§12) from data the resolvers already compute -- no new fetches,
 * no new AI calls, nothing invented.
 */

export const PRODUCER_LABEL = "Your Producer";

/** Maps a `WorkflowRecommendation.actionId` (the Creative Workflow
 * Engine's real, namespaced action ids -- "book.write",
 * "hero.portrait", "artwork.animate", ...) to the specialist framing
 * label the PRD's §16 asks for ("Art Director's Recommendation").
 * Purely a display label over an existing deterministic resolver's
 * output -- never a separate agent, never a separate call. */
export function specialistForActionId(actionId: string): string {
  const domain = actionId.split(".")[0] ?? "";
  const action = actionId.split(".")[1] ?? "";

  if (domain === "book") {
    if (action === "illustrate") return "Art Director";
    if (action === "learning") return "Learning Team";
    if (action === "publish" || action === "compile") return "Publishing";
    return "Story Team";
  }
  if (domain === "hero") {
    if (action === "portrait") return "Art Director";
    return "Story Team";
  }
  if (domain === "artwork") {
    if (action === "animate") return "Animation Director";
    return "Art Director";
  }
  if (domain === "reel") return "Animation Director";

  return "Production Team";
}

const LADDER_STEP_SPECIALIST: Record<CharacterLadderStepKey, string> = {
  character: "Character Team",
  relationships: "Character Team",
  appearance: "Art Director",
  portrait: "Art Director",
  turnaround: "Art Director",
  expressions: "Art Director",
  story: "Story Team",
  book_illustrations: "Story Team",
  voice: "Voice Director",
  animation: "Animation Director",
  publish: "Publishing",
};

/** Same framing as `specialistForActionId`, over the richer
 * 11-step Character Production Ladder's own step vocabulary
 * (`characterProductionLadder.ts`, v6.0.0/v7.0.0). */
export function specialistForLadderStep(key: CharacterLadderStepKey): string {
  return LADDER_STEP_SPECIALIST[key] ?? "Production Team";
}

/** PRD §5, "One continuous relationship" -- its own worked example:
 * "Welcome back. Vector's expressions are finished. Next we'll work
 * on the voice." This composes that same shape from two signals this
 * app already computes honestly: `characterActivity.ts`'s real
 * last-approved-take timestamp (v7.0.0) and the ladder's own current
 * step (v6.0.0). Returns `null` when there's nothing real to report
 * yet -- an honest silence, not a fabricated "Welcome back" on a
 * Character nobody has touched. */
export function composeWelcomeBack(
  lastActivity: CharacterLastActivity | null | undefined,
  currentStepLabel: string | null,
  missionLabel: string,
): string | null {
  if (!lastActivity) return null;

  const name = missionLabel.replace(/^Publish /, "");
  const lastPart = `Last time, we worked on ${name}'s ${lastActivity.stepLabel.toLowerCase()}, ${lastActivity.relativeLabel}.`;

  if (!currentStepLabel) {
    return `Welcome back. ${lastPart}`;
  }

  return `Welcome back. ${lastPart} Next, we'll work on ${currentStepLabel.toLowerCase()}.`;
}

/** PRD §20, "The Producer should celebrate meaningful milestones" --
 * computed purely from the ladder's own current step states, so it's
 * always an accurate statement of present fact ("all of these steps
 * are done right now"), never a claim about something that "just
 * happened" (this app has no session/event log to know that from --
 * see `characterActivity.ts`'s own honesty note on the same point).
 * Checks the PRD's own worked groupings, richest-true-group first, so
 * only one banner shows at a time. `null` when no group is complete
 * yet -- most Characters, most of the time. The ladder's own terminal
 * "fully published" message (rendered separately in
 * `ProductionMissionCard`) already covers full completion, so this
 * function never duplicates that case. */
export function composeMilestoneMoment(
  ladder: CharacterProductionLadder,
): string | null {
  const name = ladder.missionLabel.replace(/^Publish /, "");
  const stateOf = (key: CharacterLadderStepKey) =>
    ladder.steps.find((step) => step.key === key)?.state;
  const done = (key: CharacterLadderStepKey) => stateOf(key) === "done";

  const readyToPublish = ladder.steps
    .filter((step) => step.key !== "publish")
    .every((step) => step.state === "done");
  if (readyToPublish && !done("publish")) {
    return `Everything is ready. Publish ${name}?`;
  }

  if (done("story") && done("book_illustrations")) {
    return `${name}'s story is fully illustrated.`;
  }

  if (done("portrait") && done("turnaround") && done("expressions")) {
    return `All of ${name}'s core artwork is finished.`;
  }

  if (done("character") && done("relationships") && done("appearance")) {
    return `${name}'s character foundation is complete.`;
  }

  return null;
}
