import type { BookProgress } from "../../storyJourney";

import "./BookProgressPanel.css";

interface BookProgressPanelProps {
  progress: BookProgress;
}

/** v4.15.0 -- "Guided Story Journey" (Task 11, "Estimated Book
 * Progress"). Real running totals only -- see `computeBookProgress()`'s
 * own doc comment for why this deliberately omits the PRD mockup's
 * fabricated word-count target ("420 / 3,000") and relabels "Learning
 * Goals Covered" as "Scenes with a Learning Purpose" (the real,
 * honest signal this Canon actually has). */
export default function BookProgressPanel({ progress }: BookProgressPanelProps) {
  return (
    <div className="book-progress-panel">
      <p className="book-progress-title">Book Progress</p>
      <div className="book-progress-grid">
        <div className="book-progress-stat">
          <span className="book-progress-value">
            {progress.scenesComplete} / {progress.scenesTotal}
          </span>
          <span className="book-progress-label">Scenes Approved</span>
        </div>
        <div className="book-progress-stat">
          <span className="book-progress-value">{progress.wordsWritten.toLocaleString()}</span>
          <span className="book-progress-label">Words Written</span>
        </div>
        <div className="book-progress-stat">
          <span className="book-progress-value">
            {progress.readingMinutes > 0 ? `${progress.readingMinutes} min` : "--"}
          </span>
          <span className="book-progress-label">Reading Time So Far</span>
        </div>
        <div className="book-progress-stat">
          <span className="book-progress-value">
            {progress.scenesWithLearningPurpose} / {progress.scenesTotal}
          </span>
          <span className="book-progress-label">Scenes with a Learning Purpose</span>
        </div>
      </div>
    </div>
  );
}
