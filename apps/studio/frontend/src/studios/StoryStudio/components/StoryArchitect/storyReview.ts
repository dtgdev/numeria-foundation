import type { StoryArchitectSceneDraft } from "../../../../api/storyArchitect";
import {
  computeReadingGradeLevel,
  gradeLevelLabel,
} from "../../../../components/creator/LivingStoryCanvas/copilotProfile";
import { wordCount } from "./storyJourney";

/** v4.16.0 -- "AI Story Review & Refinement Studio". The PRD's
 * complaint: after "Approve Blueprint & Create Story," the author
 * never actually saw what the AI produced -- "the AI disappears."
 * Its fix: an "AI writes First Draft -> Story Review Studio -> Approve
 * Story -> Guided Scene Journey" step, inserted between Blueprint
 * (scene planning, already real) and the per-scene Write/Review/
 * Approved journey v4.11.0/v4.15.0 already built.
 *
 * Reconciling the PRD with what this app already ships: v4.11.0-
 * v4.15.0 already gave every scene a real Write/Review/Approved
 * lifecycle with a full-manuscript read-through (`StoryPreview`) and
 * an end-of-book celebration -- none of that is the gap. The actual
 * gap is narrower and exactly what the PRD's own complaint describes:
 * there was no way to have the AI draft the *whole* manuscript in one
 * pass and read it end-to-end, formatted, before diving into
 * scene-by-scene writing. This module is the honest, deterministic
 * half of that gap -- manuscript assembly, review scoring, and
 * book-level consistency -- kept separate from the real
 * `generateAiDraft()` calls (AI first-draft generation, selection
 * rewrites, and the optional Editor's Note), which stay in
 * `StoryReviewStudio.tsx` itself, mirroring `writeCoPilot.ts`'s own
 * split between pure brief-builders (here) and the component that
 * actually calls the API.
 *
 * Every score below is a real, inspectable percentage computed from
 * the blueprint's own fields -- never an AI-fabricated number. This
 * directly satisfies the PRD's own explicit requirement for the AI
 * Review Panel: "Not fake. Grounded in deterministic review plus AI
 * commentary." The one deliberately declined metric is the PRD's
 * literal "Math Accuracy: 100%" -- there is no honest, deterministic
 * way to verify a prose scene's mathematical *correctness* from text
 * alone, so this ships as "Concept Grounding" (whether the book's
 * real mathematical concept actually shows up in the prose) instead
 * of a fabricated accuracy claim. See STORY_ARCHITECT.md's v4.16.0
 * section for the full Declined list. */

// ---------------------------------------------------------------------
// Manuscript assembly -- the title page + Chapter N sections the
// Review Studio reads top to bottom. Pure reshaping of real scene
// fields; nothing invented.
// ---------------------------------------------------------------------

export interface ManuscriptChapter {
  index: number;
  chapterNumber: number;
  title: string;
  text: string;
  hasDraft: boolean;
  paragraphs: string[];
  wordCount: number;
}

function splitParagraphs(text: string): string[] {
  return text
    .split(/\n{2,}|\n/)
    .map((line) => line.trim())
    .filter((line) => line.length > 0);
}

/** A scene without manuscript prose yet falls back to its `summary`
 * so the chapter is never blank -- clearly marked `hasDraft: false`
 * so the Review Studio can visually distinguish "the AI/author wrote
 * this" from "this is still just the Blueprint synopsis." */
export function buildManuscript(scenes: StoryArchitectSceneDraft[]): ManuscriptChapter[] {
  return scenes.map((scene, index) => {
    const hasDraft = scene.draft.trim().length > 0;
    const text = hasDraft ? scene.draft.trim() : scene.summary.trim();

    return {
      index,
      chapterNumber: index + 1,
      title: scene.title || `Scene ${index + 1}`,
      text,
      hasDraft,
      paragraphs: splitParagraphs(text),
      wordCount: wordCount(text),
    };
  });
}

export function manuscriptTotalWords(chapters: ManuscriptChapter[]): number {
  return chapters.reduce((sum, chapter) => sum + chapter.wordCount, 0);
}

export function scenesNeedingFirstDraft(scenes: StoryArchitectSceneDraft[]): number[] {
  return scenes
    .map((scene, index) => ({ scene, index }))
    .filter(({ scene }) => scene.draft.trim().length === 0)
    .map(({ index }) => index);
}

/** Chapters with real, authored/AI-written manuscript prose --
 * distinct from `scenesNeedingFirstDraft()`'s complement because a
 * whole-story refinement (v4.17.0) should only ever touch prose that
 * exists, never quietly "expand" a bare structural synopsis into a
 * rewrite the author never asked for. */
