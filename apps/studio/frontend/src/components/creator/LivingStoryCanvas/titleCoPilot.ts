import type { MarginSuggestion, MarginSuggestionMeta } from "./copilotProfile";
import { nextSuggestionId } from "./copilotProfile";

/**
 * v4.0.1 -- "Contextual Story Co-Pilot" (Title Co-Pilot). Pure
 * helpers behind the chapter-title field's Co-Pilot, following this
 * directory's own `copilotProfile.ts` convention: side-effect-free,
 * defensive, and honest about what's a real AI call versus a
 * deterministic template.
 *
 * Task 9 asks for a deterministic Canon-based fallback that works
 * with no AI provider at all, built from five named template
 * patterns. Task 4 asks for six *balanced* categories rather than
 * six variations on one phrase. This file reconciles both by
 * treating Task 9's five patterns as five of the six category
 * generators, plus one more (younger-reader) to reach six -- so the
 * fallback set doubles as the categorized set; nothing about the
 * "six categories" experience depends on the AI provider being
 * configured.
 */

export const TITLE_TONES = [
  "Adventurous",
  "Mysterious",
  "Poetic",
  "Playful",
  "Younger Readers",
  "Cinematic",
] as const;

export type TitleTone = (typeof TITLE_TONES)[number];

export type TitleCategory =
  | "character-led"
  | "adventure-led"
  | "math-approachable"
  | "mystery-led"
  | "poetic"
  | "younger-reader";

export interface TitleContext {
  heroName: string;
  /** Character's own DNA `identity.hero_title` -- stands in for
   * "Role" in Task 9's `{Role}` template; Character entities have no
   * separate plain "role" field of their own. */
  heroTitle: string;
  mathematicalDomain: string;
  mathematicalSymbol: string;
  signatureQuote: string;
  signatureArtifact: string;
  bookTitle: string;
  chapterNumber: number;
  mathematicalTopic: string;
  learningGoalLabel: string;
  manuscriptText: string;
  participantNames: string[];
  relationshipNames: string[];
  locationName: string;
  /** Resolved from the current Book's own `target_age.min`/`max`
   * (the same field `storyProfile.ts` and Artwork Style Studio's
   * audience targeting already use) -- e.g. "Ages 8-10". Empty when
   * the Book hasn't set one yet. The writer never re-enters this. */
  targetAgeLabel: string;
  existingBookTitles: string[];
  existingSceneTitles: string[];
  currentTitle: string;
}

export interface TitleIdea {
  id: string;
  category: TitleCategory;
  categoryLabel: string;
  title: string;
  origin: "ai" | "canon";
  reason: string;
  conflict: { kind: "duplicate" | "similar"; matchedTitle: string } | null;
}

const CATEGORY_LABEL: Record<TitleCategory, string> = {
  "character-led": "Character-led",
  "adventure-led": "Adventure-led",
  "math-approachable": "Mathematical, approachable",
  "mystery-led": "Mystery-led",
  poetic: "Emotional / poetic",
  "younger-reader": "Younger-reader friendly",
};

interface ToneVocabulary {
  adjective: string;
  theme: string;
  verb: string;
  mysteryWord: string;
}

// A small, governed vocabulary per tone -- not a language model,
// just word choices an author can predict and recognize.
const TONE_VOCAB: Record<TitleTone, ToneVocabulary> = {
  Adventurous: { adjective: "Daring", theme: "Quest", verb: "Chased", mysteryWord: "Unknown" },
  Mysterious: { adjective: "Hidden", theme: "Mystery", verb: "Uncovered", mysteryWord: "Secret" },
  Poetic: { adjective: "Quiet", theme: "Journey", verb: "Followed", mysteryWord: "Silence" },
  Playful: { adjective: "Curious", theme: "Adventure", verb: "Discovered", mysteryWord: "Puzzle" },
  "Younger Readers": { adjective: "Big", theme: "Discovery", verb: "Found", mysteryWord: "Riddle" },
  Cinematic: { adjective: "Epic", theme: "Odyssey", verb: "Chased", mysteryWord: "Enigma" },
};

