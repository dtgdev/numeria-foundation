import { useEffect, useState } from "react";

import { getCanonDiff, listCanonRevisions } from "../../../api/build";
import type { CanonDiffResponse, CanonRevision } from "../../../api/build";

import { Badge, Card, StatusMessage } from "../../../components/ui";

function statusTone(status: string): "success" | "warning" | "danger" | "neutral" {
  switch (status) {
    case "added":
      return "success";
    case "deleted":
      return "danger";
    case "modified":
      return "warning";
    default:
      return "neutral";
  }
}

/** "Diff Canon revisions" (v0.32.0 -- "Visual Build Explorer").
 * knowledge/ is a real, git-tracked directory -- this asks git
 * directly (GET /api/build/canon-revisions, /canon-diff) rather than
 * numeria_forge or any Studio-side bookkeeping. Read-only: nothing
 * here writes to the repository. */
export default function CanonDiffTab() {
  const [revisions, setRevisions] = useState<CanonRevision[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [fromRef, setFromRef] = useState("");
  const [toRef, setToRef] = useState("HEAD");
  const [diff, setDiff] = useState<CanonDiffResponse | null>(null);
  const [diffLoading, setDiffLoading] = useState(false);
  const [diffError, setDiffError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);

    listCanonRevisions()
      .then((result) => {
        setRevisions(result);

        if (result.length > 1) {
          setFromRef(result[1].commit);
        }
      })
      .catch((err) =>
        setError(
          err instanceof Error
            ? err.message
            : "Failed to load Canon revisions.",
        ),
      )
      .finally(() => setLoading(false));
  }, []);

  async function handleDiff() {
    if (!fromRef || !toRef) {
      return;
    }

    setDiffLoading(true);
    setDiffError(null);

    try {
      const result = await getCanonDiff(fromRef, toRef);
      setDiff(result);
    } catch (err) {
      setDiff(null);
      setDiffError(
        err instanceof Error ? err.message : "Failed to diff the Canon.",
      );
    } finally {
      setDiffLoading(false);
    }
  }

  if (loading) {
    return <div className="build-studio-loading">Loading revisions…</div>;
  }

  if (error) {
    return <StatusMessage tone="danger">{error}</StatusMessage>;
  }

  if (!revisions || revisions.length === 0) {
    return (
      <StatusMessage tone="info">
        No commit history touching knowledge/ was found in this
        repository.
      </StatusMessage>
    );
  }

  return (
    <div className="build-explorer-split">
      <Card
        title="Canon Revisions"
        description="Commits that touched knowledge/."
        padding="small"
        className="build-explorer-list"
      >
        <ul className="build-explorer-history-list">
          {revisions.map((revision) => (
            <li key={revision.commit}>
              <Badge tone="neutral">{revision.short_commit}</Badge>
              <div>
                <strong>{revision.message}</strong>
                <small>
                  {revision.author} ·{" "}
                  {new Date(revision.date).toLocaleDateString()}
                </small>
              </div>
            </li>
          ))}
        </ul>
      </Card>

      <Card
        title="Diff"
        padding="small"
        className="build-explorer-detail"
      >
        <div className="build-explorer-compare-pickers">
          <label>
            From
            <select value={fromRef} onChange={(e) => setFromRef(e.target.value)}>
              <option value="">Select…</option>
              {revisions.map((revision) => (
                <option key={revision.commit} value={revision.commit}>
                  {revision.short_commit} — {revision.message}
                </option>
              ))}
            </select>
          </label>

          <label>
            To
            <select value={toRef} onChange={(e) => setToRef(e.target.value)}>
              <option value="HEAD">HEAD (working tree)</option>
              {revisions.map((revision) => (
                <option key={revision.commit} value={revision.commit}>
                  {revision.short_commit} — {revision.message}
                </option>
              ))}
            </select>
          </label>

          <button
            type="button"
            className="numeria-button numeria-button-secondary"
            disabled={!fromRef || !toRef || diffLoading}
            onClick={() => void handleDiff()}
          >
            {diffLoading ? "Diffing…" : "Diff"}
          </button>
        </div>

        {diffError && <StatusMessage tone="danger">{diffError}</StatusMessage>}

        {diff && (
          diff.files.length === 0 ? (
            <StatusMessage tone="info">
              No Canon changes between these two revisions.
            </StatusMessage>
          ) : (
            <div className="build-explorer-diff-files">
              {diff.files.map((file) => (
                <details key={file.path}>
                  <summary>
                    <Badge tone={statusTone(file.status)}>
                      {file.status}
                    </Badge>
                    <code>{file.path}</code>
                  </summary>

                  <pre className="build-explorer-diff">{file.diff}</pre>
                </details>
              ))}
            </div>
          )
        )}
      </Card>
    </div>
  );
}
