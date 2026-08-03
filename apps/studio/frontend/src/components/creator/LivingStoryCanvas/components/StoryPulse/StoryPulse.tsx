import type { AmbientObservation, StoryEnergyResult } from "../../livingCompanionProfile";

import "./StoryPulse.css";

interface StoryPulseProps {
  energy: StoryEnergyResult;
  observations: AmbientObservation[];
}

/** v4.9.0 -- "Living Story Companion" (Story Energy + Ambient
 * Observations). Sits directly under the manuscript, not buried at
 * the bottom of the page the way `EmotionMeter`/`StoryHealthCard`
 * are -- the PRD's own framing is "while you write", so this is the
 * one panel meant to be glanced at mid-sentence. The heartbeat is an
 * honestly-labeled composite estimate (`computeStoryEnergy()`), and
 * the observations are quiet, non-actionable notices -- no Apply/
 * Edit First/Ignore buttons, unlike `MarginNotes`' suggestion cards.
 * Renders nothing until there's real text to observe. */
export default function StoryPulse({ energy, observations }: StoryPulseProps) {
  if (energy.score === 0 && observations.length === 0) {
    return null;
  }

  return (
    <div className="story-pulse">
      <div className="story-pulse-energy">
        <span className="story-pulse-energy-label">
          <span aria-hidden="true">❤️</span> Story Energy
        </span>
        <div className="story-pulse-energy-track">
          <div
            className="story-pulse-energy-fill"
            style={{ width: `${energy.score}%` }}
          />
        </div>
        <span className="story-pulse-energy-value">{energy.label}</span>
      </div>

      {observations.length > 0 && (
        <ul className="story-pulse-observations">
          {observations.map((observation) => (
            <li key={observation.id} className="story-pulse-observation">
              {observation.text}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
