import type { MarginSuggestion, MarginSuggestionMeta } from "./copilotProfile";
import { nextSuggestionId } from "./copilotProfile";
import type { TitleTone } from "./titleCoPilot";
import { TITLE_TONES } from "./titleCoPilot";

/**
 * v4.0.2 -- "Contextual Opening Co-Pilot". Sibling to `titleCoPilot.ts`,
 * same conventions: pure, side-effect-free helpers, honest about
 * which idea came from a real AI call versus a deterministic
 * template. Reuses `titleCoPilot.ts`'s own `TITLE_TONES`/`TitleTone`
 * rather than inventing a second tone vocabulary -- one Co-Pilot
 * "voice" across both fields.
 *
 * Task 8 asks for five named fallback template patterns; Task 3 asks
 * for six *required* categories (Action-led, Mystery-led,
 * Dialogue-led, Setting-led, Character-led,
 * Mathematical-discovery-led). Exactly the same reconciliation
 * `titleCoPilot.ts` already used for Title Co-Pilot: the five PRD
 * patterns become five of the six category generators, plus one more
 * (Character-led) to reach six -- so the deterministic fallback set
 * and the "six balanced categories" experience are the same set.
 */

export const OPENING_TONES = TITLE_TONES;

export type OpeningTone = TitleTone;

export type OpeningCategory =
  | "action-led"
  | "mystery-led"
  | "dialogue-led"
  | "setting-led"
  | "character-led"
  | "math-discovery-led";

export interface OpeningContext {
  heroName: string;
  heroTitle: string;
  mathematicalDomain: string;
  mathematicalSymbol: string;
  signatureQuote: string;
  signatureArtifact: string;
  bookTitle: string;
  chapterTitle: string;
  chapterNumber: number;
  targetAgeLabel: string;
  mathematicalTopic: string;
  learningGoalLabel: string;
  participantNames: string[];
  relationshipNames: string[];
  locationName: string;
  /** The manuscript as it currently stands -- used both to detect an
   * empty/placeholder opening (Task 9) and, when non-empty, passed
   * to the real AI call as continuity context (Task 4). */
  manuscriptText: string;
  /** Task 4, Task 7's "continuity with a prior scene" -- the most
   * recently authored Scene in this same Book, when one exists.
   * Empty string when this is the Book's first chapter. */
  priorSceneSummary: string;
}

export interface OpeningIdea {
  id: string;
  category: OpeningCategory;
  categoryLabel: string;
  text: string;
  origin: "ai" | "canon";
  reason: string;
}

const CATEGORY_LABEL: Record<OpeningCategory, string> = {
  "action-led": "Action-led",
  "mystery-led": "Mystery-led",
  "dialogue-led": "Dialogue-led",
  "setting-led": "Setting-led",
  "character-led": "Character-led",
  "math-discovery-led": "Mathematical-discovery-led",
};

interface ToneVocabulary {
  adjective: string;
  verb: string;
  mysteryWord: string;
}

// A small governed vocabulary per tone -- word choices an author can
// predict and recognize, not a language model. Kept independent from
// `titleCoPilot.ts`'s own tone vocabulary since these need to read as
// prose fragments rather than title fragments, but drawn from the
// same six named tones so the Co-Pilot experience feels consistent.
const TONE_VOCAB: Record<OpeningTone, ToneVocabulary> = {
  Adventurous: { adjective: "daring", verb: "raced", mysteryWord: "unknown" },
  Mysterious: { adjective: "quiet", verb: "crept", mysteryWord: "secret" },
  Poetic: { adjective: "gentle", verb: "drifted", mysteryWord: "silence" },
  Playful: { adjective: "curious", verb: "hopped", mysteryWord: "puzzle" },
  "Younger Readers": { adjective: "big", verb: "ran", mysteryWord: "riddle" },
  Cinematic: { adjective: "sweeping", verb: "moved", mysteryWord: "enigma" },
};

function nonEmpty(value: string, fallback: string): string {
  return value.trim() ? value.trim() : fallback;
}

/** Task 9 -- "the manuscript is empty" / "has only a few words" both
 * count as a blank page worth inviting the writer to fill, not just
 * a strictly-zero-length string. */
export function isManuscriptNearEmpty(manuscriptText: string): boolean {
  const words = manuscriptText.trim().split(/\s+/).filter(Boolean);
  return words.length <= 6;
}

// ---------------------------------------------------------------
// Canon-based deterministic generator -- Task 9's own five patterns
// (Action/Mystery/Dialogue/Setting/Mathematical-discovery), extended
// by one more (Character-led) to reach Task 4's six categories.
// Every substitution is a real Canon field this Canvas already
// resolves -- nothing here is invented prose.
// ---------------------------------------------------------------

