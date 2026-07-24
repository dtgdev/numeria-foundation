import { useEffect, useState } from "react";

import { compareBuildHistory, getBuildHistory } from "../../../api/build";
import type {
  BuildHistoryComparison,
  BuildHistoryEntry,
} from "../../../api/build";

import { Badge, Card, StatusMessage } from "../../../components/ui";

function formatDelta(value: unknown): string {
  if (value === null || value === undefined) {
    return "—";
  }

  if (typeof value === "boolean") {
    return value ? "yes" : "no";
  }

  return String(value);
}

/** "Compare build outputs across versions" (v0.32.0 -- "Visual Build
 * Explorer"). numeria_forge itself has no notion of compile history --
 * every build/ write is unconditionally overwritten -- so this reads
 * Studio's own append-only log (build/studio/history.jsonl), recorded
 * by CompilerService after every real compile since this version. */
export default function HistoryTab() {
  const [entries, setEntries] = useState<BuildHistoryEntry[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [fromId, setFromId] = useState("");
  const [toId, setToId] = useState("");
  const [comparison, setComparison] = useState<BuildHistoryComparison | null>(
    null,
  );
  const [comparing, setComparing] = useState(false);
  const [compareError, setCompareError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);

    getBuildHistory()
      .then((result) => {
        setEntries(result);

        if (result.length >= 2) {
          setToId(result[0].id);
          setFromId(result[1].id);
        }
      })
      .catch((err) =>
        setError(
          err instanceof Error
            ? err.message
            : "Failed to load compile history.",
        ),
      )
      .finally(() => setLoading(false));
  }, []);

  async function handleCompare() {
    if (!fromId || !toId) {
      return;
    }

    setComparing(true);
    setCompareError(null);

    try {
      const result = await compareBuildHistory(fromId, toId);
      setComparison(result);
    } catch (err) {
      setComparison(null);
      setCompareError(
        err instanceof Error ? err.message : "Failed to compare compiles.",
      );
    } finally {
      setComparing(false);
    }
  }

  if (loading) {
    return <div className="build-studio-loading">Loading history…</div>;
  }

  if (error) {
    return <StatusMessage tone="danger">{error}</StatusMessage>;
  }

  if (!entries || entries.length === 0) {
    return (
      <StatusMessage tone="info">
        No compile history yet -- run a compile from the Overview tab to
        start recording it.
      </StatusMessage>
    );
  }

  return (
    <div className="build-explorer-split">
      <Card title="Compile History" padding="small" className="build-explorer-list">
        <ul className="build-explorer-history-list">
          {entries.map((entry) => (
            <li key={entry.id}>
              <Badge tone={entry.success ? "success" : "danger"}>
                {entry.success ? "success" : "failed"}
              </Badge>

              <div>
                <strong>
                  {new Date(entry.compiled_at).toLocaleString()}
                </strong>

                <small>
                  {entry.git_commit ?? "no commit"} ·{" "}
                  {entry.error_count} error(s), {entry.warning_count}{" "}
                  warning(s)
                  {entry.incremental ? " · incremental" : ""}
                </small>
              </div>
            </li>
          ))}
        </ul>
      </Card>

      <Card
        title="Compare Two Compiles"
        padding="small"
        className="build-explorer-detail"
      >
        <div className="build-explorer-compare-pickers">
          <label>
            From
            <select value={fromId} onChange={(e) => setFromId(e.target.value)}>
              <option value="">Select…</option>
              {entries.map((entry) => (
                <option key={entry.id} value={entry.id}>
                  {new Date(entry.compiled_at).toLocaleString()}
                </option>
              ))}
            </select>
          </label>

          <label>
            To
            <select value={toId} onChange={(e) => setToId(e.target.value)}>
              <option value="">Select…</option>
              {entries.map((entry) => (
                <option key={entry.id} value={entry.id}>
                  {new Date(entry.compiled_at).toLocaleString()}
                </option>
              ))}
            </select>
          </label>

          <button
            type="button"
            className="numeria-button numeria-button-secondary"
            disabled={!fromId || !toId || comparing}
            onClick={() => void handleCompare()}
          >
            {comparing ? "Comparing…" : "Compare"}
          </button>
        </div>

        {compareError && (
          <StatusMessage tone="danger">{compareError}</StatusMessage>
        )}

        {comparison && (
          <>
            {comparison.deltas.length === 0 ? (
              <StatusMessage tone="info">
                Nothing measurable changed between these two compiles.
              </StatusMessage>
            ) : (
              <table className="build-explorer-delta-table">
                <thead>
                  <tr>
                    <th>Field</th>
                    <th>Before</th>
                    <th>After</th>
                  </tr>
                </thead>
                <tbody>
                  {comparison.deltas.map((delta) => (
                    <tr key={delta.field}>
                      <td>{delta.field}</td>
                      <td>{formatDelta(delta.before)}</td>
                      <td>{formatDelta(delta.after)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </>
        )}
      </Card>
    </div>
  );
}
