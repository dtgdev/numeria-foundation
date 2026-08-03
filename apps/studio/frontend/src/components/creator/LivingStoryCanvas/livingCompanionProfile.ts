import type { CanonEntity } from "../../../api";
import {
  readStringList,
  readText,
} from "../../../studios/CharacterStudio/characterProfile";
import { NARRATIVE_BEATS } from "../../../studios/StoryStudio/storyProfile";

import type { EmotionScores } from "./copilotProfile";
import { dominantEmotion } from "./copilotProfile";

/**
 * v4.9.0 -- "Living Story Companion". Pure, side-effect-free helpers
 * behind the manuscript-facing panels this release adds -- same
 * "resolve once, render plain data" convention `copilotProfile.ts`
 * and every other `*Profile.ts` in this codebase already follows.
 *
 * The PRD this release scopes from ("the platform knows far more
 * than it is helping the author use") asked for a long list of
 * ambient, book-editor-style companions: a Scene Frame, ambient
 * observations, a Story Energy heartbeat, a Scene Purpose checklist,
 * a Character Presence panel, and a Living Canon Timeline. Every one
 * of them here is computed honestly from real signals this Studio
 * already resolves -- `StoryMathGrounding` (hero/symbol/domain/
 * concept), `computeEmotionScores()` (v4.0.0's lexicon scorer), and
 * real Scene entities' own `participants`/`narrative_beat` fields --
 * never a fabricated number or an invented future event. Three PRD
 * ideas are deliberately NOT here: Reader Reaction Simulation (claims
 * about how a specific age group would react need real testing, not
 * a heuristic guess -- see the release doc's "Declined, with
 * reasons"), the Mathematical Discovery Meter's staged unlock (needs
 * a full per-concept discovery-stage taxonomy authored into Canon,
 * out of scope for a UI pass), and the Cinematic Scene Board /
 * upgraded AI Director (both need new authored metadata or a new AI
 * prompt design, each a release of their own).
 */

// ---------------------------------------------------------------
// Scene Frame -- replaces the blank "Chapter N" header the PRD
// specifically calls out with a real, computed Goal / Math /
// Emotion summary of the chapter about to be written.
// ---------------------------------------------------------------

export interface SceneFrame {
  sceneLabel: string;
  goalLabel: string;
  mathLabel: string;
  emotionLabel: string;
  emotionGlyph: string;
}

const EMOTION_META: Record<
  keyof EmotionScores,
  { label: string; glyph: string }
> = {
  wonder: { label: "Wonder", glyph: "✨" },
  adventure: { label: "Adventure", glyph: "🧭" },
  humor: { label: "Humor", glyph: "😄" },
  learning: { label: "Learning", glyph: "🔍" },
};

export function computeSceneFrame(input: {
  chapterLabel: string;
  conceptName: string;
  symbol: string;
  domain: string;
  emotionScores: EmotionScores;
}): SceneFrame {
  const { chapterLabel, conceptName, symbol, domain, emotionScores } = input;

  const subject = conceptName || symbol || domain;
  const goalLabel = subject
    ? `Introduce ${subject}`
    : "Begin the chapter";

  const mathLabel = domain || symbol || "Not yet linked";

  const dominant = dominantEmotion(emotionScores);
  const meta = EMOTION_META[dominant];

  return {
    sceneLabel: chapterLabel,
    goalLabel,
    mathLabel,
    emotionLabel: meta.label,
    emotionGlyph: meta.glyph,
  };
}

// ---------------------------------------------------------------
// Scene Purpose checklist -- real, computed presence checks against
// the manuscript's own text, not an author-ticked to-do list. Every
// goal is parametrized off the real grounding subject and hero name
// rather than a hardcoded "Vector"/"Direction" worked example.
// ---------------------------------------------------------------

export interface ScenePurposeGoal {
  label: string;
  achieved: boolean;
}

const CURIOSITY_WORDS = [
  "wonder", "curious", "curiosity", "mystery", "mysterious", "discover",
  "strange", "unknown", "secret", "surprise",
];

const TENSION_WORDS = [
  "but", "however", "danger", "problem", "stuck", "worried", "afraid",
  "trouble", "lost", "wrong", "couldn't", "can't", "difficult", "chase",
];

function containsAnyWord(text: string, words: string[]): boolean {
  const lower = text.toLowerCase();
  return words.some((word) => new RegExp(`\\b${word}\\b`, "i").test(lower));
}

function containsSubstring(text: string, needle: string): boolean {
  if (!needle.trim()) return false;
  return text.toLowerCase().includes(needle.trim().toLowerCase());
}

