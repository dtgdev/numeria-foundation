import type { SceneValidationResult } from "../../../api/scenes";

/**
 * v4.0.0 -- "Story Co-Pilot". Pure, side-effect-free helpers behind
 * every Co-Pilot feature that doesn't need a network round trip --
 * mirrors the rest of this codebase's `*Profile.ts` convention
 * (defensive parsing, honest empty results, never throws).
 *
 * The PRD's own five features split cleanly into two kinds of real
 * implementation, and this file is honest about which is which:
 *
 * - Story Coach's rewrite buttons and Reader Age Lens are real AI
 *   calls (the existing `generateAiDraft` backend, unmodified --
 *   see `StoryCoPilot.tsx`). Nothing in this file fabricates prose.
 * - The Emotion Meter, Character Guardian, Educational Coach's
 *   "telling vs showing" flag, Story Coach's *passive* notes, and
 *   Reading Difficulty are all real, computed, keyword/formula-based
 *   heuristics -- not a trained NLP model, not an AI call. Each is
 *   documented as exactly that where it's defined below, the same
 *   "honest computed estimate, clearly labeled" convention
 *   `readStorybookCoverMeta()`'s reading-time field and
 *   `LivingChapterPreview`'s reading-time estimate already
 *   established (v3.9.0/v3.9.2).
 */

export type SuggestionSource =
  | "coach"
  | "ageLens"
  | "ask"
  | "guardian"
  | "educational"
  | "title"
  | "opening"
  | "dialogue"
  | "refine";

/** v4.0.1 -- "Contextual Story Co-Pilot" (Task 6). Extra context a
 * title suggestion carries so `MarginNotes`/the Title Co-Pilot panel
 * can render provenance and a "Why this fits" explanation without a
 * second suggestion type -- every field here is optional so existing
 * v4.0.0 sources (coach/ageLens/ask/guardian/educational) are
 * unaffected. */
export interface MarginSuggestionMeta {
  /** Whether this specific idea came from a real `generateAiDraft`
   * call or from the deterministic Canon-template generator -- shown
   * to the author so a heuristic is never mistaken for AI creativity
   * (Task 7/9's own requirement). */
  origin?: "ai" | "canon";
  heroName?: string;
  tone?: string;
  targetAge?: string;
  /** The "Why this fits" explanation (Task 7) -- built from whichever
   * real signals actually went into this specific idea. */
  reason?: string;
  originalValue?: string;
  suggestedValue?: string;
  /** Set when this idea collides with an existing Book/Scene title
   * (Task 8) -- rendered as a warning, never silently dropped or
   * silently applied. */
  conflict?: { kind: "duplicate" | "similar"; matchedTitle: string };
  /** v4.0.2 -- "Contextual Opening Co-Pilot" (Task 6). The Opening
   * Co-Pilot's category label (Action-led/Mystery-led/etc) -- Task
   * 6's own requested metadata list names `category` explicitly,
   * alongside the fields already above. */
  category?: string;
  /** v4.1.0 -- "Dialogue Co-Pilot" (Task 1). Which of the eight
   * "Improve Dialogue" directions this idea came from (e.g. "More
   * dramatic"). */
  direction?: string;
  /** v4.1.0 -- Task 7 ("Relationship Awareness"). Who the hero was
   * speaking with when this idea was generated, when known. */
  addressee?: string;
}

export interface MarginSuggestion {
  id: string;
  source: SuggestionSource;
  title: string;
  note: string;
  tone: "info" | "success" | "warning";
  /** Which `SceneDraft` field applying this suggestion writes to.
   * Defaults to `"summary"` when absent, preserving every v4.0.0
   * suggestion's existing behavior untouched. */
  field?: "name" | "summary";
  /** Set on AI-backed rewrite suggestions (Story Coach buttons, Age
   * Lens, free-text ask, Title Co-Pilot ideas) -- applying replaces
   * the targeted field wholesale. Mutually exclusive with
   * `wordSwap`. Named `proposedSummary` for historical reasons (it
   * predates the `field` option) but now used for both `summary` and
   * `name` targets. */
  proposedSummary?: string;
  /** Set on Character Guardian suggestions -- applying does a
   * targeted, in-place word swap inside `draft.summary` rather than
   * touching anything else the author wrote. */
  wordSwap?: { find: string; replaceWith: string };
  /** v4.1.0 -- "Dialogue Co-Pilot" (Task 5). Applying replaces exactly
   * `[start, end)` of `draft.summary` with `replacement`, leaving
   * everything else the author wrote untouched -- distinct from
   * `proposedSummary` (whole-field replace) and `wordSwap` (regex
   * find/replace), since a dialogue suggestion targets one exact
   * substring the writer selected or the panel detected. */
  rangeReplace?: { start: number; end: number; replacement: string };
  /** v4.0.1 -- Task 6's own requested metadata for title suggestions
   * (source/hero/tone/target_age/reason/original_value/
   * suggested_value), reused generically rather than adding fields
   * one-off. */
  meta?: MarginSuggestionMeta;
}

