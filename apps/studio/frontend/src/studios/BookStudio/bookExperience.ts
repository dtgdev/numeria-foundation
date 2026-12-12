import type { CanonEntity } from "../../api";

import { mediaUrl } from "../../api/media";

/** Pure helpers for v4.22.0 -- "Immersive Book Experience".
 *
 * Everything here is derived deterministically from the same
 * `entities: CanonEntity[]` StudioContext already loads -- the same
 * client-side reasoning `bookProfile.ts` (v0.71.0) established for
 * the page-composition view. Two honest-data rules govern every
 * field below:
 *
 *   1. Every number is a real count or a labeled derivation of real
 *      counts (reading time is `ceil(words / 150)` and the UI says
 *      so). Nothing is estimated, scored, or invented.
 *   2. Every image URL is only returned when a real published
 *      ArtworkTake exists behind it -- the same
 *      "publishedTakeArtworkIds, built from a real scan, never
 *      fabricated" discipline `characterProfile.ts`'s
 *      `resolveLibraryPortrait()` (v1.27.0) documents.
 *
 * Two book shapes coexist in this Canon and both are first-class
 * here: page-composed books (Book.page_ids -> BookPage -> Scene,
 * v0.70.0's composition pipeline -- Book 1 today) and
 * manuscript books (Scenes pointing back via `data.book.id` and
 * carrying `draft` prose written in the Story Architect -- Books
 * 2-5 today). Chapters below come from the Scene walk, which covers
 * both shapes, ordered by Scene id (the Story Architect allocates
 * scene ids in story order, and Book 1's hand-authored scenes are
 * likewise id-ordered).
 */

export interface BookChapter {
  scene: CanonEntity;
  /** 1-based story position. */
  number: number;
  title: string;
  summary: string;
  /** Real `narrative_beat` field, "" when the Scene doesn't carry one. */
  narrativeBeat: string;
  /** Real `emotional_beat` field, "" when absent. */
  emotionalBeat: string;
  /** Full manuscript prose (`draft` field), "" when not written yet. */
  draft: string;
  wordCount: number;
  /** SceneArtwork with a real published take -> servable image URL. */
  illustrationUrl: string | null;
  /** SceneArtwork entity id when the Scene has an illustration slot
   * at all (published or not) -- what the Artwork Studio deep-link
   * targets. */
  sceneArtworkId: string | null;
  /** v5.5.0 -- "Creative Continuity & Production Confidence". The
   * real state of this chapter's Artwork slot, computed from every
   * ArtworkTake pointing at its SceneArtwork -- not just whether one
   * happens to be published. "approved" is the trust-gap case the
   * PRD calls out by name: a take has cleared review and is ready to
   * go live, but the Book a reader opens still shows the *previous*
   * published take (or nothing) until someone actually publishes it.
   * "none" when the chapter has no Artwork slot yet, or a slot with
   * zero takes. */
  artworkStatus: "none" | "draft" | "approved" | "published";
}

export interface BookConceptView {
  entity: CanonEntity | null;
  /** The Book's own `educational_concepts` string (e.g. "subtraction"). */
  key: string;
  name: string;
  kidFriendlyDefinition: string;
  summary: string;
}

export interface BookCharacterView {
  entity: CanonEntity;
  name: string;
  title: string;
  role: string;
  /** Only non-null when a portrait-slot Artwork with a real published
   * ArtworkTake exists for this character. */
  portraitUrl: string | null;
}

export interface RelatedBookView {
  entity: CanonEntity;
  title: string;
  /** Human-readable, deterministic reason ("Also teaches Subtraction",
   * "Also stars Vector"). */
  reason: string;
}

export interface ProductionTrack {
  label: string;
  ready: number;
  total: number;
  detail: string;
}

export interface BookExperience {
  chapters: BookChapter[];
  totalWords: number;
  /** ceil(totalWords / 150) -- label it as derived wherever shown. */
  readingMinutes: number;
  draftedChapterCount: number;
  illustratedChapterCount: number;
  concepts: BookConceptView[];
  characters: BookCharacterView[];
  relatedBooks: RelatedBookView[];
  targetAge: { min: number; max: number } | null;
  /** Book cover: the first chapter illustration with real pixels,
   * null -> typographic cover. */
  coverUrl: string | null;
  artworkTrack: ProductionTrack;
  /** Only present for page-composed books (Narration hangs off
   * BookPage, which manuscript books don't have yet). */
  narrationTrack: ProductionTrack | null;
}

