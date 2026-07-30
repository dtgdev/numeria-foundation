import type { SmartContinue } from "../../shared/navigator/navigatorProfile";

import "./ContinueCard.css";

/** v1.14.0 -- "Unified Creative Workspace". Extraction of Dashboard's
 * v1.13.0 Smart Continue CTA into a reusable, presentational card --
 * the spec's `ContinueCard` shared component. Unlike `ProductionSidebar`/
 * `ActivityTimeline` (which are global-mount, self-contained via
 * `useStudio()`), this one stays prop-driven: its data --
 * `navigatorProfile.SmartContinue` plus a `ProductionPlan` -- comes
 * from an API fetch DashboardStudio already owns (`fetchProductionPlan`),
 * so duplicating that fetch inside a globally-mounted component would
 * add a redundant network call per Studio. Same visual result, just
 * called from wherever a "what's next" moment belongs -- today that's
 * only the Dashboard. */
export interface ContinueCardProps {
  /** Null when there's no ranked next action to resolve a specific
   * target for (see `navigatorProfile.resolveSmartContinue`). */
  smartContinue: SmartContinue | null;
  /** Whether a plain "Continue Production" fallback should render when
   * `smartContinue` is null (true once a Book is active). */
  fallbackAvailable: boolean;
  onContinue: () => void;
  onFallback: () => void;
}

export default function ContinueCard({
  smartContinue,
  fallbackAvailable,
  onContinue,
  onFallback,
}: ContinueCardProps) {
  if (smartContinue) {
    return (
      <button type="button" className="continue-card" onClick={onContinue}>
        <span className="continue-card-label">
          Continue &rarr; {smartContinue.target}
        </span>
        <span className="continue-card-detail">{smartContinue.action}</span>
      </button>
    );
  }

  if (fallbackAvailable) {
    return (
      <button type="button" className="continue-card" onClick={onFallback}>
        <span className="continue-card-label">Continue Production</span>
      </button>
    );
  }

  return null;
}
