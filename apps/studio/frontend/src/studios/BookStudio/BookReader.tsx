import { useCallback, useEffect, useRef, useState } from "react";

import type { BookChapter } from "./bookExperience";

/** v4.22.0 -- "Immersive Book Experience": the Reading Experience.
 *
 * A full-screen, distraction-free reader over the book's real
 * manuscript -- each chapter renders its Scene's actual `draft`
 * prose (never a summary, never generated filler) in the same
 * serif book typography Story Review Studio's Reading mode
 * (v4.20.0) established. Published chapter illustrations appear
 * above their chapter; chapters without prose yet get an honest,
 * inviting placeholder instead of fake text.
 *
 * Deliberately simple: continuous scroll with a chapter rail,
 * Escape/Close to leave, prev/next chapter controls. No page-turn
 * simulation, ambient audio, or bookmark persistence -- see the
 * v4.22.0 "Declined, with reasons" notes in STORY_ARCHITECT.md.
 */

interface BookReaderProps {
  title: string;
  chapters: BookChapter[];
  /** Chapter number (1-based) to open at. */
  startAt?: number;
  onClose: () => void;
}

export default function BookReader({
  title,
  chapters,
  startAt,
  onClose,
}: BookReaderProps) {
  const [activeChapter, setActiveChapter] = useState(startAt ?? 1);
  const scrollRef = useRef<HTMLDivElement | null>(null);

  const scrollToChapter = useCallback((number: number) => {
    const target = scrollRef.current?.querySelector(
      `[data-reader-chapter="${number}"]`,
    );
    if (target instanceof HTMLElement) {
      target.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, []);

  // Escape closes the reader.
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  // Open at the requested chapter once mounted.
  useEffect(() => {
    if (startAt && startAt > 1) scrollToChapter(startAt);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Track which chapter dominates the viewport, for the progress
  // line and the chapter rail highlight (same IntersectionObserver
  // pattern as Story Review Studio's Story Journey, v4.20.0).
  useEffect(() => {
    const root = scrollRef.current;
    if (!root) return;

    const observer = new IntersectionObserver(
      (observations) => {
        const visible = observations
          .filter((o) => o.isIntersecting)
          .sort((a, b) => b.intersectionRatio - a.intersectionRatio);
        const first = visible[0]?.target;
        if (first instanceof HTMLElement) {
          const number = Number(first.dataset.readerChapter);
          if (Number.isFinite(number) && number > 0) {
            setActiveChapter(number);
          }
        }
      },
      { root, threshold: [0.1, 0.4] },
    );

    root
      .querySelectorAll("[data-reader-chapter]")
      .forEach((node) => observer.observe(node));

    return () => observer.disconnect();
  }, [chapters]);

  return (
    <div className="book-reader" role="dialog" aria-label={`Reading ${title}`}>
      <header className="book-reader-topbar">
        <div className="book-reader-topbar-text">
          <strong>{title}</strong>
          <span>
            Chapter {activeChapter} of {chapters.length}
          </span>
        </div>

        <div className="book-reader-topbar-actions">
          <button
            type="button"
            disabled={activeChapter <= 1}
            onClick={() => scrollToChapter(activeChapter - 1)}
          >
            ‹ Previous
          </button>
          <button
            type="button"
            disabled={activeChapter >= chapters.length}
            onClick={() => scrollToChapter(activeChapter + 1)}
          >
            Next ›
          </button>
          <button type="button" className="book-reader-close" onClick={onClose}>
            ✕ Close
          </button>
        </div>
      </header>

      <div className="book-reader-body">
        <nav className="book-reader-rail" aria-label="Chapters">
          {chapters.map((chapter) => (
            <button
              key={chapter.scene.id}
              type="button"
              className={
                chapter.number === activeChapter ? "active" : undefined
              }
              onClick={() => scrollToChapter(chapter.number)}
            >
              <span className="book-reader-rail-number">{chapter.number}</span>
              <span className="book-reader-rail-title">{chapter.title}</span>
            </button>
          ))}
        </nav>

        <div className="book-reader-scroll" ref={scrollRef}>
          <div className="book-reader-page">
            <h1 className="book-reader-book-title">{title}</h1>

            {chapters.map((chapter) => (
              <section
                key={chapter.scene.id}
                className="book-reader-chapter"
                data-reader-chapter={chapter.number}
              >
                <header className="book-reader-chapter-header">
                  <span className="book-reader-chapter-kicker">
                    Chapter {chapter.number}
                  </span>
                  <h2>{chapter.title}</h2>
                </header>

                {chapter.illustrationUrl && (
                  <img
                    className="book-reader-illustration"
                    src={chapter.illustrationUrl}
                    alt={`Illustration for ${chapter.title}`}
                  />
                )}

                {chapter.draft ? (
                  chapter.draft
                    .split(/\n{2,}/)
                    .map((paragraph, index) => (
                      <p key={index}>{paragraph.trim()}</p>
                    ))
                ) : (
                  <p className="book-reader-unwritten">
                    This chapter is still waiting to be written. Open it in
                    Story Forge to bring it to life.
                  </p>
                )}
              </section>
            ))}

            <footer className="book-reader-end">
              <span>The End</span>
            </footer>
          </div>
        </div>
      </div>
    </div>
  );
}
