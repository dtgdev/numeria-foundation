import type { CanonEntity, CanonRelationship } from "../../api";

import type { BookSceneAppearance } from "./storyProfile";
import { readText } from "./storyProfile";

import {
  resolveBookConcepts,
  type ResolvedConcept,
} from "../../components/creator/LivingStoryCanvas/storyGrounding";

import {
  bookAgeRange,
  GRADE_BANDS,
  resolveGradeBand,
} from "./storyGalaxyProfile";

/**
 * v4.7.2 -- "Story Learning Identity". Pure, side-effect-free helpers
 * resolving a Book's real educational identity -- what it teaches,
 * to whom, and how each chapter advances it -- from real Canon data
 * already authored elsewhere in this Foundation. Same discipline as
 * every other `*Profile.ts`/`*Identity.ts` file in this codebase:
 * defensive parsing, honest empty states, never a fabricated value.
 *
 * Two real, previously-unused Canon signals made this release
 * possible without inventing anything:
 * - Every real Scene already carries a real `concepts` id list (not
 *   the free-text `Book.educational_concepts` labels, which
 *   frequently don't name-match any real Concept -- confirmed for
 *   NUM-BOOK-000001 itself). Aggregating a Book's Scenes' real
 *   `concepts` gives an honest, ID-precise "what this story
 *   teaches" signal -- this is now also `resolveBookConcepts()`'s
 *   own fallback (see storyGrounding.ts), so the Learning Identity
 *   Card, the Story Grounding Card, every Co-Pilot module, and the
 *   Galaxy Library's own classification line all agree.
 * - Every real `LearningObjective` entity carries a real
 *   `introduced_in.work_id` pointer to the Book that introduces it
 *   -- a genuine 1:1 mapping today (4 real Books, 4 real
 *   LearningObjectives, one each), not a fabricated pairing.
 */

export interface BookLearningIdentity {
  /** The Book's real most-emphasized Concept (highest Scene-concept
   * frequency, ties broken by earliest introduction) -- `null` only
   * when the Book has no resolvable Concepts at all. */
  primaryConcept: ResolvedConcept | null;
  /** Every other real Concept this Book's Scenes touch, most-taught
   * first -- discoverability tags, not a second "primary". */
  relatedConcepts: ResolvedConcept[];
  /** The real `LearningObjective.objective` text introduced by this
   * Book (`introduced_in.work_id === book.id`), or `""` when no real
   * LearningObjective claims this Book. */
  learningGoal: string;
  /** The LearningObjective entity `learningGoal` was read from, so
   * callers can link to it -- `null` when `learningGoal` is `""`. */
  learningGoalSource: CanonEntity | null;
  /** "{Band} - Ages {min}-{max}" from the Book's real `target_age`
   * range mapped onto this Foundation's real grade bands (the same
   * resolver the Galaxy Hub's difficulty stars already use) --
   * `null` when the Book has no real `target_age`. */
  readerLevel: string | null;
}

/** Real per-Book LearningObjective lookup -- `introduced_in.work_id`
 * is a real, already-authored field on all 4 real LearningObjective
 * records, each pointing at exactly one real Book. */
function resolveLearningObjective(
  book: CanonEntity,
  allEntities: CanonEntity[],
): CanonEntity | null {
  return (
    allEntities.find((entity) => {
      if (entity.type !== "LearningObjective") {
        return false;
      }
      const introducedIn = entity.data.introduced_in;
      const workId =
        introducedIn && typeof introducedIn === "object"
          ? (introducedIn as { work_id?: unknown }).work_id
          : undefined;
      return workId === book.id;
    }) ?? null
  );
}

/** The friendly display name for a Concept -- its real `title` field
 * (a plain-language alias like "Rate of Change" for the "Derivative"
 * Concept, present on 89 of 90 real Concept records) when present,
 * else its formal `name`. Never invented. */
export function conceptDisplayName(concept: CanonEntity): string {
  return readText(concept, "title", concept.name);
}

