/** v4.15.0 -- "Guided Story Journey". Pure, testable helpers turning
 * the Story Architect's per-scene lifecycle (Blueprint -> Write ->
 * Review -> Approved, from `storyArchitectProfile.ts`) into a
 * continuous guided journey rather than a series of dead ends: what
 * a finished scene accomplished, what the next one is about, what an
 * author should carry forward into it, whether they're ready to
 * start, and how the whole Book is progressing.
 *
 * Every value here traces back to a real field already on
 * `StoryArchitectSceneDraft` (or a value the author typed) -- the
 * same "no fabricated observations" discipline `storyArchitectProfile.ts`'s
 * `computeCoPilotNotes()`/`computeDirectorSuggestions()` already
 * hold themselves to. In particular, the "AI Editor" completion
 * summary (PRD Task 2) is deliberately a rule-based template over
 * real scene fields -- not a live AI call -- so it never depends on
 * whether the optional AI backend is configured and never risks
 * inventing an "observation" a language model merely guessed at.
 * The one genuinely AI-backed piece (PRD Task 9, "Talk with your
 * Story Editor") stays explicitly advisory and reuses the same real
 * `generateAiDraft()`/`getAiStatus()` pair every other Co-Pilot in
 * this app already calls -- see `StoryEditorChat.tsx`.
 */

import type { StoryArchitectSceneDraft } from "../../../../api/storyArchitect";

// ---------------------------------------------------------------------
// Reading time -- a real word-count-derived estimate, never a fixed
// fabricated number. Mirrors `storyArchitectProfile.ts`'s own
// `computeSceneDisplayDurationMs()` reading pace, but expressed as
// whole minutes for a book-progress/reading-time context rather than
// milliseconds for an autoplay timer.
// ---------------------------------------------------------------------

const READING_WPM = 130;

export function wordCount(text: string): number {
  const trimmed = text.trim();
  return trimmed.length === 0 ? 0 : trimmed.split(/\s+/).filter(Boolean).length;
}

/** Whole minutes, rounded up so a short scene still reads as "1
 * minute" rather than "0 minutes." Zero only when there's truly no
 * text yet. */
export function estimateReadingMinutes(totalWords: number): number {
  if (totalWords <= 0) return 0;
  return Math.max(1, Math.ceil(totalWords / READING_WPM));
}

/** A coarse, honest length label for a scene that hasn't been
 * written yet -- computed from its real `summary` (the only text
 * that exists at Blueprint/pre-Write time), never a fabricated
 * "2-3 minutes" precision the unwritten prose can't back up. */
export function estimateSceneLengthLabel(
  scene: StoryArchitectSceneDraft,
): "Short" | "Medium" | "Long" | null {
  const source = scene.draft.trim() || scene.summary.trim();
  if (!source) return null;

  const words = wordCount(source);
  const isWritten = scene.draft.trim().length > 0;
  // A summary is a compressed synopsis, not the eventual prose -- so
  // when only a summary exists, the word thresholds are scaled down
  // to reflect that it's a rough proxy, not a real word count.
  const scale = isWritten ? 1 : 0.15;
  const scaledWords = words / scale;

  if (scaledWords < 300) return "Short";
  if (scaledWords < 900) return "Medium";
  return "Long";
}

// ---------------------------------------------------------------------
// Task 1/2 -- Scene Completion Experience + AI Editor Transition.
// A rule-based, real-field-grounded summary of what a scene actually
// established -- never an invented literary observation.
// ---------------------------------------------------------------------

export interface SceneCompletionSummary {
  headline: string;
  achievements: string[];
}

function capitalize(text: string): string {
  return text.length === 0 ? text : text[0].toUpperCase() + text.slice(1);
}

