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
 */

import type { CanonEntity } from "../../api";
import type {
  StoryArchitectSceneDraft,
  StoryBlueprintSceneInput,
} from "../../api/storyArchitect";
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
    // v4.8.1 -- Hero first (always a participant), plus whichever
    // secondary Characters the author assigned to this scene,
    // deduplicated.
    participants: Array.from(new Set([heroId, ...scene.characters])),
    concepts: [primaryConceptId],
    location_id: scene.location_id,
  }));
}
