import type { CanonEntity } from "../api";

import type { WorkflowRecommendation, WorkflowResolver } from "./types";
import { registerWorkflowResolver } from "./types";

/** v5.1.0 -- "Intent-Driven Navigation & One-Click Production". The
 * Animation department's deterministic ladder, entity-scoped on a
 * Reel the same way `bookWorkflow.ts`/`heroWorkflow.ts` are scoped on
 * their own entities (unlike `artworkWorkflow.ts`'s surface-scoped
 * shape -- a Reel is a specific record a producer is already looking
 * at, not "the whole Canon's next artwork target").
 *
 *   1. no AnimationDirection exists yet for this Reel -> direct it
 *      (deep link into Animation Studio, this Reel preselected --
 *      the fix `AnimationStudio.tsx` ships alongside this resolver
 *      so the deep link actually lands on the right Reel instead of
 *      whichever one happened to be first).
 *   2. at least one AnimationDirection exists -> complete. The ladder
 *      deliberately stops here rather than adding an "exported"/
 *      "released" rung: export status is a compiler/CLI action
 *      result, never a field written back onto Canon (the same
 *      reason `bookExperience.resolveMilestones()` omits "compiled"
 *      -- "no honest data source... omitted rather than guessed").
 *      A "complete" recommendation still carries a deep link (mirrors
 *      `artworkWorkflow.ts`'s own complete state), so producers who
 *      want to revisit the Direction/Export tabs get there in one
 *      click rather than a dead read-only card. */
export function resolveReelWorkflow(
  reel: CanonEntity,
  entities: CanonEntity[],
): WorkflowRecommendation {
  const directions = entities.filter(
    (entity) =>
      entity.type === "AnimationDirection" &&
      String((entity.data.reel as { id?: string } | undefined)?.id ?? "") ===
        reel.id,
  );

  const milestones = [
    {
      label: "Animation direction created",
      done: directions.length > 0,
      detail:
        directions.length > 0
          ? `${directions.length} direction(s)`
          : "none yet",
    },
  ];

  if (directions.length === 0) {
    return {
      actionId: "reel.animate",
      title: `Direct the animation for "${reel.name}"`,
      reason: "This reel has no Animation Direction yet.",
      milestones,
      deepLink: { section: "animation", entityId: reel.id },
    };
  }

  return {
    actionId: "reel.animated",
    title: `Open "${reel.name}" in Animation Studio`,
    reason: `${directions.length} Animation Direction${directions.length === 1 ? "" : "s"} already exist${directions.length === 1 ? "s" : ""} for this reel.`,
    milestones,
    deepLink: { section: "animation", entityId: reel.id },
    complete: true,
  };
}

export const reelWorkflowResolver: WorkflowResolver = {
  id: "reel",
  supports: (entity) => entity.type === "Reel",
  resolve: resolveReelWorkflow,
};

registerWorkflowResolver(reelWorkflowResolver);