export function scenesWithDraft(scenes: StoryArchitectSceneDraft[]): number[] {
  return scenes
    .map((scene, index) => ({ scene, index }))
    .filter(({ scene }) => scene.draft.trim().length > 0)
    .map(({ index }) => index);
}

/** The Flesch-Kincaid grade averaged across every chapter with real
 * text -- the same computation `computeStoryReviewScores()`'s
 * Vocabulary/Age Fit metric already did inline, pulled out so the
 * v4.17.0 Audience Control Bar's "Reading level" readout and the
 * Refinement queue's before/after impact stats can reuse the exact
 * same number instead of a second, possibly-drifting copy. */
export function computeAverageReadingGrade(chapters: ManuscriptChapter[]): number | null {
  const grades = chapters
    .filter((chapter) => chapter.text.trim().length > 0)
    .map((chapter) => computeReadingGradeLevel(chapter.text))
    .filter((grade): grade is number => grade !== null);

  return grades.length > 0 ? grades.reduce((sum, grade) => sum + grade, 0) / grades.length : null;
}

// ---------------------------------------------------------------------
// AI Review Panel -- every metric below is a real percentage over the
// blueprint's own scenes, computed the same "count what's actually
// true, divide by total" way `computeBlueprintProgress()` already
// does for the Blueprint Health checklist.
// ---------------------------------------------------------------------

export interface ReviewMetric {
  key: string;
  label: string;
  percent: number;
  detail: string;
}

export interface StoryReviewScores {
  overall: number;
  metrics: ReviewMetric[];
}

function percentOf(count: number, total: number): number {
  return total === 0 ? 0 : Math.round((count / total) * 100);
}

function mentions(haystack: string, needle: string): boolean {
  const trimmedNeedle = needle.trim().toLowerCase();
  if (!trimmedNeedle) return false;
  return haystack.toLowerCase().includes(trimmedNeedle);
}

export interface StoryReviewContext {
  heroId: string;
  heroName: string;
  conceptName: string;
  learningGoal: string;
  targetAgeMin: number;
  targetAgeMax: number;
}

export function computeStoryReviewScores(
  scenes: StoryArchitectSceneDraft[],
  context: StoryReviewContext,
): StoryReviewScores {
  const total = scenes.length;

  if (total === 0) {
    return { overall: 0, metrics: [] };
  }

  const chapters = buildManuscript(scenes);

  // Character Consistency -- the Hero is either an explicit
  // participant (always true, per buildPublishScenes) or genuinely
  // named in the scene's own prose/summary.
  const heroPresentCount = scenes.filter((scene, index) =>
    mentions(chapters[index].text, context.heroName) || scene.characters.includes(context.heroId),
  ).length;

  // Educational Quality -- an educational purpose is set, and either
  // that purpose or the scene's own prose references the book's
  // stated learning goal in some real, checkable way (word overlap,
  // not vibes).
  const learningGoalWords = context.learningGoal
    .toLowerCase()
    .split(/\W+/)
    .filter((word) => word.length > 4);
  const educationalQualityCount = scenes.filter((scene, index) => {
    if (!scene.educational_purpose.trim()) return false;
    if (learningGoalWords.length === 0) return true;
    const haystack = `${scene.educational_purpose} ${chapters[index].text}`.toLowerCase();
    return learningGoalWords.some((word) => haystack.includes(word));
  }).length;

  // Concept Grounding -- honestly renamed from the PRD's "Math
  // Accuracy": this checks whether the book's real mathematical
  // concept actually appears in the scene, never whether the math
  // itself is correct (unverifiable from prose text alone).
  const conceptGroundingCount = scenes.filter((scene, index) =>
    mentions(chapters[index].text, context.conceptName) ||
    mentions(scene.educational_purpose, context.conceptName),
  ).length;

  // Emotional Arc Coverage -- every scene has a stated emotion.
  const emotionCount = scenes.filter((scene) => Boolean(scene.emotion && scene.emotion.trim())).length;

  // Vocabulary / Age Fit -- Flesch-Kincaid grade level (already used
  // for Review-stage coaching notes) compared against the target
  // age's rough expected US grade band (age - 5, the standard US
  // school-entry offset), scored down for how far off it lands.
  const averageGrade = computeAverageReadingGrade(chapters);
  const expectedGrade = (context.targetAgeMin + context.targetAgeMax) / 2 - 5;
  const vocabularyPercent =
    averageGrade === null
      ? 0
      : Math.max(0, Math.round(100 - Math.abs(averageGrade - expectedGrade) * 12));

  const metrics: ReviewMetric[] = [
    {
      key: "educational_quality",
      label: "Educational Quality",
      percent: percentOf(educationalQualityCount, total),
      detail: `${educationalQualityCount}/${total} scenes teach toward "${context.learningGoal || "the learning goal"}"`,
    },
    {
      key: "character_consistency",
      label: "Character Consistency",
      percent: percentOf(heroPresentCount, total),
      detail: `${context.heroName || "The hero"} appears in ${heroPresentCount}/${total} scenes`,
    },
    {
      key: "emotional_arc",
      label: "Emotional Arc Coverage",
      percent: percentOf(emotionCount, total),
      detail: `${emotionCount}/${total} scenes have a stated emotional beat`,
    },
    {
      key: "vocabulary_fit",
      label: "Vocabulary / Age Fit",
      percent: vocabularyPercent,
      detail:
        averageGrade === null
          ? "Not enough written prose yet to estimate reading level"
          : `Estimated ${gradeLevelLabel(averageGrade)} reading level for ages ${context.targetAgeMin}-${context.targetAgeMax}`,
    },
    {
      key: "concept_grounding",
      label: "Concept Grounding",
      percent: percentOf(conceptGroundingCount, total),
      detail: `${context.conceptName || "The mathematical concept"} shows up in ${conceptGroundingCount}/${total} scenes -- not a math-correctness check`,
    },
  ];

  const overall = Math.round(
    metrics.reduce((sum, metric) => sum + metric.percent, 0) / metrics.length,
  );

  return { overall, metrics };
}