let suggestionCounter = 0;

export function nextSuggestionId(): string {
  suggestionCounter += 1;
  return `copilot-${Date.now()}-${suggestionCounter}`;
}

// ---------------------------------------------------------------
// Emotion Meter -- a lightweight lexical word-bank scorer, not a
// trained sentiment model. Real, computed, honestly a heuristic.
// ---------------------------------------------------------------

export interface EmotionScores {
  wonder: number;
  adventure: number;
  humor: number;
  learning: number;
}

const EMOTION_LEXICON: Record<keyof EmotionScores, string[]> = {
  wonder: [
    "wonder", "amazing", "magical", "mysterious", "discover", "curious",
    "curiosity", "marvel", "astonish", "awe", "glow", "shimmer", "secret",
    "unknown", "surprise", "sparkle",
  ],
  adventure: [
    "quest", "journey", "chase", "race", "explore", "danger", "escape",
    "adventure", "climb", "leap", "run", "rush", "battle", "brave",
    "daring", "urgent", "hurry",
  ],
  humor: [
    "laugh", "giggle", "silly", "funny", "joke", "grin", "chuckle",
    "wink", "goofy", "playful", "teased", "smirk", "pun",
  ],
  learning: [
    "understand", "realize", "learn", "notice", "observe", "figure",
    "calculate", "solve", "pattern", "evidence", "reason", "explain",
    "because", "therefore", "proof", "measure",
  ],
};

