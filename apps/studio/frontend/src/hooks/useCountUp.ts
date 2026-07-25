import { useEffect, useRef, useState } from "react";

const DEFAULT_DURATION_MS = 700;

function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || !window.matchMedia) {
    return false;
  }
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

// Apple-level ease-out cubic -- fast start, gentle settle.
function easeOutCubic(t: number): number {
  return 1 - Math.pow(1 - t, 3);
}

/**
 * v0.60 -- "Statistics count up from zero." Animates a displayed
 * integer from its previous value to `target` whenever `target`
 * changes (including the very first render, from 0) over a short
 * ease-out curve. Skips straight to `target` under
 * prefers-reduced-motion, same convention as every other animation
 * added this round (Hero fade-in, Galaxy node entrance, casting-card
 * breathe) -- this hook is the one place that decision lives for
 * every stat tile that uses it.
 */
export default function useCountUp(
  target: number,
  durationMs: number = DEFAULT_DURATION_MS,
): number {
  // Starts at 0, not `target` -- this hook is meant to be mounted
  // fresh each time its surface reveals (the Hero remounts per
  // character via `key`), so "from 0" here is what makes every
  // reveal count up rather than only the first one.
  const [displayed, setDisplayed] = useState(0);
  const frameRef = useRef<number | null>(null);
  const fromRef = useRef(0);

  useEffect(() => {
    if (prefersReducedMotion()) {
      setDisplayed(target);
      fromRef.current = target;
      return;
    }

    const from = fromRef.current;
    if (from === target) {
      return;
    }

    const start = performance.now();

    const tick = (now: number) => {
      const elapsed = now - start;
      const t = Math.min(1, elapsed / durationMs);
      const eased = easeOutCubic(t);
      const value = Math.round(from + (target - from) * eased);
      setDisplayed(value);

      if (t < 1) {
        frameRef.current = requestAnimationFrame(tick);
      } else {
        fromRef.current = target;
      }
    };

    frameRef.current = requestAnimationFrame(tick);

    return () => {
      if (frameRef.current !== null) {
        cancelAnimationFrame(frameRef.current);
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [target, durationMs]);

  return displayed;
}