// A small governed hook per mathematical domain, used only for the
// "math-approachable" category -- authored phrasing, not AI
// creativity, and limited to domains this Canon actually uses.
const DOMAIN_APPROACHABLE_HOOK: Record<string, string> = {
  Arithmetic: "Not Just Numbers -- What They Mean",
  Fractions: "Not Just Parts -- How They Fit",
  Decimals: "Not Just Digits -- How Close",
  Algebra: "Not Just Letters -- What's Balanced",
  Geometry: "Not Just Shapes -- How They Hold",
  Trigonometry: "Not Just Angles -- How Far Around",
  Calculus: "Not Just Change -- How Fast",
  Statistics: "Not Just Numbers -- What They Show",
  Probability: "Not Just Chance -- How Likely",
  "Linear Algebra": "Not Just Vectors -- Which Way, How Far",
  "Differential Equations": "Not Just Rates -- Where They Lead",
};

function nonEmpty(value: string, fallback: string): string {
  return value.trim() ? value.trim() : fallback;
}

function pick<T>(list: T[], index: number, fallback: T): T {
  return list.length > 0 ? list[index % list.length] : fallback;
}

// ---------------------------------------------------------------
// Task 8 -- duplicate/near-duplicate detection. A real, computed
// Jaccard word-overlap similarity, not a fabricated "AI thinks these
// are alike" claim.
// ---------------------------------------------------------------

function normalizeTitle(value: string): string {
  return value.toLowerCase().replace(/[^a-z0-9\s]/g, "").trim();
}

function titleSimilarity(a: string, b: string): number {
  const wordsA = new Set(normalizeTitle(a).split(/\s+/).filter(Boolean));
  const wordsB = new Set(normalizeTitle(b).split(/\s+/).filter(Boolean));

  if (wordsA.size === 0 || wordsB.size === 0) {
    return 0;
  }

  let intersection = 0;
  for (const word of wordsA) {
    if (wordsB.has(word)) intersection += 1;
  }

  const union = new Set([...wordsA, ...wordsB]).size;
  return union === 0 ? 0 : intersection / union;
}

export function titleConflict(
  candidate: string,
  existingTitles: string[],
): { kind: "duplicate" | "similar"; matchedTitle: string } | null {
  const normalizedCandidate = normalizeTitle(candidate);

  for (const existing of existingTitles) {
    if (!existing.trim()) continue;

    if (normalizeTitle(existing) === normalizedCandidate) {
      return { kind: "duplicate", matchedTitle: existing };
    }
  }

  for (const existing of existingTitles) {
    if (!existing.trim()) continue;

    if (titleSimilarity(candidate, existing) >= 0.6) {
      return { kind: "similar", matchedTitle: existing };
    }
  }

  return null;
}

// ---------------------------------------------------------------
// Canon-based deterministic generator -- Task 9's own five patterns,
// extended by one more to reach Task 4's six categories. Every
// substitution comes from a real Canon field already resolved by
// `LivingStoryCanvas.tsx` (hero DNA, Book, location, learning goal) --
// nothing here is invented prose.
// ---------------------------------------------------------------

