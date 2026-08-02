import { useEffect, useRef, useState } from "react";
import type { CSSProperties } from "react";

import type { CanonEntity } from "../../../../api";

import { getEntityAccent } from "../../../../theme/characterAccent";
import { resolveHeroNarrative } from "../../../../theme/heroNarrative";

import type { HeroMathematicalSignature } from "../../characterProfile";
import { readText } from "../../characterProfile";

import "./BookTransition.css";

/** v3.9.0 -- "Hero Storybook Entry" (Task 2, "Cinematic Book
 * Transition"). Read once per mount, same convention
 * `HeroIntroduction.tsx` established in v3.8.1 -- if the OS setting
 * changes mid-sequence, the current play-through finishes as it
 * started. */
function prefersReducedMotion(): boolean {
  try {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch {
    return false;
  }
}

interface BookTransitionProps {
  character: CanonEntity;
  bookId: string;
  bookTitle: string;
  heroMathematicalSignature: HeroMathematicalSignature | null;
  portraitPath: string;
  /** Called once the cinematic finishes (or is skipped) -- the
   * caller is responsible for the actual navigation (`selectEntity` +
   * `setActiveSection("stories")`), this component only owns the
   * animation and timing. */
  onComplete: (bookId: string) => void;
}

type TransitionStage =
  | "veil"
  | "turn"
  | "glow"
  | "book-appear"
  | "book-open"
  | "fly"
  | "done";

/** v3.9.0 -- "Hero Storybook Entry" (Task 2). Architecturally mirrors
 * `HeroIntroduction.tsx`'s own staged `useState<Stage>` +
 * `setTimeout` choreography (established v3.7.0, hardened v3.8.1):
 * the same Skip-always-available / reduced-motion-brief-fade / clean-
 * teardown contract, applied to a different cinematic. The PRD's own
 * named beats this Foundation can't honestly deliver with a true 3D
 * camera or a rigged "hero turns toward you" pose -- no 3D/WebGL
 * pipeline and no character rig exist anywhere in this app (the same
 * limitation `HeroIntroduction.tsx`'s own "Declined, with reasons"
 * notes already cover for its "hero turns toward the learner" beat)
 * -- are simulated with 2D CSS transforms instead: a subtle portrait
 * scale/tilt for "turning", a `perspective`/`rotateY` flip for the
 * book opening, and a whole-overlay scale-up for "the camera flies
 * into the page". Total run time ~4.1s, inside the PRD's own 3-5s
 * window. */
export default function BookTransition({
  character,
  bookId,
  bookTitle,
  heroMathematicalSignature,
  portraitPath,
  onComplete,
}: BookTransitionProps) {
  const [stage, setStage] = useState<TransitionStage>("veil");
  const skippedRef = useRef(false);

  const accent = getEntityAccent(character);
  const accentStyle = { "--character-accent": accent } as CSSProperties;

  const mathematicalSymbol = heroMathematicalSignature?.mathematicalSymbol || "";
  const narrative = resolveHeroNarrative(
    heroMathematicalSignature?.mathematicalDomain || "",
  );
  const artifact = heroMathematicalSignature?.mathematicalArtifact || "";
  const hasArtifactBeat = Boolean(artifact) && artifact.length <= 60;

  function finish() {
    if (skippedRef.current) return;
    skippedRef.current = true;
    onComplete(bookId);
  }

  useEffect(() => {
    skippedRef.current = false;
    setStage("veil");

    const timers: number[] = [];

    // v3.9.0 -- "gentle fade" reduced-motion path: a single ~550ms
    // opacity fade to the accent-tinted veil, then straight to
    // completion -- no staged beats, matching the PRD's own "reduced-
    // motion mode shall replace this with a gentle fade" instruction
    // literally, and the same one motion reduced-motion guidance
    // treats as safe that `HeroIntroduction.tsx` already relies on.
    if (prefersReducedMotion()) {
      setStage("fly");
      timers.push(window.setTimeout(finish, 550));
      return () => {
        timers.forEach((id) => window.clearTimeout(id));
      };
    }

    timers.push(window.setTimeout(() => setStage("turn"), 300));
    timers.push(window.setTimeout(() => setStage("glow"), 1100));
    timers.push(
      window.setTimeout(() => setStage("book-appear"), hasArtifactBeat ? 2000 : 1700),
    );
    timers.push(
      window.setTimeout(() => setStage("book-open"), hasArtifactBeat ? 2700 : 2400),
    );
    timers.push(window.setTimeout(() => setStage("fly"), 3500));
    timers.push(window.setTimeout(finish, 4100));

    return () => {
      timers.forEach((id) => window.clearTimeout(id));
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [character.id, bookId, hasArtifactBeat]);

  return (
    <div
      className={`book-transition-overlay book-transition-stage-${stage}`}
      style={accentStyle}
      role="dialog"
      aria-label={`Entering ${bookTitle}`}
    >
      <div className="book-transition-veil" />

      <button type="button" className="book-transition-skip" onClick={finish}>
        Skip
      </button>

      <div className="book-transition-content">
        <div className="book-transition-hero-frame">
          {portraitPath ? (
            <img
              className="book-transition-hero-image"
              src={portraitPath}
              alt={`${character.name} portrait`}
            />
          ) : (
            mathematicalSymbol && (
              <span className="book-transition-hero-symbol" aria-hidden="true">
                {mathematicalSymbol}
              </span>
            )
          )}
          <span className="book-transition-hero-glow" aria-hidden="true" />
        </div>

        {stage === "glow" && hasArtifactBeat && (
          <p className="book-transition-artifact-line">
            {readText(character, "name", "The hero")}'s {artifact.toLowerCase()} lights the way.
          </p>
        )}

        <div className="book-transition-book" aria-hidden="true">
          <div className="book-transition-book-cover book-transition-book-cover-left" />
          <div className="book-transition-book-spine" />
          <div className="book-transition-book-cover book-transition-book-cover-right" />
          <div className="book-transition-book-pages" />
        </div>

        {(stage === "book-appear" || stage === "book-open") && (
          <p className="book-transition-title-line">{bookTitle}</p>
        )}

        {stage === "book-open" && (
          <p className="book-transition-greeting-line">{narrative.greeting}</p>
        )}
      </div>
    </div>
  );
}