export function storyScoreStars(overall: number): number {
  return Math.max(1, Math.min(5, Math.round(overall / 20)));
}

// ---------------------------------------------------------------------
// v4.17.0 -- "Audience & Refinement Controls". The user's own complaint:
// a long, choppy manuscript with no visible way to tell whether its
// language/pacing/vocabulary/math depth actually match the intended
// reader. Every readout in the control bar below is a real, deterministic
// derivation from fields this book already has -- age range (already a
// real prop), reading level (the same Flesch-Kincaid grade the Vocabulary
// Fit metric already computes), tone (a fixed keyword bucket over the
// scenes' own real, author-typed `emotion` text -- never an AI guess),
// and math depth (a fixed tier table over the concept's own real Canon
// `mathematicalDomain` field). None of these are AI-fabricated numbers;
// each is inspectable and reproducible from the same real inputs.
// ---------------------------------------------------------------------

/** Buckets a Flesch-Kincaid grade into the PRD's own vocabulary
 * ("Early Reader", etc.) rather than reusing `gradeLevelLabel()`'s
 * "Grade N" wording verbatim -- this is a friendlier restatement of
 * the exact same real number, not a different metric. */
export function readingLevelBand(grade: number | null): string {
  if (grade === null) return "Not enough prose yet";
  if (grade <= 2) return "Early Reader";
  if (grade <= 5) return "Middle Grade";
  if (grade <= 8) return "Middle School";
  if (grade <= 12) return "Young Adult";
  return "Advanced";
}

/** A fixed keyword-bucket heuristic over every scene's own real
 * `emotion` field (freeform text an author typed -- see
 * `StoryArcRibbon`'s doc comment for why this has no governed
 * vocabulary to map onto precisely). Picks the tone whose keyword set
 * matches the most scenes; ties break in table order. Deliberately
 * coarse and inspectable rather than an AI-guessed mood. */
const TONE_KEYWORDS: Record<string, string[]> = {
  Adventure: ["adventure", "excited", "curious", "brave", "bold", "explore", "thrill"],
  Heartfelt: ["warm", "gentle", "love", "kind", "tender", "grateful", "comfort"],
  Suspenseful: ["tense", "nervous", "scared", "worried", "afraid", "danger", "urgent"],
  Playful: ["funny", "silly", "playful", "joy", "happy", "giggle", "fun"],
  Reflective: ["calm", "thoughtful", "quiet", "wonder", "curious", "peaceful"],
};

export function toneFromEmotions(scenes: StoryArchitectSceneDraft[]): string {
  const emotions = scenes
    .map((scene) => scene.emotion?.trim().toLowerCase() ?? "")
    .filter((text) => text.length > 0);

  if (emotions.length === 0) return "Not set yet";

  const toneNames = Object.keys(TONE_KEYWORDS);
  const counts = toneNames.map(
    (tone) => emotions.filter((text) => TONE_KEYWORDS[tone].some((word) => text.includes(word))).length,
  );
  const best = Math.max(...counts);

  return best === 0 ? "Balanced" : toneNames[counts.indexOf(best)];
}

/** A fixed, real tier table over the book's primary concept's own
 * Canon `mathematicalDomain` field (e.g. "Calculus", "Algebra") --
 * never an AI estimate. Returns "Not available" when the concept
 * entity or its domain field can't be resolved, rather than guessing. */