export function generateCanonTitleIdeas(
  context: TitleContext,
  tone: TitleTone,
  variant: number,
): TitleIdea[] {
  const vocab = TONE_VOCAB[tone];
  const hero = nonEmpty(context.heroName, "The Hero");
  const role = nonEmpty(context.heroTitle, "Guardian");
  const artifact = nonEmpty(context.signatureArtifact, nonEmpty(context.mathematicalSymbol, "Compass"));
  const symbol = nonEmpty(context.mathematicalSymbol, nonEmpty(context.mathematicalDomain, "★"));
  const location = nonEmpty(context.locationName, nonEmpty(context.mathematicalDomain, "the Unknown"));
  const storyTheme = nonEmpty(
    context.mathematicalTopic || context.learningGoalLabel,
    `${context.mathematicalDomain || "the"} ${vocab.theme}`,
  ).replace(/\.$/, "");
  const approachableHook =
    DOMAIN_APPROACHABLE_HOOK[context.mathematicalDomain] ||
    `${hero}: The ${vocab.theme} of ${nonEmpty(context.mathematicalDomain, "Numbers")}`;

  const raw: Array<{ category: TitleCategory; title: string; reason: string }> = [
    {
      category: "character-led",
      title: pick(
        [`${hero} and the ${artifact}`, `${hero} and the ${vocab.adjective} ${artifact}`],
        variant,
        `${hero} and the ${artifact}`,
      ),
      reason: context.signatureArtifact
        ? `Uses ${hero}'s canonical artifact (${context.signatureArtifact}) from Character DNA.`
        : `Built from ${hero}'s name -- no signature artifact is authored yet, so a general symbol stands in.`,
    },
    {
      category: "adventure-led",
      title: pick(
        [`The ${role} of ${location}`, `The ${vocab.adjective} ${role} of ${location}`],
        variant,
        `The ${role} of ${location}`,
      ),
      reason: context.locationName
        ? `Combines ${hero}'s hero title with this story's real location (${context.locationName}).`
        : `Combines ${hero}'s hero title with the story's mathematical domain, since no location is set yet.`,
    },
    {
      category: "math-approachable",
      title: approachableHook,
      reason: DOMAIN_APPROACHABLE_HOOK[context.mathematicalDomain]
        ? `A phrase authored for the ${context.mathematicalDomain} domain, kept approachable rather than technical.`
        : `Built from ${hero}'s name and this story's mathematical domain (${context.mathematicalDomain || "not yet set"}).`,
    },
    {
      category: "mystery-led",
      title: pick(
        [`The Mystery of the ${symbol}`, `The ${vocab.mysteryWord} of the ${symbol}`],
        variant,
        `The Mystery of the ${symbol}`,
      ),
      reason: context.mathematicalSymbol
        ? `Centers this story's real mathematical symbol (${context.mathematicalSymbol}).`
        : `Centers the story's mathematical domain, since no specific symbol is authored yet.`,
    },
    {
      category: "poetic",
      title: pick(
        [`${artifact} Beyond the ${location}`, `The One Who ${vocab.verb} the ${storyTheme}`],
        variant,
        `${artifact} Beyond the ${location}`,
      ),
      reason: `A gentler phrasing for the "${tone}" tone, built from ${hero}'s artifact and this story's location.`,
    },
    {
      category: "younger-reader",
      title: pick(
        [`${hero} Finds the ${storyTheme}`, `${hero} and the Big ${vocab.theme}`],
        variant,
        `${hero} Finds the ${storyTheme}`,
      ),
      reason: `Short and direct -- ${hero}'s name plus this story's own topic, phrased for younger readers.`,
    },
  ];

  return raw.map(({ category, title, reason }) => ({
    id: nextSuggestionId(),
    category,
    categoryLabel: CATEGORY_LABEL[category],
    title,
    origin: "canon",
    reason,
    conflict: titleConflict(title, [
      ...context.existingBookTitles,
      ...context.existingSceneTitles,
    ]),
  }));
}

/** Wraps a real `generateAiDraft()` result's `.draft.name` as a
 * `TitleIdea` -- the one genuinely AI-generated idea per request,
 * honestly labeled `origin: "ai"`. Never fabricates a reason beyond
 * what the call actually did. */
export function buildAiTitleIdea(
  aiTitle: string,
  context: TitleContext,
  tone: TitleTone,
): TitleIdea {
  return {
    id: nextSuggestionId(),
    category: "poetic",
    categoryLabel: CATEGORY_LABEL.poetic,
    title: aiTitle,
    origin: "ai",
    reason: `AI-generated based on ${context.heroName || "your hero"}'s story context, the "${tone}" tone${
      context.targetAgeLabel ? `, and ${context.targetAgeLabel.toLowerCase()}` : ""
    } -- a creative interpretation, not a Canon-derived fact.`,
    conflict: titleConflict(aiTitle, [
      ...context.existingBookTitles,
      ...context.existingSceneTitles,
    ]),
  };
}

/** Assembles a real `MarginSuggestion` from a `TitleIdea` -- the one
 * and only path an idea ever takes to become a review-able
 * suggestion (Task 6: no second suggestion architecture). */
export function buildTitleSuggestion(
  idea: TitleIdea,
  context: TitleContext,
  tone: TitleTone,
): MarginSuggestion {
  const meta: MarginSuggestionMeta = {
    origin: idea.origin,
    heroName: context.heroName,
    tone,
    targetAge: context.targetAgeLabel || undefined,
    reason: idea.reason,
    originalValue: context.currentTitle,
    suggestedValue: idea.title,
    conflict: idea.conflict ?? undefined,
  };

  return {
    id: idea.id,
    source: "title",
    title: idea.categoryLabel,
    note: idea.conflict
      ? `${idea.title} -- similar to an existing ${idea.conflict.kind === "duplicate" ? "title" : "Book/Scene title"} ("${idea.conflict.matchedTitle}").`
      : idea.title,
    tone: idea.conflict ? "warning" : idea.origin === "ai" ? "success" : "info",
    field: "name",
    proposedSummary: idea.title,
    meta,
  };
}
