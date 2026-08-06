import type { CanonEntity } from "../api";

import {
  resolveBookExperience,
  resolveNextStep,
  resolveMilestones,
} from "../studios/BookStudio/bookExperience";
import type { WorkflowRecommendation, WorkflowResolver } from "./types";
import { registerWorkflowResolver } from "./types";

/** v4.29.0 -- Book Studio's v4.28.0 ladder, migrated verbatim into
 * the Workflow Engine. The ladder itself still lives in
 * `bookExperience.resolveNextStep()` (unchanged -- behavior remains
 * byte-for-byte identical to v4.28.0); this resolver only adapts its
 * output to the shared contract. "write" and "illustrate" become
 * deep links; "compile" and "read" stay local actions Book Studio
 * maps to its own compile/reader handlers. */
export function resolveBookWorkflow(
  book: CanonEntity,
  entities: CanonEntity[],
): WorkflowRecommendation {
  const experience = resolveBookExperience(book, entities);
  const step = resolveNextStep(book, experience);
  const milestones = resolveMilestones(book, experience);

  const base = {
    title: step.label,
    reason: step.reason,
    milestones,
  };

  if (step.kind === "write") {
    return {
      ...base,
      actionId: "book.write",
      deepLink: { section: "stories", entityId: book.id },
    };
  }
  if (step.kind === "illustrate") {
    return {
      ...base,
      actionId: "book.illustrate",
      deepLink: { section: "artwork", entityId: step.sceneArtworkId },
    };
  }
  if (step.kind === "compile") {
    return { ...base, actionId: "book.compile" };
  }
  return { ...base, actionId: "book.read", complete: true };
}

export const bookWorkflowResolver: WorkflowResolver = {
  id: "book",
  supports: (entity) => entity.type === "Book",
  resolve: resolveBookWorkflow,
};

registerWorkflowResolver(bookWorkflowResolver);