const MATH_DEPTH_TIER: Record<string, string> = {
  Arithmetic: "Introductory",
  Fractions: "Introductory",
  Decimals: "Introductory",
  Algebra: "Intermediate",
  Geometry: "Intermediate",
  Trigonometry: "Advanced",
  Calculus: "Advanced",
  Statistics: "Advanced",
  Probability: "Advanced",
  "Linear Algebra": "Advanced",
  "Differential Equations": "Advanced",
};

export function mathDepthForDomain(domain: string | null | undefined): string {
  if (!domain) return "Not available";
  return MATH_DEPTH_TIER[domain] ?? "Not available";
}

// ---------------------------------------------------------------------
// Story Consistency checklist -- a book-wide rollup, distinct from
// `storyJourney.ts`'s `buildContinuityChecklist()` (which is scoped to
// one scene's transition from its immediate predecessor). This checks
// the whole manuscript at once, matching the PRD's "Character / Canon
// / Math / Learning Goal / Continuity" always-visible list.
// ---------------------------------------------------------------------

export interface BookConsistencyItem {
  key: string;
  label: string;
  met: boolean;
  detail: string;
}

export function buildBookConsistencyChecklist(
  scenes: StoryArchitectSceneDraft[],
  context: StoryReviewContext,
): BookConsistencyItem[] {
  const total = scenes.length;
  if (total === 0) return [];

  const scores = computeStoryReviewScores(scenes, context);
  const consistencyMetric = (key: string) => scores.metrics.find((m) => m.key === key);

  const structurallySound = scenes.every(
    (scene) => scene.title.trim().length > 0 && scene.summary.trim().length > 0,
  );

  const emotionGaps = scenes.filter((scene, index) => {
    const previous = index > 0 ? scenes[index - 1] : null;
    return previous && !scene.emotion?.trim() && !previous.emotion?.trim();
  }).length;

  return [
    {
      key: "character",
      label: "Character",
      met: (consistencyMetric("character_consistency")?.percent ?? 0) >= 80,
      detail: consistencyMetric("character_consistency")?.detail ?? "",
    },
    {
      key: "canon",
      label: "Canon",
      met: structurallySound,
      detail: structurallySound
        ? "Every scene has a title and summary grounded in this Blueprint"
        : "Some scenes are missing a title or summary",
    },
    {
      key: "concept",
      label: "Concept",
      met: (consistencyMetric("concept_grounding")?.percent ?? 0) >= 60,
      detail: consistencyMetric("concept_grounding")?.detail ?? "",
    },
    {
      key: "learning_goal",
      label: "Learning Goal",
      met: (consistencyMetric("educational_quality")?.percent ?? 0) >= 60,
      detail: consistencyMetric("educational_quality")?.detail ?? "",
    },
    {
      key: "continuity",
      label: "Continuity",
      met: emotionGaps === 0,
      detail:
        emotionGaps === 0
          ? "No back-to-back scenes are missing an emotional beat"
          : `${emotionGaps} scene transition${emotionGaps === 1 ? "" : "s"} could use a clearer emotional shift`,
    },
  ];
}

// ---------------------------------------------------------------------
// Real `generateAiDraft()` brief-builders -- mirrors `writeCoPilot.ts`'s
// own split (pure brief text here, the actual fetch call lives in the
// component). Every brief is grounded only in real Blueprint fields.
// ---------------------------------------------------------------------

export interface FirstDraftContext {
  heroName: string;
  conceptName: string;
  learningGoal: string;
  targetAgeLabel: string;
}

/** "AI writes First Draft" -- one call per scene lacking a `draft`,
 * reusing the exact same `entity_type: "Scene"` + `draft.summary`
 * mechanism `writeCoPilot.ts`'s "continue" action already established
 * as this app's real manuscript-generation contract (see
 * `ai_assist_service.py`'s `draft_scene` tool schema). Explicitly asks
 * for a *complete* scene, not a continuation. */
export function buildFirstDraftBrief(
  scene: StoryArchitectSceneDraft,
  context: FirstDraftContext,
): string {
  const parts: string[] = [
    `Write the complete manuscript prose for this children's story scene, ` +
      `titled "${scene.title || "Untitled scene"}." Respond with ONLY the finished ` +
      `scene prose (4-8 sentences) in the "summary" field -- no headings, no notes.`,
  ];

  if (context.heroName) parts.push(`Hero: ${context.heroName}.`);
  if (context.conceptName) parts.push(`Mathematical concept to weave in naturally: ${context.conceptName}.`);
  if (context.learningGoal) parts.push(`Book's overall learning goal: ${context.learningGoal}.`);
  if (context.targetAgeLabel) parts.push(`Target reader: ${context.targetAgeLabel}.`);
  if (scene.narrative_purpose) parts.push(`This scene's narrative purpose: ${scene.narrative_purpose}.`);
  if (scene.educational_purpose) parts.push(`This scene's educational purpose: ${scene.educational_purpose}.`);
  if (scene.emotion) parts.push(`This scene's emotional beat: ${scene.emotion}.`);
  if (scene.summary) parts.push(`Structural synopsis to expand into full prose: ${scene.summary}`);

  return parts.join(" ");
}