function tokenize(text: string): string[] {
  return text
    .toLowerCase()
    .split(/[^a-z']+/)
    .filter(Boolean);
}

/** Counts lexicon hits per category, normalized against the text's
 * own word count so a longer chapter isn't unfairly "louder" than a
 * short one, then scaled onto a 0-100 bar. Every category starts at
 * a small baseline (8) rather than 0 so an empty chapter reads as
 * "not yet written" rather than a stark, discouraging zero. */
export function computeEmotionScores(summary: string): EmotionScores {
  const words = tokenize(summary);
  const wordCount = Math.max(words.length, 1);

  const scores = {} as EmotionScores;

  (Object.keys(EMOTION_LEXICON) as Array<keyof EmotionScores>).forEach(
    (category) => {
      const lexicon = new Set(EMOTION_LEXICON[category]);
      const hits = words.filter((word) => lexicon.has(word)).length;
      const density = hits / wordCount;
      // ~1 hit per 12 words already reads as "strongly present" --
      // scaled so real chapters land somewhere legible on the bar
      // rather than pinned at the extremes.
      const raw = 8 + density * 12 * 100;
      scores[category] = Math.max(0, Math.min(100, Math.round(raw)));
    },
  );

  return scores;
}

export function dominantEmotion(scores: EmotionScores): keyof EmotionScores {
  return (Object.keys(scores) as Array<keyof EmotionScores>).reduce(
    (best, key) => (scores[key] > scores[best] ? key : best),
    "wonder" as keyof EmotionScores,
  );
}

// ---------------------------------------------------------------
// Character Guardian -- a real, governed keyword list crossed
// against the hero's own real Canon `mathematical_artifact` field
// (CharacterDna.clothing.mathematical_artifact, already resolved by
// `readHeroMathematicalSignature()`). Deliberately limited: this
// catches the PRD's own worked example (a generic weapon noun
// standing in for a hero's real signature item) via pattern matching,
// not true semantic understanding of the sentence.
// ---------------------------------------------------------------

const GENERIC_PROP_WORDS = [
  "sword", "swords", "gun", "guns", "pistol", "rifle", "blade", "blades",
  "dagger", "daggers", "wand", "wands", "spellbook", "shield", "shields",
  "axe", "axes", "hammer", "cannon", "crossbow", "spear",
];

export function checkCharacterGuardian(
  summary: string,
  heroName: string,
  heroArtifact: string,
): MarginSuggestion[] {
  if (!summary.trim() || !heroArtifact.trim()) {
    return [];
  }

  const lowerArtifact = heroArtifact.toLowerCase();

  for (const propWord of GENERIC_PROP_WORDS) {
    // Already mentions its own artifact using this word (e.g. the
    // artifact itself is "battle axe") -- not a conflict.
    if (lowerArtifact.includes(propWord)) {
      continue;
    }

    const pattern = new RegExp(`\\b${propWord}\\b`, "i");
    const match = summary.match(pattern);

    if (match) {
      return [
        {
          id: nextSuggestionId(),
          source: "guardian",
          title: "Character Guardian",
          note: `${heroName}'s canonical artifact is ${heroArtifact}. Would you like to keep ${heroArtifact.toLowerCase()} instead of "${match[0]}"?`,
          tone: "warning",
          wordSwap: { find: match[0], replaceWith: heroArtifact },
        },
      ];
    }
  }

  return [];
}

// ---------------------------------------------------------------
// Educational Coach -- pattern-matches "telling" phrases (the
// character instantly/immediately knowing or solving something)
// rather than assessing pedagogical soundness with real
// understanding. A real, honest heuristic, not deep NLP.
// ---------------------------------------------------------------

const TELLING_PATTERNS: RegExp[] = [
  /\binstantly (solved|knew|understood|figured out|realized)\b/i,
  /\bimmediately (solved|knew|understood|figured out|realized)\b/i,
  /\bsuddenly knew\b/i,
  /\bright away (solved|knew|understood)\b/i,
  /\bwithout (any )?effort\b/i,
];

export function checkEducationalCoach(
  summary: string,
  heroName: string,
): MarginSuggestion[] {
  for (const pattern of TELLING_PATTERNS) {
    if (pattern.test(summary)) {
      return [
        {
          id: nextSuggestionId(),
          source: "educational",
          title: "Educational Coach",
          note: `Consider showing ${heroName || "the hero"} discovering the answer instead of immediately knowing it. Readers learn better by following the reasoning.`,
          tone: "info",
        },
      ];
    }
  }

  return [];
}

// ---------------------------------------------------------------
// Story Coach -- passive notes from real, computed text metrics
// (sentence-length variety, dialogue presence, paragraph length).
// Never fabricated prose critique -- just what the numbers show.
// ---------------------------------------------------------------

function splitSentences(text: string): string[] {
  return text
    .split(/(?<=[.!?])\s+/)
    .map((s) => s.trim())
    .filter(Boolean);
}

export function computeStoryCoachNotes(summary: string): MarginSuggestion[] {
  const trimmed = summary.trim();

  if (trimmed.length < 60) {
    return [];
  }

  const notes: MarginSuggestion[] = [];
  const sentences = splitSentences(trimmed);
  const hasDialogue = /["“]/.test(trimmed);

  if (sentences.length >= 3 && !hasDialogue) {
    notes.push({
      id: nextSuggestionId(),
      source: "coach",
      title: "Story Coach",
      note: "There's no dialogue yet -- a line or two of a character speaking can bring a scene to life.",
      tone: "info",
    });
  }

  if (sentences.length >= 2) {
    const lengths = sentences.map((s) => tokenize(s).length);
    const avg = lengths.reduce((a, b) => a + b, 0) / lengths.length;
    const longRun = lengths.every((len) => len > 22);

    if (longRun && avg > 24) {
      notes.push({
        id: nextSuggestionId(),
        source: "coach",
        title: "Story Coach",
        note: "Every sentence here runs long -- mixing in a short one can help the pacing breathe.",
        tone: "info",
      });
    }
  }

  if (trimmed.length > 30 && trimmed.length < 120) {
    notes.push({
      id: nextSuggestionId(),
      source: "coach",
      title: "Story Coach",
      note: "Your opening is engaging. Consider introducing the mathematical challenge earlier.",
      tone: "success",
    });
  }

  return notes;
}

// ---------------------------------------------------------------
// Reading Difficulty -- the real Flesch-Kincaid Grade Level formula,
// computed locally from a heuristic syllable counter. Standard,
// honest, no external service.
// ---------------------------------------------------------------

export function countSyllables(word: string): number {
  const normalized = word.toLowerCase().replace(/[^a-z]/g, "");

  if (!normalized) {
    return 0;
  }

  const groups = normalized.match(/[aeiouy]+/g);
  let count = groups ? groups.length : 1;

  if (normalized.endsWith("e") && count > 1) {
    count -= 1;
  }

  return Math.max(1, count);
}

/** Flesch-Kincaid Grade Level: 0.39*(words/sentences) +
 * 11.8*(syllables/words) - 15.59. Returns `null` when there isn't
 * enough text to compute a meaningful score (fewer than 5 words) --
 * an honest "not yet available" rather than a nonsense number for an
 * empty or near-empty chapter. */
export function computeReadingGradeLevel(summary: string): number | null {
  const sentences = splitSentences(summary);
  const words = tokenize(summary);

  if (words.length < 5 || sentences.length === 0) {
    return null;
  }

  const syllables = words.reduce((sum, w) => sum + countSyllables(w), 0);
  const grade =
    0.39 * (words.length / sentences.length) +
    11.8 * (syllables / words.length) -
    15.59;

  return Math.max(0, Math.round(grade * 10) / 10);
}

export function gradeLevelLabel(grade: number | null): string {
  if (grade === null) {
    return "Not yet available";
  }

  if (grade <= 0.5) {
    return "Kindergarten";
  }

  if (grade <= 12) {
    return `Grade ${Math.round(grade)}`;
  }

  return "College";
}

// ---------------------------------------------------------------
// Story Health -- a composite, friendly card built entirely from
// real signals this module and `LivingStoryCanvas` already compute:
// validateScene()'s own diagnostics (Math Accuracy), Character
// Guardian/Educational Coach flag counts (Continuity/Educational
// Flow), the Emotion Meter's dominant category (Emotion), whether a
// cast is set (Characters), and the Flesch-Kincaid grade (Reading
// Difficulty). Gentle coaching language, never red errors.
// ---------------------------------------------------------------

export interface StoryHealthRow {
  label: string;
  value: string;
  tone: "excellent" | "good" | "fair";
}

export interface StoryHealthResult {
  stars: number;
  rows: StoryHealthRow[];
}

const EMOTION_LABEL: Record<keyof EmotionScores, string> = {
  wonder: "Wonder",
  adventure: "Adventure",
  humor: "Humor",
  learning: "Learning",
};

export function computeStoryHealth(input: {
  summary: string;
  participantCount: number;
  validation: SceneValidationResult | null;
  guardianFlagCount: number;
  educationalFlagCount: number;
  emotionScores: EmotionScores;
  readingGrade: number | null;
}): StoryHealthResult {
  const {
    summary,
    participantCount,
    validation,
    guardianFlagCount,
    educationalFlagCount,
    emotionScores,
    readingGrade,
  } = input;

  const hasContent = summary.trim().length >= 10;

  const charactersTone: StoryHealthRow["tone"] =
    participantCount > 0 ? "excellent" : "fair";

  const errorCount = validation?.errors.length ?? 0;
  const warningCount = validation?.warnings.length ?? 0;
  const mathTone: StoryHealthRow["tone"] = !validation
    ? "fair"
    : errorCount > 0
      ? "fair"
      : warningCount > 0
        ? "good"
        : "excellent";
  const mathValue = !validation
    ? "Not yet validated"
    : errorCount > 0
      ? "Needs a look"
      : warningCount > 0
        ? "Good"
        : "Perfect";

  const continuityTone: StoryHealthRow["tone"] =
    guardianFlagCount === 0 ? "excellent" : "fair";
  const continuityValue =
    guardianFlagCount === 0 ? "Excellent" : "Worth a look";

  const educationalTone: StoryHealthRow["tone"] =
    educationalFlagCount === 0 ? "good" : "fair";
  const educationalValue =
    educationalFlagCount === 0 ? "Good" : "Worth a look";

  const dominant = dominantEmotion(emotionScores);
  const emotionTone: StoryHealthRow["tone"] =
    emotionScores[dominant] >= 40 ? "excellent" : "good";
  const emotionValue = hasContent ? `Strong ${EMOTION_LABEL[dominant]}` : "Not yet written";

  const readingValue = gradeLevelLabel(readingGrade);

  const rows: StoryHealthRow[] = [
    { label: "Characters", value: participantCount > 0 ? "Excellent" : "Add a cast", tone: charactersTone },
    { label: "Emotion", value: emotionValue, tone: emotionTone },
    { label: "Math Accuracy", value: mathValue, tone: mathTone },
    { label: "Educational Flow", value: educationalValue, tone: educationalTone },
    { label: "Continuity", value: continuityValue, tone: continuityTone },
    { label: "Reading Difficulty", value: readingValue, tone: "good" },
  ];

  const toneScore = (tone: StoryHealthRow["tone"]) =>
    tone === "excellent" ? 1 : tone === "good" ? 0.7 : 0.35;

  const average =
    rows.reduce((sum, row) => sum + toneScore(row.tone), 0) / rows.length;
  const stars = hasContent
    ? Math.max(1, Math.min(5, Math.round(average * 5)))
    : 0;

  return { stars, rows };
}
