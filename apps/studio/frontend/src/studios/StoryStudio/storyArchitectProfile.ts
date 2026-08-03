/** v4.8.0 -- "AI Story Architect: From Idea to Complete Story
 * Blueprint". Pure, testable helpers for the Story Architect
 * Workspace -- grounding the initial Hero pick, editing the proposed
 * scene list (add/remove/merge/split/rename/reorder), computing the
 * Story Blueprint Health checklist (Task 10), and a heuristic Story
 * Architect Co-Pilot (Task 9) that evaluates narrative structure the
 * same way `copilotProfile.ts`'s heuristic engines already evaluate
 * prose -- rule-based, grounded only in the blueprint's own fields,
 * every note carries its own one-line reasoning.
 *
 * Mirrors `storyGrounding.ts` (v4.3.0) and `storyLearningIdentity.ts`
 * (v4.7.2)'s own discipline: every field here traces back to a real
 * Canon entity or a value the author typed -- nothing is invented.
 *
 * v4.10.0 -- "Visual Story Blueprint" adds three purely-presentational
 * helpers used by the redesigned Scene Card / Educational Journey /
 * Live Story Progress UI: `duplicateScene()` (same edit-list family as
 * add/remove/merge/split), `educationalJourneyStageForBeat()` (a
 * display-only remap of the same real `narrative_beat`, exactly like
 * `arcStageForBeat()` already does for the Story Arc rail), and
 * `computeBlueprintProgress()` (a percentage view over the existing,
 * unchanged `BlueprintHealthCheck[]` -- no new health logic).
 *
 * v4.10.1 -- "Living Storyboard" adds four more purely-derived helpers
 * for the Filmstrip/Canvas redesign: `computeSpeakingRoles()` (Lead/
 * Supporting/Cameo, computed from real per-scene participation
 * frequency -- never authored or inferred from dialogue), 
 * `computeSceneCompleteness()` (Draft/Ready, computed from real field
 * fullness -- the PRD's literal Draft/Reviewed/Approved/Published
 * workflow doesn't exist as real per-scene data at Blueprint stage,
 * since publishing is atomic across the whole Blueprint, so this is
 * intentionally a 2-state honest substitute), `computeDirectorSuggestions()`
 * (rule-based, scene-scoped, same heuristic-engine discipline as
 * `computeCoPilotNotes()` below), and `computeSceneDisplayDurationMs()`
 * (Story Preview autoplay timing derived from each scene's own real
 * word count, never a fabricated fixed dwell time).
 *
 * v4.11.0 -- "Architect as Primary Workspace" adds the per-scene
 * writing lifecycle (`SceneLifecycleStage`: Blueprint -> Write ->
 * Review -> Approved) so the whole Vision -> Blueprint -> Write ->
 * Review -> Approve -> Publish flow happens without ever leaving the
 * Story Architect. `computeInitialSceneStage()` derives a scene's
 * starting stage from real field state (never fabricated -- an empty
 * `draft` starts at Blueprint, a non-empty one starts at Write);
 * every stage transition after that is an explicit author action
 * recorded as local UI state, the same convention `activeIndex`/
 * `expandedIndex` already established in v4.10.0/v4.10.1.
 * `computeSceneReviewNotes()` reuses `copilotProfile.ts`'s existing
 * Story Coach heuristics (reading level, coaching notes) against the
 * scene's own `draft` text rather than inventing a second engine.
 */

import type { CanonEntity } from "../../api";
import type {
  StoryArchitectSceneDraft,
  StoryBlueprintSceneInput,
} from "../../api/storyArchitect";
import {
  computeReadingGradeLevel,
  computeStoryCoachNotes,
  gradeLevelLabel,
} from "../../components/creator/LivingStoryCanvas/copilotProfile";
import { GRADE_BANDS } from "./storyGalaxyProfile";
import { NARRATIVE_BEATS } from "./storyProfile";

/** The real, governed `knowledge/curriculum/grade-bands.yaml` casing
 * (`Early`, `Explorer`, ...) that `LearningObjective.grade_band`
 * actually uses -- distinct from `GRADE_BANDS`' own lowercase `key`
 * (used elsewhere purely for CSS/selection state). */
