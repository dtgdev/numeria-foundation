import type { CanonTimelineResult } from "../../livingCompanionProfile";

import "./CanonTimeline.css";

interface CanonTimelineProps {
  timeline: CanonTimelineResult;
}

/** v4.9.0 -- "Living Story Companion" (Living Canon Timeline). The
 * 4th and final new sidebar card -- sits after `CharacterPresence`,
 * answering "where does this chapter sit in the hero's story?"
 * Yesterday is the hero's last recorded scene in this book (real
 * data, `computeCanonTimeline()` reading the already-loaded entity
 * list); Today is this chapter. Tomorrow is deliberately, always
 * "Not yet written" -- this codebase's strict no-fabrication
 * convention means we never invent a future beat, unlike the PRD's
 * own worked example. */
export default function CanonTimeline({ timeline }: CanonTimelineProps) {
  return (
    <div className="canon-timeline">
      <h5 className="canon-timeline-title">Living Canon Timeline</h5>

      <dl className="canon-timeline-list">
        <div className="canon-timeline-row">
          <dt>Yesterday</dt>
          <dd className={timeline.yesterday ? "" : "canon-timeline-empty"}>
            {timeline.yesterday ?? "No prior scene yet"}
          </dd>
        </div>
        <div className="canon-timeline-row canon-timeline-row-today">
          <dt>Today</dt>
          <dd>{timeline.today}</dd>
        </div>
        <div className="canon-timeline-row">
          <dt>Tomorrow</dt>
          <dd className="canon-timeline-empty">{timeline.tomorrow}</dd>
        </div>
      </dl>
    </div>
  );
}