export function computeScenePurposeChecklist(input: {
  summary: string;
  heroName: string;
  conceptName: string;
  symbol: string;
  domain: string;
}): ScenePurposeGoal[] {
  const { summary, heroName, conceptName, symbol, domain } = input;
  const subject = conceptName || symbol || domain;
  const hasContent = summary.trim().length >= 10;

  const goals: ScenePurposeGoal[] = [];

  goals.push({
    label: subject ? `Introduce ${subject}` : "Introduce the mathematical idea",
    achieved:
      hasContent &&
      Boolean(subject) &&
      (containsSubstring(summary, subject) ||
        (Boolean(symbol) && containsSubstring(summary, symbol)) ||
        (Boolean(domain) && containsSubstring(summary, domain))),
  });

  goals.push({
    label: "Build curiosity",
    achieved: hasContent && containsAnyWord(summary, CURIOSITY_WORDS),
  });

  goals.push({
    label: heroName ? `Show ${heroName} in action` : "Show the hero in action",
    achieved:
      hasContent &&
      Boolean(heroName) &&
      containsSubstring(summary, heroName) &&
      summary.trim().length >= 40,
  });

  goals.push({
    label: "Add a moment of tension",
    achieved: hasContent && containsAnyWord(summary, TENSION_WORDS),
  });

  return goals;
}

// ---------------------------------------------------------------
// Ambient observations -- quiet, non-actionable notices distinct
// from Story Coach's `MarginSuggestion` cards (which always carry an
// Apply/Edit First/Ignore action). These never propose a rewrite;
// they only name what the numbers already computed elsewhere in this
// Canvas (grounding, emotion scores, word count) show is still
// missing, so the author can decide for themselves whether to act.
// ---------------------------------------------------------------

export interface AmbientObservation {
  id: string;
  text: string;
}

function wordCount(text: string): number {
  return text.trim().split(/\s+/).filter(Boolean).length;
}

export function computeAmbientObservations(input: {
  summary: string;
  heroName: string;
  heroArtifact: string;
  conceptName: string;
}): AmbientObservation[] {
  const { summary, heroName, heroArtifact, conceptName } = input;
  const trimmed = summary.trim();
  const observations: AmbientObservation[] = [];

  if (trimmed.length === 0) {
    return observations;
  }

  const words = wordCount(trimmed);

  if (
    heroName &&
    heroArtifact &&
    trimmed.length > 150 &&
    !containsSubstring(trimmed, heroArtifact)
  ) {
    observations.push({
      id: "artifact-unused",
      text: `${heroName} hasn't used the ${heroArtifact.toLowerCase()} yet.`,
    });
  }

  if (!conceptName && trimmed.length > 80) {
    observations.push({
      id: "concept-missing",
      text: "No mathematical concept is linked to this chapter yet.",
    });
  }

  if (trimmed.length > 220 && !containsAnyWord(trimmed, TENSION_WORDS)) {
    observations.push({
      id: "no-conflict",
      text: "There's no conflict or challenge yet -- what's standing in the way?",
    });
  }

  if (words > 550) {
    observations.push({
      id: "scene-long",
      text: "This scene is getting long -- readers may lose momentum around here.",
    });
  }

  return observations.slice(0, 3);
}

// ---------------------------------------------------------------
// Story Energy -- a single composite "heartbeat" gauge, honestly
// labeled as a computed estimate (same discipline as the Emotion
// Meter and Reading Difficulty scorers), built from three real,
// already-available signals: how much of the four Emotion Meter
// categories are present, whether dialogue exists, and whether
// sentence length varies (the same pacing signal Story Coach's own
// passive notes already use).
// ---------------------------------------------------------------

export interface StoryEnergyResult {
  score: number;
  label: string;
}

function splitSentences(text: string): string[] {
  return text
    .split(/(?<=[.!?])\s+/)
    .map((s) => s.trim())
    .filter(Boolean);
}