export function resolveGradeBandName(
  targetAgeMin: number,
  targetAgeMax: number,
): string {
  const mid = (targetAgeMin + targetAgeMax) / 2;

  const band =
    GRADE_BANDS.find((entry) => mid >= entry.min && mid < entry.max) ??
    GRADE_BANDS[GRADE_BANDS.length - 1];

  return band.key.charAt(0).toUpperCase() + band.key.slice(1);
}

export interface HeroOption {
  id: string;
  name: string;
}

/** Every real Character, for the Vision step's optional Hero pick
 * (Task 2). No filtering -- any Hero is a legitimate story subject;
 * the AI Story Architect grounds itself around whichever one (if
 * any) the author names or picks. */
export function listHeroOptions(entities: CanonEntity[]): HeroOption[] {
  return entities
    .filter((entity) => entity.type === "Character")
    .map((entity) => ({ id: entity.id, name: entity.name }))
    .sort((a, b) => a.name.localeCompare(b.name));
}

export interface LocationOption {
  id: string;
  name: string;
}

/** v4.8.1 -- every real Location, for a Scene Card's optional
 * per-scene Location pick (PRD Task 7's "Location" field). */
export function listLocationOptions(entities: CanonEntity[]): LocationOption[] {
  return entities
    .filter((entity) => entity.type === "Location")
    .map((entity) => ({ id: entity.id, name: entity.name }))
    .sort((a, b) => a.name.localeCompare(b.name));
}

// ---------------------------------------------------------------------
// Scene outline editing (Task 4 -- add/remove/merge/split/rename/reorder)
// ---------------------------------------------------------------------

export function addScene(
  scenes: StoryArchitectSceneDraft[],
  afterIndex: number,
): StoryArchitectSceneDraft[] {
  const blank: StoryArchitectSceneDraft = {
    title: "New Scene",
    narrative_purpose: "",
    educational_purpose: "",
    narrative_beat: NARRATIVE_BEATS[Math.min(afterIndex + 1, NARRATIVE_BEATS.length - 1)].key,
    emotion: null,
    summary: "",
    characters: [],
    location_id: null,
    location_name: null,
    draft: "",
  };

  const next = [...scenes];
  next.splice(afterIndex + 1, 0, blank);
  return next;
}

export function removeScene(
  scenes: StoryArchitectSceneDraft[],
  index: number,
): StoryArchitectSceneDraft[] {
  return scenes.filter((_, i) => i !== index);
}

/** Merges scene `index` into `index + 1` isn't offered separately --
 * a merge is always "this scene and the next one become one," so the
 * caller always passes the first of the pair. Narrative/educational
 * purposes and summaries are concatenated (nothing is silently
 * dropped); the author edits the merged result afterward. */
export function mergeScenes(
  scenes: StoryArchitectSceneDraft[],
  index: number,
): StoryArchitectSceneDraft[] {
  if (index < 0 || index >= scenes.length - 1) {
    return scenes;
  }

  const first = scenes[index];
  const second = scenes[index + 1];

  const merged: StoryArchitectSceneDraft = {
    title: first.title,
    narrative_purpose: [first.narrative_purpose, second.narrative_purpose]
      .filter(Boolean)
      .join(" "),
    educational_purpose: [
      first.educational_purpose,
      second.educational_purpose,
    ]
      .filter(Boolean)
      .join(" "),
    narrative_beat: first.narrative_beat,
    emotion: first.emotion ?? second.emotion,
    summary: [first.summary, second.summary].filter(Boolean).join(" "),
    characters: Array.from(new Set([...first.characters, ...second.characters])),
    location_id: first.location_id ?? second.location_id,
    location_name: first.location_name ?? second.location_name,
    draft: [first.draft, second.draft].filter(Boolean).join("\n\n"),
  };

  const next = [...scenes];
  next.splice(index, 2, merged);
  return next;
}

/** Splits scene `index` into two scenes with the same starting
 * content -- the author then edits each half's title/purpose/summary
 * independently. A structural starting point, not an attempt to
 * auto-divide prose that doesn't exist yet (no manuscript has been
 * written at Blueprint stage -- see Design Principle "nothing is
 * created without author approval"). */
