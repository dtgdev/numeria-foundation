import type { EmotionScores } from "../../copilotProfile";

import "./EmotionMeter.css";

interface EmotionMeterProps {
  scores: EmotionScores;
}

const BARS: Array<{ key: keyof EmotionScores; label: string; glyph: string }> = [
  { key: "wonder", label: "Wonder", glyph: "✨" },
  { key: "adventure", label: "Adventure", glyph: "🧭" },
  { key: "humor", label: "Humor", glyph: "😄" },
  { key: "learning", label: "Learning", glyph: "🔍" },
];

/** v4.0.0 -- "Story Co-Pilot" (Task 4, "Emotion Meter"). Purely
 * presentational -- `LivingStoryCanvas` recomputes `scores` via
 * `computeEmotionScores()` (a `useMemo` off `draft.summary`) and
 * passes the finished numbers down, the same "resolve once, render
 * plain data" split `StoryContinuityPanel` already established. Four
 * live bars, no claim to be reading anyone's actual feelings -- just
 * how often the chapter's own words lean into each of the PRD's four
 * categories. */
export default function EmotionMeter({ scores }: EmotionMeterProps) {
  return (
    <div className="emotion-meter">
      <h5 className="emotion-meter-title">Emotion Meter</h5>
      <div className="emotion-meter-bars">
        {BARS.map((bar) => (
          <div key={bar.key} className="emotion-meter-row">
            <span className="emotion-meter-label">
              <span aria-hidden="true">{bar.glyph}</span> {bar.label}
            </span>
            <div className="emotion-meter-track">
              <div
                className={`emotion-meter-fill emotion-meter-fill-${bar.key}`}
                style={{ width: `${scores[bar.key]}%` }}
              />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