function text(entity: CanonEntity | null | undefined, key: string): string {
  if (!entity) return "";
  const value = entity.data[key];
  return typeof value === "string" && value.trim() ? value.trim() : "";
}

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

export function countWords(prose: string): number {
  const trimmed = prose.trim();
  return trimmed ? trimmed.split(/\s+/).length : 0;
}

/** Artwork ids that have at least one really-published ArtworkTake --
 * the only artwork `mediaUrl("artwork", ...)` can serve real pixels
 * for today (same gap `resolveLibraryPortrait()` documents). */
export function collectPublishedArtworkIds(entities: CanonEntity[]): Set<string> {
  const ids = new Set<string>();
  for (const entity of entities) {
    if (entity.type !== "ArtworkTake") continue;
    if (entity.data.published !== true) continue;
    const artworkId = pointerId(entity.data.artwork);
    if (artworkId) ids.add(artworkId);
  }
  return ids;
}

/** v5.5.0 -- "Creative Continuity & Production Confidence". Every
 * SceneArtwork id that has at least one `ArtworkTake` whose
 * `approval_status` is `"approved"` -- used alongside
 * `collectPublishedArtworkIds()` to tell "published" apart from
 * "approved but not published yet" instead of collapsing both into
 * one boolean, the same distinction `ArtworkPreview.approval_status`/
 * `.published` already carry on the wire but `BookChapter` never
 * surfaced until now. */
export function collectApprovedArtworkIds(entities: CanonEntity[]): Set<string> {
  const ids = new Set<string>();
  for (const entity of entities) {
    if (entity.type !== "ArtworkTake") continue;
    if (entity.data.approval_status !== "approved") continue;
    const artworkId = pointerId(entity.data.artwork);
    if (artworkId) ids.add(artworkId);
  }
  return ids;
}

export function resolveArtworkStatus(
  sceneArtwork: CanonEntity | null,
  publishedArtworkIds: Set<string>,
  approvedArtworkIds: Set<string>,
  takeCountsByArtwork: Map<string, number>,
): BookChapter["artworkStatus"] {
  if (!sceneArtwork) return "none";
  if (publishedArtworkIds.has(sceneArtwork.id)) return "published";
  if (approvedArtworkIds.has(sceneArtwork.id)) return "approved";
  if ((takeCountsByArtwork.get(sceneArtwork.id) ?? 0) > 0) return "draft";
  return "none";
}