/** "The AI reads its own work" (Editor's Note) -- one advisory
 * comment per chapter, on demand (never fired automatically for every
 * scene on open, to keep this an author-requested, bounded cost, and
 * to keep with `StoryEditorChat`'s "advisory only" precedent). */
export function buildEditorNoteBrief(chapter: ManuscriptChapter, context: FirstDraftContext): string {
  return (
    `You are a children's book editor reviewing a chapter you did not write, ` +
    `for a reader around ${context.targetAgeLabel || "the book's target age"}. ` +
    `Read this chapter and give one honest, specific piece of feedback (1-2 sentences) ` +
    `in the "rationale" field -- something that would genuinely improve it, or a real ` +
    `strength if it's already strong. Don't rewrite it, just comment. ` +
    `Chapter "${chapter.title}": ${chapter.text || "(nothing written yet)"}`
  );
}

export type ReviewRewriteAction =
  | "rewrite"
  | "simplify"
  | "funnier"
  | "emotional"
  | "cinematic"
  | "mystery"
  | "shorter"
  | "longer"
  | "different_ending"
  // v4.17.0 -- "Audience & Refinement Controls". Whole-chapter scope
  // (an entire scene's manuscript prose), never a highlighted excerpt --
  // kept out of the selection popup's `REVIEW_REWRITE_ACTIONS` on
  // purpose so that smaller, in-flow menu stays uncluttered; these only
  // ever appear in the new "More Refinement Options" menu.
  | "simplify_younger"
  | "middle_school"
  | "high_school"
  | "math_depth"
  | "pacing"
  | "dialogue"
  | "ending"
  // v4.21.0 -- "Concept Grounding Coach". Launched from the sidebar's
  // Concept Drift panel (and per-chapter quick action), never from the
  // refinement menus -- it targets exactly the chapters whose prose
  // never mentions the book's concept, so a generic menu entry would
  // mislead.
  | "concept_grounding"
  | "canon_check";

export const REVIEW_REWRITE_ACTIONS: ReviewRewriteAction[] = [
  "rewrite",
  "simplify",
  "funnier",
  "emotional",
  "cinematic",
  "mystery",
  "shorter",
  "longer",
  "different_ending",
];

export const REVIEW_REWRITE_LABEL: Record<ReviewRewriteAction, string> = {
  rewrite: "Rewrite",
  simplify: "Simplify",
  funnier: "More funny",
  emotional: "More emotional",
  cinematic: "More cinematic",
  mystery: "More mystery",
  shorter: "Shorter",
  longer: "Longer",
  different_ending: "Different ending",
  simplify_younger: "Simplify for younger readers",
  middle_school: "Make suitable for middle school",
  high_school: "Make suitable for high school",
  math_depth: "Increase mathematical depth",
  pacing: "Improve pacing",
  dialogue: "Strengthen dialogue",
  ending: "Improve ending",
  concept_grounding: "Ground the math concept",
  canon_check: "Check Canon and mathematical accuracy",
};

/** The v4.17.0 "More Refinement Options" menu -- the PRD's own
 * 12-item list, in the PRD's own order. Four of these (`cinematic`,
 * `emotional`, `shorter`, `longer`) are the same enum values the
 * selection popup already uses; `buildWholeSceneRefinementBrief()`
 * below gives them whole-chapter-scoped instruction text distinct
 * from `buildSelectionRewriteBrief()`'s excerpt-scoped text for the
 * same action. */
export const STORY_REFINEMENT_ACTIONS: ReviewRewriteAction[] = [
  "simplify_younger",
  "middle_school",
  "high_school",
  "math_depth",
  "cinematic",
  "emotional",
  "pacing",
  "dialogue",
  "shorter",
  "longer",
  "ending",
  "canon_check",
];

/** The three age-directed presets surfaced by the compact "Refine for
 * Audience" quick action -- a filtered slice of
 * `STORY_REFINEMENT_ACTIONS` rather than a separate list, so the two
 * menus can never drift out of sync on wording. */
export const AUDIENCE_REFINEMENT_ACTIONS: ReviewRewriteAction[] = [
  "simplify_younger",
  "middle_school",
  "high_school",
];