export function buildSceneCompletionSummary(
  scene: StoryArchitectSceneDraft,
  heroName: string,
  castNames: string[],
): SceneCompletionSummary {
  const achievements: string[] = [];

  if (scene.narrative_purpose.trim()) {
    achievements.push(`Introduced: ${scene.narrative_purpose.trim()}`);
  }

  if (scene.educational_purpose.trim()) {
    achievements.push(`Taught: ${scene.educational_purpose.trim()}`);
  }

  if (scene.emotion && scene.emotion.trim()) {
    achievements.push(`${capitalize(scene.emotion.trim())} established`);
  }

  if (castNames.length > 0) {
    achievements.push(`${heroName || "The Hero"}'s bond with ${castNames.join(", ")}`);
  }

  if (scene.location_name) {
    achievements.push(`Setting grounded: ${scene.location_name}`);
  }

  return {
    headline: scene.title || "This scene",
    achievements,
  };
}

// ---------------------------------------------------------------------
// Task 3 -- Automatic Next Scene Preview. Every field comes straight
// off the next real `StoryArchitectSceneDraft` in the Blueprint.
// ---------------------------------------------------------------------

export interface NextScenePreview {
  index: number;
  title: string;
  emotion: string | null;
  narrativePurpose: string;
  educationalPurpose: string;
  lengthLabel: "Short" | "Medium" | "Long" | null;
}

export function buildNextScenePreview(
  scenes: StoryArchitectSceneDraft[],
  currentIndex: number,
): NextScenePreview | null {
  const next = scenes[currentIndex + 1];
  if (!next) return null;

  return {
    index: currentIndex + 1,
    title: next.title || `Scene ${currentIndex + 2}`,
    emotion: next.emotion && next.emotion.trim() ? next.emotion.trim() : null,
    narrativePurpose: next.narrative_purpose,
    educationalPurpose: next.educational_purpose,
    lengthLabel: estimateSceneLengthLabel(next),
  };
}

// ---------------------------------------------------------------------
// Task 5 -- Previous Scene Context. Recap lines come from the
// previous scene's own real `summary` (a structural synopsis, not
// invented prose); the "Ending" quote is the literal last written
// line of that scene's own `draft`, when one exists.
// ---------------------------------------------------------------------

export interface PreviousSceneRecap {
  previousTitle: string;
  recapLines: string[];
  endingQuote: string | null;
}

export function buildPreviousSceneRecap(
  scenes: StoryArchitectSceneDraft[],
  currentIndex: number,
): PreviousSceneRecap | null {
  const previous = scenes[currentIndex - 1];
  if (!previous) return null;

  const recapLines = previous.summary
    .split(/(?<=[.!?])\s+/)
    .map((sentence) => sentence.trim())
    .filter(Boolean)
    .slice(0, 3);

  const draftLines = previous.draft
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  const endingQuote = draftLines.length > 0 ? draftLines[draftLines.length - 1] : null;

  return {
    previousTitle: previous.title || `Scene ${currentIndex}`,
    recapLines,
    endingQuote,
  };
}

// ---------------------------------------------------------------------
// Task 6 -- Writing Mission. Straight off the active scene's own real
// Blueprint fields -- nothing here is synthesized prose.
// ---------------------------------------------------------------------

export interface WritingMission {
  headline: string;
  teaches: string;
  feeling: string | null;
  synopsis: string;
}

export function buildWritingMission(scene: StoryArchitectSceneDraft): WritingMission {
  return {
    headline: scene.narrative_purpose.trim() || "Continue the story",
    teaches: scene.educational_purpose.trim(),
    feeling: scene.emotion && scene.emotion.trim() ? scene.emotion.trim() : null,
    synopsis: scene.summary.trim(),
  };
}

// ---------------------------------------------------------------------
// Task 7 -- Continuity Checklist. Built only from concrete structural
// continuity signals this app actually has: a recurring Location, a
// recurring supporting Character, an emotion transition between two
// real scenes, and the Book's own audience band. No literary-motif
// detection ("the golden arrow") is attempted -- that would require
// inventing meaning the Blueprint doesn't encode.
// ---------------------------------------------------------------------