export function resolveBookExperience(
  book: CanonEntity,
  entities: CanonEntity[],
): BookExperience {
  const publishedArtworkIds = collectPublishedArtworkIds(entities);
  const approvedArtworkIds = collectApprovedArtworkIds(entities);
  const takeCountsByArtwork = new Map<string, number>();
  for (const entity of entities) {
    if (entity.type !== "ArtworkTake") continue;
    const artworkId = pointerId(entity.data.artwork);
    if (!artworkId) continue;
    takeCountsByArtwork.set(artworkId, (takeCountsByArtwork.get(artworkId) ?? 0) + 1);
  }

  const sceneArtworksByScene = new Map<string, CanonEntity>();
  for (const entity of entities) {
    if (entity.type !== "SceneArtwork") continue;
    const sceneId = pointerId(entity.data.scene);
    if (sceneId) sceneArtworksByScene.set(sceneId, entity);
  }

  // -- Chapters: every Scene pointing back at this Book, in id order.
  const scenes = entities
    .filter(
      (entity) =>
        entity.type === "Scene" && pointerId(entity.data.book) === book.id,
    )
    .sort((a, b) => a.id.localeCompare(b.id));

  const chapters: BookChapter[] = scenes.map((scene, index) => {
    const draft = text(scene, "draft");
    const sceneArtwork = sceneArtworksByScene.get(scene.id) ?? null;
    const artworkPublished =
      sceneArtwork !== null && publishedArtworkIds.has(sceneArtwork.id);

    return {
      scene,
      number: index + 1,
      title: scene.name,
      summary: text(scene, "summary"),
      narrativeBeat: text(scene, "narrative_beat"),
      emotionalBeat: text(scene, "emotional_beat"),
      draft,
      wordCount: countWords(draft),
      illustrationUrl: artworkPublished
        ? mediaUrl("artwork", sceneArtwork.id)
        : null,
      sceneArtworkId: sceneArtwork?.id ?? null,
      artworkStatus: resolveArtworkStatus(
        sceneArtwork,
        publishedArtworkIds,
        approvedArtworkIds,
        takeCountsByArtwork,
      ),
    };
  });

  const totalWords = chapters.reduce((sum, c) => sum + c.wordCount, 0);
  const draftedChapterCount = chapters.filter((c) => c.wordCount > 0).length;
  const illustratedChapterCount = chapters.filter(
    (c) => c.illustrationUrl !== null,
  ).length;

  // -- Concepts: Book.educational_concepts holds lowercase names
  // ("subtraction"); resolve each against real Concept entities by
  // case-insensitive name match so the Learning panel can show the
  // governed kid_friendly_definition instead of a bare string.
  const conceptEntities = entities.filter((e) => e.type === "Concept");
  const concepts: BookConceptView[] = stringList(
    book.data.educational_concepts,
  ).map((key) => {
    const match =
      conceptEntities.find(
        (concept) => concept.name.toLowerCase() === key.toLowerCase(),
      ) ?? null;
    return {
      entity: match,
      key,
      name: match ? match.name : key,
      kidFriendlyDefinition: text(match, "kid_friendly_definition"),
      summary: text(match, "summary"),
    };
  });

  // -- Characters: Book.primary_characters plus every Scene
  // participant, deduped, primaries first.
  const characterIds: string[] = [];
  for (const id of stringList(book.data.primary_characters)) {
    if (!characterIds.includes(id)) characterIds.push(id);
  }
  for (const scene of scenes) {
    for (const id of stringList(scene.data.participants)) {
      if (!characterIds.includes(id)) characterIds.push(id);
    }
  }

  const entitiesById = new Map(entities.map((entity) => [entity.id, entity]));

  const characters: BookCharacterView[] = characterIds
    .map((id) => entitiesById.get(id))
    .filter((entity): entity is CanonEntity => Boolean(entity))
    .map((entity) => {
      const portraitArtwork = entities.find(
        (candidate) =>
          candidate.type === "Artwork" &&
          pointerId(candidate.data.character) === entity.id &&
          candidate.data.portrait_slot === true &&
          publishedArtworkIds.has(candidate.id),
      );

      return {
        entity,
        name: entity.name,
        title: text(entity, "title"),
        role: text(entity, "role"),
        portraitUrl: portraitArtwork
          ? mediaUrl("artwork", portraitArtwork.id)
          : null,
      };
    });

  // -- Related stories: other Books sharing a concept or a primary
  // character. Deterministic; first matching reason wins.
  const conceptKeys = new Set(
    stringList(book.data.educational_concepts).map((k) => k.toLowerCase()),
  );
  const primaryIds = new Set(stringList(book.data.primary_characters));

  const relatedBooks: RelatedBookView[] = entities
    .filter((entity) => entity.type === "Book" && entity.id !== book.id)
    .flatMap((candidate) => {
      const sharedConcept = stringList(
        candidate.data.educational_concepts,
      ).find((k) => conceptKeys.has(k.toLowerCase()));
      if (sharedConcept) {
        const pretty =
          sharedConcept.charAt(0).toUpperCase() + sharedConcept.slice(1);
        return [
          {
            entity: candidate,
            title: text(candidate, "title") || candidate.name,
            reason: `Also teaches ${pretty}`,
          },
        ];
      }

      const sharedCharacterId = stringList(
        candidate.data.primary_characters,
      ).find((id) => primaryIds.has(id));
      if (sharedCharacterId) {
        const character = entitiesById.get(sharedCharacterId);
        if (character) {
          return [
            {
              entity: candidate,
              title: text(candidate, "title") || candidate.name,
              reason: `Also stars ${character.name}`,
            },
          ];
        }
      }

      return [];
    });

  // -- Target age straight off the Book record.
  const ageRaw = book.data.target_age;
  let targetAge: { min: number; max: number } | null = null;
  if (ageRaw && typeof ageRaw === "object") {
    const min = (ageRaw as { min?: unknown }).min;
    const max = (ageRaw as { max?: unknown }).max;
    if (typeof min === "number" && typeof max === "number") {
      targetAge = { min, max };
    }
  }

  // -- Production tracks. Artwork works for both book shapes (per
  // chapter); Narration only exists on page-composed books, where
  // BookPage.narration points at a Narration record.
  const artworkTrack: ProductionTrack = {
    label: "Artwork",
    ready: illustratedChapterCount,
    total: chapters.length,
    detail: `${illustratedChapterCount} of ${chapters.length} chapters have a published illustration`,
  };

  const pageIds = stringList(book.data.page_ids);
  let narrationTrack: ProductionTrack | null = null;
  if (pageIds.length > 0) {
    let approved = 0;
    for (const pageId of pageIds) {
      const page = entitiesById.get(pageId);
      const narrationId = pointerId(page?.data.narration);
      const narration = narrationId ? entitiesById.get(narrationId) : null;
      if (narration && narration.data.approval_status === "approved") {
        approved += 1;
      }
    }
    narrationTrack = {
      label: "Narration",
      ready: approved,
      total: pageIds.length,
      detail: `${approved} of ${pageIds.length} pages have approved narration`,
    };
  }

  return {
    chapters,
    totalWords,
    readingMinutes: totalWords > 0 ? Math.ceil(totalWords / 150) : 0,
    draftedChapterCount,
    illustratedChapterCount,
    concepts,
    characters,
    relatedBooks,
    targetAge,
    coverUrl: chapters.find((c) => c.illustrationUrl)?.illustrationUrl ?? null,
    artworkTrack,
    narrationTrack,
  };
}