/** "Highlight Anything" -- rewrites just the highlighted excerpt
 * (Rewrite Scope narrowed for this release to "this selection" /
 * "entire scene," see STORY_ARCHITECT.md's Declined section for why
 * sentence/paragraph/chapter/story-wide scope wasn't built). The full
 * scene is passed as surrounding context so the rewrite fits, but the
 * instruction is explicit that only the selected excerpt should come
 * back. */
export function buildSelectionRewriteBrief(
  action: ReviewRewriteAction,
  selectedText: string,
  fullSceneText: string,
  context: FirstDraftContext,
): string {
  // v4.17.0 -- widened `ReviewRewriteAction` to also cover the 8
  // whole-chapter-only refinement actions, which never reach this
  // selection-scoped function in practice (the selection popup only
  // ever offers `REVIEW_REWRITE_ACTIONS`). `Partial` + a generic
  // fallback keeps this exhaustive-enough without inventing
  // excerpt-scoped phrasing for actions that are, by design, whole-
  // chapter only.
  const instruction: Partial<Record<ReviewRewriteAction, string>> = {
    rewrite: "Rewrite this excerpt to read better overall, keeping the same plot events.",
    simplify: `Simplify this excerpt's vocabulary and sentence complexity for ${context.targetAgeLabel || "the target reader"}.`,
    funnier: "Rewrite this excerpt to be more funny, keeping the same plot events.",
    emotional: "Rewrite this excerpt to bring out more emotion, keeping the same plot events.",
    cinematic: "Rewrite this excerpt to feel more cinematic -- more visual, more pacing -- keeping the same plot events.",
    mystery: "Rewrite this excerpt to add a sense of mystery, keeping the same plot events.",
    shorter: "Rewrite this excerpt to be noticeably shorter while keeping the key plot events.",
    longer: "Rewrite this excerpt to be noticeably longer with more sensory/story detail, keeping the same plot events.",
    different_ending: "Rewrite this excerpt with a different, still age-appropriate outcome for this beat.",
  };

  return (
    `An author is revising one excerpt of a children's story scene inside a larger ` +
    `manuscript-review tool. ${instruction[action] ?? "Rewrite this excerpt to read better overall, keeping the same plot events."} Respond with ONLY the rewritten ` +
    `excerpt in the "summary" field -- do not rewrite anything outside the excerpt. ` +
    `Full scene for context (do not repeat it back): ${fullSceneText.trim()} ` +
    `Excerpt to rewrite: "${selectedText.trim()}"`
  );
}

// ---------------------------------------------------------------------
// v4.17.0 -- whole-chapter refinement briefs. Distinct from
// `buildSelectionRewriteBrief()` above: these always operate on an
// entire chapter's manuscript prose (never a highlighted excerpt), and
// they explicitly instruct the AI to preserve plot/characters/intent --
// directly satisfying the PRD's central rule: "Changing the age group
// must not silently rewrite the story... generate a reviewable
// alternative while preserving the author's plot, characters, and
// intent."
// ---------------------------------------------------------------------

export interface WholeSceneRefinementContext extends FirstDraftContext {
  /** Free-text preserved terms the brief should explicitly call out --
   * the hero's name, the concept name, and any proper nouns detected in
   * the original prose (see `extractPreservedTerms()` below). Passed
   * through so the AI is told, not left to guess, what must survive
   * the rewrite. */
  preserveTerms: string[];
}

const WHOLE_SCENE_INSTRUCTION: Record<ReviewRewriteAction, string> = {
  rewrite: "Rewrite this entire chapter to read better overall.",
  simplify: "Simplify this entire chapter's vocabulary and sentence complexity for the target reader.",
  funnier: "Rewrite this entire chapter to be more funny.",
  emotional: "Rewrite this entire chapter to bring out more emotion.",
  cinematic: "Rewrite this entire chapter to feel more cinematic -- more visual, better paced.",
  mystery: "Rewrite this entire chapter to add a sense of mystery.",
  shorter: "Rewrite this entire chapter to be noticeably shorter while keeping every key plot event.",
  longer: "Rewrite this entire chapter to be noticeably longer with more sensory/story detail.",
  different_ending: "Rewrite this entire chapter's ending to a different, still age-appropriate outcome.",
  simplify_younger:
    "Rewrite this entire chapter for a noticeably younger reader: shorter sentences, simpler vocabulary, more concrete (less abstract) language.",
  middle_school:
    "Rewrite this entire chapter so its language, pacing, and vocabulary suit a middle-school reader (roughly ages 11-13) -- more sophisticated sentence structure than an early reader, still age-appropriate.",
  high_school:
    "Rewrite this entire chapter so its language, pacing, and vocabulary suit a high-school reader (roughly ages 14-18) -- fuller sentence variety, more nuance, still age-appropriate.",
  math_depth:
    "Rewrite this entire chapter to engage with its mathematical concept in more depth -- more precise mathematical language and reasoning woven into the prose -- without turning it into a textbook passage.",
  pacing: "Rewrite this entire chapter to improve its pacing -- tighten slow stretches, give key beats room to land.",
  dialogue: "Rewrite this entire chapter to strengthen its dialogue -- more distinct character voices, less flat exposition.",
  ending: "Rewrite this entire chapter's ending to land with more impact, keeping the same overall outcome.",
  concept_grounding:
    "Rewrite this entire chapter so it genuinely engages with the story's mathematical concept: name the concept, show it at work inside the events that already happen in this chapter, and let the hero actually use it -- without turning the chapter into a textbook passage.",
  canon_check: "", // canon_check never rewrites; see buildCanonAccuracyCheckBrief() below.
};

