import type { CanonEntity } from "../../../api";
import type { ArtworkPreview } from "../../../api/artwork-authoring";

/** Pure, side-effect-free helpers for v1.11.0 ("Scene Illustration
 * Storytelling Pass"). Same reasoning `bookProfile.ts`/
 * `dashboardProfile.ts` already established: the full entity graph
 * `useStudio()` loads once for the whole app already carries every
 * field this module reads (`Scene.narrative_beat`/`atmosphere`/
 * `summary`/`misconception_addressed` from v0.46.0/v0.63.0's Story
 * Cinematics work, `ScenePlan.sequence`/`purpose` from v1.6.0's Scene
 * Planning Foundation, and the `Reel`/`AnimationDirection` pointers
 * from v0.75.0/v0.84.0) -- no new backend endpoint needed, the graph
 * already has it.
 */

function readPointerId(value: unknown): string | null {
  if (value && typeof value === "object") {
    const id = (value as { id?: unknown }).id;
    return typeof id === "string" && id ? id : null;
  }
  return null;
}

function readText(entity: CanonEntity | null | undefined, key: string): string | null {
  const value = entity?.data[key];
  return typeof value === "string" && value.trim() ? value.trim() : null;
}

export interface SceneCreativeContext {
  /** `ScenePlan.sequence` -- the scene's position within its Book,
   * e.g. "Scene 4". `null` when no ScenePlan resolves for this Scene
   * yet (a Scene can have an illustration slot before it's been
   * formally sequenced into a production plan). */
  sequence: number | null;
  narrativeBeat: string | null;
  mood: string[];
  /** `ScenePlan.purpose` -- why this scene exists in the production,
   * not what happens in it. */
  purpose: string | null;
  /** `Scene.misconception_addressed`, falling back to
   * `Scene.transition_to_lesson` -- both are Story Production Card
   * fields (v0.46.0) written specifically to answer "what does this
   * scene teach," the closest existing governed field to "Educational
   * Focus." */
  educationalFocus: string | null;
  /** The creative brief's own "what to illustrate" -- `Scene.summary`
   * falling back to `Scene.visual_action`. */
  goal: string | null;
}

export function resolveSceneCreativeContext(
  sceneId: string,
  entities: CanonEntity[],
): SceneCreativeContext {
  const scene = entities.find((entity) => entity.id === sceneId) ?? null;

  const scenePlan =
    entities.find(
      (entity) => entity.type === "ScenePlan" && readPointerId(entity.data.scene) === sceneId,
    ) ?? null;

  const moodRaw = (scene?.data.atmosphere as { mood?: unknown } | undefined)?.mood;
  const mood = Array.isArray(moodRaw)
    ? moodRaw.filter((m): m is string => typeof m === "string")
    : [];

  const sequenceRaw = scenePlan?.data.sequence;

  return {
    sequence: typeof sequenceRaw === "number" ? sequenceRaw : null,
    narrativeBeat: readText(scene, "narrative_beat"),
    mood,
    purpose: readText(scenePlan, "purpose"),
    educationalFocus: readText(scene, "misconception_addressed") ?? readText(scene, "transition_to_lesson"),
    goal: readText(scene, "summary") ?? readText(scene, "visual_action"),
  };
}

export interface DownstreamConsumer {
  label: string;
  present: boolean;
  name: string | null;
}

export interface DownstreamImpact {
  book: DownstreamConsumer;
  reel: DownstreamConsumer;
  animation: DownstreamConsumer;
}

/** Which already-compiled/directed production artifacts read from
 * this Scene's Book -- so publishing a new illustration take here
 * reinforces Numeria's "single source of truth" story: everything
 * listed here is downstream of the same Book, not a separate copy. */
export function resolveDownstreamImpact(
  bookId: string | null,
  bookTitle: string | null,
  entities: CanonEntity[],
): DownstreamImpact {
  const reel = bookId
    ? entities.find(
        (entity) => entity.type === "Reel" && readPointerId(entity.data.book) === bookId,
      ) ?? null
    : null;

  const animation = reel
    ? entities.find(
        (entity) =>
          entity.type === "AnimationDirection" && readPointerId(entity.data.reel) === reel.id,
      ) ?? null
    : null;

  return {
    book: { label: "Book", present: Boolean(bookId), name: bookTitle },
    reel: { label: "Story Reel", present: Boolean(reel), name: reel?.name ?? null },
    animation: {
      label: "Animation",
      present: Boolean(animation),
      name: animation?.name ?? null,
    },
  };
}

export interface PipelineStage {
  key: string;
  label: string;
  done: boolean;
}

/** The 7-stage governed workflow indicator: Scene Planned -> Creative
 * Brief -> Generate -> Review -> Approve -> Publish -> Book Updates
 * Automatically. Every stage is a ratchet (once true, stays
 * true-looking for anything downstream of it) derived entirely from
 * data this panel already has in hand -- no new resolution. */
export function buildScenePipeline(params: {
  scenePlanned: boolean;
  briefResolved: boolean;
  currentArtwork: ArtworkPreview | null;
  bookPlaced: boolean;
}): PipelineStage[] {
  const { scenePlanned, briefResolved, currentArtwork, bookPlaced } = params;

  const generated = Boolean(currentArtwork);
  const reviewed = Boolean(currentArtwork) && currentArtwork!.approval_status !== "draft";
  const approved =
    Boolean(currentArtwork) &&
    (currentArtwork!.approval_status === "approved" || currentArtwork!.published);
  const published = Boolean(currentArtwork?.published);

  // v7.10.0 -- "The Art Department". Relabeled to cinematic language
  // per product feedback ("Creative Journey: Idea -> Sketch ->
  // Illustration -> Review -> Approved -> Published... more
  // cinematic"). Same 7 real stages, same real `done` derivation --
  // only the display label changed, never the underlying signal.
  return [
    { key: "planned", label: "Idea", done: scenePlanned },
    { key: "brief", label: "Creative Direction", done: briefResolved },
    { key: "generate", label: "Illustration", done: generated },
    { key: "review", label: "Review", done: reviewed },
    { key: "approve", label: "Approved", done: approved },
    { key: "publish", label: "Published", done: published },
    { key: "book", label: "Live in the Book", done: published && bookPlaced },
  ];
}
