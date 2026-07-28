import { Card, StatusMessage } from "../ui";

interface BibleDiagnosticsPanelProps {
  warnings: string[];
}

/** The shared "Diagnostics" section -- semantic-quality warnings from
 * the record's own opt-in validator (unrecognized vocabulary, invalid
 * colors, missing fields, ...), independent of whether the record
 * resolves cleanly. Split out from Resolved Specification per product
 * feedback's own "Diagnostics" section in the unified layout. */
export function BibleDiagnosticsPanel({ warnings }: BibleDiagnosticsPanelProps) {
  return (
    <Card title="Diagnostics" padding="medium">
      {warnings.length > 0 ? (
        <ul className="bible-diagnostics-list">
          {warnings.map((warning, index) => (
            <li key={index}>{warning}</li>
          ))}
        </ul>
      ) : (
        <StatusMessage tone="success">No diagnostics.</StatusMessage>
      )}
    </Card>
  );
}

export default BibleDiagnosticsPanel;