/** The "More Refinement Options" / "Refine for Audience" actual rewrite
 * call. Every instruction explicitly names what must be preserved
 * (plot, characters, named terms) so the AI is constrained toward "a
 * reviewable alternative," not a silent free rewrite -- the PRD's
 * central rule. Like every other rewrite in this app, the result lands
 * in a proposal the author must explicitly Apply; nothing here commits
 * on its own. */
export function buildWholeSceneRefinementBrief(
  action: ReviewRewriteAction,
  chapter: ManuscriptChapter,
  context: WholeSceneRefinementContext,
): string {
  const preserveLine =
    context.preserveTerms.length > 0
      ? `You MUST preserve these exact names/terms somewhere in the rewrite: ${context.preserveTerms.join(", ")}. `
      : "";

  return (
    `An author is refining one whole chapter of a children's story manuscript. ` +
    `${WHOLE_SCENE_INSTRUCTION[action]} Keep the same plot events, the same characters, ` +
    `and the same overall intent of the chapter -- this is a revision, not a new story. ` +
    `${preserveLine}` +
    `Respond with ONLY the rewritten chapter prose in the "summary" field. ` +
    (context.heroName ? `Hero: ${context.heroName}. ` : "") +
    (context.conceptName ? `Mathematical concept: ${context.conceptName}. ` : "") +
    (context.targetAgeLabel ? `Current target reader: ${context.targetAgeLabel}. ` : "") +
    `Chapter "${chapter.title}" to rewrite: ${chapter.text.trim()}`
  );
}

/** v4.21.0 -- "Concept Grounding Coach". The chapters (with real
 * prose) whose text never mentions the book's concept by name --
 * word-boundary, case-insensitive, the same honest containment idea
 * the Concept Grounding metric already reports ("Subtraction shows up
 * in 1/7 scenes"). Deliberately deterministic: this detects *absence
 * of the concept's name*, nothing more -- it makes no claim about
 * teaching quality (that would need judgment this check doesn't have),
 * which is why the panel that consumes it says exactly that. */
export function chaptersMissingConcept(
  chapters: ManuscriptChapter[],
  conceptName: string,
): number[] {
  const name = conceptName.trim();
  if (!name) return [];
  const pattern = new RegExp(
    `\\b${name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`,
    "i",
  );
  return chapters
    .filter((chapter) => chapter.hasDraft && !pattern.test(chapter.text))
    .map((chapter) => chapter.index);
}

/** "Check Canon and mathematical accuracy" -- deliberately reuses the
 * advisory-only Editor's Note pattern rather than a pass/fail
 * verification. Per this app's own v4.16.0 precedent (see
 * `buildEditorNoteBrief()` above and STORY_ARCHITECT.md's Declined
 * section): there is no honest, deterministic way to verify a prose
 * scene's mathematical correctness from text alone, so this asks for a
 * real, specific editorial read rather than fabricating a green
 * checkmark. Returned as a report, never applied as a rewrite. */
export function buildCanonAccuracyCheckBrief(
  chapter: ManuscriptChapter,
  context: FirstDraftContext,
): string {
  return (
    `You are a mathematics-literate children's book editor. Read this chapter and check ` +
    `whether its portrayal of "${context.conceptName || "the mathematical concept"}" is ` +
    `plausible and age-appropriate for ${context.targetAgeLabel || "the target reader"} -- ` +
    `note anything that reads as mathematically confusing, misleading, or inconsistent with ` +
    `how the concept actually works. Also flag anything that seems inconsistent with the ` +
    `hero "${context.heroName || "the hero"}" as established elsewhere in the story. ` +
    `Respond with ONE honest, specific finding (1-3 sentences) in the "rationale" field. ` +
    `If you find nothing concerning, say so plainly rather than inventing an issue. ` +
    `This is advisory only, not a certified accuracy check. ` +
    `Chapter "${chapter.title}": ${chapter.text.trim()}`
  );
}

