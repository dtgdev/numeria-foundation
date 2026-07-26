import { Badge, Card, StatusMessage } from "../../components/ui";
import type { BadgeTone } from "../../components/ui";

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

function formatDuration(seconds: number | null): string {
  if (seconds === null) {
    return "—";
  }

  return `${seconds.toFixed(2)}s`;
}

/**
 * v0.79.0 -- shared between `WorkspaceOverview` and `ProjectOverview`.
 * `last_build` is honestly whatever `compiler_service.get_report()`
 * returns *right now* -- the same "no compile yet this session" honesty
 * convention `BuildStudio`'s own `has_compiled` check follows -- not a
 * real per-Workspace/per-Project build history (there isn't one yet;
 * see `workspace_studio_service.py`'s `_last_build()` docstring).
 */
export default function LastBuildCard({ lastBuild }: LastBuildCardProps) {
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

  const tone: BadgeTone = success ? "success" : "danger";

  return (
    <Card title="Last Build" padding="small">
      <div className="workspace-studio-build-summary">
        <Badge tone={tone}>{success ? "Success" : "Failed"}</Badge>
        <span>{formatDuration(durationSeconds)}</span>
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
