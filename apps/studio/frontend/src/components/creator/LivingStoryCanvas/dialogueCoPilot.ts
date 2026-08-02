import type { MarginSuggestion, MarginSuggestionMeta } from "./copilotProfile";
import { nextSuggestionId } from "./copilotProfile";

/**
 * v4.1.0 -- "Dialogue Co-Pilot". Third concrete field type through
 * the `FieldCoPilot` pattern (Task 10 of v4.0.1 named "Dialogue ->
 * Refine Voice" as a future candidate; this is that future arriving).
 * Same conventions as `titleCoPilot.ts`/`openingCoPilot.ts`: pure,
 * side-effect-free helpers, honest about AI-origin vs Canon-origin,
 * one path to a real `MarginSuggestion`.
 *
 * Structural difference from title/opening: a dialogue suggestion
 * targets a *substring* of the manuscript (the quoted line the
 * writer selected or has their cursor inside), not the whole field.
 * `findDialogueSpan()`/`composeRangeReplace()` below are the two
 * pure functions that make a range-scoped edit possible without
 * touching anything else the author wrote.
 */

// Dialogue tone is a genuinely different vocabulary from
// title/opening's narrative-voice tones (Adventurous/Mysterious/
// Poetic/...) -- the PRD spells out its own 12-item conversational-
// register list, so this doesn't force-reuse `TITLE_TONES`.
export const DIALOGUE_TONES = [
  "Curious",
  "Friendly",
  "Funny",
  "Serious",
  "Mysterious",
  "Adventurous",
  "Emotional",
  "Inspiring",
  "Teacher",
  "Mentor",
  "Detective",
  "Scientific",
] as const;

export type DialogueTone = (typeof DIALOGUE_TONES)[number];

// PRD Task 1's own eight "Improve Dialogue" directions -- these are
// this feature's category axis (mirrors Title/Opening's six
// categories), not a second tone list.
export type DialogueDirection =
  | "natural"
  | "emotional"
  | "simpler"
  | "dramatic"
  | "humorous"
  | "mysterious"
  | "educational"
  | "inspirational";

const DIRECTION_LABEL: Record<DialogueDirection, string> = {
  natural: "More natural",
  emotional: "More emotional",
  simpler: "Simpler",
  dramatic: "More dramatic",
  humorous: "More humorous",
  mysterious: "More mysterious",
  educational: "More educational",
  inspirational: "More inspirational",
};

export interface DialogueContext {
  heroName: string;
  heroTitle: string;
  mathematicalDomain: string;
  mathematicalSymbol: string;
  signatureQuote: string;
  signatureArtifact: string;
  /** Real `catchphrases` field from Character Canon, when authored --
   * the strongest honest signal for "stays in character" (Task 2). */
  catchphrases: string[];
  /** Real `voice:` block fields (v0.61 Character Voice Canon), when
   * authored -- `signatureLine` in particular is a real example of
   * this hero's own phrasing, not a fabricated one. */
  voiceArchetype: string;
  voiceEnergy: string;
  voiceWarmth: string;
  voiceSignatureLine: string;
  bookTitle: string;
  chapterTitle: string;
  chapterNumber: number;
  targetAgeLabel: string;
  mathematicalTopic: string;
  learningGoalLabel: string;
  locationName: string;
  participantNames: string[];
  /** The dialogue text currently selected or detected under the
   * cursor -- Task's own "the assistant reviews the selected
   * dialogue." Empty when nothing is selected. */
  selectedDialogue: string;
  /** Full manuscript, for Character Guardian/Educational Coach
   * context beyond just the selection. */
  manuscriptText: string;
  /** Task 7 -- "Relationship Awareness." Who the hero is currently
   * speaking with in this scene, when the writer has picked one from
   * the real Scene participant list -- never invented. */
  addresseeName: string;
  /** The real authored `dynamic` text from the hero's own
   * `relationships:` bond with the addressee, when one exists
   * (Character Canon's inline bonds, the same field
   * `StoryContinuityPanel` already surfaces as "Current
   * Relationships"). */
  addresseeDynamic: string;
}

export interface DialogueIdea {
  id: string;
  direction: DialogueDirection;
  directionLabel: string;
  text: string;
  origin: "ai" | "canon";
  reason: string;
}

function nonEmpty(value: string, fallback: string): string {
  return value.trim() ? value.trim() : fallback;
}

interface ToneVocabulary {
  opener: string;
  connector: string;
}

