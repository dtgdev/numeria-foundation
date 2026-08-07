/** v4.38.0 -- "Contextual Writing Workflow".
 *
 * The deterministic writing resolver: given an existing Book, decide
 * exactly which chapter the creator should be writing -- so every
 * "Continue Writing" surface routes to one obvious destination and
 * NEVER back to Story Vision. Creation begins with intent;
 * continuation begins with context.
 *
 * Priority ladder (documented + regression-tested):
 *   1. an explicitly requested Scene (deep link) that belongs to the
 *      book
 *   2. the persisted active Scene, if it belongs to the book and is
 *      still unwritten (finished chapters don't trap the resume)
 *   3. the first unwritten Scene, in chapter order
 *   4. every chapter written -> mode "review" targeting the final
 *      chapter (forward to review/read, never backward to planning)
 *   5. no Scenes at all -> mode "revise-structure" (the book needs
 *      explicit structural work; never silently fall back to Story
 *      Vision)
 *
 * "Written" means the Scene carries non-empty draft prose -- the only
 * governed manuscript state. No fabricated in-progress/approved
 * stages.
 */

import type { CanonEntity } from "../api";

function pointerId(value: unknown): string | null {
  if (value && typeof value === "object") {
    const id = (value as { id?: unknown }).id;
    return typeof id === "string" && id ? id : null;
  }
  return null;
}

function hasDraft(scene: CanonEntity): boolean {
  const draft = scene.data.draft;
  return typeof draft === "string" && draft.trim().length > 0;
}

export interface WritingTarget {
  mode: "write" | "review" | "revise-structure";
  bookId: string;
  sceneId: string | null;
  /** 1-based chapter position of sceneId within the book. */
  chapterNumber: number | null;
  chapterCount: number;
  reason: string;
}

export function resolveBookChapters(
  book: CanonEntity,
  entities: CanonEntity[],
): CanonEntity[] {
  return entities
    .filter(
      (entity) =>
        entity.type === "Scene" &&
        pointerId(entity.data.book) === book.id,
    )
    .sort((a, b) => a.id.localeCompare(b.id));
}

export function resolveWritingTarget(
  book: CanonEntity,
  entities: CanonEntity[],
  options: {
    requestedSceneId?: string | null;
    persistedSceneId?: string | null;
  } = {},
): WritingTarget {
  const chapters = resolveBookChapters(book, entities);

  if (chapters.length === 0) {
    return {
      mode: "revise-structure",
      bookId: book.id,
      sceneId: null,
      chapterNumber: null,
      chapterCount: 0,
      reason: "This book has no chapters to write yet.",
    };
  }

  const target = (
    scene: CanonEntity,
    mode: "write" | "review",
    reason: string,
  ): WritingTarget => ({
    mode,
    bookId: book.id,
    sceneId: scene.id,
    chapterNumber: chapters.indexOf(scene) + 1,
    chapterCount: chapters.length,
    reason,
  });

  const requested = options.requestedSceneId
    ? chapters.find((scene) => scene.id === options.requestedSceneId)
    : undefined;
  if (requested) {
    return target(requested, "write", "Explicitly requested chapter.");
  }

  const persisted = options.persistedSceneId
    ? chapters.find((scene) => scene.id === options.persistedSceneId)
    : undefined;
  if (persisted && !hasDraft(persisted)) {
    return target(
      persisted,
      "write",
      "Resuming your last writing destination.",
    );
  }

  const firstUnwritten = chapters.find((scene) => !hasDraft(scene));
  if (firstUnwritten) {
    return target(
      firstUnwritten,
      "write",
      "The next chapter without prose.",
    );
  }

  return target(
    chapters[chapters.length - 1],
    "review",
    "Every chapter is written -- review the final chapter.",
  );
}
