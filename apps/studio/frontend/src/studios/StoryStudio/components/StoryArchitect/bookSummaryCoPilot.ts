import type { RefineFocus } from "../../../../components/creator/LivingStoryCanvas/refineCoPilot";
import {
  REFINE_FOCUSES,
  focusInstruction,
  focusLabel,
} from "../../../../components/creator/LivingStoryCanvas/refineCoPilot";

export type { RefineFocus };
export { REFINE_FOCUSES, focusInstruction, focusLabel };

/**
 * v4.11.3 -- "Book Summary Co-Pilot". The Book Blueprint's `Summary`
 * field (the whole-book synopsis shown in "Grounded In" context, not
 * a Scene's `draft`/`summary`) had no AI assist at all -- every other
 * text field this deep into the Story Architect/Living Story Canvas
 * family has either a suggestion Co-Pilot or a refine Co-Pilot, but
 * this one field was skipped. Rather than reinvent rewrite mechanics,
 * this reuses `refineCoPilot.ts`'s real `RefineFocus` taxonomy
 * (clarity/vivid/tighten/age-appropriate/grounded) and its
 * `focusLabel()`/`focusInstruction()` verbatim -- the *meaning* of
 * "Improve Clarity" or "Ground in the Symbol" doesn't change just
 * because the field being rewritten is a book synopsis instead of
 * scene prose.
 *
 * What's new here is only the *context* the brief is grounded in:
 * Story Architect doesn't fetch the deep Hero DNA fields
 * (mathematicalSymbol/signatureArtifact/signatureQuote) that
 * `RefineContext` expects -- it only has what the Blueprint's
 * "Grounded In" card already shows (hero name, concept name,
 * learning goal, target age). So this module defines its own
 * `BookSummaryContext`/`buildBookSummaryRefineBrief()` grounded
 * honestly in exactly those fields, instead of fabricating a
 * mathematical symbol Story Architect doesn't have.
 */

export interface BookSummaryContext {
  heroName: string;
  conceptName: string;
  learningGoal: string;
  targetAgeLabel: string;
  summaryText: string;
}

function buildBriefParts(instructionSentence: string, context: BookSummaryContext): string {
  const parts = [
    `Rewrite this book's short synopsis. ${instructionSentence} Respond with just the rewritten text in the "summary" field.`,
  ];

  if (context.heroName) parts.push(`Hero: ${context.heroName}.`);
  if (context.conceptName) parts.push(`Mathematical concept: ${context.conceptName}.`);
  if (context.learningGoal) parts.push(`Learning goal: ${context.learningGoal}.`);
  if (context.targetAgeLabel) parts.push(`Target reader age: ${context.targetAgeLabel}.`);
  parts.push(`Text to rewrite: ${context.summaryText.trim()}`);

  return parts.join(" ");
}

export function buildBookSummaryRefineBrief(
  focus: RefineFocus,
  context: BookSummaryContext,
): string {
  return buildBriefParts(focusInstruction(focus), context);
}

/**
 * v4.12.5 -- "Custom Refine instruction". The preset `RefineFocus`
 * chips (Improve Clarity / Add Vivid Imagery / Tighten & Trim /
 * Age-Appropriate Tone / Ground in the Symbol) don't cover every
 * direction someone might want -- "make it more dramatic" or "make it
 * sad" are tonal directions no preset captures. Rather than grow the
 * preset taxonomy indefinitely, this lets the user type their own
 * instruction, which is dropped into the same grounded brief shape as
 * the preset path via the shared `buildBriefParts()` helper -- so a
 * custom instruction is grounded in exactly the same real fields
 * (Hero/Concept/Learning goal/Age) as every preset rewrite.
 */
export function buildBookSummaryCustomRefineBrief(
  instruction: string,
  context: BookSummaryContext,
): string {
  const trimmed = instruction.trim();
  return buildBriefParts(`Apply this specific direction: "${trimmed}."`, context);
}

export function buildBookSummaryGroundingLabel(context: BookSummaryContext): string {
  return [context.heroName, context.conceptName, context.targetAgeLabel]
    .filter(Boolean)
    .join(" · ");
}