// A small governed vocabulary per tone, the same convention
// `openingCoPilot.ts` established -- word choices an author can
// predict and recognize, not a language model.
const TONE_VOCAB: Record<DialogueTone, ToneVocabulary> = {
  Curious: { opener: "I wonder", connector: "what if" },
  Friendly: { opener: "Come on", connector: "together we'll" },
  Funny: { opener: "Ha!", connector: "just watch" },
  Serious: { opener: "Listen closely", connector: "we must" },
  Mysterious: { opener: "Strange...", connector: "hidden within" },
  Adventurous: { opener: "Onward", connector: "toward" },
  Emotional: { opener: "I feel it", connector: "deep down" },
  Inspiring: { opener: "Believe this", connector: "we can" },
  Teacher: { opener: "Here's the idea", connector: "step by step" },
  Mentor: { opener: "Trust the process", connector: "in time" },
  Detective: { opener: "Notice this", connector: "the clue is" },
  Scientific: { opener: "Observe", connector: "the evidence shows" },
};

/** Task 7 -- addresses the hero's line to whoever they're speaking
 * with, when known; falls back to a generic address otherwise. Never
 * invents a relationship that isn't real Canon data. */
function addressPhrase(context: DialogueContext): string {
  if (!context.addresseeName) return "";
  return context.addresseeDynamic
    ? ` ${context.addresseeName}, ${context.addresseeDynamic.toLowerCase()}--`
    : ` ${context.addresseeName}--`;
}

// ---------------------------------------------------------------
// Canon-based deterministic generator -- Task 1's own eight
// directions, each grounded in a real Canon field (catchphrase,
// voice signature line, mathematical symbol/artifact, learning
// goal, signature quote) rather than invented dialogue.
// ---------------------------------------------------------------

export function generateCanonDialogueIdeas(
  context: DialogueContext,
  tone: DialogueTone,
  variant: number,
): DialogueIdea[] {
  const vocab = TONE_VOCAB[tone];
  const hero = nonEmpty(context.heroName, "the hero");
  const symbol = nonEmpty(context.mathematicalSymbol, context.mathematicalDomain);
  const artifact = nonEmpty(context.signatureArtifact, symbol || "the path ahead");
  const topic = nonEmpty(
    context.mathematicalTopic || context.learningGoalLabel,
    "this idea",
  ).replace(/\.$/, "");
  const catchphrase = context.catchphrases[variant % Math.max(context.catchphrases.length, 1)];
  const address = addressPhrase(context);

  const raw: Array<{ direction: DialogueDirection; text: string; reason: string }> = [
    {
      direction: "natural",
      text: context.voiceSignatureLine
        ? `"${context.voiceSignatureLine}"`
        : `"${vocab.opener},${address || ""} let's see where ${symbol || "this"} leads."`,
      reason: context.voiceSignatureLine
        ? `Uses ${hero}'s own authored Voice Canon signature line -- the most natural-sounding real phrase available.`
        : `Built from ${hero}'s real tone vocabulary ("${tone}") since no Voice Canon signature line is authored yet.`,
    },
    {
      direction: "emotional",
      text: `"I feel it too --${address || ""} ${vocab.connector} something is changing."`,
      reason: `Leans into the "${tone}" tone's emotional register without naming a fact this Canon hasn't authored.`,
    },
    {
      direction: "simpler",
      text: `"${symbol || "It"}'s changing. Do you see it?"`,
      reason: `Short sentences, plain words -- Task 4's "only vocabulary changes" rule applied directly.`,
    },
    {
      direction: "dramatic",
      text: `"${artifact} will not fail us now."`,
      reason: context.signatureArtifact
        ? `Centers ${hero}'s own canonical artifact (${context.signatureArtifact}) at the moment of highest stakes.`
        : `Centers the story's mathematical domain as the dramatic stake, since no signature artifact is authored yet.`,
    },
    {
      direction: "humorous",
      text: catchphrase
        ? `"${catchphrase}"`
        : `"${vocab.opener} -- ${symbol || "this"} again? Some things never change."`,
      reason: catchphrase
        ? `Uses one of ${hero}'s own authored catchphrases -- real Canon, not invented humor.`
        : `Built from the "${tone}" tone's own vocabulary, since no catchphrases are authored yet.`,
    },
    {
      direction: "mysterious",
      text: `"${vocab.opener}...${address || ""} ${vocab.connector} ${symbol || "the answer"} lies something no one has noticed."`,
      reason: `Withholds the answer rather than stating it -- dialogue that invites the reader to keep reading.`,
    },
    {
      direction: "educational",
      text: `"${vocab.opener} -- ${topic} isn't as hard as it looks once you see the pattern."`,
      reason: `Names this story's real mathematical topic (${topic}) directly in the hero's own voice, per Task 5's "naturally teach" goal.`,
    },
    {
      direction: "inspirational",
      text: context.signatureQuote
        ? `"${context.signatureQuote}"`
        : `"${vocab.opener} -- ${vocab.connector} find the answer together."`,
      reason: context.signatureQuote
        ? `Uses ${hero}'s own authored signature quote -- Canon-derived, not a generic inspirational line.`
        : `Built from the "${tone}" tone's vocabulary, since no signature quote is authored yet.`,
    },
  ];

  return raw.map(({ direction, text, reason }) => ({
    id: nextSuggestionId(),
    direction,
    directionLabel: DIRECTION_LABEL[direction],
    text,
    origin: "canon",
    reason,
  }));
}

