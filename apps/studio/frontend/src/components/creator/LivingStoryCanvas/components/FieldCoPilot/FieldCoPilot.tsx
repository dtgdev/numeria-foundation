import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { FocusEvent, KeyboardEvent, ReactNode } from "react";

import "./FieldCoPilot.css";

interface FieldCoPilotProps {
  /** Stable id for this field's Co-Pilot instance -- used to wire
   * `aria-controls`/labelling between the trigger and the panel. */
  fieldId: string;
  /** e.g. "✨ Suggest Titles" -- Task 1's own label, verbatim. */
  actionLabel: string;
  /** Task 1's visibility rule (focused/hovered/empty/explicit) is the
   * caller's to compute -- this component only renders the trigger
   * with reduced opacity when `false`, never removes it from the tab
   * order, so keyboard users can still reach it. */
  visible: boolean;
  panelAriaLabel: string;
  /** Announced to screen readers once new results land inside the
   * open panel (Task: "Screen readers must announce new suggestion
   * results"). */
  liveMessage?: string;
  /** Closes the panel from the outside -- e.g. when the Living Story
   * Canvas itself closes or the stage changes away from "writing". */
  forceClose?: boolean;
  /** v4.3.0 -- "Mathematical Story Grounding" (Task 2). When true,
   * the trigger stays visible (so it's not a mystery why Co-Pilot
   * disappeared) but can't be opened -- `disabledReason` explains why
   * via the button's native tooltip. Never hides the trigger outright,
   * matching this component's existing "always reachable, never
   * silently removed" convention. */
  disabled?: boolean;
  disabledReason?: string;
  /** v4.3.0 (Task 8, "Visible Co-Pilot Context"). A one-line summary
   * of the grounding this panel's suggestions will use (e.g. "Lady
   * Limit · lim · Calculus"), shown in the panel header so the writer
   * can see why a suggestion turned out the way it did before reading
   * a single idea. */
  groundedInLabel?: string;
  /** v7.1.0 -- "One Guide, Many Agents" (PRD §16, "Specialist
   * identity may appear contextually"). A small credit line in the
   * panel header ("Story Team"), naming which of this app's real
   * domain-specialized surfaces this suggestion came from -- not a
   * separate agent or a separate call, just the same honest framing
   * `producerVoice.ts` gives `WhatsNextCard`/`ProductionMissionCard`,
   * extended to the Story Co-Pilot family so the persona feels
   * consistent everywhere a creator gets a suggestion. Optional --
   * omitted, this renders nothing, same as before this version. */
  specialistLabel?: string;
  /** v4.12.6 -- opt-in. Instead of the default small popover anchored
   * beside the trigger (fixed `width: min(360px, 88vw)` /
   * `max-height: 420px`, prone to the left/right clipping the
   * v4.12.1/v4.12.4 fixes worked around), renders the panel centered
   * on screen over a dim backdrop, sized to fit its content up to a
   * generous viewport-relative cap. Meant for panels whose content
   * length varies a lot and benefits from a comfortable, undistracted
   * reading area -- e.g. a full refined book summary -- rather than
   * every FieldCoPilot consumer, so it defaults to `false` and leaves
   * Title/Opening/Dialogue/Refine's existing anchored-popover feel
   * unchanged. */
  centered?: boolean;
  renderPanel: (helpers: { close: () => void }) => ReactNode;
}

/** v4.12.4 -- the v4.12.1 off-screen check compared the panel's
 * position against the browser viewport's left edge (x < 8), on the
 * assumption a panel that isn't literally off the physical window is
 * safe. It isn't: the Studio's main content column sits inside its
 * own scrollable pane with `overflow` set, and a panel that overhangs
 * *that* pane's left edge gets silently clipped there, well before it
 * would ever reach the real viewport edge -- exactly the "panel is
 * missing its left half" bug this was meant to fix in the first
 * place. This walks up from the panel to find the nearest ancestor
 * that actually clips overflow (the real boundary that matters) and
 * measures against its edge instead of the window's. */
function findClipBoundaryLeft(node: HTMLElement | null): number {
  let current = node?.parentElement ?? null;
  while (current && current !== document.body) {
    const style = window.getComputedStyle(current);
    if (
      style.overflowX === "hidden" ||
      style.overflowX === "clip" ||
      style.overflowX === "auto" ||
      style.overflowX === "scroll"
    ) {
      return current.getBoundingClientRect().left;
    }
    current = current.parentElement;
  }
  return 0;
}

