import { useEffect, useRef, useState } from "react";
import type { CSSProperties } from "react";

import type { CanonEntity } from "../../../api";

import { getEntityAccent } from "../../../theme/characterAccent";
import { readText } from "../../../studios/CharacterStudio/characterProfile";

import "./QuickStoryTransition.css";

/** v3.9.1 -- "Direct Story Forge Entry" (Task 2, "Carry Hero Context
 * Automatically" + the PRD's own "Transition" section). Deliberately
 * NOT `BookTransition.tsx` (v3.9.0's ~4.1s Story Invitation
 * cinematic) -- the PRD is explicit that this is "a navigation
 * transition, not a full introduction sequence." A brief, single-beat
 * overlay: the hero's portrait softly fades, a book glyph settles in
 * with an accent glow, then the whole thing dissolves into Story
 * Forge. No Skip control -- at well under 1.2s total, the transition
 * itself is already over before a Skip button could be usefully
 * clicked, and adding one would draw more attention than the
 * transition it's meant to skip (see the release doc's "Declined,
 * with reasons"). */
function prefersReducedMotion(): boolean {
  try {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch {
    return false;
  }
}

type QuickTransitionStage = "portrait" | "book" | "done";

interface QuickStoryTransitionProps {
  character: CanonEntity;
  onComplete: () => void;
}

export default function QuickStoryTransition({
  character,
  onComplete,
}: QuickStoryTransitionProps) {
  const [stage, setStage] = useState<QuickTransitionStage>("portrait");
  const firedRef = useRef(false);

  const accent = getEntityAccent(character);
  const accentStyle = { "--character-accent": accent } as CSSProperties;
  const portraitPath = readText(character, "portrait_path", "");

  function finish() {
    if (firedRef.current) return;
    firedRef.current = true;
    onComplete();
  }

  useEffect(() => {
    firedRef.current = false;
    setStage("portrait");

    const timers: number[] = [];

    if (prefersReducedMotion()) {
      timers.push(window.setTimeout(finish, 150));
      return () => {
        timers.forEach((id) => window.clearTimeout(id));
      };
    }

    timers.push(window.setTimeout(() => setStage("book"), 300));
    timers.push(window.setTimeout(() => setStage("done"), 650));
    timers.push(window.setTimeout(finish, 900));

    return () => {
      timers.forEach((id) => window.clearTimeout(id));
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [character.id]);

  return (
    <div
      className={`quick-story-transition quick-story-transition-stage-${stage}`}
      style={accentStyle}
      role="presentation"
      aria-hidden="true"
    >
      <div className="quick-story-transition-portrait">
        {portraitPath ? (
          <img src={portraitPath} alt="" />
        ) : (
          <span className="quick-story-transition-initial">
            {readText(character, "name", "?").charAt(0)}
          </span>
        )}
      </div>

      <span className="quick-story-transition-book" aria-hidden="true">
        📖
      </span>
    </div>
  );
}