// ---------------------------------------------------------------
// v4.28.0 -- "Seamless Creative Workflow". The deterministic
// next-step engine and milestone model. Every recommendation and
// every checkmark is computed from real Canon state -- no AI, no
// invented priorities, no percentages. The reason line always states
// the real fact that produced the recommendation.
// ---------------------------------------------------------------

export type NextStepKind =
  | "write"
  | "illustrate"
  | "learning"
  | "publish"
  | "compile"
  | "read";

export interface CreativeNextStep {
  kind: NextStepKind;
  /** Button label ("Continue writing -- Chapter 3"). */
  label: string;
  /** The real Canon fact behind the recommendation
   * ("2 of 8 chapters have no prose yet."). */
  reason: string;
  /** For "illustrate": the SceneArtwork to preselect in Artwork
   * Studio (the v1.9.2 deep-link hand-off). */
  sceneArtworkId?: string;
  /** For "write"/"read": the 1-based chapter to land on. */
  chapterNumber?: number;
}

/** One deterministic recommendation per book, by a fixed priority
 * ladder over real state:
 *   1. unwritten chapters  -> write (the story comes first)
 *   2. unillustrated chapters -> illustrate (hand-off preselects the
 *                          real SceneArtwork slot when one exists)
 *   3. page-composed book  -> compile (real artifacts)
 *   4. everything above    -> read
 * Narration deliberately produces a milestone but never a next-step
 * button: no Studio surface exists to record narration for a page
 * (it's a CLI/production-job flow), and a button that opens nowhere
 * would be a dead end.
 *
 * v5.4.1 -- "Context-Preserving Production Handoff". Step 2 used to
 * require `sceneArtworkId !== null` before a chapter could be
 * flagged "unillustrated" -- meaning a chapter with *no* Artwork
 * slot at all (never even started) was invisible to the ladder and
 * silently treated as "fine," letting a book with zero real
 * illustrations reach "Prepare to Publish." `artworkStatus` (v5.5.0)
 * is the correct, complete signal: it's `"none"` for exactly that
 * no-slot case and only `"published"` once a real take is live, so
 * comparing against it (instead of the old `illustrationUrl`/
 * `sceneArtworkId` pair) closes the gap without changing behavior
 * for chapters that already had a slot. */