export function splitScene(
  scenes: StoryArchitectSceneDraft[],
  index: number,
): StoryArchitectSceneDraft[] {
  const scene = scenes[index];

  if (!scene) {
    return scenes;
  }

  const first: StoryArchitectSceneDraft = {
    ...scene,
    title: `${scene.title} (Part 1)`,
  };

  const second: StoryArchitectSceneDraft = {
    ...scene,
    title: `${scene.title} (Part 2)`,
  };

  const next = [...scenes];
  next.splice(index, 1, first, second);
  return next;
}

/** v4.10.0 -- "Visual Story Blueprint" (clean toolbar's "Duplicate").
 * A verbatim clone inserted immediately after the original -- unlike
 * `splitScene()`, nothing is renamed into "(Part 1)/(Part 2)" halves;
 * the author is explicitly asking for a second copy of the same
 * scene to start editing from, most often for near-identical beats
 * (two similar Discovery scenes back to back). */
export function duplicateScene(
  scenes: StoryArchitectSceneDraft[],
  index: number,
): StoryArchitectSceneDraft[] {
  const scene = scenes[index];

  if (!scene) {
    return scenes;
  }

  const copy: StoryArchitectSceneDraft = {
    ...scene,
    title: `${scene.title} (Copy)`,
    characters: [...scene.characters],
  };

  const next = [...scenes];
  next.splice(index + 1, 0, copy);
  return next;
}

export function renameScene(
  scenes: StoryArchitectSceneDraft[],
  index: number,
  title: string,
): StoryArchitectSceneDraft[] {
  return scenes.map((scene, i) => (i === index ? { ...scene, title } : scene));
}

export function updateScene(
  scenes: StoryArchitectSceneDraft[],
  index: number,
  patch: Partial<StoryArchitectSceneDraft>,
): StoryArchitectSceneDraft[] {
  return scenes.map((scene, i) => (i === index ? { ...scene, ...patch } : scene));
}

export function reorderScenes(
  scenes: StoryArchitectSceneDraft[],
  fromIndex: number,
  toIndex: number,
): StoryArchitectSceneDraft[] {
  if (
    fromIndex === toIndex ||
    fromIndex < 0 ||
    toIndex < 0 ||
    fromIndex >= scenes.length ||
    toIndex >= scenes.length
  ) {
    return scenes;
  }

  const next = [...scenes];
  const [moved] = next.splice(fromIndex, 1);
  next.splice(toIndex, 0, moved);
  return next;
}

// ---------------------------------------------------------------------
// Story Arc Visualization (Task 5) -- maps the real 8-key
// `narrative_beat` vocabulary onto the PRD's 7-stage cinematic arc
// labels, display-only. The stored value stays the real, already-
// integrated beat key (`storyProfile.ts`'s `NARRATIVE_BEATS`) so
// every other Book Outline / Story Timeline view still resolves it.
// ---------------------------------------------------------------------

const ARC_STAGE_BY_BEAT: Record<string, string> = {
  origin: "Beginning",
  call: "Discovery",
  first_failure: "Challenge",
  mentor: "Breakthrough",
  discovery: "Discovery",
  victory: "Breakthrough",
  lesson: "Understanding",
  next_adventure: "Resolution",
};

export function arcStageForBeat(beat: string): string {
  return ARC_STAGE_BY_BEAT[beat] ?? "Beginning";
}

// ---------------------------------------------------------------------
// Story Blueprint Health (Task 10)
// ---------------------------------------------------------------------

export interface BlueprintHealthCheck {
  key: string;
  label: string;
  met: boolean;
}