export interface ContinuityItem {
  key: string;
  label: string;
  met: boolean;
}

export function buildContinuityChecklist(
  scenes: StoryArchitectSceneDraft[],
  currentIndex: number,
  heroName: string,
  targetAgeMin: number,
  targetAgeMax: number,
  castNameById: Map<string, string>,
): ContinuityItem[] {
  const current = scenes[currentIndex];
  const previous = scenes[currentIndex - 1] ?? null;
  const items: ContinuityItem[] = [];

  items.push({
    key: "hero",
    label: `${heroName || "The Hero"}'s personality`,
    met: true,
  });

  if (previous) {
    if (current.location_id && current.location_id === previous.location_id) {
      items.push({
        key: "location",
        label: `Same setting as Scene ${currentIndex} (${current.location_name ?? "chosen location"})`,
        met: true,
      });
    } else if (current.location_name) {
      items.push({
        key: "location",
        label: `Setting: ${current.location_name}`,
        met: true,
      });
    }

    const recurring = current.characters.filter((id) => previous.characters.includes(id));
    if (recurring.length > 0) {
      const names = recurring.map((id) => castNameById.get(id) ?? id);
      items.push({
        key: "recurring-cast",
        label: `${names.join(", ")} return${names.length === 1 ? "s" : ""}`,
        met: true,
      });
    }

    if (previous.emotion && current.emotion) {
      items.push({
        key: "emotion-transition",
        label: `${capitalize(previous.emotion)} → ${capitalize(current.emotion)}`,
        met: true,
      });
    }
  }

  items.push({
    key: "audience",
    label: `Ages ${targetAgeMin}-${targetAgeMax} language`,
    met: true,
  });

  return items;
}

// ---------------------------------------------------------------------
// Task 8 -- Scene Readiness. Real gating signals -- whether a Hero,
// setting, purpose, and learning goal are actually set on this scene,
// and whether the previous scene has been marked Approved (index 0
// has no previous scene, so it's trivially ready on that count).
// ---------------------------------------------------------------------

export interface SceneReadinessItem {
  key: string;
  label: string;
  met: boolean;
}

export interface SceneReadiness {
  items: SceneReadinessItem[];
  readyCount: number;
  totalCount: number;
  ready: boolean;
}

export function computeSceneReadiness(
  scene: StoryArchitectSceneDraft,
  heroId: string,
  currentIndex: number,
  previousApproved: boolean,
  continuityItems: ContinuityItem[],
): SceneReadiness {
  const items: SceneReadinessItem[] = [
    { key: "hero", label: "Hero", met: Boolean(heroId) },
    { key: "setting", label: "Setting", met: Boolean(scene.location_id) },
    { key: "purpose", label: "Purpose", met: scene.narrative_purpose.trim().length > 0 },
    {
      key: "learning-goal",
      label: "Learning Goal",
      met: scene.educational_purpose.trim().length > 0,
    },
    {
      key: "previous-scene",
      label: "Previous Scene",
      met: currentIndex === 0 || previousApproved,
    },
    {
      key: "continuity",
      label: "Continuity",
      met: currentIndex === 0 || continuityItems.some((item) => item.met),
    },
  ];

  const readyCount = items.filter((item) => item.met).length;

  return {
    items,
    readyCount,
    totalCount: items.length,
    ready: readyCount === items.length,
  };
}

// ---------------------------------------------------------------------
// Task 10/4 -- Scene Progress + Story Journey Timeline share one data
// shape: every scene's real current lifecycle stage, condensed into
// a per-scene "complete / current / upcoming" journey state. One
// helper feeds both the compact progress chip row and the fuller
// connector-chain timeline (`StoryJourneyTimeline.tsx`), rather than
// building two separate progress computations for what is, at heart,
// the same real signal.
// ---------------------------------------------------------------------

export type JourneySceneState = "complete" | "current" | "upcoming";

export interface JourneyStep {
  index: number;
  title: string;
  state: JourneySceneState;
}

