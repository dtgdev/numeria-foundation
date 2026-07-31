import type { ArtworkTakeSummary } from "../../api/artwork-authoring";

import "./VersionHistoryDots.css";

/** v1.15.0 -- "Creative Interaction & Gallery Experience". Replaces
 * the plain "Take 000049 · Attempt 6" text with the review's own
 * mockup: "1 2 3 4 5 ●6" -- one dot per take in generation order, the
 * active one highlighted, every dot clickable. Deliberately tiny and
 * dumb: it takes the same `takes` array every other gallery component
 * already receives from `ArtworkDetail.takes` (no new backend field),
 * and fires `onSelect(takeId)` -- the parent decides what "select"
 * means (open the lightbox, swap the hero image, etc.). Caps at 12
 * dots before falling back to a compact "Take N of M" label so a
 * Target with 40 takes doesn't render 40 dots in a single row. */
export interface VersionHistoryDotsProps {
  takes: ArtworkTakeSummary[];
  activeTakeId: string;
  onSelect: (takeId: string) => void;
}

const MAX_DOTS = 12;

export default function VersionHistoryDots({
  takes,
  activeTakeId,
  onSelect,
}: VersionHistoryDotsProps) {
  if (takes.length <= 1) {
    return null;
  }

  if (takes.length > MAX_DOTS) {
    const activeIndex = takes.findIndex((take) => take.id === activeTakeId);
    return (
      <p className="version-history-dots-fallback">
        Version {activeIndex === -1 ? "?" : activeIndex + 1} of {takes.length}
      </p>
    );
  }

  return (
    <div className="version-history-dots" role="tablist" aria-label="Version history">
      {takes.map((take, index) => {
        const active = take.id === activeTakeId;
        return (
          <button
            key={take.id}
            type="button"
            role="tab"
            aria-selected={active}
            aria-label={`Take ${index + 1}${take.published ? " (published)" : ""}`}
            className={
              active
                ? "version-history-dot is-active"
                : take.published
                  ? "version-history-dot is-published"
                  : "version-history-dot"
            }
            onClick={() => onSelect(take.id)}
          >
            <span className="version-history-dot-mark" aria-hidden="true" />
            <span className="version-history-dot-index">{index + 1}</span>
          </button>
        );
      })}
    </div>
  );
}
