import { useState } from "react";

import type { BlueprintHealthCheck, BlueprintProgress as BlueprintProgressData } from "../../../../storyArchitectProfile";

import "./BlueprintProgress.css";

interface BlueprintProgressProps {
  progress: BlueprintProgressData;
  healthChecks: BlueprintHealthCheck[];
}

/** v4.10.0 -- "Visual Story Blueprint" (Live Story Progress). Replaces
 * the always-visible eight-line health checklist with one bar +
 * percentage -- the exact same `BlueprintHealthCheck[]` still drives
 * it (`computeBlueprintProgress()` just counts the same `met` flags),
 * the detail list is still the same list, just collapsed by default
 * and revealed on click ("clicking the progress reveals details"). */
export default function BlueprintProgress({ progress, healthChecks }: BlueprintProgressProps) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="blueprint-progress">
      <button
        type="button"
        className="blueprint-progress-summary"
        onClick={() => setExpanded((value) => !value)}
        aria-expanded={expanded}
      >
        <span className="blueprint-progress-title">Story Blueprint</span>
        <div className="blueprint-progress-track">
          <div
            className="blueprint-progress-fill"
            style={{ width: `${progress.percent}%` }}
          />
        </div>
        <span className="blueprint-progress-percent">{progress.percent}%</span>
        <span className="blueprint-progress-caption">
          {progress.metCount} of {progress.totalCount} checks complete
        </span>
      </button>

      {expanded && (
        <ul className="blueprint-progress-detail">
          {healthChecks.map((check) => (
            <li key={check.key} className={check.met ? "is-met" : "is-unmet"}>
              {check.met ? "✓" : "○"} {check.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