export function buildJourneySteps(
  scenes: StoryArchitectSceneDraft[],
  stageByIndex: Map<number, string>,
  activeIndex: number | null,
): JourneyStep[] {
  return scenes.map((scene, index) => {
    const stage = stageByIndex.get(index) ?? "blueprint";
    const state: JourneySceneState =
      stage === "approved" ? "complete" : index === activeIndex ? "current" : "upcoming";

    return {
      index,
      title: scene.title || `Scene ${index + 1}`,
      state,
    };
  });
}

export function countApprovedScenes(stageByIndex: Map<number, string>, total: number): number {
  let count = 0;
  for (let i = 0; i < total; i += 1) {
    if (stageByIndex.get(i) === "approved") count += 1;
  }
  return count;
}

// ---------------------------------------------------------------------
// Task 11 -- Book Progress. Real running totals only -- deliberately
// no fabricated word-count *target* (e.g. a fixed "3,000 words"),
// since no such target exists anywhere in this app's real Blueprint
// schema. "Learning Goals Covered" is honestly relabeled as "Scenes
// with a Learning Purpose," since Scenes don't carry their own
// distinct LearningObjective entities in this Canon -- only the
// Book-level `learningGoal` does -- so per-scene `educational_purpose`
// fullness is the real, honest proxy available.
// ---------------------------------------------------------------------

export interface BookProgress {
  scenesComplete: number;
  scenesTotal: number;
  wordsWritten: number;
  readingMinutes: number;
  scenesWithLearningPurpose: number;
}

export function computeBookProgress(
  scenes: StoryArchitectSceneDraft[],
  stageByIndex: Map<number, string>,
): BookProgress {
  const wordsWritten = scenes.reduce((sum, scene) => sum + wordCount(scene.draft), 0);
  const scenesWithLearningPurpose = scenes.filter(
    (scene) => scene.educational_purpose.trim().length > 0,
  ).length;

  return {
    scenesComplete: countApprovedScenes(stageByIndex, scenes.length),
    scenesTotal: scenes.length,
    wordsWritten,
    readingMinutes: estimateReadingMinutes(wordsWritten),
    scenesWithLearningPurpose,
  };
}

export type ContinuityQuality = "Excellent" | "Good" | "Needs Review";

/** Reuses `storyArchitectProfile.ts`'s own `BlueprintProgress` percent
 * (the same 8-check Blueprint Health score already shown throughout
 * the Storyboard) as the real signal behind the Celebration screen's
 * qualitative "Continuity" band -- not a second, invented metric. */
export function qualityBandForHealthPercent(percent: number): ContinuityQuality {
  if (percent >= 90) return "Excellent";
  if (percent >= 70) return "Good";
  return "Needs Review";
}

// ---------------------------------------------------------------------
// Task 13 -- Guided Production Pipeline. A static, honest roadmap of
// what happens after this Book is published -- "Assessment" from the
// PRD's own mockup is deliberately not included, since no real
// Assessment entity type or Studio exists anywhere in this app to
// link to (unlike Illustrations/Artwork, Voice, Animation, Lesson,
// and Publication/Compiler, which all have real, working Studios
// already). Every other stage genuinely exists and is reachable once
// this Book's real Scene/Book entities exist in Canon (i.e. after
// "Publish to Canon" -- before that, these Studios have nothing real
// to operate on, so the Celebration screen shows this list as
// informational rather than linking anywhere that would 404 on a
// nonexistent entity).
// ---------------------------------------------------------------------

export interface ProductionRoadmapStage {
  key: string;
  label: string;
}

export const PRODUCTION_ROADMAP_STAGES: ProductionRoadmapStage[] = [
  { key: "story", label: "Story" },
  { key: "illustrations", label: "Illustrations" },
  { key: "voice", label: "Voice" },
  { key: "animation", label: "Animation" },
  { key: "lesson", label: "Lesson" },
  { key: "publication", label: "Publication" },
];
