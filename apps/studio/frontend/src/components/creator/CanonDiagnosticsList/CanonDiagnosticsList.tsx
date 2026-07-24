import type { CanonDiagnostic } from "../../../api/canon-diagnostic";

import { StatusMessage, type StatusTone } from "../../ui";

interface CanonDiagnosticsListProps {
  diagnostics: CanonDiagnostic[];
}

function severityTone(
  severity: CanonDiagnostic["severity"],
): StatusTone {
  switch (severity) {
    case "error":
      return "danger";
    case "warning":
      return "warning";
    default:
      return "info";
  }
}

/** Renders one real Canon Validation Engine finding per diagnostic
 * (v0.30.0 -- "Canon Authoring"). Shared by every creator dialog so
 * "what did the real compiler's validators say about this draft"
 * looks and behaves the same everywhere. */
export default function CanonDiagnosticsList({
  diagnostics,
}: CanonDiagnosticsListProps) {
  if (diagnostics.length === 0) {
    return null;
  }

  return (
    <div className="canon-diagnostics-list">
      {diagnostics.map((diagnostic, index) => (
        <StatusMessage
          key={`${diagnostic.code}-${index}`}
          tone={severityTone(diagnostic.severity)}
          title={diagnostic.code}
        >
          {diagnostic.message}
        </StatusMessage>
      ))}
    </div>
  );
}