export function computeStoryEnergy(
  summary: string,
  emotionScores: EmotionScores,
): StoryEnergyResult {
  const trimmed = summary.trim();

  if (trimmed.length < 10) {
    return { score: 0, label: "Not yet begun" };
  }

  const emotionAverage =
    (emotionScores.wonder +
      emotionScores.adventure +
      emotionScores.humor +
      emotionScores.learning) /
    4;

  const hasDialogue = /["“]/.test(trimmed);
  const dialogueBonus = hasDialogue ? 18 : 0;

  const sentences = splitSentences(trimmed);
  let varietyBonus = 0;
  if (sentences.length >= 2) {
    const lengths = sentences.map((s) => s.split(/\s+/).filter(Boolean).length);
    const shortest = Math.min(...lengths);
    const longest = Math.max(...lengths);
    varietyBonus = longest - shortest >= 6 ? 12 : 4;
  }

  const score = Math.max(
    5,
    Math.min(100, Math.round(emotionAverage * 0.7 + dialogueBonus + varietyBonus)),
  );

  const label =
    score >= 70
      ? "Pulsing"
      : score >= 40
        ? "Steady"
        : score >= 15
          ? "Quiet"
          : "Just waking up";

  return { score, label };
}

// ---------------------------------------------------------------
// Character Presence -- the hero's real current state, read from
// the same `HeroMathematicalSignature`/`PowerSummary`/
// `CharacterBond`/`signature_quote` data this Studio's Character
// Appearance and Hero Command Deck surfaces already resolve, cross-
// referenced against the manuscript's own text via honest substring
// presence -- the same technique Character Guardian already uses to
// detect whether the hero's real artifact was mentioned.
// ---------------------------------------------------------------

export interface CharacterPresenceResult {
  emotionLabel: string;
  emotionGlyph: string;
  statusLines: string[];
  unusedElements: string[];
}

export function computeCharacterPresence(input: {
  summary: string;
  heroName: string;
  emotionScores: EmotionScores;
  heroArtifact: string;
  domain: string;
  signatureQuote: string;
  powerHeadline: string;
  companionName: string;
}): CharacterPresenceResult {
  const {
    summary,
    emotionScores,
    heroArtifact,
    domain,
    signatureQuote,
    powerHeadline,
    companionName,
  } = input;

  const dominant = dominantEmotion(emotionScores);
  const meta = EMOTION_META[dominant];

  const statusLines: string[] = [];

  if (heroArtifact && containsSubstring(summary, heroArtifact)) {
    statusLines.push(`Holding the ${heroArtifact}`);
  }

  if (domain && containsSubstring(summary, domain)) {
    statusLines.push(`Thinking about ${domain.toLowerCase()}`);
  }

  const unusedElements: string[] = [];

  if (signatureQuote && !containsSubstring(summary, signatureQuote)) {
    unusedElements.push("Signature Quote");
  }

  if (powerHeadline && !containsSubstring(summary, powerHeadline)) {
    unusedElements.push("Mathematical Power");
  }

  if (companionName && !containsSubstring(summary, companionName)) {
    unusedElements.push("Companion");
  }

  if (heroArtifact && !containsSubstring(summary, heroArtifact)) {
    unusedElements.push(heroArtifact);
  }

  return {
    emotionLabel: meta.label,
    emotionGlyph: meta.glyph,
    statusLines,
    unusedElements,
  };
}

// ---------------------------------------------------------------
// Living Canon Timeline -- Yesterday / Today / Tomorrow, built from
// real prior Scene entities in this same Book that this hero
// actually appears in (via `participants`, the same plain id-array
// field `SceneDraft.participants` itself writes to) and their real
// authored `narrative_beat`. "Tomorrow" is deliberately never
// fabricated: this Foundation has no way to know what a not-yet-
// written future scene will be about, so it says exactly that,
// rather than inventing a next encounter the way the PRD's own
// worked example ("Meets Captain Chain Rule") does.
// ---------------------------------------------------------------

export interface CanonTimelineResult {
  yesterday: string | null;
  today: string;
  tomorrow: string;
}

const NARRATIVE_BEAT_LABEL_BY_KEY: Record<string, string> = Object.fromEntries(
  NARRATIVE_BEATS.map((beat) => [beat.key, beat.label]),
);

export function computeCanonTimeline(input: {
  bookId: string | null;
  characterId: string;
  entities: CanonEntity[];
  chapterLabel: string;
  todayGoalLabel: string;
}): CanonTimelineResult {
  const { bookId, characterId, entities, chapterLabel, todayGoalLabel } = input;

  let yesterday: string | null = null;

  if (bookId && characterId) {
    const priorScenes = entities
      .filter((entity) => entity.type === "Scene")
      .filter((entity) => {
        const book = entity.data.book;
        const id =
          book && typeof book === "object"
            ? (book as { id?: unknown }).id
            : undefined;
        return id === bookId;
      })
      .filter((entity) => readStringList(entity, "participants").includes(characterId))
      .map((entity) => ({
        entity,
        beat: readText(entity, "narrative_beat", ""),
      }))
      .filter((row) => row.beat)
      .sort((a, b) => a.entity.id.localeCompare(b.entity.id));

    const last = priorScenes[priorScenes.length - 1];
    if (last) {
      const beatLabel = NARRATIVE_BEAT_LABEL_BY_KEY[last.beat] ?? last.beat;
      yesterday = `${last.entity.name} -- ${beatLabel}`;
    }
  }

  const today = `${chapterLabel} -- ${todayGoalLabel}`;

  return {
    yesterday,
    today,
    tomorrow: "Not yet written",
  };
}