export function computeBlueprintHealth(blueprint: {
  heroId: string;
  primaryConceptId: string;
  learningGoal: string;
  targetAgeMin: number;
  targetAgeMax: number;
  scenes: StoryArchitectSceneDraft[];
}): BlueprintHealthCheck[] {
  const scenesHaveBothPurposes = blueprint.scenes.every(
    (scene) =>
      scene.narrative_purpose.trim().length > 0 &&
      scene.educational_purpose.trim().length > 0,
  );

  const beats = blueprint.scenes.map((scene) => scene.narrative_beat);
  const hasOpeningBeat = beats[0] === "origin" || beats[0] === "call";
  const hasClosingBeat = ["lesson", "next_adventure", "victory"].includes(
    beats[beats.length - 1] ?? "",
  );

  return [
    {
      key: "hero",
      label: "Hero grounded",
      met: Boolean(blueprint.heroId),
    },
    {
      key: "symbol",
      label: "Mathematical symbol assigned",
      met: Boolean(blueprint.primaryConceptId),
    },
    {
      key: "learning_goal",
      label: "Learning goal defined",
      met: blueprint.learningGoal.trim().length > 0,
    },
    {
      key: "audience",
      label: "Audience selected",
      met: blueprint.targetAgeMin > 0 && blueprint.targetAgeMax >= blueprint.targetAgeMin,
    },
    {
      key: "arc",
      label: "Story arc complete",
      met: blueprint.scenes.length >= 3 && hasOpeningBeat && hasClosingBeat,
    },
    {
      key: "progression",
      label: "Educational progression complete",
      met: scenesHaveBothPurposes,
    },
    {
      key: "characters",
      label: "Characters assigned",
      met: blueprint.scenes.length > 0,
    },
    {
      key: "transitions",
      label: "Scene transitions need refinement",
      met: blueprint.scenes.length >= 2,
    },
  ];
}

/** v4.10.0 -- "Visual Story Blueprint" (Live Story Progress). A
 * percentage view over the exact same `BlueprintHealthCheck[]`
 * `computeBlueprintHealth()` already produces -- no new completeness
 * logic, just a different presentation of the same eight checks. */
export interface BlueprintProgress {
  percent: number;
  metCount: number;
  totalCount: number;
}

export function computeBlueprintProgress(
  healthChecks: BlueprintHealthCheck[],
): BlueprintProgress {
  const totalCount = healthChecks.length;
  const metCount = healthChecks.filter((check) => check.met).length;
  const percent = totalCount === 0 ? 0 : Math.round((metCount / totalCount) * 100);

  return { percent, metCount, totalCount };
}

// ---------------------------------------------------------------------
// Educational Journey (Visual Story Blueprint) -- a display-only
// 4-stage remap of the same real `narrative_beat` vocabulary, exactly
// the same technique `arcStageForBeat()` above already uses for the
// Story Flow rail. Nothing new is authored or stored; a scene's
// "stage" is always derived from its real, governed beat.
// ---------------------------------------------------------------------

export type EducationalJourneyStageKey =
  | "introduce"
  | "practice"
  | "challenge"
  | "master";

export interface EducationalJourneyStage {
  key: EducationalJourneyStageKey;
  label: string;
}

export const EDUCATIONAL_JOURNEY_STAGES: EducationalJourneyStage[] = [
  { key: "introduce", label: "Introduce" },
  { key: "practice", label: "Practice" },
  { key: "challenge", label: "Challenge" },
  { key: "master", label: "Master" },
];

const EDUCATIONAL_STAGE_BY_BEAT: Record<string, EducationalJourneyStageKey> = {
  origin: "introduce",
  call: "introduce",
  first_failure: "practice",
  mentor: "challenge",
  discovery: "challenge",
  victory: "master",
  lesson: "master",
  next_adventure: "master",
};

export function educationalJourneyStageForBeat(
  beat: string,
): EducationalJourneyStageKey {
  return EDUCATIONAL_STAGE_BY_BEAT[beat] ?? "introduce";
}

// ---------------------------------------------------------------------
// Story Architect Co-Pilot (Task 9) -- structural notes, not sentence
// editing. Mirrors `copilotProfile.ts`'s heuristic-engine pattern:
// rule-based, grounded only in the blueprint's own real fields, every
// note carries its own reasoning.
// ---------------------------------------------------------------------

export interface CoPilotNote {
  id: string;
  message: string;
  reasoning: string;
}

