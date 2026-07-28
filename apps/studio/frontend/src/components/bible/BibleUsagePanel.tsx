import { Badge, Card, StatusMessage } from "../ui";
import type { BibleUsageItem } from "./types";

interface BibleUsagePanelProps {
  items: BibleUsageItem[];
  emptyMessage: string;
}

/** The shared "Usage" section -- product feedback's own reasoning:
 * "Not because providers need configuration. Rather because it
 * reassures the producer: 'This [record] is valid everywhere.'" Shows
 * what actually consumed this record (e.g. the ArtworkTakes generated
 * with this StyleBible, read from their own recorded
 * `generation.style_bible_id` provenance) -- real usage, computed
 * from real Canon data, never a static "compatible with" claim. */
export function BibleUsagePanel({ items, emptyMessage }: BibleUsagePanelProps) {
  return (
    <Card title="Usage" padding="medium">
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
