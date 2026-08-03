import type { CanonEntity } from "../../../api";
import type { HeroMathematicalSignature } from "../../../studios/CharacterStudio/characterProfile";
import { readText } from "../../../studios/CharacterStudio/characterProfile";
import { getBookCharacters } from "../../../studios/StoryStudio/storyProfile";
import type { BookSceneAppearance } from "../../../studios/StoryStudio/storyProfile";

/**
 * v4.3.0 -- "Mathematical Story Grounding". The one shared resolver
 * every Co-Pilot module (Title/Opening/Dialogue/Refine) and the new
 * Story Grounding Card consume, per the PRD's Task 4 ("Do not
 * reconstruct hero or symbol context separately inside each Co-Pilot
 * module"). Everything here is assembled from real, already-authored
 * Canon fields -- no invented data, no silent generic fallback.
 *
 * Two real fields discovered on this Canon's `Concept` entities during
 * research made an honest "book -> concept -> hero" resolution path
 * possible without inventing a new relationship: every Concept already
 * carries a `guardian: {id, name}` pointer to the Character who
 * teaches it (e.g. NUM-CON-000006 "Limit" -> Lady Limit), and a
 * Book's `educational_concepts` field (plain lowercase strings like
 * "limit", "tangent") name-matches real Concept entities. Neither
 * field was wired into the frontend before this release.
 *
 * The PRD's 6-step resolution order names two Book-character steps
 * ("Book primary character" and "Book participating characters") that
 * collapse to one real step here: this Canon has exactly one field
 * for a Book's cast (`primary_characters`), not two -- see the
 * "Declined, with reasons" note in CONTEXTUAL_STORY_COPILOT.md.
 */

export type StoryMathGroundingSource =
  | "explicit"
  | "book-primary-character"
  | "scene-participant"
  | "concept"
  | "manual";

export interface ResolvedConcept {
  concept: CanonEntity;
  guardian: CanonEntity | null;
}

/** This Book's `educational_concepts` (real free-text labels, e.g.
 * "limit", "tangent") matched against real `Concept` entities by
 * name -- case-insensitive, since the Book's labels are authored
 * lowercase and Concept names are title-case ("Limit"). Concepts
 * that don't match any real Concept entity are silently dropped
 * (an honest gap, not a crash) rather than fabricating a Concept. */
export function resolveBookConcepts(
  book: CanonEntity | null,
  entities: CanonEntity[],
  bookScenes?: BookSceneAppearance[],
): ResolvedConcept[] {
  if (!book) {
    return [];
  }

  const raw = book.data.educational_concepts;
  const names = Array.isArray(raw)
    ? raw.filter(
        (item): item is string => typeof item === "string" && Boolean(item.trim()),
      )
    : [];

  if (names.length > 0) {
    const lowerNames = new Set(names.map((name) => name.toLowerCase().trim()));

    const matched = entities
      .filter(
        (entity) =>
          entity.type === "Concept" && lowerNames.has(entity.name.toLowerCase().trim()),
      )
      .map((concept) => ({
        concept,
        guardian: readConceptGuardian(concept, entities),
      }));

    if (matched.length > 0) {
      return matched;
    }
  }

  // v4.7.2 -- "Story Learning Identity". `Book.educational_concepts`
  // is free-text and frequently doesn't name-match any real Concept
  // (confirmed for NUM-BOOK-000001 itself -- its labels are
  // "change"/"observation"/"difference"/"curiosity"/"evidence",
  // none of which match a real Concept name like "Delta" or
  // "Derivative"). Every real Scene, though, carries its own real
  // `concepts` id list (no name-matching needed), so fall back to
  // the real, ID-precise union of every Scene's `concepts`,
  // most-frequent first -- an honest, stronger signal than the
  // free-text path, never a fabricated concept list. Prefer the
  // caller's own precisely-ordered `bookScenes` (resolved from the
  // real `PART_OF_BOOK` edge, e.g. StoryStudio's Book Outline) when
  // given; otherwise derive the same Scene set directly from
  // `entities` using each real Scene's own inline `book.id` field --
  // so every caller of this shared resolver (Story Grounding Card,
  // every Co-Pilot module, Galaxy classification, the Learning
  // Identity Card) resolves the same Concepts even when it hasn't
  // fetched the Book's neighbor graph itself.
  const scenesForFallback =
    bookScenes && bookScenes.length > 0
      ? bookScenes
      : deriveBookScenesFromEntities(book, entities);

  if (scenesForFallback.length > 0) {
    return resolveConceptsFromScenes(scenesForFallback, entities);
  }

  return [];
}

