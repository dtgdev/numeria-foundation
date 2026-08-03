import type { StoryArchitectSceneDraft } from "../../../../../../api/storyArchitect";

import "./StoryArcRibbon.css";

interface StoryArcRibbonProps {
  scenes: StoryArchitectSceneDraft[];
  activeIndex: number | null;
  onSelect: (index: number) => void;
}

/** v4.10.1 -- "Living Storyboard" (Story Arc Ribbon). Visualizes the
 * emotional progression across the whole Blueprint by simply laying
 * out each scene's own real, author-typed `emotion` text in sequence
 * -- no invented sentiment score or color-coded valence mapping
 * (freeform emotion text has no governed vocabulary to map onto a
 * "positive/negative" scale honestly). The ribbon is the connecting
 * line; each tick is one scene's actual emotion (or "--" if unset). */
export default function StoryArcRibbon({ scenes, activeIndex, onSelect }: StoryArcRibbonProps) {
  if (scenes.length === 0) {
    return null;
  }

  return (
    <div className="story-arc-ribbon" aria-label="Emotional progression across the story">
      <div className="story-arc-ribbon-line" aria-hidden="true" />
      {scenes.map((scene, index) => (
        <button
          key={index}
          type="button"
          className={`story-arc-ribbon-tick ${
            activeIndex === index ? "story-arc-ribbon-tick-active" : ""
          }`}
          onClick={() => onSelect(index)}
          title={scene.title || `Scene ${index + 1}`}
        >
          <span className="story-arc-ribbon-dot" aria-hidden="true" />
          <span className="story-arc-ribbon-label">{scene.emotion || "--"}</span>
        </button>
      ))}
    </div>
  );
}
