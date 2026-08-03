import { Fragment } from "react";

import type { StoryArchitectSceneDraft } from "../../../../../../api/storyArchitect";
import { arcStageForBeat } from "../../../../storyArchitectProfile";

import "./StoryFlowRail.css";

interface StoryFlowRailProps {
  scenes: StoryArchitectSceneDraft[];
  activeIndex: number | null;
  onSelect: (index: number) => void;
}

/** v4.10.0 -- "Visual Story Blueprint" (Horizontal Story Flow).
 * Replaces the old static "Story Arc" card -- same
 * `arcStageForBeat()` label per scene, now a clickable rail that
 * scrolls to (and opens) the chosen Scene Card instead of just
 * displaying the sequence. "Story flow visible without scrolling
 * through forms" (acceptance criteria) -- the whole shape of the
 * story reads in one horizontal glance. */
export default function StoryFlowRail({ scenes, activeIndex, onSelect }: StoryFlowRailProps) {
  if (scenes.length === 0) {
    return null;
  }

  return (
    <div className="story-flow-rail" role="tablist" aria-label="Story flow">
      {scenes.map((scene, index) => (
        <Fragment key={index}>
          <button
            type="button"
            role="tab"
            aria-selected={activeIndex === index}
            className={`story-flow-rail-node ${activeIndex === index ? "story-flow-rail-node-active" : ""}`}
            onClick={() => onSelect(index)}
          >
            <span className="story-flow-rail-node-index">{index + 1}</span>
            <span className="story-flow-rail-node-label">
              {arcStageForBeat(scene.narrative_beat)}
            </span>
          </button>
          {index < scenes.length - 1 && (
            <span className="story-flow-rail-connector" aria-hidden="true">
              →
            </span>
          )}
        </Fragment>
      ))}
    </div>
  );
}