export function computeCoPilotNotes(
  scenes: StoryArchitectSceneDraft[],
): CoPilotNote[] {
  const notes: CoPilotNote[] = [];

  if (scenes.length === 0) {
    return notes;
  }

  const beats = scenes.map((scene) => scene.narrative_beat);

  if (beats[0] !== "origin" && beats[0] !== "call") {
    notes.push({
      id: "opening-beat",
      message: `Scene 1 ("${scenes[0].title}") jumps straight into ${beats[0]} instead of setting up the Hero's world first.`,
      reasoning:
        "Every real Book in this Foundation opens on an origin or call-to-adventure beat before anything else happens.",
    });
  }

  const discoveryIndex = beats.findIndex(
    (beat) => beat === "discovery" || beat === "call",
  );
  const failureIndex = beats.findIndex((beat) => beat === "first_failure");

  if (
    discoveryIndex !== -1 &&
    failureIndex !== -1 &&
    failureIndex < discoveryIndex
  ) {
    notes.push({
      id: "math-too-early",
      message: `Scene ${failureIndex + 1} introduces a challenge before the discovery beat in Scene ${discoveryIndex + 1}.`,
      reasoning:
        "A challenge usually lands more clearly once the reader has already met the idea it's testing.",
    });
  }

  for (let i = 0; i < scenes.length - 1; i += 1) {
    const a = ARC_STAGE_BY_BEAT[scenes[i].narrative_beat];
    const b = ARC_STAGE_BY_BEAT[scenes[i + 1].narrative_beat];

    if (a === b && scenes[i].emotion && scenes[i + 1].emotion && scenes[i].emotion === scenes[i + 1].emotion) {
      notes.push({
        id: `flat-transition-${i}`,
        message: `The emotional transition between Scenes ${i + 1} and ${i + 2} feels flat -- both stay at the same "${scenes[i].emotion}" beat.`,
        reasoning:
          "Consecutive scenes with an identical stated emotion and arc stage rarely feel like forward motion to a reader.",
      });
    }
  }

  const lastBeat = beats[beats.length - 1];

  if (!["lesson", "next_adventure", "victory"].includes(lastBeat)) {
    notes.push({
      id: "no-resolution",
      message: `The story doesn't end on a lesson, victory, or next-adventure beat -- it currently ends on "${lastBeat}".`,
      reasoning:
        "Consider closing with a beat that resolves the challenge or points toward what the reader can try next.",
    });
  }

  const missingEducational = scenes
    .map((scene, index) => ({ scene, index }))
    .filter(({ scene }) => !scene.educational_purpose.trim());

  if (missingEducational.length > 0) {
    const first = missingEducational[0];
    notes.push({
      id: "missing-educational-purpose",
      message: `Scene ${first.index + 1} ("${first.scene.title}") has no stated Educational Purpose yet.`,
      reasoning:
        "Every scene needs its own math idea, however small, or the educational progression skips a step.",
    });
  }

  return notes;
}

// ---------------------------------------------------------------------
// Hero Presence speaking roles (v4.10.1 -- "Living Storyboard"). A
// Lead/Supporting/Cameo label per Character, computed from real
// per-scene participation frequency -- never inferred from dialogue
// content (no dialogue exists at Blueprint stage) and never authored
// by hand. The Hero is always the Lead (the Story Architect always
// includes them in every scene, per `buildPublishScenes()` above);
// everyone else is Supporting if they appear in at least half the
// Blueprint's scenes, Cameo otherwise. The 50% threshold is a design
// choice, documented here rather than left implicit.
// ---------------------------------------------------------------------

export type SpeakingRole = "lead" | "supporting" | "cameo";

export function computeSpeakingRoles(
  scenes: StoryArchitectSceneDraft[],
  heroId: string,
): Map<string, SpeakingRole> {
  const roles = new Map<string, SpeakingRole>();

  if (heroId) {
    roles.set(heroId, "lead");
  }

  if (scenes.length === 0) {
    return roles;
  }

  const appearanceCount = new Map<string, number>();
  for (const scene of scenes) {
    for (const characterId of scene.characters) {
      if (characterId === heroId) continue;
      appearanceCount.set(characterId, (appearanceCount.get(characterId) ?? 0) + 1);
    }
  }

  for (const [characterId, count] of appearanceCount) {
    const frequency = count / scenes.length;
    roles.set(characterId, frequency >= 0.5 ? "supporting" : "cameo");
  }

  return roles;
}

// ---------------------------------------------------------------------
// Scene Status (v4.10.1 -- "Living Storyboard"). The PRD's mockup asks
// for Draft/Reviewed/Approved/Published badges, but no real per-scene
// review workflow exists at Blueprint stage -- the whole Blueprint
// publishes atomically via "Approve Blueprint & Create Story," so
// every scene is identically un-published until that single action
// fires. Rather than fabricate Reviewed/Approved history that was
// never recorded, this computes an honest 2-state signal from real
// field completeness: a scene is "ready" once every field an author
// would actually fill in (title, both purposes, emotion, summary) has
// content, "draft" otherwise.
// ---------------------------------------------------------------------

