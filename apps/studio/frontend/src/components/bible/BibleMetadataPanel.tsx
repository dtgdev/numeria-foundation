import { Badge, Card } from "../ui";
import type { BibleMetadataRow } from "./types";

interface BibleMetadataPanelProps {
  id: string;
  status: string;
  isDefault: boolean;
  rows?: BibleMetadataRow[];
}

/** The shared "Metadata" section: identity (id/status/default badge)
 * plus any domain-specific extra rows (e.g. a CharacterAppearance's
 * owning Character, a StyleBible's slug) the owning Studio wants to
 * surface. */
export function BibleMetadataPanel({ id, status, isDefault, rows = [] }: BibleMetadataPanelProps) {
  return (
    <Card title="Metadata" padding="medium">
      <dl className="bible-metadata-grid">
        <div>
          <dt>ID</dt>
          <dd>{id}</dd>
        </div>
        <div>
          <dt>Status</dt>
          <dd>
            <Badge tone={status === "CANON" ? "success" : "neutral"}>{status}</Badge>
            {isDefault && (
              <Badge tone="brand" className="bible-metadata-default-badge">
                Default
              </Badge>
            )}
          </dd>
        </div>
        {rows.map((row) => (
          <div key={row.label}>
            <dt>{row.label}</dt>
            <dd>{row.value}</dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}

export default BibleMetadataPanel;
