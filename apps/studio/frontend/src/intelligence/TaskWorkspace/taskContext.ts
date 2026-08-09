import type { CanonEntity } from "../../api";
import type { StudioSection } from "../../app/StudioRegistry";
import { getStudio } from "../../app/StudioRegistry";
import { resolveWorkflow } from "../../workflow";
import type { WorkflowRecommendation } from "../../workflow";

/**
 * v7.5.0 -- "Intelligent Task Workspace". The PRD's own framing: "The
 * next step should not be another UI. It should make Continue
 * actually magical" -- every "Continue" action should open a single,
 * unified workspace instead of exposing raw Studio navigation, and
 * the Task Header should always answer "Where am I? What am I doing?
 * How much remains?"
 *
 * This module is the pure data layer answering that question, reusing
 * the same `resolveWorkflow(entity, entities)` façade every other
 * "what's next" surface in this app already reads from (Front Door's
 * Producer card, v7.4.0; My Drafts, v4.30.0) -- never a second,
 * disagreeing calculation. `WorkflowRecommendation.milestones` is
 * already the real, honest "N of M" signal (real counts, never a
 * fabricated percentage) -- `resolveTaskContext` only adds the step
 * arithmetic ("Task 2 of 3") the Task Header needs on top of it.
 *
 * Deliberately narrower than `characterProductionLadder.ts`'s richer
 * 11-step ladder, for the same reason v7.4.0's front door declined it
 * (see docs/architecture/INTELLIGENT_STUDIO_FRONT_DOOR.md's Declined
 * section): that ladder's inputs (`neighborData`, `bonds`,
 * `storyAppearances`, `artworks`, `voiceProfile`, `animationCompleteness`)
 * are computed deep inside `CharacterStudio.tsx` itself, not available
 * to a generic cross-Studio surface without duplicating that whole
 * chain. `resolveWorkflow()`'s 2-3 milestone granularity is coarser
 * ("Portrait published" rather than "Create Expressions") but it's the
 * one signal every entity kind with a registered resolver (Character,
 * Book) already agrees on.
 */

export interface TaskContext {
  /** The real recommendation this task's header/producer strip is
   * built from -- `null` when the focused entity has no registered
   * Workflow Engine resolver (e.g. an Artwork or VoiceTake opened
   * directly), in which case every field below falls back to an
   * honest, generic framing rather than a fabricated one. */
  recommendation: WorkflowRecommendation | null;
  /** Task Header's task name -- already natural language ("Create
   * Vector's portrait"), never a technical action id. */
  taskTitle: string;
  /** The structural reason behind this task -- the Producer's "why,"
   * never a fabricated causal story beyond what the resolver computed. */
  reason: string;
  /** 1-based current step count, 0 when no real milestone data exists
   * for this entity kind. */
  stepIndex: number;
  /** Total real milestone count for this entity kind. */
  stepTotal: number;
  complete: boolean;
}

export function resolveTaskContext(
  entity: CanonEntity | null,
  entities: CanonEntity[],
  section: StudioSection,
): TaskContext {
  const recommendation = entity ? resolveWorkflow(entity, entities) : null;

  if (!recommendation) {
    return {
      recommendation: null,
      taskTitle: getStudio(section)?.title ?? "This task",
      reason: "",
      stepIndex: 0,
      stepTotal: 0,
      complete: false,
    };
  }

  const total = recommendation.milestones.length;
  const done = recommendation.milestones.filter((m) => m.done).length;
  const complete = recommendation.complete === true;
  const stepIndex = complete ? total : Math.min(done + 1, Math.max(total, 1));

  return {
    recommendation,
    taskTitle: recommendation.title,
    reason: recommendation.reason,
    stepIndex,
    stepTotal: total,
    complete,
  };
}

/** Task Header's "Task N of M" line -- empty string when this entity
 * kind has no registered resolver, so the header honestly omits the
 * count rather than showing "Task 1 of 0". */
export function formatStepLabel(context: TaskContext): string {
  if (context.stepTotal === 0) return "";
  return `Task ${context.stepIndex} of ${context.stepTotal}`;
}
