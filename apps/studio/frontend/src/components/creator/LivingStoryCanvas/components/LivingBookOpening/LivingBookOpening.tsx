import { useEffect, useRef, useState } from "react";
import type { CSSProperties } from "react";

import type { CanonEntity } from "../../../../../api";

import { getEntityAccent } from "../../../../../theme/characterAccent";
import { readText } from "../../../../../studios/CharacterStudio/characterProfile";

import "./LivingBookOpening.css";

function prefersReducedMotion(): boolean {
  try {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch {
    return false;
  }
}

type OpeningStage = "cover" | "zoom" | "open" | "pages" | "reveal";
type ClosingStage = "pages" | "close" | "shrink" | "smile";

interface LivingBookOpeningProps {
  character: CanonEntity | null;
  bookTitle: string;
  /** "opening" -- Task 2, cover -> zoom -> open -> pages turn -> blank
   * chapter fades in. "closing" -- Task 8's Return Journey, the same
   * beats played in reverse (save -> book closes -> cover fades ->
   * camera pulls back -> hero smiles), ending on `heroLine` rather
   * than a blank page. */
  direction: "opening" | "closing";
  /** Task 8 -- "Hero says 'Excellent work. Our adventure
   * continues.'" Only rendered during the "closing" direction. */
  heroLine?: string;
  onComplete: () => void;
}

/** v3.9.2 -- "The Living Story Canvas" (Task 2, "Living Book
 * Opening" + Task 8, "Return Journey"). A single component for both
 * directions rather than two near-duplicates: the PRD explicitly
 * asks for the return animation to "mirror" entry, so sharing one
 * set of CSS book shapes/timings for both keeps them honestly in
 * sync rather than two hand-tuned sequences that could drift apart.
 * 2D CSS transforms only (scale/rotateY/opacity) -- the same "no 3D/
 * WebGL pipeline exists" honest substitute `BookTransition.tsx`
 * (v3.9.0) already uses for its own cover-opening beat. Total run
 * time ~2.4s for either direction, inside the PRD's own "2-3 seconds"
 * window; reduced motion collapses either direction to a single
 * ~200ms fade. */
export default function LivingBookOpening({
  character,
  bookTitle,
  direction,
  heroLine,
  onComplete,
}: LivingBookOpeningProps) {
  const [openingStage, setOpeningStage] = useState<OpeningStage>("cover");
  const [closingStage, setClosingStage] = useState<ClosingStage>("pages");
  const firedRef = useRef(false);

  const accent = character ? getEntityAccent(character) : "#5b6bd6";
  const accentStyle = { "--character-accent": accent } as CSSProperties;
  const name = character ? readText(character, "name", "Your hero") : "";

  function finish() {
    if (firedRef.current) return;
    firedRef.current = true;
    onComplete();
  }

  useEffect(() => {
    firedRef.current = false;
    setOpeningStage("cover");
    setClosingStage("pages");

    const timers: number[] = [];
    const reduced = prefersReducedMotion();

    if (direction === "opening") {
      if (reduced) {
        setOpeningStage("reveal");
        timers.push(window.setTimeout(finish, 200));
      } else {
        timers.push(window.setTimeout(() => setOpeningStage("zoom"), 350));
        timers.push(window.setTimeout(() => setOpeningStage("open"), 900));
        timers.push(window.setTimeout(() => setOpeningStage("pages"), 1500));
        timers.push(window.setTimeout(() => setOpeningStage("reveal"), 2000));
        timers.push(window.setTimeout(finish, 2400));
      }
    } else {
      if (reduced) {
        setClosingStage("smile");
        timers.push(window.setTimeout(finish, 200));
      } else {
        timers.push(window.setTimeout(() => setClosingStage("close"), 500));
        timers.push(window.setTimeout(() => setClosingStage("shrink"), 1100));
        timers.push(window.setTimeout(() => setClosingStage("smile"), 1600));
        timers.push(window.setTimeout(finish, 2400));
      }
    }

    return () => {
      timers.forEach((id) => window.clearTimeout(id));
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [character?.id, direction]);

  const stage = direction === "opening" ? openingStage : closingStage;

  return (
    <div
      className={`living-book-opening living-book-opening-${direction} living-book-opening-stage-${stage}`}
      style={accentStyle}
      role="presentation"
      aria-hidden="true"
    >
      <div className="living-book-opening-book">
        <div className="living-book-opening-cover living-book-opening-cover-left" />
        <div className="living-book-opening-spine" />
        <div className="living-book-opening-cover living-book-opening-cover-right" />
        <div className="living-book-opening-pages" />
      </div>

      {bookTitle && direction === "opening" && (
        <p className="living-book-opening-title">{bookTitle}</p>
      )}

      {direction === "closing" && closingStage === "smile" && (
        <div className="living-book-opening-farewell">
          {character && (
            <span className="living-book-opening-hero-initial" aria-hidden="true">
              {name.charAt(0)}
            </span>
          )}
          {heroLine && <p className="living-book-opening-hero-line">{heroLine}</p>}
        </div>
      )}
    </div>
  );
}