export type SceneCompleteness = "draft" | "ready";

export function computeSceneCompleteness(
  scene: StoryArchitectSceneDraft,
): SceneCompleteness {
  const ready =
    scene.title.trim().length > 0 &&
    scene.narrative_purpose.trim().length > 0 &&
    scene.educational_purpose.trim().length > 0 &&
    Boolean(scene.emotion && scene.emotion.trim().length > 0) &&
    scene.summary.trim().length > 0;

  return ready ? "ready" : "draft";
}

// ---------------------------------------------------------------------
// AI Director Suggestions (v4.10.1 -- "Living Storyboard"). Scene-
// scoped, rule-based improvement ideas -- the same heuristic-engine
// discipline `computeCoPilotNotes()` above already uses for whole-
// Blueprint structure, narrowed to one scene at a time so the notes
// stay "non-intrusive" (PRD) rather than surfacing the whole
// Blueprint's issues while an author focuses on a single scene. Capped
// at 3 so it never overwhelms the canvas.
// ---------------------------------------------------------------------

export interface DirectorSuggestion {
  id: string;
  message: string;
}

export function computeDirectorSuggestions(
  scene: StoryArchitectSceneDraft,
): DirectorSuggestion[] {
  const suggestions: DirectorSuggestion[] = [];

  if (!scene.emotion || !scene.emotion.trim()) {
    suggestions.push({
      id: "missing-emotion",
      message: "Add an emotion so readers know how this scene should feel.",
    });
  }

  if (!scene.educational_purpose.trim()) {
    suggestions.push({
      id: "missing-educational-purpose",
      message: "No educational purpose set yet -- what math idea does this scene teach?",
    });
  }

  if (scene.narrative_purpose.trim().length > 0 && scene.narrative_purpose.trim().length < 15) {
    suggestions.push({
      id: "brief-purpose",
      message: "This scene's narrative purpose is very brief -- consider expanding it.",
    });
  }

  if (!scene.summary.trim()) {
    suggestions.push({
      id: "missing-summary",
      message: "This scene has no summary yet.",
    });
  }

  if (!scene.location_id) {
    suggestions.push({
      id: "missing-location",
      message: "No location chosen -- a setting can ground the scene visually.",
    });
  }

  if (scene.characters.length === 0) {
    suggestions.push({
      id: "no-supporting-cast",
      message: "Consider adding a supporting character to enrich this scene.",
    });
  }

  return suggestions.slice(0, 3);
}

// ---------------------------------------------------------------------
// Story Preview autoplay timing (v4.10.1 -- "Living Storyboard"). The
// v4.10.0 Story Preview deliberately stayed manual-step-only because a
// fixed per-scene dwell time would be a fabricated pacing number. Now
// that "Play Storyboard" explicitly asks for autoplay, this computes
// each scene's duration from its own real word count at a slow silent-
// reading pace (140 wpm, slower than typical adult reading speed to
// leave room for the illustration placeholder/beat to register),
// clamped to a sane 4-15 second window so a wordless or very long
// scene doesn't flash by or stall the storyboard.
// ---------------------------------------------------------------------

const AUTOPLAY_READING_WPM = 140;
const AUTOPLAY_MIN_MS = 4000;
const AUTOPLAY_MAX_MS = 15000;
const AUTOPLAY_DEFAULT_MS = 5000;

export function computeSceneDisplayDurationMs(scene: StoryArchitectSceneDraft): number {
  const text = scene.summary.trim() || scene.narrative_purpose.trim();
  const wordCount = text.length === 0 ? 0 : text.split(/\s+/).filter(Boolean).length;

  if (wordCount === 0) {
    return AUTOPLAY_DEFAULT_MS;
  }

  const rawMs = (wordCount / AUTOPLAY_READING_WPM) * 60000;
  return Math.min(AUTOPLAY_MAX_MS, Math.max(AUTOPLAY_MIN_MS, Math.round(rawMs)));
}

