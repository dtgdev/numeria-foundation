import { Badge } from "../../../../ui";

import "./LivingChapterPreview.css";

interface LivingChapterPreviewProps {
  chapterTitle: string;
  summary: string;
  portraitPath: string;
  heroInitial: string;
}

// v3.9.2 -- "A blank chapter awaits" precedes any real content; once
// typing begins, the preview shows the *actual* draft, live -- never
// a placeholder pretending to be finished prose.
const WORDS_PER_MINUTE = 130;

function estimateReadingTime(text: string): string {
  const wordCount = text.trim().split(/\s+/).filter(Boolean).length;

  if (wordCount === 0) {
    return "";
  }

  const minutes = Math.max(1, Math.round(wordCount / WORDS_PER_MINUTE));
  return `~${minutes} min read`;
}

/** v3.9.2 -- "The Living Story Canvas" (Task 5, "Living Chapter
 * Preview"). Replaces `SceneCreatorDialog`'s old "Unnamed Scene" /
 * Live Preview card with a preview that reads as a page of the book
 * being written, not a database record -- opening paragraph (the
 * summary's own text, not a fabricated excerpt), an honest computed
 * reading-time estimate (same "real data, honestly-labeled estimate"
 * convention `readStorybookCoverMeta()`'s reading-time field already
 * established), and the hero's own portrait rather than a generic
 * icon. "Atmosphere artwork" (per the PRD) is declined as a real
 * generated illustration -- Artwork Studio already owns that
 * pipeline -- and rendered here as a quiet gradient wash instead, see
 * the release doc's "Declined, with reasons". */
export default function LivingChapterPreview({
  chapterTitle,
  summary,
  portraitPath,
  heroInitial,
}: LivingChapterPreviewProps) {
  const title = chapterTitle.trim();
  const openingParagraph = summary.trim();
  const readingTime = estimateReadingTime(summary);

  if (!title && !openingParagraph) {
    return (
      <div className="living-chapter-preview living-chapter-preview-empty">
        <span className="living-chapter-preview-empty-glyph" aria-hidden="true">
          📖
        </span>
        <p>A Blank Chapter Awaits</p>
      </div>
    );
  }

  return (
    <div className="living-chapter-preview">
      <div className="living-chapter-preview-atmosphere" aria-hidden="true" />

      <div className="living-chapter-preview-header">
        {portraitPath ? (
          <img
            className="living-chapter-preview-portrait"
            src={portraitPath}
            alt=""
          />
        ) : (
          <span className="living-chapter-preview-initial" aria-hidden="true">
            {heroInitial}
          </span>
        )}

        <div>
          <Badge tone="brand">Live Preview</Badge>
          <h4 className="living-chapter-preview-title">
            {title || "Untitled Chapter"}
          </h4>
        </div>
      </div>

      <p className="living-chapter-preview-opening">
        {openingParagraph || "This chapter's opening line will appear here as you write."}
      </p>

      {readingTime && (
        <span className="living-chapter-preview-reading-time">{readingTime}</span>
      )}
    </div>
  );
}
