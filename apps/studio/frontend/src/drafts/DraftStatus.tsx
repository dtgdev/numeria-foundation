/** The draft status line every Release 1 screen shows (spec §4.3). */

import type { DraftLaneHandle } from "./useDraftLane";

import "./DraftStatus.css";

interface DraftStatusProps<T> {
  lane: DraftLaneHandle<T>;
  /** Show "Discard draft" (moves it to Recently discarded in Home). */
  onDiscard?: () => void;
}

export default function DraftStatus<T>({ lane, onDiscard }: DraftStatusProps<T>) {
  const { status } = lane;
  const warn = ["unavailable", "not-synced", "signin-needed", "no-access", "too-large"].includes(status.kind);
  return (
    <div className={`draft-status draft-status-${status.kind}${warn ? " draft-status-warn" : ""}`} data-testid="draft-status">
      <span className="draft-status-dot" aria-hidden="true" />
      <span role="status" aria-live="polite">
        {status.label}
        {status.detail ? <span className="draft-status-detail"> · {status.detail}</span> : null}
      </span>
      {lane.persistent === false && status.kind !== "unavailable" ? (
        <span className="draft-status-detail" title="The browser may clear site data when storage is low.">
          {" "}· Browser storage isn't persistent
        </span>
      ) : null}
      {lane.needsBase ? (
        <button
          type="button"
          className="draft-status-action"
          onClick={() => {
            if (
              window.confirm(
                "This edit was started while signed out. Use the record as it is now as the starting point? Changes others made to it before now won't be detected.",
              )
            ) {
              void lane.adoptCurrentBase();
            }
          }}
        >
          Use the current record as the starting point
        </button>
      ) : null}
      {onDiscard && lane.draftId ? (
        <button type="button" className="draft-status-action" onClick={onDiscard}>
          Discard draft
        </button>
      ) : null}
    </div>
  );
}