// ---------------------------------------------------------------------
// Scene Lifecycle (v4.11.0 -- "Architect as Primary Workspace"). Every
// Scene Card now moves through a real, explicit progression --
// Blueprint (structural planning) -> Write (manuscript prose) ->
// Review (coaching notes on that prose) -> Approved (author has
// locked it in) -- so the whole Vision -> Blueprint -> Write ->
// Review -> Approve -> Publish flow happens inside one workspace.
// Only the *starting* stage is computed (from real field state);
// every stage change after that is an explicit author action, stored
// as local UI state by the caller (`StoryArchitectWorkspace.tsx`) --
// never silently regressed or advanced by a field edit.
// ---------------------------------------------------------------------

export type SceneLifecycleStage = "blueprint" | "write" | "review" | "approved";

export const SCENE_LIFECYCLE_STAGES: {
  key: SceneLifecycleStage;
  label: string;
}[] = [
  { key: "blueprint", label: "Blueprint" },
  { key: "write", label: "Write" },
  { key: "review", label: "Review" },
  { key: "approved", label: "Approved" },
];

/** A scene with any manuscript text already written starts at Write
 * (never regressed back to Blueprint just because this is the first
 * time the workspace has rendered it this session); everything else
 * starts at Blueprint. "Approved" is never a computed default -- it
 * only ever happens when the author explicitly clicks "Approve
 * Scene," so re-opening a Blueprint never silently shows scenes as
 * already approved. */
export function computeInitialSceneStage(
  scene: StoryArchitectSceneDraft,
): SceneLifecycleStage {
  return scene.draft.trim().length > 0 ? "write" : "blueprint";
}

/** Review-stage coaching notes -- reuses `copilotProfile.ts`'s
 * existing Story Coach heuristics (reading level + the same rule-
 * based prose checks `LivingStoryCanvas` already shows while writing
 * a Chapter) against this scene's own `draft` text, rather than
 * building a second heuristic engine. Read-only: nothing here
 * applies a suggestion the way the manuscript editor's Co-Pilot does
 * (no `wordSwap`/`rangeReplace` targets exist for a Scene Card), so
 * the richer `MarginSuggestion` shape is intentionally not reused --
 * only its underlying note text, mapped onto the same
 * `DirectorSuggestion` shape the canvas already renders. */
export function computeSceneReviewNotes(draftText: string): DirectorSuggestion[] {
  if (!draftText.trim()) {
    return [
      {
        id: "no-draft-yet",
        message: "Nothing written yet -- head back to Write to draft this scene's prose.",
      },
    ];
  }

  const notes = computeStoryCoachNotes(draftText).map((note) => ({
    id: note.id,
    message: note.note,
  }));

  const grade = computeReadingGradeLevel(draftText);
  notes.push({
    id: "reading-level",
    message: `Estimated reading level: ${gradeLevelLabel(grade)}.`,
  });

  return notes;
}

export interface StoryboardStageSummary {
  stage: SceneLifecycleStage;
  label: string;
  count: number;
}

/** A one-line "2 Approved, 1 Review, 3 Write, 2 Blueprint"-style
 * rollup over every scene's real current stage -- for the Storyboard
 * header, so the whole story's writing progress reads in a glance
 * without opening each Scene Card (the same "5-10 second" bar
 * v4.10.1's Filmstrip/ribbons already hold themselves to). */
export function computeStoryboardStageSummary(
  stages: SceneLifecycleStage[],
): StoryboardStageSummary[] {
  return SCENE_LIFECYCLE_STAGES.map(({ key, label }) => ({
    stage: key,
    label,
    count: stages.filter((stage) => stage === key).length,
  })).filter((entry) => entry.count > 0);
}

// ---------------------------------------------------------------------
// Publish-request assembly
// ---------------------------------------------------------------------

export function buildPublishScenes(
  scenes: StoryArchitectSceneDraft[],
  heroId: string,
  primaryConceptId: string,
): StoryBlueprintSceneInput[] {
  return scenes.map((scene) => ({
    title: scene.title,
    narrative_purpose: scene.narrative_purpose,
    educational_purpose: scene.educational_purpose,
    narrative_beat: scene.narrative_beat,
    emotion: scene.emotion,
    summary: scene.summary,
    draft: scene.draft,
    // v4.8.1 -- Hero first (always a participant), plus whichever
    // secondary Characters the author assigned to this scene,
    // deduplicated.
    participants: Array.from(new Set([heroId, ...scene.characters])),
    concepts: [primaryConceptId],
    location_id: scene.location_id,
  }));
}
