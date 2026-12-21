import { Button } from "../../../../../../components/ui";
import { PRODUCTION_ROADMAP_STAGES } from "../../storyJourney";
import type { BookProgress, ContinuityQuality } from "../../storyJourney";

import "./BookCompletionCelebration.css";

interface BookCompletionCelebrationProps {
  title: string;
  progress: BookProgress;
  continuityQuality: ContinuityQuality;
  onReadBook: () => void;
  onPublish: () => void;
  publishing: boolean;
}

/** v4.15.0 -- "Guided Story Journey" (Tasks 12-13). Shown once every
 * scene in the Blueprint is marked Approved (a local writing-progress
 * checkpoint -- see `storyArchitectProfile.ts`'s own note that this
 * is "a personal writing checkpoint, not a Canon requirement"). "Read
 * Book" reuses the existing `StoryPreview` overlay (real, already
 * built); "Publish to Canon" reuses the existing `handleApprove()` /
 * "Approve Blueprint & Create Story" action -- this panel doesn't
 * duplicate either, just gives them a celebratory home. The four
 * production stages beyond Story are shown as an informational
 * roadmap, not live links: no real Scene/Book entities exist for
 * Artwork/Voice/Animation/Lesson Studios to operate on until *after*
 * publish, and linking to them now would either 404 or require
 * fabricating IDs that don't exist yet. "Assessment," present in the
 * PRD's own mockup, is intentionally left out of the roadmap -- see
 * `PRODUCTION_ROADMAP_STAGES`'s doc comment. */
export default function BookCompletionCelebration({
  title,
  progress,
  continuityQuality,
  onReadBook,
  onPublish,
  publishing,
}: BookCompletionCelebrationProps) {
  return (
    <div className="book-completion-celebration">
      <p className="book-completion-eyebrow">🎉 Congratulations!</p>
      <h3 className="book-completion-title">{title || "Your story"} is complete.</h3>

      <div className="book-completion-stats">
        <div className="book-completion-stat">
          <span className="book-completion-stat-value">
            {progress.scenesComplete} / {progress.scenesTotal}
          </span>
          <span className="book-completion-stat-label">Scenes</span>
        </div>
        <div className="book-completion-stat">
          <span className="book-completion-stat-value">
            {progress.readingMinutes > 0 ? `${progress.readingMinutes} min` : "--"}
          </span>
          <span className="book-completion-stat-label">Reading Time</span>
        </div>
        <div className="book-completion-stat">
          <span className="book-completion-stat-value">{continuityQuality}</span>
          <span className="book-completion-stat-label">Continuity</span>
        </div>
        <div className="book-completion-stat">
          <span className="book-completion-stat-value">
            {progress.scenesWithLearningPurpose === progress.scenesTotal ? "Complete" : "Partial"}
          </span>
          <span className="book-completion-stat-label">Learning Purpose</span>
        </div>
      </div>

      <div className="book-completion-actions">
        <Button variant="secondary" onClick={onReadBook}>
          Read Book
        </Button>
        <Button requires="canon.write" onClick={onPublish} disabled={publishing}>
          {publishing ? "Publishing…" : "Publish to Canon"}
        </Button>
      </div>

      <div className="book-completion-roadmap">
        <p className="book-completion-roadmap-label">What's Next</p>
        <div className="book-completion-roadmap-stages">
          {PRODUCTION_ROADMAP_STAGES.map((stage, index) => (
            <span
              key={stage.key}
              className={`book-completion-roadmap-stage ${
                index === 0
                  ? "book-completion-roadmap-stage-done"
                  : "book-completion-roadmap-stage-pending"
              }`}
            >
              {index === 0 ? "✓" : "○"} {stage.label}
            </span>
          ))}
        </div>
        <p className="book-completion-roadmap-note">
          Illustrations, Voice, Animation, and Lesson unlock once this Book is published to
          Canon.
        </p>
      </div>
    </div>
  );
}
