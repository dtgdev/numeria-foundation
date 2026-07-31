import { TAKE_FILTERS } from "../../shared/artwork/artworkTakeProfile";
import type { TakeFilterKey } from "../../shared/artwork/artworkTakeProfile";

import "./ArtworkTakeFilters.css";

/** v1.14.2 -- "Artwork Take Gallery & Published Image Replacement".
 * The gallery's own filter row: "[All] [Published] [Approved]
 * [Draft] [Rejected]" from the spec's own mockup, each chip carrying
 * a live count so a producer can tell at a glance whether there's
 * anything to review in a bucket before clicking into it. */
export interface ArtworkTakeFiltersProps {
  active: TakeFilterKey;
  counts: Record<TakeFilterKey, number>;
  onChange: (filter: TakeFilterKey) => void;
}

export default function ArtworkTakeFilters({ active, counts, onChange }: ArtworkTakeFiltersProps) {
  return (
    <div className="artwork-take-filters" role="tablist" aria-label="Filter takes by status">
      {TAKE_FILTERS.map((filter) => (
        <button
          key={filter.key}
          type="button"
          role="tab"
          aria-selected={active === filter.key}
          className={
            active === filter.key
              ? "artwork-take-filter-chip is-active"
              : "artwork-take-filter-chip"
          }
          onClick={() => onChange(filter.key)}
        >
          {filter.label}
          <span className="artwork-take-filter-count">{counts[filter.key]}</span>
        </button>
      ))}
    </div>
  );
}
