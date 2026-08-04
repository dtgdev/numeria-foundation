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
  const gradesWithText = chapters
    .filter((chapter) => chapter.text.trim().length > 0)
    .map((chapter) => computeReadingGradeLevel(chapter.text))
    .filter((grade): grade is number => grade !== null);
  const averageGrade =
    gradesWithText.length > 0
      ? gradesWithText.reduce((sum, grade) => sum + grade, 0) / gradesWithText.length
      : null;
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
  | "different_ending";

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
};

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
  const instruction: Record<ReviewRewriteAction, string> = {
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
    `manuscript-review tool. ${instruction[action]} Respond with ONLY the rewritten ` +
    `excerpt in the "summary" field -- do not rewrite anything outside the excerpt. ` +
    `Full scene for context (do not repeat it back): ${fullSceneText.trim()} ` +
    `Excerpt to rewrite: "${selectedText.trim()}"`
  );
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