// ---------------------------------------------------------------------
// Preserved-terms extraction -- a real, deterministic containment
// check, not an AI claim. Satisfies the PRD's "Preserved: * Vector *
// silver bird * golden arrow * plot * mathematical concept" requirement
// honestly: this extracts proper nouns/capitalized terms from the
// original chapter plus the hero/concept names, then (after a rewrite
// comes back) verifies which of those terms are still actually present
// in the refined text via plain string containment. Nothing here is an
// AI-generated bullet list of claimed changes.
// ---------------------------------------------------------------------

const STOP_WORDS = new Set([
  "The", "A", "An", "This", "That", "These", "Those", "He", "She", "It", "They",
  "His", "Her", "Its", "Their", "I", "You", "We", "But", "And", "Or", "So", "Yet",
  "Chapter", "Scene", "Then", "Now", "When", "While", "As", "If", "In", "On", "At",
]);

/** Capitalized-word runs (e.g. "Silver Bird", "Golden Arrow") plus
 * single capitalized words not at a sentence's very start and not a
 * common stop word -- a plain, inspectable heuristic for "proper noun,"
 * not an NLP model. Always includes the hero and concept names since
 * those are always real, known-important terms regardless of whether
 * this heuristic would have caught them. */
export function extractPreservedTerms(
  chapterText: string,
  heroName: string,
  conceptName: string,
): string[] {
  const terms = new Set<string>();
  if (heroName.trim()) terms.add(heroName.trim());
  if (conceptName.trim()) terms.add(conceptName.trim());

  const runPattern = /\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})\b/g;
  let match: RegExpExecArray | null;
  while ((match = runPattern.exec(chapterText)) !== null) {
    const candidate = match[1].trim();
    const firstWord = candidate.split(/\s+/)[0];
    if (STOP_WORDS.has(firstWord)) continue;
    if (candidate.length < 3) continue;
    terms.add(candidate);
  }

  return Array.from(terms).slice(0, 8);
}

export interface PreservedTermCheck {
  term: string;
  preserved: boolean;
}

/** The real, checkable half of the "Changed / Preserved" impact
 * summary -- plain case-insensitive string containment against the
 * refined text, run after a rewrite comes back. */
export function checkPreservedTerms(terms: string[], refinedText: string): PreservedTermCheck[] {
  const haystack = refinedText.toLowerCase();
  return terms.map((term) => ({ term, preserved: haystack.includes(term.toLowerCase()) }));
}

export interface RefinementImpactStats {
  beforeWordCount: number;
  afterWordCount: number;
  beforeGrade: number | null;
  afterGrade: number | null;
  preserved: PreservedTermCheck[];
}

/** The rest of the "explain the impact" requirement -- real word-count
 * and reading-grade deltas (both already-real metrics elsewhere in this
 * module), plus the preserved-terms check above. The UI pairs this with
 * the AI's own genuine `rationale` field (see `buildEditorNoteBrief()`'s
 * precedent) for the free-text "what changed" commentary, rather than
 * fabricating categorized "Changed:" bullets the PRD's mockup shows as
 * a literal example. */
export function computeRefinementImpact(
  beforeText: string,
  afterText: string,
  preserveTerms: string[],
): RefinementImpactStats {
  return {
    beforeWordCount: wordCount(beforeText),
    afterWordCount: wordCount(afterText),
    beforeGrade: computeReadingGradeLevel(beforeText),
    afterGrade: computeReadingGradeLevel(afterText),
    preserved: checkPreservedTerms(preserveTerms, afterText),
  };
}

// ---------------------------------------------------------------------
// Story Diff / Story Evolution -- scoped to in-memory, session-local
// history (no backend persistence infra exists for Story Architect
// drafts, consistent with v4.14.0's precedent that re-opening the
// Architect starts fresh). "Draft 1/2/3/Final" labels are meaningful
// only within one open session, not persisted across app reloads.
// ---------------------------------------------------------------------

export interface RewriteDiffEntry {
  id: string;
  sceneIndex: number;
  sceneTitle: string;
  action: ReviewRewriteAction;
  before: string;
  after: string;
  timestamp: number;
}

let diffCounter = 0;
export function nextDiffId(): string {
  diffCounter += 1;
  return `story-review-diff-${diffCounter}`;
}

export function draftVersionLabel(versionNumber: number, isFinal: boolean): string {
  if (isFinal) return "Final Draft";
  return `Draft ${versionNumber}`;
}
