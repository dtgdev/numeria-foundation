/** v4.11.2 -- "Living Writing Experience". The Write stage's floating
 * "✨ Co-Pilot" -- a single consolidated entry point for the manuscript
 * actions the PRD asked for, instead of a row of separate buttons.
 *
 * Mirrors `refineCoPilot.ts`'s own honesty discipline exactly: every
 * action here is a real `generateAiDraft()` call (see
 * `WriteCoPilotMenu.tsx`) with an instruction that explicitly
 * preserves the author's plot events and asks only for a change in
 * *how* the prose reads -- never a fabricated "Canon-based" fallback,
 * since there is no honest deterministic way to template a rewrite of
 * prose the author already wrote. "Continue Writing" is the one
 * exception in shape (it asks for new text, not a rewrite of existing
 * text), so its instruction explicitly forbids repeating what's
 * already there and its result is appended, never used to replace the
 * manuscript.
 *
 * Two PRD wishlist items are deliberately NOT modeled as AI actions
 * here: "Check Learning" reuses the Review stage's existing
 * `computeSceneReviewNotes()` (a real heuristic already built in
 * v4.11.0) rather than a second AI call for the same honest signal --
 * see `WriteCoPilotMenu.tsx`'s "checkLearning" affordance, which just
 * switches the scene to Review. "Character Consistency" is declined
 * entirely for this release (see docs/architecture/STORY_ARCHITECT.md
 * v4.11.2's Declined section) -- it needs the hero's canonical
 * signature artifact, which Story Architect doesn't fetch today.
 */

export type WriteCoPilotAction =
  | "continue"
  | "cinematic"
  | "emotion"
  | "simplify"
  | "grounded";

export const WRITE_COPILOT_ACTIONS: WriteCoPilotAction[] = [
  "continue",
  "cinematic",
  "emotion",
  "simplify",
  "grounded",
];

export const ACTION_LABEL: Record<WriteCoPilotAction, string> = {
  continue: "Continue Writing",
  cinematic: "Make More Cinematic",
  emotion: "Add Emotion",
  simplify: "Simplify for Age",
  grounded: "Ground in the Symbol",
};

export const ACTION_ICON: Record<WriteCoPilotAction, string> = {
  continue: "✨",
  cinematic: "🎬",
  emotion: "❤️",
  simplify: "👧",
  grounded: "🧭",
};

/** Whether applying this action's AI result replaces the whole
 * manuscript (every action except "continue") or appends to it
 * ("continue" only -- see module doc). */
export function actionAppliesAsAppend(action: WriteCoPilotAction): boolean {
  return action === "continue";
}

export interface WriteCoPilotContext {
  heroName: string;
  conceptName: string;
  sceneEmotion: string;
  targetAgeLabel: string;
  manuscriptText: string;
}

/** Builds the real `generateAiDraft()` brief for one action -- every
 * instruction is grounded only in fields the author actually set
 * (hero name, concept, this scene's own emotion, target age), never
 * an invented detail. */
export function buildWriteCoPilotBrief(
  action: WriteCoPilotAction,
  context: WriteCoPilotContext,
): string {
  const parts: string[] = [];

  if (action === "continue") {
    parts.push(
      "Continue this Scene's manuscript prose, picking up exactly where it stops. " +
        "Do not repeat or rewrite any existing text -- respond with ONLY the new " +
        "continuation (2-4 sentences), in the \"summary\" field.",
    );
  } else {
    const instruction: Record<Exclude<WriteCoPilotAction, "continue">, string> = {
      cinematic:
        "Rewrite this Scene's prose to feel more cinematic -- add scene-setting, " +
        "pacing, and visual detail as if directing a film. Keep every plot event " +
        "and character action exactly as written, change only how it's expressed.",
      emotion:
        `Rewrite this Scene's prose to bring out its emotional beat more clearly${
          context.sceneEmotion ? ` ("${context.sceneEmotion}")` : ""
        }. Keep every plot event and character action exactly as written, change ` +
        "only how it's expressed.",
      simplify:
        `Adjust vocabulary and sentence complexity for the target reader age${
          context.targetAgeLabel ? ` (${context.targetAgeLabel})` : ""
        }. Keep every plot event and character action exactly as written.`,
      grounded:
        `Weave the hero's real mathematical concept${
          context.conceptName ? ` (${context.conceptName})` : ""
        } in more explicitly wherever it fits naturally, without forcing it. Keep ` +
        "every plot event and character action exactly as written.",
    };

    parts.push(
      `Rewrite this Scene's text. ${instruction[action]} Respond with just the rewritten text in the "summary" field.`,
    );
  }

  if (context.heroName) parts.push(`Hero: ${context.heroName}.`);
  parts.push(`Text${action === "continue" ? " so far" : " to rewrite"}: ${context.manuscriptText.trim()}`);

  return parts.join(" ");
}
