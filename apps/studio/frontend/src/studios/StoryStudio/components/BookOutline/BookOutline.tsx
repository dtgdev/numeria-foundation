import type { ChapterOutlineNode } from "../../livingWorkspaceProfile";

import "./BookOutline.css";

interface BookOutlineProps {
  chapters: ChapterOutlineNode[];
  nextChapterNumber: number;
  onOpenChapter: (sceneId: string) => void;
  onWriteNext: () => void;
  canWriteNext: boolean;
}

/**
 * v4.5.0 -- "Living Story Workspace" (Tasks 1, 8, 9, 10, 17 merged
 * into one real chapter list rather than four near-duplicate nav
 * widgets). This is the PRD's "Book Outline"/"Table of Contents" --
 * built directly from `getBookScenes()`'s real, already-authored
 * `scene_number` ordering, not a fabricated plan. Every written
 * chapter is real and clickable; the one "+ Write Chapter N" row is
 * the single honest next slot, not a guessed-at full table of
 * contents for a book whose length isn't known in advance.
 *
 * Deliberately mounted in `StoryStudio.tsx`, not inside
 * `LivingStoryCanvas` -- the real Scene ordering data
 * (`neighborData`'s `PART_OF_BOOK` relationships) is only resolved
 * where a Book is actually selected in the library, and threading it
 * into the writing modal as a new prop would duplicate a fetch this
 * screen already owns. See the release doc's "Declined, with
 * reasons" for the full architecture note.
 */
export default function BookOutline({
  chapters,
  nextChapterNumber,
  onOpenChapter,
  onWriteNext,
  canWriteNext,
}: BookOutlineProps) {
  return (
    <div className="book-outline">
      <ol className="book-outline-list">
        {chapters.map((chapter) => (
          <li key={chapter.sceneId}>
            <button
              type="button"
              className="book-outline-row"
              onClick={() => onOpenChapter(chapter.sceneId)}
            >
              <span className="book-outline-glyph book-outline-glyph-written" aria-hidden="true">
                &#10003;
              </span>
              <span className="book-outline-text">
                <strong>
                  Chapter {chapter.chapterNumber} &mdash; {chapter.title}
                </strong>
                {chapter.storyPurpose && (
                  <span className="book-outline-purpose">
                    Story: {chapter.storyPurpose}
                  </span>
                )}
                <span className="book-outline-purpose book-outline-purpose-math">
                  {chapter.mathPurpose
                    ? `Math: ${chapter.mathPurpose}`
                    : "Math focus not yet defined"}
                </span>
              </span>
            </button>
          </li>
        ))}

        {canWriteNext && (
          <li>
            <button
              type="button"
              className="book-outline-row book-outline-row-next"
              onClick={onWriteNext}
            >
              <span className="book-outline-glyph book-outline-glyph-empty" aria-hidden="true">
                &#9675;
              </span>
              <span className="book-outline-text">
                <strong>+ Write Chapter {nextChapterNumber}</strong>
                <span className="book-outline-title">Continue the story</span>
              </span>
            </button>
          </li>
        )}
      </ol>

      {chapters.length === 0 && !canWriteNext && (
        <p className="book-outline-empty">
          This story doesn't have any chapters yet.
        </p>
      )}
    </div>
  );
}
