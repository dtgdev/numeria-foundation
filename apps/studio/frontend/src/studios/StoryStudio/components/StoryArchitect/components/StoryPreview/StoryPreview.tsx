import { useEffect, useState } from "react";

import type { StoryArchitectSceneDraft } from "../../../../../../api/storyArchitect";
import { arcStageForBeat, computeSceneDisplayDurationMs } from "../../../../storyArchitectProfile";

import "./StoryPreview.css";

interface StoryPreviewProps {
  scenes: StoryArchitectSceneDraft[];
  onClose: () => void;
}

/** v4.10.0 -- "Visual Story Blueprint" (Story Preview). Plays the
 * Blueprint back like a storyboard: one Scene at a time, title +
 * one-line purpose + emotion + an inert illustration placeholder +
 * narration summary, no editing controls visible.
 *
 * v4.10.1 -- "Living Storyboard" (Play Storyboard). Now autoplays by
 * default -- each scene's dwell time is `computeSceneDisplayDurationMs()`,
 * derived from that scene's own real word count, never a fabricated
 * fixed timer (the v4.10.0 concern this superseded). Autoplay stops
 * automatically at the last scene rather than looping silently, and
 * any manual Prev/Next/Play-Pause action hands control back to the
 * author -- the storyboard never fights the person watching it.
 *
 * v4.12.2 -- a user reported "no sound" while watching this preview,
 * reasonably expecting narration. There is nothing to honestly play:
 * these are unpublished Blueprint scenes -- plain in-memory drafts,
 * not Canon Scene entities -- so none of them can have a Narration/
 * VoiceLine/VoiceTake chain yet (that chain only exists for a
 * *published* Book's composed pages, see StoryReel's real audio
 * playback in PlayMode.tsx). Faking audio, or silently saying
 * nothing, both fail the "honest computed, never fabricated"
 * convention -- so this preview now says outright that it's a silent
 * read-through, and that narration comes after publishing. */
export default function StoryPreview({ scenes, onClose }: StoryPreviewProps) {
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(true);

  const scene = scenes[index];

  useEffect(() => {
    if (!playing || !scene) {
      return undefined;
    }

    if (index >= scenes.length - 1) {
      setPlaying(false);
      return undefined;
    }

    const durationMs = computeSceneDisplayDurationMs(scene);
    const timer = window.setTimeout(() => {
      setIndex((value) => Math.min(scenes.length - 1, value + 1));
    }, durationMs);

    return () => window.clearTimeout(timer);
  }, [playing, index, scene, scenes.length]);

  if (scenes.length === 0 || !scene) {
    return null;
  }

  const beatLabel = arcStageForBeat(scene.narrative_beat);

  return (
    <div className="story-preview-overlay" role="dialog" aria-modal="true" aria-label="Story preview">
      <div className="story-preview">
        <div className="story-preview-header">
          <div className="story-preview-header-labels">
            <span className="story-preview-eyebrow">
              Scene {index + 1} of {scenes.length} · {beatLabel}
            </span>
            <span className="story-preview-silent-note" title="Narration audio is recorded once this story is published -- these are still unpublished draft scenes.">
              🔇 Silent read-through -- narration comes after publishing
            </span>
          </div>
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
            onClick={() => {
              setPlaying(false);
              setIndex((value) => Math.max(0, value - 1));
            }}
            disabled={index === 0}
          >
            ← Previous
          </button>
          <button
            type="button"
            className="story-preview-play"
            onClick={() => {
              if (!playing && index === scenes.length - 1) {
                setIndex(0);
              }
              setPlaying((value) => !value);
            }}
          >
            {playing ? "⏸ Pause" : "▶ Play"}
          </button>
          <button
            type="button"
            className="story-preview-nav"
            onClick={() => {
              setPlaying(false);
              setIndex((value) => Math.min(scenes.length - 1, value + 1));
            }}
            disabled={index === scenes.length - 1}
          >
            Next →
          </button>
        </div>
      </div>
    </div>
  );
}