/** Same real inline `Scene.book.id` field every real Scene YAML
 * already carries (independent of the graph `PART_OF_BOOK` edge) --
 * lets this shared resolver work from a flat `entities` list alone,
 * with no neighbor-graph fetch required. */
function deriveBookScenesFromEntities(
  book: CanonEntity,
  entities: CanonEntity[],
): BookSceneAppearance[] {
  return entities
    .filter((entity) => entity.type === "Scene")
    .filter((scene) => {
      const raw = scene.data.book;
      const id =
        raw && typeof raw === "object" ? (raw as { id?: unknown }).id : undefined;
      return id === book.id;
    })
    .map((scene) => ({
      scene,
      chapter: null,
      sceneNumber: null,
      openingScene: false,
    }));
}

/** Real per-Scene `concepts` (id list) aggregated across a Book's
 * Scenes, sorted by how many Scenes touch each Concept (most-taught
 * first, ties broken by which Scene introduces it earliest) -- the
 * same "most-emphasized concept wins" rule `resolveBookLearningIdentity()`
 * (storyLearningIdentity.ts) uses for its own "Primary Concept". */
function resolveConceptsFromScenes(
  bookScenes: BookSceneAppearance[],
  entities: CanonEntity[],
): ResolvedConcept[] {
  const entitiesById = new Map(entities.map((entity) => [entity.id, entity]));
  const counts = new Map<string, number>();
  const order: string[] = [];

  for (const appearance of bookScenes) {
    const raw = appearance.scene.data.concepts;
    const ids = Array.isArray(raw)
      ? raw.filter((item): item is string => typeof item === "string" && Boolean(item))
      : [];

    for (const id of ids) {
      if (!counts.has(id)) {
        counts.set(id, 0);
        order.push(id);
      }
      counts.set(id, (counts.get(id) ?? 0) + 1);
    }
  }

  return order
    .map((id) => entitiesById.get(id))
    .filter((entity): entity is CanonEntity => entity !== undefined && entity.type === "Concept")
    .sort((a, b) => {
      const byCount = (counts.get(b.id) ?? 0) - (counts.get(a.id) ?? 0);
      return byCount !== 0 ? byCount : order.indexOf(a.id) - order.indexOf(b.id);
    })
    .map((concept) => ({
      concept,
      guardian: readConceptGuardian(concept, entities),
    }));
}

export function readConceptGuardian(
  concept: CanonEntity,
  entities: CanonEntity[],
): CanonEntity | null {
  const raw = concept.data.guardian;
  const id =
    raw && typeof raw === "object" ? (raw as { id?: unknown }).id : undefined;

  if (typeof id !== "string" || !id) {
    return null;
  }

  return entities.find((entity) => entity.id === id) ?? null;
}

/** Every distinct Character that guards one of this Book's real
 * matched Concepts -- the "linked Concept" resolution step (PRD
 * Task 3, step 5). */
function resolveBookConceptGuardians(
  book: CanonEntity | null,
  entities: CanonEntity[],
): CanonEntity[] {
  const seen = new Map<string, CanonEntity>();

  for (const resolved of resolveBookConcepts(book, entities)) {
    if (resolved.guardian && !seen.has(resolved.guardian.id)) {
      seen.set(resolved.guardian.id, resolved.guardian);
    }
  }

  return Array.from(seen.values());
}

export interface HeroResolution {
  character: CanonEntity | null;
  source: StoryMathGroundingSource;
  /** Real candidates when more than one hero resolves and none has
   * been chosen yet -- drives the "Who leads this chapter?"
   * chooser. Empty once a single hero is resolved. */
  candidates: CanonEntity[];
}

/** PRD Task 3, "Automatic Context Recovery" -- real resolution order:
 * 1. explicitly passed hero
 * 2/4. Book's real cast (`primary_characters` -- the one field this
 *    Canon has for both "primary" and "participating" characters)
 * 3. Scene participants already entered in the draft
 * 5. linked Concept's real `guardian`
 * 6. user selection (manual pick, tracked by the caller)
 *
 * If exactly one candidate resolves at any step, it's auto-selected.
 * If more than one resolves at the Book-cast or Concept-guardian
 * step, resolution stops there and `candidates` is returned so the
 * caller can render a chooser instead of guessing. */