export function resolveNextStep(
  book: CanonEntity,
  experience: BookExperience,
): CreativeNextStep {
  const { chapters } = experience;

  // v7.14.0 -- "Resume Existing Work Before Creating New Work". A
  // Book that exists in Canon (title, summary, primary_characters
  // all authored) but has had zero Scenes written yet used to fall
  // through every check below to the final "read the book" branch,
  // which claims "All 0 chapters are written -- the book is ready to
  // read." That's a real, honest-sounding lie: a book with no
  // chapters isn't finished, it's simply not started. Left
  // uncorrected, this would silently defeat the new Character-level
  // resume ranking in `heroWorkflow.ts` (`mostActiveBookFor`), which
  // relies on `complete` to mean "no real work left" -- an
  // outline-only Book would be misread as finished and skipped in
  // favor of recommending a brand new one, the exact bug this
  // release exists to fix, just one layer deeper. Checked first,
  // before the `unwritten`/`unillustrated` scans below (which would
  // both silently no-op on an empty array anyway).
  //
  // Gated on the absence of real `page_ids`: older "page-composed"
  // books never had Scene-based chapters in the first place --
  // `chapters.length === 0` is their normal, expected state, and
  // they must still fall through to the `pageIds` check further
  // down (-> `book.compile`), not be misdiagnosed as "not started."
  const hasRealPageIds =
    Array.isArray(book.data.page_ids) && book.data.page_ids.length > 0;
  if (chapters.length === 0 && !hasRealPageIds) {
    return {
      kind: "write",
      label: "Write the first chapter",
      reason: "No chapters have been written yet.",
      chapterNumber: 1,
    };
  }

  const unwritten = chapters.find((c) => c.wordCount === 0);
  if (unwritten) {
    const missing = chapters.filter((c) => c.wordCount === 0).length;
    return {
      kind: "write",
      label: `Continue writing -- Chapter ${unwritten.number}`,
      reason:
        missing === 1
          ? `Chapter ${unwritten.number} ("${unwritten.title}") has no prose yet.`
          : `${missing} of ${chapters.length} chapters have no prose yet.`,
      chapterNumber: unwritten.number,
    };
  }

  const unillustrated = chapters.find((c) => c.artworkStatus !== "published");
  if (unillustrated) {
    const missing = chapters.filter(
      (c) => c.artworkStatus !== "published",
    ).length;
    return {
      kind: "illustrate",
      label: `Illustrate Chapter ${unillustrated.number}`,
      reason:
        `Every chapter is written; ${missing} of ${chapters.length} ` +
        `still ${missing === 1 ? "awaits" : "await"} a published illustration.`,
      sceneArtworkId: unillustrated.sceneArtworkId ?? undefined,
      chapterNumber: unillustrated.number,
    };
  }

  const missingLearning = chapters.find((c) => {
    const learning = c.scene.data.learning;
    if (!learning || typeof learning !== "object") return true;
    const focus = (learning as Record<string, unknown>).mathematical_focus;
    return typeof focus !== "string" || focus.trim() === "";
  });
  if (missingLearning) {
    const missing = chapters.filter((c) => {
      const learning = c.scene.data.learning;
      if (!learning || typeof learning !== "object") return true;
      const focus = (learning as Record<string, unknown>).mathematical_focus;
      return typeof focus !== "string" || focus.trim() === "";
    }).length;
    return {
      kind: "learning",
      label: `Complete Learning -- Chapter ${missingLearning.number}`,
      reason:
        missing === 1
          ? `Chapter ${missingLearning.number} ("${missingLearning.title}") has no learning model yet.`
          : `${missing} of ${chapters.length} chapters have no learning model yet.`,
      chapterNumber: missingLearning.number,
    };
  }

  if (chapters.length > 0) {
    return {
      kind: "publish",
      label: "Prepare to Publish",
      reason: `Every chapter is written, illustrated (where started), and has its learning model -- ${chapters.length} of ${chapters.length} chapters are ready for release.`,
    };
  }

  const pageIds = book.data.page_ids;
  if (Array.isArray(pageIds) && pageIds.length > 0) {
    return {
      kind: "compile",
      label: "Generate Printable Book",
      reason:
        "Chapters and illustrations are ready -- generate the real printable book.",
    };
  }

  return {
    kind: "read",
    label: "Read the book",
    reason: `All ${chapters.length} chapters are written -- the book is ready to read.`,
    chapterNumber: 1,
  };
}

export interface CreativeMilestone {
  label: string;
  done: boolean;
  /** Real counts behind the checkmark ("6/8"). */
  detail: string;
}

/** Milestones, not percentages: each row is a real, checkable state.
 * Milestones with no honest data source (e.g. "compiled" -- artifact
 * state lives on disk, not in Canon) are omitted rather than guessed. */