export function resolveBookLearningIdentity(
  book: CanonEntity,
  allEntities: CanonEntity[],
  bookScenes: BookSceneAppearance[],
): BookLearningIdentity {
  const concepts = resolveBookConcepts(book, allEntities, bookScenes);
  const [primaryConcept = null, ...relatedConcepts] = concepts;

  const learningGoalSource = resolveLearningObjective(book, allEntities);
  const learningGoal = learningGoalSource
    ? readText(learningGoalSource, "objective", "")
    : "";

  const range = bookAgeRange(book);
  const bandKey = resolveGradeBand(book);
  const band = bandKey ? GRADE_BANDS.find((entry) => entry.key === bandKey) : null;
  const bandName = band ? band.label.split(" (")[0] : null;
  const readerLevel =
    range && bandName ? `${bandName} · Ages ${range.min}–${range.max}` : null;

  return {
    primaryConcept,
    relatedConcepts,
    learningGoal,
    learningGoalSource,
    readerLevel,
  };
}

/** Task 4, "Story Readiness". A fixed-order checklist, each item a
 * real, already-resolved fact -- never a diagnostics dump, just the
 * same 6 facts the rest of this card and the Book Outline already
 * surface, restated as a compact glance. */
export interface ReadinessItem {
  key: string;
  label: string;
  met: boolean;
}

export function resolveStoryReadiness(params: {
  hasGalaxy: boolean;
  hasPrimaryHero: boolean;
  hasReaderAge: boolean;
  identity: BookLearningIdentity;
  chaptersComplete: boolean;
  hasChapters: boolean;
}): ReadinessItem[] {
  const { hasGalaxy, hasPrimaryHero, hasReaderAge, identity, chaptersComplete, hasChapters } =
    params;

  return [
    {
      key: "galaxy",
      label: hasGalaxy ? "Galaxy assigned" : "Galaxy not assigned",
      met: hasGalaxy,
    },
    {
      key: "hero",
      label: hasPrimaryHero ? "Primary hero assigned" : "Primary hero missing",
      met: hasPrimaryHero,
    },
    {
      key: "age",
      label: hasReaderAge ? "Reader age assigned" : "Reader age missing",
      met: hasReaderAge,
    },
    {
      key: "concept",
      label: identity.primaryConcept ? "Primary concept assigned" : "Primary concept missing",
      met: Boolean(identity.primaryConcept),
    },
    {
      key: "goal",
      label: identity.learningGoal ? "Learning goal assigned" : "Learning goal missing",
      met: Boolean(identity.learningGoal),
    },
    {
      key: "arc",
      label:
        hasChapters && chaptersComplete
          ? "Chapter learning arc complete"
          : "Chapter learning arc incomplete",
      met: hasChapters && chaptersComplete,
    },
  ];
}

/** Task 3, "Chapter Learning Arc". Real per-Scene `INTRODUCES_CONCEPT`
 * relationships (Scene -> Concept, `relationship_properties.introductory`
 * / `.reinforcement`) each carry a real, hand-authored `description`
 * sentence -- e.g. "The scene begins connecting observed change with
 * the role of Derivative." Preferring the `introductory: true` edge
 * (the scene's headline new idea) over a `reinforcement: true` one
 * keeps the arc's "Math:" line honest about what's actually new in
 * that chapter, not just what it touches. `null` (never invented)
 * when a Scene has no real `INTRODUCES_CONCEPT` edge yet. */
export function resolveChapterMathPurpose(
  sceneId: string,
  introducesConceptRelationships: CanonRelationship[],
): string | null {
  const forScene = introducesConceptRelationships.filter(
    (relationship) => relationship.source === sceneId,
  );

  if (forScene.length === 0) {
    return null;
  }

  const introductory = forScene.find((relationship) => {
    const properties = relationship.data.relationship_properties as
      | Record<string, unknown>
      | undefined;
    return properties?.introductory === true;
  });

  const chosen = introductory ?? forScene[0];
  const description = chosen.data.description;

  return typeof description === "string" && description.trim()
    ? description.trim()
    : null;
}
