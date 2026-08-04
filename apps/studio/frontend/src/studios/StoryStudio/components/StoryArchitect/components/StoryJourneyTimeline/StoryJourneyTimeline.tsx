import type { JourneyStep } from "../../storyJourney";

import "./StoryJourneyTimeline.css";

interface StoryJourneyTimelineProps {
  steps: JourneyStep[];
  onSelect: (index: number) => void;
  /** "compact" -- a single-row chip strip with a "X of Y complete"
   * caption (PRD Task 10, "Scene Progress"). "chain" -- a vertical
   * connector chain with per-step titles (PRD Task 4, "Story Journey
   * Timeline"). Both read the exact same `JourneyStep[]` -- the PRD
   * describes these as two separate features, but they're the same
   * real per-scene stage signal at two sizes, so one component and
   * one data shape serves both rather than computing progress twice.
   * This also covers PRD Task 15's "always know where you left off":
   * the "current" step's glow *is* the persistent momentum signal,
   * so a separate always-on "Continue Writing" card was judged
   * redundant with this and not built separately (see the release
   * doc's Declined section). */
  mode?: "compact" | "chain";
}

/** v4.15.0 -- "Guided Story Journey". Renders every scene's real
 * lifecycle stage as complete (✓, animated in briefly)/current
 * (glowing)/upcoming (muted) -- never a fabricated percentage beyond
 * what `computeInitialSceneStage()`/an author's own stage clicks
 * already produced elsewhere in this Workspace. */
export default function StoryJourneyTimeline({
  steps,
  onSelect,
  mode = "compact",
}: StoryJourneyTimelineProps) {
  const completeCount = steps.filter((step) => step.state === "complete").length;

  if (mode === "compact") {
    return (
      <div className="story-journey-timeline story-journey-timeline-compact">
        <div className="story-journey-timeline-row">
          {steps.map((step) => (
            <button
              key={step.index}
              type="button"
              className={`story-journey-dot story-journey-dot-${step.state}`}
              onClick={() => onSelect(step.index)}
              title={step.title}
              aria-label={`Scene ${step.index + 1}: ${step.title}`}
            >
              {step.state === "complete" ? "✓" : step.index + 1}
            </button>
          ))}
        </div>
        <p className="story-journey-timeline-caption">
          {completeCount} of {steps.length} scenes complete
        </p>
      </div>
    );
  }

  return (
    <div className="story-journey-timeline story-journey-timeline-chain">
      {steps.map((step, position) => (
        <div key={step.index} className="story-journey-chain-item">
          <button
            type="button"
            className={`story-journey-chain-node story-journey-chain-node-${step.state}`}
            onClick={() => onSelect(step.index)}
          >
            <span className="story-journey-chain-marker">
              {step.state === "complete" ? "✓" : step.index + 1}
            </span>
            <span className="story-journey-chain-title">{step.title}</span>
          </button>
          {position < steps.length - 1 && (
            <span className="story-journey-chain-connector" aria-hidden="true">
              ↓
            </span>
          )}
        </div>
      ))}
    </div>
  );
}
