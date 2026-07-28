import { Badge, Button, Card, StatusMessage } from "../../components/ui";
import type { BadgeTone } from "../../components/ui";

import { useStudio } from "../../hooks";

interface LastBuildCardProps {
  lastBuild: Record<string, unknown> | null;
}

function readNumber(
  record: Record<string, unknown>,
  key: string,
): number | null {
  const value = record[key];
  return typeof value === "number" ? value : null;
}

function readRecord(
  record: Record<string, unknown>,
  key: string,
): Record<string, unknown> | null {
  const value = record[key];
  return value && typeof value === "object"
    ? (value as Record<string, unknown>)
    : null;
}

function formatDuration(seconds: number | null): string {
  if (seconds === null) {
    return "—";
  }

  return `${seconds.toFixed(2)}s`;
}

/** v0.93.0 -- "Workspace Studio Polish", suggestion #5 ("Last Build
 * becomes a health indicator"). No date library in this codebase --
 * a small hand-rolled relative-time formatter, same spirit as
 * `WorkspaceOverview.tsx`'s own `formatTimestamp`. */
function formatTimeAgo(iso: string): string {
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;

  const seconds = Math.max(
    0,
    Math.round((Date.now() - parsed.getTime()) / 1000),
  );

  if (seconds < 5) return "just now";
  if (seconds < 60) return `${seconds}s ago`;

  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} minute${minutes === 1 ? "" : "s"} ago`;

  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} hour${hours === 1 ? "" : "s"} ago`;

  const days = Math.round(hours / 24);
  return `${days} day${days === 1 ? "" : "s"} ago`;
}

function totalEntityCount(entityCounts: Record<string, unknown> | null): number | null {
  if (!entityCounts) return null;

  return Object.values(entityCounts).reduce<number>(
    (sum, value) => (typeof value === "number" ? sum + value : sum),
    0,
  );
}

/**
 * v0.79.0 -- shared between `WorkspaceOverview` and `ProjectOverview`.
 * `last_build` is honestly whatever `compiler_service.get_report()`
 * returns *right now* -- the same "no compile yet this session" honesty
 * convention `BuildStudio`'s own `has_compiled` check follows -- not a
 * real per-Workspace/per-Project build history (there isn't one yet;
 * see `workspace_studio_service.py`'s `_last_build()` docstring).
 *
 * v0.93.0 -- "Workspace Studio Polish" turns this from a bare status
 * line into a real health indicator: how long ago the compile ran
 * (`provenance.compiled_at`, already present in every compile report
 * since v0.19.0's PassManager work -- just never surfaced here),
 * total entity count (`entity_counts`, summed), and an "Open Report"
 * button that jumps to Compiler Studio (`setActiveSection("build")`)
 * where the full diagnostics breakdown already lives -- no new
 * backend field needed for any of this, everything was already in
 * the report payload.
 */
export default function LastBuildCard({ lastBuild }: LastBuildCardProps) {
  const { setActiveSection } = useStudio();

  const hasCompiled = lastBuild?.has_compiled === true;

  if (!lastBuild || !hasCompiled) {
    return (
      <Card title="Last Build" padding="small">
        <StatusMessage tone="info">
          No compile has run in this backend session yet -- open Compiler
          Studio and run one to see it here.
        </StatusMessage>
      </Card>
    );
  }

  const success = lastBuild.success === true;
  const durationSeconds = readNumber(lastBuild, "duration_seconds");
  const errorCount = readNumber(lastBuild, "error_count") ?? 0;
  const warningCount = readNumber(lastBuild, "warning_count") ?? 0;
  const provenance = readRecord(lastBuild, "provenance");
  const compiledAt =
    provenance && typeof provenance.compiled_at === "string"
      ? provenance.compiled_at
      : null;
  const entityCounts = readRecord(lastBuild, "entity_counts");
  const entityCount = totalEntityCount(entityCounts);

  const tone: BadgeTone = success ? "success" : "danger";

  return (
    <Card
      title="Last Build"
      padding="small"
      action={
        <Button variant="ghost" onClick={() => setActiveSection("build")}>
          Open Report
        </Button>
      }
    >
      <div className="workspace-studio-build-summary">
        <Badge tone={tone}>{success ? "Success" : "Failed"}</Badge>
        {compiledAt && (
          <span title={new Date(compiledAt).toLocaleString()}>
            {formatTimeAgo(compiledAt)}
          </span>
        )}
        <span>{formatDuration(durationSeconds)}</span>
        {entityCount !== null && <span>{entityCount} entities</span>}
        <span>{errorCount} error{errorCount === 1 ? "" : "s"}</span>
        <span>{warningCount} warning{warningCount === 1 ? "" : "s"}</span>
      </div>

      <p className="workspace-studio-build-note">
        Reflects the Foundation's last compile, not one scoped to this
        Workspace/Project -- there's no per-Workspace build history yet.
      </p>
    </Card>
  );
}