export function generateCanonOpeningIdeas(
  context: OpeningContext,
  tone: OpeningTone,
  variant: number,
): OpeningIdea[] {
  const vocab = TONE_VOCAB[tone];
  const hero = nonEmpty(context.heroName, "the hero");
  const role = nonEmpty(context.heroTitle, "young explorer");
  const artifact = nonEmpty(
    context.signatureArtifact,
    nonEmpty(context.mathematicalSymbol, "the compass"),
  );
  const symbol = nonEmpty(context.mathematicalSymbol, nonEmpty(context.mathematicalDomain, "the stars"));
  const location = nonEmpty(context.locationName, nonEmpty(context.mathematicalDomain, "Numeria"));
  const mathematicalIdea = nonEmpty(
    context.mathematicalTopic || context.learningGoalLabel,
    `a new kind of ${nonEmpty(context.mathematicalDomain, "idea")}`,
  ).replace(/\.$/, "");
  const continuity = context.priorSceneSummary.trim()
    ? ` That morning felt different from the one before.`
    : "";

  const raw: Array<{ category: OpeningCategory; text: string; reason: string }> = [
    {
      category: "action-led",
      text: `${artifact} began to glow before ${hero} understood why.${
        variant % 2 === 1 ? ` ${hero} ${vocab.verb} toward it.` : ""
      }`,
      reason: context.signatureArtifact
        ? `Opens with ${hero}'s canonical artifact (${context.signatureArtifact}) already in motion -- immediate action, no scene-setting delay.`
        : `Opens with immediate movement, built from ${hero}'s name since no signature artifact is authored yet.`,
    },
    {
      category: "mystery-led",
      text: `No one in ${location} had ever seen ${symbol} behave this way -- it felt like a ${vocab.mysteryWord}.${continuity}`,
      reason: context.mathematicalSymbol
        ? `Centers this story's real mathematical symbol (${context.mathematicalSymbol}) as the mystery, anchored in the real location.`
        : `Centers the story's location as the mystery, since no specific symbol is authored yet.`,
    },
    {
      category: "dialogue-led",
      text: pickVariant(
        [
          `"Something has changed," ${hero} said.`,
          `"That's strange," ${hero} said. "It has never done that before."`,
        ],
        variant,
      ),
      reason: `Opens in ${hero}'s own voice -- dialogue-first, no narration needed to establish who's speaking.`,
    },
    {
      category: "setting-led",
      text: `At the ${vocab.adjective} edge of ${location}, ${hero} discovered a path that had not existed yesterday.`,
      reason: context.locationName
        ? `Grounds the opening in this story's real location (${context.locationName}) before introducing ${hero}.`
        : `Grounds the opening in the story's mathematical domain, since no location is set yet.`,
    },
    {
      category: "character-led",
      text: `${hero}${role ? `, ${role.toLowerCase()},` : ""} had a way of noticing what everyone else missed.`,
      reason: `Introduces ${hero} directly by name${
        context.heroTitle ? ` and hero title (${context.heroTitle})` : ""
      } -- a character-first opening rather than an event- or place-first one.`,
    },
    {
      category: "math-discovery-led",
      text: `The day began like any other -- until ${mathematicalIdea} appeared.`,
      reason: `Names this story's real mathematical topic (${mathematicalTopicLabel(context)}) as the inciting moment, without narrating it as a lesson.`,
    },
  ];

  return raw.map(({ category, text, reason }) => ({
    id: nextSuggestionId(),
    category,
    categoryLabel: CATEGORY_LABEL[category],
    text,
    origin: "canon",
    reason,
  }));
}

function mathematicalTopicLabel(context: OpeningContext): string {
  return nonEmpty(context.mathematicalTopic || context.learningGoalLabel, context.mathematicalDomain || "this idea");
}

function pickVariant(options: string[], variant: number): string {
  return options.length > 0 ? options[variant % options.length] : "";
}

/** Wraps a real `generateAiDraft()` result as an `OpeningIdea` -- the
 * one genuinely AI-generated idea per request, honestly labeled
 * `origin: "ai"`. Slotted into "math-discovery-led": weaving a real
 * mathematical theme into prose without sounding instructional
 * (Task 7's own worked example) is exactly the kind of nuanced
 * language work a template can't do honestly, so this is the
 * category swapped for real AI phrasing when the provider is
 * configured. */
export function buildAiOpeningIdea(
  aiText: string,
  context: OpeningContext,
  tone: OpeningTone,
): OpeningIdea {
  return {
    id: nextSuggestionId(),
    category: "math-discovery-led",
    categoryLabel: CATEGORY_LABEL["math-discovery-led"],
    text: aiText,
    origin: "ai",
    reason: `AI-generated based on ${context.heroName || "your hero"}'s story context, the "${tone}" tone${
      context.targetAgeLabel ? `, and ${context.targetAgeLabel.toLowerCase()}` : ""
    } -- a creative interpretation, not a Canon-derived fact.`,
  };
}

/** Assembles a real `MarginSuggestion` from an `OpeningIdea` -- the
 * one and only path an idea ever takes to become a review-able
 * suggestion (Task 6: reuse the existing architecture, no second
 * one). `field: "summary"` since an opening always targets the
 * manuscript, never the title. */
export function buildOpeningSuggestion(
  idea: OpeningIdea,
  context: OpeningContext,
  tone: OpeningTone,
): MarginSuggestion {
  const meta: MarginSuggestionMeta = {
    origin: idea.origin,
    heroName: context.heroName,
    tone,
    targetAge: context.targetAgeLabel || undefined,
    reason: idea.reason,
    originalValue: context.manuscriptText,
    suggestedValue: idea.text,
    category: idea.categoryLabel,
  };

  return {
    id: idea.id,
    source: "opening",
    title: idea.categoryLabel,
    note: idea.text,
    tone: idea.origin === "ai" ? "success" : "info",
    field: "summary",
    proposedSummary: idea.text,
    meta,
  };
}

/** Task 5 -- "Insert Below" composes the opening beneath whatever the
 * writer already has, rather than replacing it. A pure function so
 * the composition rule lives in one place regardless of which caller
 * (the anchored panel's fast path, a future field type) needs it. */
export function composeInsertBelow(currentManuscript: string, openingText: string): string {
  const trimmed = currentManuscript.trimEnd();
  return trimmed ? `${trimmed}\n\n${openingText}` : openingText;
}
