import type { MarginSuggestion, MarginSuggestionMeta } from "./copilotProfile";
import { nextSuggestionId } from "./copilotProfile";

/**
 * v4.2.0 -- "Refine Co-Pilot". A fourth field-level Co-Pilot, but a
 * deliberately different shape from Title/Opening/Dialogue: those
 * three each have an honest deterministic Canon-based fallback
 * (substitute real fields into a fixed template) alongside one
 * AI-generated idea. Refine has no such fallback -- there is no
 * honest, non-fabricating way to template "improve this specific
 * paragraph of prose the author already wrote" the way a title or an
 * opening line can be templated from scratch. So Refine is AI-only,
 * and says so plainly rather than offering a fake "Canon-based"
 * rewrite that would just be reordering the author's own words.
 *
 * The five focuses below are the concrete, honest thing a rewrite
 * *can* promise without inventing plot: a change in prose quality
 * along one named axis, with every instruction explicit that plot
 * events must be preserved. "Ground in the Symbol" is the direct
 * answer to the request that AI suggestions "should be grounded to
 * the symbol of the character regardless" -- it's the one focus that
 * asks the rewrite to foreground the hero's own governed
 * mathematical symbol wherever it fits naturally.
 */

export type RefineFocus =
  | "clarity"
  | "vivid"
  | "tighten"
  | "age-appropriate"
  | "grounded";

export const REFINE_FOCUSES: RefineFocus[] = [
  "clarity",
  "vivid",
  "tighten",
  "age-appropriate",
  "grounded",
];

const FOCUS_LABEL: Record<RefineFocus, string> = {
  clarity: "Improve Clarity",
  vivid: "Add Vivid Imagery",
  tighten: "Tighten & Trim",
  "age-appropriate": "Age-Appropriate Tone",
  grounded: "Ground in the Symbol",
};

const FOCUS_INSTRUCTION: Record<RefineFocus, string> = {
  clarity:
    "Rewrite for clarity and flow -- simplify tangled sentences and fix pacing. Keep every plot event and character action exactly as written, change only how it's expressed.",
  vivid:
    "Add vivid, concrete, sensory detail -- keep every plot event and character action exactly as written, change only how it's expressed.",
  tighten:
    "Tighten and trim -- remove filler words and repeated ideas, aim for the same length or shorter. Keep every plot event and character action exactly as written.",
  "age-appropriate":
    "Adjust vocabulary and sentence complexity for the target reader age. Keep every plot event and character action exactly as written.",
  grounded:
    "Weave the hero's real mathematical symbol and domain in more explicitly wherever it fits naturally, without forcing it. Keep every plot event and character action exactly as written.",
};

export function focusLabel(focus: RefineFocus): string {
  return FOCUS_LABEL[focus];
}

export function focusInstruction(focus: RefineFocus): string {
  return FOCUS_INSTRUCTION[focus];
}

export interface RefineContext {
  heroName: string;
  heroTitle: string;
  mathematicalDomain: string;
  mathematicalSymbol: string;
  signatureArtifact: string;
  signatureQuote: string;
  targetAgeLabel: string;
  manuscriptText: string;
}

export interface RefineIdea {
  id: string;
  focus: RefineFocus;
  focusLabel: string;
  text: string;
  reason: string;
}

/** Wraps a real `generateAiDraft()` result as a `RefineIdea` -- the
 * only kind of idea Refine ever produces (see the module doc for
 * why there's no Canon-based counterpart). */
export function buildAiRefineIdea(
  aiText: string,
  context: RefineContext,
  focus: RefineFocus,
): RefineIdea {
  return {
    id: nextSuggestionId(),
    focus,
    focusLabel: FOCUS_LABEL[focus],
    text: aiText,
    reason: `AI-rewritten for "${FOCUS_LABEL[focus]}"${
      context.mathematicalSymbol
        ? `, grounded in ${context.heroName || "your hero"}'s real symbol (${context.mathematicalSymbol})`
        : ""
    } -- your plot events are preserved; only the prose changed.`,
  };
}

/** Assembles a real `MarginSuggestion` from a `RefineIdea` -- reuses
 * the exact same `proposedSummary`/`field: "summary"` apply path
 * Title/Opening/Dialogue already established, so Refine needs no new
 * apply mechanism, no new undo plumbing, and no new margin-note
 * rendering. */
export function buildRefineSuggestion(
  idea: RefineIdea,
  context: RefineContext,
): MarginSuggestion {
  const meta: MarginSuggestionMeta = {
    origin: "ai",
    heroName: context.heroName,
    targetAge: context.targetAgeLabel || undefined,
    reason: idea.reason,
    originalValue: context.manuscriptText,
    suggestedValue: idea.text,
    category: idea.focusLabel,
  };

  return {
    id: idea.id,
    source: "refine",
    title: idea.focusLabel,
    note: idea.text,
    tone: "success",
    field: "summary",
    proposedSummary: idea.text,
    meta,
  };
}
