import { useEffect, useRef, useState } from "react";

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

// Fallback pacing for a scene with no published narration audio to
// drive timing from instead -- see the real-duration path below.
const AUTOPLAY_INTERVAL_MS = 4500;

/** A cinematic, one-scene-at-a-time playback of the book (v0.72.0 --
 * "Story Visualization"; narrated in v0.73.0 -- "Narrated Reel"):
 * published artwork full-bleed, narration captioned at the bottom
 * like a subtitle, mood chips from the Scene's real `atmosphere:`
 * block (Story Studio, v0.63.0), the scene's published read-along
 * voice take playing in sync, and transport controls that advance
 * the same `selectedPageId` Timeline and Graph mode share --
 * switching modes mid-playback lands on the same scene, not scene 1.
 *
 * "Timing" (per the v0.73.0 brief -- "scene artwork + narration text
 * + published voice take + atmosphere + timing = narrated story
 * reel") is deliberately not a guessed fixed interval when real audio
 * exists: a scene with a published narration take advances when its
 * own `<audio>` element's real `ended` event fires, so the page stays
 * on screen for exactly as long as its narrator actually takes to
 * read it. Only a scene with no published narration audio falls back
 * to `AUTOPLAY_INTERVAL_MS`'s fixed pacing.
 *
 * The crossfade between scenes is `.numeria-fade-in` (v0.60.0's
 * shared reveal), re-keyed by scene id so it re-triggers on every
 * change -- not a bespoke animation. `useReducedMotion` only affects
 * the *fixed-interval fallback's* pacing (slower, and the shared fade
 * already no-ops under reduced motion via its own `@media` rule in
 * index.css) -- it has no bearing on audio-driven timing, since
 * listening to real narration audio isn't the kind of motion this
 * setting is about. */
export default function PlayMode({
  scenes,
  selectedPageId,
  onSelect,
}: PlayModeProps) {
  const [playing, setPlaying] = useState(false);
  const [muted, setMuted] = useState(false);
  const reducedMotion = useReducedMotion();
  const audioRef = useRef<HTMLAudioElement | null>(null);

  const selectedIndex = Math.max(
    0,
    scenes.findIndex((item) => item.page.id === selectedPageId),
  );
  const selected = scenes[selectedIndex] ?? scenes[0] ?? null;
  const hasVoice = Boolean(selected?.narrationVoiceLine && selected?.voiceTake);

  function advance() {
    const nextIndex = (selectedIndex + 1) % scenes.length;
    onSelect(scenes[nextIndex].page.id);

    if (nextIndex === 0) {
      setPlaying(false);
    }
  }

  // Fixed-interval fallback -- only armed when the *current* scene has
  // no published narration audio to drive timing from instead.
  useEffect(() => {
    if (!playing || hasVoice || scenes.length <= 1) {
      return;
    }

    const interval = window.setInterval(
      advance,
      reducedMotion ? AUTOPLAY_INTERVAL_MS * 1.5 : AUTOPLAY_INTERVAL_MS,
    );

    return () => window.clearInterval(interval);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, hasVoice, selectedIndex, scenes, reducedMotion]);

  // Real audio-duration-driven timing -- v0.73.0 "Narrated Reel".
  useEffect(() => {
    const audio = audioRef.current;

    if (!audio || !hasVoice) {
      return;
    }

    if (playing) {
      audio.currentTime = 0;
      void audio.play().catch(() => {
        // Autoplay can be blocked without a direct user gesture on
        // some browsers -- Play mode's own Play button click is a
        // real user gesture, so this should normally succeed; if it
        // doesn't, playback just stays paused rather than throwing.
      });
    } else {
      audio.pause();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, hasVoice, selectedPageId]);

  useEffect(() => {
    const audio = audioRef.current;
    if (audio) {
      audio.muted = muted;
    }
  }, [muted, selectedPageId]);

  if (!selected) {
    return null;
  }

  const { page, atmosphere, narrativeBeat, narrationVoiceLine } = selected;
  const takeId = page.dependencies.artworkTake?.id ?? null;
  const isLast = selectedIndex === scenes.length - 1;
  const isFirst = selectedIndex === 0;
  const hasChips =
    hasVoice || narrativeBeat || (atmosphere && atmosphere.mood.length > 0);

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
          {hasChips && (
            <div className="story-reel-play-chips">
              {hasVoice && <Badge tone="success">Narrated</Badge>}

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

      {hasVoice && narrationVoiceLine && (
        <audio
          key={narrationVoiceLine.id}
          ref={audioRef}
          src={mediaUrl("voice-line", narrationVoiceLine.id)}
          preload="auto"
          onEnded={advance}
        />
      )}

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

        {hasVoice && (
          <Button
            variant="ghost"
            onClick={() => setMuted((current) => !current)}
          >
            {muted ? "Unmute" : "Mute"}
          </Button>
        )}

        <span className="story-reel-play-position">
          Scene {selectedIndex + 1} of {scenes.length}
        </span>
      </div>
    </div>
  );
}
