import type {
  AlignmentMode,
  SceneAlignmentStatus,
  StoryAlignmentSceneInput,
  StoryAlignmentVision,
} from "../../../../api/storyArchitect";
import type { StoryArchitectSceneDraft } from "../../../../api/storyArchitect";

/**
 * v4.13.0 -- "Blueprint Alignment". User feedback: editing the Book
 * Summary (or Learning Goal, audience, Hero, Concept) never touched
 * the Scene Blueprint -- the two could silently drift apart, with no
 * way to tell or reconcile them short of manually re-reading every
 * scene. The explicit, author-directed fix: track the story-vision
 * fields the scenes were last aligned to (`VisionSnapshot`), detect
 * when the *live* vision has since diverged, and -- only on request
 * -- ask the AI to compare and propose scene-level revisions the
 * author reviews and applies one at a time. Never silent, never
 * automatic.
 */

export interface VisionSnapshot {
  title: string;
  summary: string;
  learningGoal: string;
  targetAgeMin: number;
  targetAgeMax: number;
  heroId: string;
  heroName: string;
  conceptId: string;
  conceptName: string;
}

export function hasVisionDrifted(
  aligned: VisionSnapshot | null,
  live: VisionSnapshot,
): boolean {
  if (!aligned) return false;

  return (
    aligned.title !== live.title ||
    aligned.summary !== live.summary ||
    aligned.learningGoal !== live.learningGoal ||
    aligned.targetAgeMin !== live.targetAgeMin ||
    aligned.targetAgeMax !== live.targetAgeMax ||
    aligned.heroId !== live.heroId ||
    aligned.conceptId !== live.conceptId
  );
}

export function toAlignmentVision(vision: VisionSnapshot): StoryAlignmentVision {
  return {
    title: vision.title,
    summary: vision.summary,
    learning_goal: vision.learningGoal,
    target_age_min: vision.targetAgeMin,
    target_age_max: vision.targetAgeMax,
    hero_name: vision.heroName,
    concept_name: vision.conceptName,
  };
}

export function toAlignmentSceneInputs(
  scenes: StoryArchitectSceneDraft[],
): StoryAlignmentSceneInput[] {
  return scenes.map((scene, index) => ({
    index,
    title: scene.title,
    narrative_purpose: scene.narrative_purpose,
    educational_purpose: scene.educational_purpose,
    narrative_beat: scene.narrative_beat,
    emotion: scene.emotion,
    summary: scene.summary,
  }));
}

/** v4.13.0 -- "Rebuild Blueprint" reuses the existing
 * `generateStoryBlueprint()` AI call (no new backend endpoint needed)
 * by synthesizing a fresh Story Vision brief from the updated vision
 * fields -- the same shape a human would type into the Vision stage's
 * own textarea. */
export function buildRebuildBrief(vision: VisionSnapshot): string {
  const parts = [`Write a story titled "${vision.title || "(untitled)"}."`];

  if (vision.summary) parts.push(vision.summary);
  if (vision.learningGoal) parts.push(`Learning goal: ${vision.learningGoal}.`);

  parts.push(`For readers ages ${vision.targetAgeMin}-${vision.targetAgeMax}.`);

  return parts.join(" ");
}

export const ALIGNMENT_MODES: AlignmentMode[] = ["preserve", "adapt"];

export function alignmentModeLabel(mode: AlignmentMode): string {
  return mode === "preserve" ? "Preserve My Story" : "Adapt Scenes to Summary";
}

export function alignmentModeDescription(mode: AlignmentMode): string {
  return mode === "preserve"
    ? "Keeps your plot and characters, improving only clarity, pacing, educational grounding, and age suitability."
    : "Proposes revisions so the current scenes match the updated Book Summary.";
}

export function statusLabel(status: SceneAlignmentStatus): string {
  switch (status) {
    case "aligned":
      return "Still aligned";
    case "needs_refinement":
      return "Needs refinement";
    case "strongly_supported":
      return "New idea strongly supported";
  }
}

export function statusIcon(status: SceneAlignmentStatus): string {
  switch (status) {
    case "aligned":
      return "✓";
    case "needs_refinement":
      return "△";
    case "strongly_supported":
      return "+";
  }
}

/** Rebuild-mode comparison: matches scenes between the current and a
 * freshly-generated blueprint by position, so authors can see what a
 * full regeneration would add, remove, or change before committing to
 * it -- also usable generically for any two scene lists. */
export interface SceneDiffEntry {
  kind: "added" | "removed" | "kept";
  previousIndex: number | null;
  nextIndex: number | null;
  title: string;
  changedPurpose: boolean;
  changedLearningFocus: boolean;
  changedCharacters: boolean;
  changedOrder: boolean;
}

interface DiffableScene {
  title: string;
  narrative_purpose: string;
  educational_purpose: string;
  characters?: string[];
}

export function diffScenes(
  previous: DiffableScene[],
  next: DiffableScene[],
): SceneDiffEntry[] {
  const entries: SceneDiffEntry[] = [];
  const matchedNext = new Set<number>();

  previous.forEach((prevScene, prevIndex) => {
    const nextIndex = next.findIndex(
      (candidate, idx) =>
        !matchedNext.has(idx) &&
        candidate.title.trim().toLowerCase() === prevScene.title.trim().toLowerCase(),
    );

    if (nextIndex === -1) {
      entries.push({
        kind: "removed",
        previousIndex: prevIndex,
        nextIndex: null,
        title: prevScene.title,
        changedPurpose: false,
        changedLearningFocus: false,
        changedCharacters: false,
        changedOrder: false,
      });
      return;
    }

    matchedNext.add(nextIndex);
    const nextScene = next[nextIndex];

    entries.push({
      kind: "kept",
      previousIndex: prevIndex,
      nextIndex,
      title: nextScene.title,
      changedPurpose: prevScene.narrative_purpose !== nextScene.narrative_purpose,
      changedLearningFocus:
        prevScene.educational_purpose !== nextScene.educational_purpose,
      changedCharacters:
        JSON.stringify(prevScene.characters ?? []) !==
        JSON.stringify(nextScene.characters ?? []),
      changedOrder: prevIndex !== nextIndex,
    });
  });

  next.forEach((nextScene, nextIndex) => {
    if (matchedNext.has(nextIndex)) return;

    entries.push({
      kind: "added",
      previousIndex: null,
      nextIndex,
      title: nextScene.title,
      changedPurpose: false,
      changedLearningFocus: false,
      changedCharacters: false,
      changedOrder: false,
    });
  });

  return entries;
}

/** A small, session-scoped recoverable snapshot -- see the v4.13.0
 * "Declined, with reasons" doc section for why this stops short of
 * durable cross-session version history. */
export interface AlignmentHistoryEntry {
  id: string;
  label: string;
  timestamp: number;
  title: string;
  summary: string;
  learningGoal: string;
  targetAgeMin: number;
  targetAgeMax: number;
  scenes: StoryArchitectSceneDraft[];
}

export const MAX_ALIGNMENT_HISTORY = 5;

export function pushAlignmentHistory(
  history: AlignmentHistoryEntry[],
  entry: AlignmentHistoryEntry,
): AlignmentHistoryEntry[] {
  return [entry, ...history].slice(0, MAX_ALIGNMENT_HISTORY);
}