export function resolveMilestones(
  book: CanonEntity,
  experience: BookExperience,
): CreativeMilestone[] {
  const milestones: CreativeMilestone[] = [];
  const total = experience.chapters.length;

  milestones.push({
    label: "Story written",
    done: total > 0 && experience.draftedChapterCount === total,
    detail: `${experience.draftedChapterCount}/${total} chapters`,
  });

  milestones.push({
    label: "Chapters illustrated",
    done: total > 0 && experience.illustratedChapterCount === total,
    detail: `${experience.illustratedChapterCount}/${total}`,
  });

  // v4.31.0 -- Story Readiness expansion: the Educational milestone,
  // from the same governed learning blocks resolveBookIntelligence()
  // reads. Real counts, never a percentage.
  {
    const authored = experience.chapters.filter((chapter) => {
      const learning = chapter.scene.data.learning;
      return (
        Boolean(learning) &&
        typeof learning === "object" &&
        typeof (learning as Record<string, unknown>).mathematical_focus ===
          "string" &&
        ((learning as Record<string, unknown>).mathematical_focus as string).trim() !== ""
      );
    }).length;
    milestones.push({
      label: "Learning model authored",
      done: total > 0 && authored === total,
      detail: `${authored}/${total} chapters`,
    });
  }

  if (experience.narrationTrack) {
    milestones.push({
      label: "Narration approved",
      done:
        experience.narrationTrack.ready === experience.narrationTrack.total &&
        experience.narrationTrack.total > 0,
      detail: `${experience.narrationTrack.ready}/${experience.narrationTrack.total} pages`,
    });
  }

  // v5.2.0 -- "Production Workflow Card": renamed from "Published to
  // Canon". That label read as if the finished book had gone live even
  // at 0/7 illustrations -- it was only ever reporting the Book
  // entity's own Canon-governance status (book.data.status === "CANON"),
  // not a production release. "Publish Book" is reserved for the real
  // release event: the v5.0.0 Release Ceremony's `release_book()`,
  // surfaced by Production Studio's "Release" action. This milestone
  // never claims that.
  const status =
    typeof book.data.status === "string"
      ? book.data.status.trim().toUpperCase()
      : "";
  milestones.push({
    label: "Saved to Canon",
    done: status === "CANON",
    detail: status === "CANON" ? "CANON" : status || "draft",
  });

  return milestones;
}

export interface ProductionStat {
  label: string;
  icon: string;
  detail: string;
  done: boolean;
}

/** v5.3.0 -- "The Creative Producer". The same four real counts
 * `ProductionWorkflowCard` computes, reshaped for the Hero dashboard:
 * "Story ✓ / Illustration 1/7 / Learning 1/7 / Publishing Not Ready".
 * One shared function so the Hero and the Production Workflow Card
 * never drift into reporting two different numbers for the same
 * book. */
export function resolveProductionStats(
  book: CanonEntity,
  experience: BookExperience,
  learningAuthoredCount: number,
): ProductionStat[] {
  const total = experience.chapters.length;
  const status =
    typeof book.data.status === "string"
      ? book.data.status.trim().toUpperCase()
      : "";
  const canonDone = status === "CANON";

  return [
    {
      label: "Story",
      icon: "✍",
      detail: total > 0 ? `${experience.draftedChapterCount}/${total}` : "—",
      done: total > 0 && experience.draftedChapterCount === total,
    },
    {
      label: "Illustration",
      icon: "🎨",
      detail:
        total > 0 ? `${experience.illustratedChapterCount}/${total}` : "—",
      done: total > 0 && experience.illustratedChapterCount === total,
    },
    {
      label: "Learning",
      icon: "🎓",
      detail: total > 0 ? `${learningAuthoredCount}/${total}` : "—",
      done: total > 0 && learningAuthoredCount === total,
    },
    {
      label: "Publishing",
      icon: "📚",
      detail: canonDone ? "Saved to Canon" : "Not ready",
      done: canonDone,
    },
  ];
}

// ---------------------------------------------------------------
// v5.2.0 -- "Production Workflow Card". Per-milestone next-chapter
// resolution: the same "find the first chapter still missing X"
// pattern `resolveNextStep()` already uses for its single ladder,
// pulled out so each milestone row can carry its own independent
// action instead of only the one highest-priority recommendation.
// Every result is a real Scene the row's action targets, or null
// when every chapter already has that milestone -- never guessed.
// ---------------------------------------------------------------

export function findNextUnwrittenChapter(
  experience: BookExperience,
): BookChapter | null {
  return experience.chapters.find((c) => c.wordCount === 0) ?? null;
}

export function findNextUnillustratedChapter(
  experience: BookExperience,
): BookChapter | null {
  return experience.chapters.find((c) => c.illustrationUrl === null) ?? null;
}

/** Same governed-field check `resolveMilestones()`'s "Learning model
 * authored" row uses, exposed so the Production Workflow Card can
 * name which chapter its "Complete Chapter N" action would target --
 * even though that action has no real Studio destination yet (see
 * `ProductionWorkflowCard.tsx`'s honest disabled-state handling). */
export function findNextChapterMissingLearning(
  experience: BookExperience,
): BookChapter | null {
  return (
    experience.chapters.find((c) => {
      const learning = c.scene.data.learning;
      if (!learning || typeof learning !== "object") return true;
      const focus = (learning as Record<string, unknown>).mathematical_focus;
      return typeof focus !== "string" || focus.trim() === "";
    }) ?? null
  );
}

export type ChapterProductionState = "story" | "art" | "learning" | "ready";

