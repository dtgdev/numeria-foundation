/** v4.35.0 -- "Scene Context & Assisted Story Direction".
 *
 * Pure resolvers that turn a selected Scene into an actionable
 * creative hub: who is in it (governed `participants`), where it
 * happens (governed `location` + the v4.34.0 Living Place identity),
 * its sibling scenes (the real story timeline), and the Story
 * Director's deterministic findings -- each finding naming exactly
 * one authorable Canon field. No placeholders where Canon already
 * knows the answer; no field targets the backend can't write.
 */

import type { CanonEntity } from "../../api";
import type { SceneContextField } from "../../api/sceneContext";

function pointerId(value: unknown): string | null {
  if (value && typeof value === "object") {
    const id = (value as { id?: unknown }).id;
    return typeof id === "string" && id ? id : null;
  }
  return null;
}

function stringList(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((item): item is string => typeof item === "string")
    : [];
}

function readText(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value : null;
}

export interface SceneContext {
  /** Governed participants, in Canon order. */
  characters: CanonEntity[];
  /** Governed setting (Scene.location.id), when authored. */
  location: CanonEntity | null;
  /** Governed concepts, in Canon order. */
  concepts: CanonEntity[];
  /** The scene's book, when governed. */
  book: CanonEntity | null;
  /** All sibling scenes of the same book (including this one),
   * ordered by id -- the real story timeline. */
  siblings: CanonEntity[];
}

export function resolveSceneContext(
  scene: CanonEntity,
  entities: CanonEntity[],
): SceneContext {
  const byId = new Map(entities.map((entity) => [entity.id, entity]));

  const characters = stringList(scene.data.participants)
    .map((id) => byId.get(id))
    .filter((entity): entity is CanonEntity => Boolean(entity));

  const locationId = pointerId(scene.data.location);
  const location = locationId ? byId.get(locationId) ?? null : null;

  const concepts = stringList(scene.data.concepts)
    .map((id) => byId.get(id))
    .filter((entity): entity is CanonEntity => Boolean(entity));

  const bookId = pointerId(scene.data.book);
  const book = bookId ? byId.get(bookId) ?? null : null;

  const siblings = bookId
    ? entities
        .filter(
          (entity) =>
            entity.type === "Scene" &&
            pointerId(entity.data.book) === bookId,
        )
        .sort((a, b) => a.id.localeCompare(b.id))
    : [];

  return { characters, location, concepts, book, siblings };
}

export interface SceneFinding {
  id: string;
  severity: "warning" | "info";
  title: string;
  message: string;
  /** The exact governed Canon field this finding is about --
   * the Story Director always knows what it is helping author. */
  field: SceneContextField;
  /** Whether the Help Me flow can author this field. */
  authorable: boolean;
}

/** Deterministic Story Director findings for a Scene. Same spirit as
 * EducationalCompletenessValidator (v4.31.0), scoped to the fields
 * the assisted-authoring backend can write. Never AI. */
export function resolveSceneFindings(
  scene: CanonEntity,
): SceneFinding[] {
  const findings: SceneFinding[] = [];
  const learning =
    scene.data.learning && typeof scene.data.learning === "object"
      ? (scene.data.learning as Record<string, unknown>)
      : {};

  if (!readText(learning.learning_objective)) {
    findings.push({
      id: `${scene.id}-learning-objective`,
      severity: "warning",
      title: "Learning goal is missing",
      message:
        "This scene has no governed learning objective -- what " +
        "should a reader be able to do after it?",
      field: "learning.learning_objective",
      authorable: true,
    });
  }

  if (!readText(learning.mathematical_focus)) {
    findings.push({
      id: `${scene.id}-mathematical-focus`,
      severity: "warning",
      title: "Mathematical focus is missing",
      message:
        "Name the single mathematical idea this scene teaches so " +
        "the learning arc stays honest.",
      field: "learning.mathematical_focus",
      authorable: true,
    });
  }

  if (!readText(learning.misconception)) {
    findings.push({
      id: `${scene.id}-misconception`,
      severity: "info",
      title: "Misconception is missing",
      message:
        "Which common misunderstanding does this scene address? " +
        "Naming it makes the scene teachable.",
      field: "learning.misconception",
      authorable: true,
    });
  }

  const atmosphere = scene.data.atmosphere;
  if (
    !atmosphere ||
    typeof atmosphere !== "object" ||
    !Array.isArray((atmosphere as { mood?: unknown }).mood)
  ) {
    findings.push({
      id: `${scene.id}-atmosphere`,
      severity: "info",
      title: "Atmosphere is missing",
      message:
        "Time of day, weather, and mood let Artwork and Animation " +
        "resolve this scene's feel from Canon.",
      field: "atmosphere",
      authorable: true,
    });
  }

  if (!pointerId(scene.data.location)) {
    findings.push({
      id: `${scene.id}-location`,
      severity: "warning",
      title: "Location is missing",
      message:
        "Every scene happens somewhere in the Living World -- give " +
        "it a governed place.",
      field: "location",
      authorable: true,
    });
  }

  return findings;
}
