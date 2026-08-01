/**
 * v1.27.1 -- "Character Navigation & Context Preservation". Pure DOM
 * helpers shared by every navigation action in CharacterStudio.tsx
 * (Library card select, tab bar, Hero Command Deck action buttons,
 * the Add Portrait / Continue Artwork shortcut, Back to Character
 * Library) -- one place that knows how to "transport the user to the
 * destination" instead of each call site reimplementing scroll +
 * focus + reduced-motion handling slightly differently.
 *
 * No React state lives here -- callers own their own "arriving"
 * boolean (for the temporary highlight class) and clear it on a
 * timeout; this module only ever touches the DOM directly through the
 * element it's given.
 */

/** Real per-user OS/browser preference, not a Studio setting -- reused
 * exactly the way CharacterStudio.css's own
 * `@media (prefers-reduced-motion: reduce)` rules already gate the
 * v1.26.0 tab-panel fade. Read live (not cached) since the user can
 * change it at any time without reloading. */
export function prefersReducedMotion(): boolean {
  return (
    typeof window !== "undefined" &&
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

/**
 * Scrolls `el` into view (smooth, unless reduced motion is on, per
 * the PRD's section accessibility requirement) with its top aligned
 * near the viewport top -- avoids landing content underneath the
 * sticky tab nav / studio header -- then moves keyboard focus to it.
 *
 * `el` must be focusable (a real control, or a container with
 * `tabIndex={-1}` so it can receive programmatic focus without
 * joining the natural Tab order). `preventScroll: true` on the focus
 * call is deliberate: `scrollIntoView` already did the scrolling with
 * the exact alignment this component wants, so focus() doesn't get a
 * second, competing say in where the viewport lands.
 */
export function scrollAndFocus(el: HTMLElement | null): void {
  if (!el) {
    return;
  }

  el.scrollIntoView({
    behavior: prefersReducedMotion() ? "auto" : "smooth",
    block: "start",
  });

  el.focus({ preventScroll: true });
}