export function resolveGroundingHero(params: {
  explicitCharacter: CanonEntity | null;
  manualCharacter: CanonEntity | null;
  bookContext: CanonEntity | null;
  participantCharacters: CanonEntity[];
  entities: CanonEntity[];
  entitiesById: Map<string, CanonEntity>;
}): HeroResolution {
  const {
    explicitCharacter,
    manualCharacter,
    bookContext,
    participantCharacters,
    entities,
    entitiesById,
  } = params;

  if (explicitCharacter) {
    return { character: explicitCharacter, source: "explicit", candidates: [] };
  }

  const bookCandidates = bookContext
    ? getBookCharacters(bookContext, entitiesById)
    : [];

  if (manualCharacter) {
    const source: StoryMathGroundingSource = bookCandidates.some(
      (candidate) => candidate.id === manualCharacter.id,
    )
      ? "book-primary-character"
      : "manual";

    return { character: manualCharacter, source, candidates: [] };
  }

  if (bookCandidates.length === 1) {
    return {
      character: bookCandidates[0],
      source: "book-primary-character",
      candidates: [],
    };
  }

  if (bookCandidates.length === 0 && participantCharacters.length === 1) {
    return {
      character: participantCharacters[0],
      source: "scene-participant",
      candidates: [],
    };
  }

  if (bookCandidates.length > 1) {
    return { character: null, source: "book-primary-character", candidates: bookCandidates };
  }

  const conceptGuardians = resolveBookConceptGuardians(bookContext, entities);

  if (conceptGuardians.length === 1) {
    return { character: conceptGuardians[0], source: "concept", candidates: [] };
  }

  if (conceptGuardians.length > 1) {
    return { character: null, source: "concept", candidates: conceptGuardians };
  }

  return { character: null, source: "manual", candidates: [] };
}

export interface StoryMathGrounding {
  heroId: string;
  heroName: string;
  heroTitle: string;
  symbol: string;
  domain: string;
  conceptIds: string[];
  conceptNames: string[];
  learningFocus: string;
  targetAge: string;
  source: StoryMathGroundingSource;
  /** Non-empty only when resolution is ambiguous and awaiting a
   * user pick -- see `resolveGroundingHero`. */
  candidateHeroes: CanonEntity[];
}

/** Assembles the one shared `StoryMathGrounding` object every
 * Co-Pilot module and the Story Grounding Card read from -- PRD
 * Task 4. Pure composition of already-resolved pieces; does no
 * fetching or matching of its own beyond picking which resolved
 * Concept's `summary` best represents the "learning focus" (the one
 * whose `guardian` matches the resolved hero, when there is one). */
export function buildStoryMathGrounding(params: {
  heroResolution: HeroResolution;
  heroSignature: HeroMathematicalSignature | null;
  bookContext: CanonEntity | null;
  entities: CanonEntity[];
  targetAgeLabel: string;
}): StoryMathGrounding {
  const { heroResolution, heroSignature, bookContext, entities, targetAgeLabel } = params;
  const { character, source, candidates } = heroResolution;

  const concepts = resolveBookConcepts(bookContext, entities);
  const preferredConcept =
    concepts.find(
      (resolved) => resolved.guardian && character && resolved.guardian.id === character.id,
    ) ?? concepts[0] ?? null;

  return {
    heroId: character?.id ?? "",
    heroName: character?.name ?? "",
    heroTitle: heroSignature?.heroTitle ?? "",
    symbol: heroSignature?.mathematicalSymbol ?? "",
    domain: heroSignature?.mathematicalDomain ?? "",
    conceptIds: concepts.map((resolved) => resolved.concept.id),
    conceptNames: concepts.map((resolved) => resolved.concept.name),
    learningFocus: preferredConcept ? readText(preferredConcept.concept, "summary", "") : "",
    targetAge: targetAgeLabel,
    source,
    candidateHeroes: candidates,
  };
}

/** PRD Task 2: Title/Opening/Dialogue/Refine "must not operate on
 * generic context when no mathematical subject is resolved". Gated
 * on a resolved hero specifically -- these four Co-Pilots are all
 * about a hero's own voice and symbol, so a Concept resolved without
 * a hero still isn't enough grounding for them to run honestly. */
export function isGroundingResolved(grounding: StoryMathGrounding): boolean {
  return Boolean(grounding.heroId);
}