/** v4.0.1 -- "Contextual Story Co-Pilot" (Task 2 + Task 10). A
 * reusable field-level trigger + anchored panel: a small "✨
 * Suggest..." button that expands into a compact panel positioned
 * beside the field it belongs to, never a full-screen modal. Owns
 * the interaction mechanics every future field-level Co-Pilot will
 * need (open/close, keyboard, focus management, reduced motion,
 * screen-reader announcement) so the Title Co-Pilot -- the only
 * concrete suggestion generator this release ships -- doesn't have
 * to reinvent them, and neither will Opening Paragraph / Dialogue /
 * Scene Ending / Learning Goal / Location / Summary Co-Pilots when
 * they're built later (Task 10 explicitly scopes those out of this
 * release). */
export default function FieldCoPilot({
  fieldId,
  actionLabel,
  visible,
  panelAriaLabel,
  liveMessage,
  forceClose,
  disabled,
  disabledReason,
  groundedInLabel,
  specialistLabel,
  centered = false,
  renderPanel,
}: FieldCoPilotProps) {
  const [open, setOpen] = useState(false);
  // v4.12.1/v4.12.4 -- the panel defaults to growing leftward from
  // the trigger (`right: 0`). When the trigger sits near the left
  // edge of the Studio's main content column (e.g. Book Summary's
  // "Refine" button), that pushes the panel past the edge of the
  // scrollable content pane it lives in and gets clipped there --
  // see `findClipBoundaryLeft()` above. After the panel first
  // paints, measure it and flip to growing rightward if it would
  // clip.
  const [growRight, setGrowRight] = useState(false);
  const wrapperRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);

  const panelId = `${fieldId}-copilot-panel`;

  useLayoutEffect(() => {
    if (!open || centered) {
      setGrowRight(false);
      return;
    }
    const panel = panelRef.current;
    if (!panel) return;
    const rect = panel.getBoundingClientRect();
    const clipBoundary = findClipBoundaryLeft(panel);
    if (rect.left < clipBoundary + 8) {
      setGrowRight(true);
    }
  }, [open, centered]);

  useEffect(() => {
    if (forceClose && open) {
      setOpen(false);
    }
  }, [forceClose, open]);

  useEffect(() => {
    if (open) {
      const target = panelRef.current?.querySelector<HTMLElement>(
        "button, input, textarea, [tabindex]",
      );
      target?.focus();
    } else {
      triggerRef.current?.focus();
    }
    // Only run when `open` itself flips -- focusing on every panel
    // re-render (e.g. while ideas stream in) would fight the author.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  function close() {
    setOpen(false);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === "Escape") {
      event.stopPropagation();
      close();
    }
  }

  function handleBlur(event: FocusEvent<HTMLDivElement>) {
    if (!open) return;
    const next = event.relatedTarget as Node | null;
    if (wrapperRef.current && next && wrapperRef.current.contains(next)) {
      return;
    }
    close();
  }

  return (
    <div
      ref={wrapperRef}
      className={`field-copilot ${visible || open ? "field-copilot-visible" : ""}`}
      onBlur={handleBlur}
    >
      <button
        ref={triggerRef}
        type="button"
        className={`field-copilot-trigger ${disabled ? "field-copilot-trigger-disabled" : ""}`}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        aria-disabled={disabled || undefined}
        title={disabled ? disabledReason : undefined}
        onClick={() => {
          if (disabled) return;
          setOpen((current) => !current);
        }}
      >
        {actionLabel}
      </button>

      {open && centered && (
        <div className="field-copilot-backdrop" onClick={close} aria-hidden="true" />
      )}

      {open && (
        <div
          ref={panelRef}
          id={panelId}
          className={`field-copilot-panel ${growRight ? "field-copilot-panel-grow-right" : ""} ${centered ? "field-copilot-panel-centered" : ""}`}
          role="dialog"
          aria-label={panelAriaLabel}
          onKeyDown={handleKeyDown}
        >
          {/* v4.1.1 -- a visible close affordance. Escape and
              clicking outside the panel already closed it, but
              neither is discoverable -- a mouse user with no reason
              to guess at Escape had no way to dismiss the panel at
              all. This header is the one addition every FieldCoPilot
              consumer (Title/Opening/Dialogue) gets for free. */}
          <div className="field-copilot-panel-header">
            <div className="field-copilot-panel-heading">
              {specialistLabel && (
                <span className="field-copilot-panel-specialist">
                  {specialistLabel}
                </span>
              )}
              <span className="field-copilot-panel-title">{panelAriaLabel}</span>
              {groundedInLabel && (
                <span className="field-copilot-panel-grounding">
                  Grounded in: {groundedInLabel}
                </span>
              )}
            </div>
            <button
              type="button"
              className="field-copilot-panel-close"
              aria-label={`Close ${panelAriaLabel}`}
              onClick={close}
            >
              ×
            </button>
          </div>

          {renderPanel({ close })}
        </div>
      )}

      <div className="numeria-sr-only" aria-live="polite">
        {open ? liveMessage || "" : ""}
      </div>
    </div>
  );
}
