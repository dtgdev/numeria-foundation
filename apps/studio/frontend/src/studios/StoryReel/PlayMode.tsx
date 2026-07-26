import { useEffect, useState } from "react";

import { mediaUrl } from "../../api/media";

import { Badge, Button, Icon } from "../../components/ui";

import { useReducedMotion } from "../../hooks";

import type { ReelScene } from "./storyReelProfile";
import { readNarrationText } from "./storyReelProfile";

interface PlayModeProps {
  scenes: ReelScene[];
  selectedPageId: string;
  onSelect: (pageId: string) => void;
}

const AUTOPLAY_INTERVAL_MS = 4500;

/** A cinematic, one-scene-at-a-time playback of the book (v0.72.0 --
 * "Story Visualization"): published artwork full-bleed, narration
 * captioned at the bottom like a subtitle, mood chips from the
 * Scene's real `atmosphere:` block (Story Studio, v0.63.0), and
 * transport controls that advance the same `selectedPageId` Timeline
 * and Graph mode share -- switching modes mid-playback lands on the
 * same scene, not scene 1.
 *
 * The crossfade between scenes is `.numeria-fade-in` (v0.60.0's
 * shared reveal), re-keyed by scene id so it re-triggers on every
 * change -- not a bespoke animation. `useReducedMotion` only affects
 * *autoplay's pacing*: under reduced motion, autoplay still advances
 * (skipping the slideshow entirely would silently break "play a
 * story," which isn't what the setting asks for), but at a slower,
 * less kinetic interval and without the shared fade re-triggering on
 * autoplay-driven change (`.numeria-fade-in` itself already no-ops
 * under reduced motion via its own `@media` rule in index.css, so
 * this is belt-and-suspenders, not a second mechanism). */
export default function PlayMode({
  scenes,
  selectedPageId,
  onSelect,
}: PlayModeProps) {
  const [playing, setPlaying] = useState(false);
  const reducedMotion = useReducedMotion();

  const selectedIndex = Math.max(
    0,
    scenes.findIndex((item) => item.page.id === selectedPageId),
  );
  const selected = scenes[selectedIndex] ?? scenes[0] ?? null;

  useEffect(() => {
    if (!playing || scenes.length <= 1) {
      return;
    }

    const interval = window.setInterval(
      () => {
        const nextIndex = (selectedIndex + 1) % scenes.length;
        onSelect(scenes[nextIndex].page.id);

        if (nextIndex === 0) {
          setPlaying(false);
        }
      },
      reducedMotion ? AUTOPLAY_INTERVAL_MS * 1.5 : AUTOPLAY_INTERVAL_MS,
    );

    return () => window.clearInterval(interval);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, selectedIndex, scenes, reducedMotion]);

  if (!selected) {
    return null;
  }

  const { page, atmosphere, narrativeBeat } = selected;
  const takeId = page.dependencies.artworkTake?.id ?? null;
  const isLast = selectedIndex === scenes.length - 1;
  const isFirst = selectedIndex === 0;

  return (
    <div className="story-reel-play">
      <div
        className="story-reel-play-frame numeria-fade-in"
        key={page.id}
      >
        {takeId ? (
          <img
            src={mediaUrl("artwork-take", takeId)}
            alt={selected.scene ? selected.scene.name : page.title}
          />
        ) : (
          <div className="story-reel-play-empty">
            <Icon name="artwork" size={28} />
            <span>No published artwork yet for this scene.</span>
          </div>
        )}

        <div className="story-reel-play-overlay">
          {(narrativeBeat || (atmosphere && atmosphere.mood.length > 0)) && (
            <div className="story-reel-play-chips">
              {narrativeBeat && (
                <Badge tone="brand">{narrativeBeat.replaceAll("_", " ")}</Badge>
              )}

              {atmosphere?.mood.map((word) => (
                <Badge tone="neutral" key={word}>
                  {word}
                </Badge>
              ))}
            </div>
          )}

          <p className="story-reel-play-caption">
            {readNarrationText(page) || "No narration text yet for this scene."}
          </p>
        </div>
      </div>

      <div className="story-reel-play-controls">
        <Button
          variant="secondary"
          disabled={isFirst}
          onClick={() => onSelect(scenes[selectedIndex - 1].page.id)}
        >
          Previous
        </Button>

        <Button
          onClick={() => setPlaying((current) => !current)}
          disabled={scenes.length <= 1}
        >
          <Icon name="play" size={14} />
          {playing ? "Pause" : "Play"}
        </Button>

        <Button
          variant="secondary"
          disabled={isLast}
          onClick={() => onSelect(scenes[selectedIndex + 1].page.id)}
        >
          Next
        </Button>

        <span className="story-reel-play-position">
          Scene {selectedIndex + 1} of {scenes.length}
        </span>
      </div>
    </div>
  );
}
