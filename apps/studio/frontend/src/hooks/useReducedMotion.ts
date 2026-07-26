import { useEffect, useState } from "react";

const QUERY = "(prefers-reduced-motion: reduce)";

function readPreference(): boolean {
  if (typeof window === "undefined" || !window.matchMedia) {
    return false;
  }

  return window.matchMedia(QUERY).matches;
}

/** Shared `prefers-reduced-motion` read, as a subscribed hook rather
 * than a one-shot check (v0.72.0 -- "Story Visualization"). Every
 * earlier motion feature (`useCountUp`, the Living Galaxy's
 * voice-line pulse, `.numeria-fade-in`) re-read
 * `window.matchMedia(...).matches` once, inline, at the one call site
 * that needed it -- fine when only one surface cared. Story
 * Visualization's Timeline, Graph, and Play modes all need the same
 * answer at once (Play mode's autoplay crossfade, Timeline's
 * scroll-into-view, Graph's selection-change animation), so this is
 * the first release where centralizing it actually removes
 * duplication rather than adding an abstraction nothing else uses
 * yet. Subscribes to the media query's `change` event so a user
 * toggling the OS setting mid-session is honored immediately, not
 * just on next mount. */
export default function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState<boolean>(readPreference);

  useEffect(() => {
    if (typeof window === "undefined" || !window.matchMedia) {
      return;
    }

    const media = window.matchMedia(QUERY);

    const handleChange = () => setReduced(media.matches);

    handleChange();
    media.addEventListener("change", handleChange);

    return () => media.removeEventListener("change", handleChange);
  }, []);

  return reduced;
}