/** v5.4.0 -- "Book Creation Flow": one understandable production
 * state per chapter, so a creator never has to interpret the
 * underlying Scene/SceneArtwork/learning-block entities to know
 * what's left. Order mirrors `resolveNextStep()`'s own ladder:
 *
 *   1. no prose yet             -> "story"
 *   2. no published illustration -> "art"
 *   3. no learning model yet    -> "learning"
 *   4. everything above is real -> "ready"
 *
 * v5.4.1 -- "Context-Preserving Production Handoff". Step 2 used to
 * only fire when a real Artwork slot already existed for the
 * chapter, so a book that never got any slots at all (Vector's exact
 * situation) showed every chapter as "Ready" the moment its learning
 * model was written -- directly contradicting the "Illustrate
 * Chapter N" recommendation `resolveNextStep()` now correctly makes
 * for the same book. Comparing `artworkStatus` (never `"published"`
 * for a no-slot chapter) closes that gap the same way the ladder fix
 * did, so the per-chapter badges and the primary CTA always agree. */
export function resolveChapterState(chapter: BookChapter): ChapterProductionState {
  if (chapter.wordCount === 0) return "story";
  if (chapter.artworkStatus !== "published") {
    return "art";
  }
  const learning = chapter.scene.data.learning;
  const focus =
    learning && typeof learning === "object"
      ? (learning as Record<string, unknown>).mathematical_focus
      : undefined;
  if (typeof focus !== "string" || focus.trim() === "") return "learning";
  return "ready";
}

export const CHAPTER_STATE_LABEL: Record<ChapterProductionState, string> = {
  story: "Story",
  art: "Art",
  learning: "Learning",
  ready: "Ready",
};

export const CHAPTER_STATE_ICON: Record<ChapterProductionState, string> = {
  story: "✍",
  art: "🎨",
  learning: "🎓",
  ready: "✓",
};

/** Where this book stands in the creative journey -- derived from
 * the same milestones, for the workflow strip. */
export function resolveJourneyStage(
  experience: BookExperience,
): "story" | "artwork" | "narration" | "published" {
  const total = experience.chapters.length;
  if (total === 0 || experience.draftedChapterCount < total) return "story";
  if (experience.illustratedChapterCount < total) return "artwork";
  if (
    experience.narrationTrack &&
    experience.narrationTrack.ready < experience.narrationTrack.total
  ) {
    return "narration";
  }
  return "published";
}

/** v4.28.0 workspace memory: the last book opened in Book Studio. */
export const LAST_OPENED_BOOK_KEY = "numeria.books.lastOpened";

// ---------------------------------------------------------------
// v4.31.0 -- "Story Intelligence & Educational Authoring". The
// Chapter Learning Model, read from each Scene's governed `learning`
// block (authored Canon, never inferred), plus the deterministic
// educational-completeness scan -- the client-side mirror of the
// backend EducationalCompletenessValidator. Structured, not
// generated; explainable, never critique.
// ---------------------------------------------------------------

export interface ChapterVocabulary {
  term: string;
  definition: string;
}

export interface ChapterLearning {
  mathematicalFocus: string;
  learningObjective: string;
  misconception: string;
  discoveryMoment: string;
  keyTakeaway: string;
  realWorldConnection: string;
  vocabulary: ChapterVocabulary[];
}

function readLearning(scene: CanonEntity): ChapterLearning | null {
  const raw = scene.data.learning;
  if (!raw || typeof raw !== "object") return null;
  const block = raw as Record<string, unknown>;
  const str = (key: string) =>
    typeof block[key] === "string" ? (block[key] as string).trim() : "";

  const vocabulary: ChapterVocabulary[] = Array.isArray(block.vocabulary)
    ? (block.vocabulary as unknown[])
        .filter(
          (entry): entry is Record<string, unknown> =>
            Boolean(entry) && typeof entry === "object",
        )
        .map((entry) => ({
          term: typeof entry.term === "string" ? entry.term.trim() : "",
          definition:
            typeof entry.definition === "string"
              ? entry.definition.trim()
              : "",
        }))
        .filter((entry) => entry.term && entry.definition)
    : [];

  return {
    mathematicalFocus: str("mathematical_focus"),
    learningObjective: str("learning_objective"),
    misconception: str("misconception"),
    discoveryMoment: str("discovery_moment"),
    keyTakeaway: str("key_takeaway"),
    realWorldConnection: str("real_world_connection"),
    vocabulary,
  };
}

/** Per-chapter learning + atmosphere + location, resolved from real
 * governed fields. Missing pieces stay null/"" -- the completeness
 * scan below names them; the UI invites rather than fabricates. */
