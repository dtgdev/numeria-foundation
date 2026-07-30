import { Badge, Card, StatusMessage } from "../ui";
import type { BibleUsageItem } from "./types";

interface BibleUsagePanelProps {
  items: BibleUsageItem[];
  emptyMessage: string;
  //  v1.8.0 -- "Character Appearance Approval & Publishing Workflow".
  //  Defaults to "Usage" (every prior caller's behavior, unchanged);
  //  Character Appearance Studio's own revision-history list reuses
  //  this same component with `title="Version History"` rather than
  //  duplicating its markup.
  title?: string;
}

/** The shared "Usage" section -- product feedback's own reasoning:
 * "Not because providers need configuration. Rather because it
 * reassures the producer: 'This [record] is valid everywhere.'" Shows
 * what actually consumed this record (e.g. the ArtworkTakes generated
 * with this StyleBible, read from their own recorded
 * `generation.style_bible_id` provenance) -- real usage, computed
 * from real Canon data, never a static "compatible with" claim. */
export function BibleUsagePanel({ items, emptyMessage, title = "Usage" }: BibleUsagePanelProps) {
  return (
    <Card title={title} padding="medium">
      {items.length > 0 ? (
        <ul className="bible-usage-list">
          {items.map((item) => (
            <li key={item.id} className="bible-usage-item">
              <span className="bible-usage-label">{item.label}</span>
              {item.status && (
                <Badge tone={item.statusTone ?? "neutral"}>{item.status}</Badge>
              )}
            </li>
          ))}
        </ul>
      ) : (
        <StatusMessage tone="info">{emptyMessage}</StatusMessage>
      )}
    </Card>
  );
}

export default BibleUsagePanel;
