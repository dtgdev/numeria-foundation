import { useState } from "react";

import type { StoryArchitectSceneDraft } from "../../../../../../api/storyArchitect";
import { arcStageForBeat } from "../../../../storyArchitectProfile";

import "./StoryPreview.css";

interface StoryPreviewProps {
  scenes: StoryArchitectSceneDraft[];
  onClose: () => void;
}

/** v4.10.0 -- "Visual Story Blueprint" (Story Preview). Plays the
 * Blueprint back like a storyboard: one Scene at a time, title +
 * one-line purpose + emotion + an inert illustration placeholder +
 * narration summary, no editing controls visible. Steps are
 * author-driven (Prev/Next) rather than a fixed auto-advance timer --
 * a fabricated fixed per-scene dwell time would either rush long
 * scenes or drag on short ones, which this codebase's "honest
 * computed, never fabricated" convention discourages. */
export default function StoryPreview({ scenes, onClose }: StoryPreviewProps) {
  const [index, setIndex] = useState(0);

  if (scenes.length === 0) {
    return null;
  }

  const scene = scenes[index];
  const beatLabel = arcStageForBeat(scene.narrative_beat);

  return (
    <div className="story-preview-overlay" role="dialog" aria-modal="true" aria-label="Story preview">
      <div className="story-preview">
        <div className="story-preview-header">
          <span className="story-preview-eyebrow">
            Scene {index + 1} of {scenes.length} · {beatLabel}
          </span>
          <button type="button" className="story-preview-close" onClick={onClose} aria-label="Close preview">
            ✕
          </button>
        </div>

        <div className="story-preview-body">
          <h3 className="story-preview-title">{scene.title || "Untitled scene"}</h3>

          {scene.emotion && <p className="story-preview-emotion">🙂 {scene.emotion}</p>}

          {scene.narrative_purpose && (
            <p className="story-preview-purpose">{scene.narrative_purpose}</p>
          )}

          <div className="story-preview-illustration">
            <span className="story-preview-illustration-label">Scene Illustration</span>
            <span className="story-preview-illustration-status">Not generated yet</span>
          </div>

          {scene.summary && <p className="story-preview-summary">{scene.summary}</p>}
        </div>

        <div className="story-preview-controls">
          <button
            type="button"
            className="story-preview-nav"
            onClick={() => setIndex((value) => Math.max(0, value - 1))}
            disabled={index === 0}
          >
            ← Previous
          </button>
          <button
            type="button"
            className="story-preview-nav"
            onClick={() => setIndex((value) => Math.min(scenes.length - 1, value + 1))}
            disabled={index === scenes.length - 1}
          >
            Next →
          </button>
        </div>
      </div>
    </div>
  );
}
