import { Card, StatusMessage } from "../ui";
import type { BibleResolvedField } from "./types";

interface BibleResolvedSpecificationPanelProps {
  fields: BibleResolvedField[] | null;
  resolutionError: string | null;
  version?: string | null;
  unresolvedHint: string;
}

/** The shared "Resolved Specification" section (renamed from
 * "Resolved Preview" per product feedback -- this is the canonical,
 * governed spec the resolver actually produces, not a visual
 * preview). Shows either the fully-resolved named fields, or the
 * resolver's own structural error -- the same fields/error every
 * Studio's own `resolve_*()` call already computes server-side, never
 * recomputed here. */
export function BibleResolvedSpecificationPanel({
  fields,
  resolutionError,
  version,
  unresolvedHint,
}: BibleResolvedSpecificationPanelProps) {
  return (
    <Card title="Resolved Specification" padding="medium">
      {fields ? (
        <dl className="bible-resolved-grid">
          {fields.map((field) => (
            <div key={field.label}>
              <dt>{field.label}</dt>
              <dd>{field.value}</dd>
            </div>
          ))}
          {version && (
            <div>
              <dt>Resolver Version</dt>
              <dd>{version}</dd>
            </div>
          )}
        </dl>
      ) : (
        <StatusMessage tone="warning">{resolutionError ?? unresolvedHint}</StatusMessage>
      )}
    </Card>
  );
}

export default BibleResolvedSpecificationPanel;