export interface ChapterIntelligence {
  sceneId: string;
  number: number;
  title: string;
  learning: ChapterLearning | null;
  atmosphere: { timeOfDay: string; weather: string; mood: string[] } | null;
  locationName: string | null;
}

export interface EducationalFinding {
  /** Chapter the field is missing from. */
  chapterNumber: number;
  sceneId: string;
  /** Exactly which governed Canon field is missing. */
  field: string;
}

export interface BookIntelligence {
  chapters: ChapterIntelligence[];
  /** Chapters whose learning block carries a mathematical_focus. */
  learningAuthoredCount: number;
  findings: EducationalFinding[];
  /** Every vocabulary entry across the book, deduped by term --
   * the book's real glossary. */
  glossary: ChapterVocabulary[];
}

// v5.3.0 -- "The Creative Producer". Educational Completeness findings
// carry the exact governed Canon field that's missing (e.g.
// "learning.mathematical_focus") -- accurate, but compiler-report
// language an author was never meant to read. This is the one place
// that raw field name is ever translated to plain language; the
// underlying finding (chapterNumber, sceneId, field) stays exactly as
// EducationalCompletenessValidator reports it server-side.
const FINDING_FIELD_LABELS: Record<string, string> = {
  learning: "a Learning Model",
  "learning.mathematical_focus": "the Math Idea",
  "learning.misconception": "a Common Mistake it addresses",
  "learning.vocabulary": "Vocabulary words",
  atmosphere: "its Mood/Atmosphere",
  location: "a Location",
};

export function describeFinding(field: string): string {
  return (
    FINDING_FIELD_LABELS[field] ??
    field.replace(/^learning\./, "").replace(/_/g, " ")
  );
}

export function resolveBookIntelligence(
  book: CanonEntity,
  entities: CanonEntity[],
): BookIntelligence {
  const entitiesById = new Map(entities.map((e) => [e.id, e]));

  const scenes = entities
    .filter(
      (entity) =>
        entity.type === "Scene" && pointerId(entity.data.book) === book.id,
    )
    .sort((a, b) => a.id.localeCompare(b.id));

  const chapters: ChapterIntelligence[] = [];
  const findings: EducationalFinding[] = [];
  const glossary = new Map<string, ChapterVocabulary>();

  scenes.forEach((scene, index) => {
    const number = index + 1;
    const learning = readLearning(scene);

    const atmosphereRaw = scene.data.atmosphere;
    let atmosphere: ChapterIntelligence["atmosphere"] = null;
    if (atmosphereRaw && typeof atmosphereRaw === "object") {
      const block = atmosphereRaw as Record<string, unknown>;
      atmosphere = {
        timeOfDay:
          typeof block.time_of_day === "string" ? block.time_of_day : "",
        weather: typeof block.weather === "string" ? block.weather : "",
        mood: Array.isArray(block.mood)
          ? (block.mood as unknown[]).filter(
              (m): m is string => typeof m === "string",
            )
          : [],
      };
    }

    const locationId = pointerId(scene.data.location);
    const locationName = locationId
      ? entitiesById.get(locationId)?.name ?? null
      : null;

    // The same checks the backend EducationalCompletenessValidator
    // performs -- one finding per missing governed field.
    if (!learning) {
      findings.push({ chapterNumber: number, sceneId: scene.id, field: "learning" });
    } else {
      if (!learning.mathematicalFocus)
        findings.push({ chapterNumber: number, sceneId: scene.id, field: "learning.mathematical_focus" });
      if (!learning.misconception)
        findings.push({ chapterNumber: number, sceneId: scene.id, field: "learning.misconception" });
      if (learning.vocabulary.length === 0)
        findings.push({ chapterNumber: number, sceneId: scene.id, field: "learning.vocabulary" });
      for (const entry of learning.vocabulary) {
        if (!glossary.has(entry.term.toLowerCase())) {
          glossary.set(entry.term.toLowerCase(), entry);
        }
      }
    }
    if (!atmosphere) {
      findings.push({ chapterNumber: number, sceneId: scene.id, field: "atmosphere" });
    }
    if (!locationName) {
      findings.push({ chapterNumber: number, sceneId: scene.id, field: "location" });
    }

    chapters.push({
      sceneId: scene.id,
      number,
      title: scene.name,
      learning,
      atmosphere,
      locationName,
    });
  });

  return {
    chapters,
    learningAuthoredCount: chapters.filter(
      (c) => c.learning?.mathematicalFocus,
    ).length,
    findings,
    glossary: Array.from(glossary.values()),
  };
}