/** Wraps a real `generateAiDraft()` result as a `DialogueIdea`.
 * Slotted into "natural" -- genuinely natural-sounding conversational
 * flow (as opposed to a templated line built from governed
 * vocabulary) is the one direction a fixed template can't do as
 * convincingly as a real model can, the same reasoning
 * `titleCoPilot.ts`/`openingCoPilot.ts` used to pick their own
 * AI-origin slot. */
export function buildAiDialogueIdea(
  aiText: string,
  context: DialogueContext,
  tone: DialogueTone,
): DialogueIdea {
  return {
    id: nextSuggestionId(),
    direction: "natural",
    directionLabel: DIRECTION_LABEL.natural,
    text: aiText,
    origin: "ai",
    reason: `AI-generated based on ${context.heroName || "your hero"}'s Character DNA and Voice Canon, the "${tone}" tone${
      context.addresseeName ? `, and the scene with ${context.addresseeName}` : ""
    } -- a creative interpretation, not a Canon-derived fact.`,
  };
}

/** Assembles a real `MarginSuggestion` from a `DialogueIdea` -- Task
 * 6's own requirement (reuse `MarginSuggestion`/`MarginNotes`, no
 * second suggestion system). Unlike title/opening, a dialogue
 * suggestion carries `rangeReplace` (targets a substring of
 * `draft.summary`) rather than `proposedSummary` (targets the whole
 * field) -- `selection` is the exact `{start, end}` the writer
 * selected or the panel detected around their cursor. */
export function buildDialogueSuggestion(
  idea: DialogueIdea,
  context: DialogueContext,
  tone: DialogueTone,
  selection: { start: number; end: number },
): MarginSuggestion {
  const meta: MarginSuggestionMeta = {
    origin: idea.origin,
    heroName: context.heroName,
    tone,
    targetAge: context.targetAgeLabel || undefined,
    reason: idea.reason,
    originalValue: context.selectedDialogue,
    suggestedValue: idea.text,
    direction: idea.directionLabel,
    addressee: context.addresseeName || undefined,
  };

  return {
    id: idea.id,
    source: "dialogue",
    title: idea.directionLabel,
    note: idea.text,
    tone: idea.origin === "ai" ? "success" : "info",
    field: "summary",
    rangeReplace: { start: selection.start, end: selection.end, replacement: idea.text },
    meta,
  };
}

/** Task 5's own apply mechanic for a range-scoped suggestion: replace
 * exactly `[start, end)` with `replacement`, leaving every other
 * character the writer wrote untouched. Pure, so both the panel's
 * preview and the real apply path use the identical calculation. */
export function composeRangeReplace(
  manuscript: string,
  start: number,
  end: number,
  replacement: string,
): string {
  const safeStart = Math.max(0, Math.min(start, manuscript.length));
  const safeEnd = Math.max(safeStart, Math.min(end, manuscript.length));
  return manuscript.slice(0, safeStart) + replacement + manuscript.slice(safeEnd);
}

/** Task 1's own trigger condition, the no-selection half: "the
 * cursor is inside dialogue." Scans outward from `cursorIndex` for
 * the nearest enclosing pair of straight or curly double quotes.
 * Returns `null` when the cursor isn't inside any quoted span --
 * an honest "no dialogue here" rather than guessing. Deliberately
 * simple (single-line lookback/lookahead over the whole text, not a
 * real parser) since manuscripts are plain text, not markup. */
export function findDialogueSpan(
  text: string,
  cursorIndex: number,
): { start: number; end: number; text: string } | null {
  const isQuote = (ch: string) => ch === '"' || ch === "“" || ch === "”";

  let openIndex = -1;
  for (let i = Math.min(cursorIndex, text.length) - 1; i >= 0; i -= 1) {
    if (isQuote(text[i])) {
      openIndex = i;
      break;
    }
    // A newline before finding an opening quote means the cursor
    // isn't inside a quoted span on this line.
    if (text[i] === "\n") return null;
  }

  if (openIndex === -1) return null;

  let closeIndex = -1;
  for (let i = cursorIndex; i < text.length; i += 1) {
    if (isQuote(text[i])) {
      closeIndex = i;
      break;
    }
    if (text[i] === "\n") return null;
  }

  if (closeIndex === -1) return null;

  const start = openIndex;
  const end = closeIndex + 1;
  return { start, end, text: text.slice(start, end) };
}
