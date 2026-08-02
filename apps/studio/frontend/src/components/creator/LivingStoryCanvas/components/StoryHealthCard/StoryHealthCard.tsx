import type { StoryHealthResult } from "../../copilotProfile";

import "./StoryHealthCard.css";

interface StoryHealthCardProps {
  health: StoryHealthResult;
}

const TONE_GLYPH: Record<"excellent" | "good" | "fair", string> = {
  excellent: "●",
  good: "●",
  fair: "●",
};

/** v4.0.0 -- "Story Co-Pilot" (Task 5, "Story Health"). The PRD's
 * own framing: "not a validator, a beautiful card" -- gentle coaching
 * language, never a red error. `LivingStoryCanvas` computes the
 * `health` prop once via `computeStoryHealth()` (real signals: the
 * existing `validateScene()` diagnostics, Character Guardian/
 * Educational Coach flag counts, the Emotion Meter's dominant
 * category, cast presence, and the real Flesch-Kincaid grade level)
 * -- this component only renders it. Zero stars while the chapter is
 * still empty, matching `LivingChapterPreview`'s own "nothing to show
 * yet" honesty rather than grading a blank page. */
export default function StoryHealthCard({ health }: StoryHealthCardProps) {
  const { stars, rows } = health;

  return (
    <div className="story-health-card">
      <div className="story-health-card-header">
        <h5 className="story-health-card-title">Story Health</h5>
        <span className="story-health-card-stars" aria-label={`${stars} out of 5 stars`}>
          {stars > 0
            ? "★".repeat(stars) + "☆".repeat(5 - stars)
            : "Not yet written"}
        </span>
      </div>

      <dl className="story-health-card-rows">
        {rows.map((row) => (
          <div key={row.label} className="story-health-card-row">
            <dt>{row.label}</dt>
            <dd className={`story-health-card-value story-health-card-value-${row.tone}`}>
              <span aria-hidden="true">{TONE_GLYPH[row.tone]}</span> {row.value}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
