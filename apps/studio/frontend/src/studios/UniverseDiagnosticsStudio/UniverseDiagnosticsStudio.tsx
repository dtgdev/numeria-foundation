import { useCallback, useEffect, useMemo, useState } from "react";

import { Badge, Card, StatusMessage } from "../../components/ui";
import type { BadgeTone } from "../../components/ui";
import { getUniverseHealth } from "../../api/dashboard";
import type { DashboardDiagnostic, DashboardHealth } from "../../api/dashboard";

import "./UniverseDiagnosticsStudio.css";

/** v1.10.0 -- "Universe Dashboard Experience Redesign", spec section
 * 13 ("Diagnostics Separation"). Everything the *old* Dashboard used
 * to render inline as repeated warning cards -- validation, compiler,
 * disconnected entities, relationship/educational issues -- lives
 * here instead: the Dashboard itself only ever shows a grouped count
 * ("Character Appearance -- 10 issues -- Review") and deep-links into
 * this page, optionally pre-filtered to one group.
 *
 * Reads the same `GET /api/dashboard/health` the Dashboard's Universe
 * Health card reads -- one live sweep of the real, unchanged
 * validator registry, never re-fetched twice for the same visit.
 */

function severityTone(severity: string): BadgeTone {
  switch (severity) {
    case "error":
      return "danger";
    case "warning":
      return "warning";
    default:
      return "neutral";
  }
}

interface UniverseDiagnosticsStudioProps {
  /** Pre-selected group label when arriving from a Dashboard "Review"
   * link (e.g. "Character Appearance"). `null` shows everything. */
  initialGroupLabel?: string | null;
}

export default function UniverseDiagnosticsStudio({
  initialGroupLabel = null,
}: UniverseDiagnosticsStudioProps) {
  const [health, setHealth] = useState<DashboardHealth | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [groupFilter, setGroupFilter] = useState<string | null>(initialGroupLabel);
  const [severityFilter, setSeverityFilter] = useState<string>("all");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      const result = await getUniverseHealth();
      setHealth(result);
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "Failed to load Universe Diagnostics.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    setGroupFilter(initialGroupLabel);
  }, [initialGroupLabel]);

  const groupLabelOf = useCallback(
    (diagnostic: DashboardDiagnostic): string => {
      if (!health) return "Other";
      const group = health.groups.find((g) => g.entity_type === diagnostic.entity_type);
      return group?.label ?? "Other";
    },
    [health],
  );

  const filteredDiagnostics = useMemo(() => {
    if (!health) return [];

    return health.diagnostics.filter((diagnostic) => {
      const matchesGroup = !groupFilter || groupLabelOf(diagnostic) === groupFilter;
      const matchesSeverity =
        severityFilter === "all" || diagnostic.severity === severityFilter;
      return matchesGroup && matchesSeverity;
    });
  }, [health, groupFilter, severityFilter, groupLabelOf]);

  return (
    <main className="diagnostics-studio">
      <header className="diagnostics-hero">
        <div>
          <span className="diagnostics-eyebrow">Technical Findings</span>
          <h1>Universe Diagnostics</h1>
          <p>
            Validation, compiler, and structural findings for creators who want
            to go deeper than the Dashboard&apos;s summary cards.
          </p>
        </div>
      </header>

      {error && <StatusMessage tone="danger">{error}</StatusMessage>}

      {loading ? (
        <div className="diagnostics-loading">Running the validator sweep...</div>
      ) : health ? (
        <>
          <section className="diagnostics-summary">
            <Card padding="medium" title="Universe Score">
              <strong className="diagnostics-score">{health.score} / 100</strong>
            </Card>

            <Card padding="medium" title="Critical">
              <strong>{health.critical_count}</strong>
            </Card>
            <Card padding="medium" title="Warnings">
              <strong>{health.warning_count}</strong>
            </Card>
            <Card padding="medium" title="Suggestions">
              <strong>{health.suggestion_count}</strong>
            </Card>
          </section>

          <section className="diagnostics-filters">
            <div className="diagnostics-filter-group">
              <button
                type="button"
                className={groupFilter === null ? "active" : ""}
                onClick={() => setGroupFilter(null)}
              >
                All groups
              </button>
              {health.groups.map((group) => (
                <button
                  key={group.label}
                  type="button"
                  className={groupFilter === group.label ? "active" : ""}
                  onClick={() => setGroupFilter(group.label)}
                >
                  {group.label} ({group.count})
                </button>
              ))}
            </div>

            <div className="diagnostics-filter-group">
              {["all", "error", "warning", "info"].map((severity) => (
                <button
                  key={severity}
                  type="button"
                  className={severityFilter === severity ? "active" : ""}
                  onClick={() => setSeverityFilter(severity)}
                >
                  {severity === "all" ? "All severities" : severity}
                </button>
              ))}
            </div>
          </section>

          {filteredDiagnostics.length === 0 ? (
            <StatusMessage tone="success">
              No findings match the current filters.
            </StatusMessage>
          ) : (
            <div className="diagnostics-list">
              {filteredDiagnostics.map((diagnostic, index) => (
                <article
                  key={`${diagnostic.code}-${diagnostic.entity_id ?? index}`}
                  className="diagnostics-card"
                >
                  <div className="diagnostics-card-heading">
                    <Badge tone={severityTone(diagnostic.severity)}>
                      {diagnostic.severity}
                    </Badge>
                    <span className="diagnostics-card-entity">
                      {diagnostic.entity_type ?? "Canon"}
                      {diagnostic.entity_id ? ` · ${diagnostic.entity_id}` : ""}
                    </span>
                  </div>
                  <p>{diagnostic.message}</p>
                  <code className="diagnostics-card-code">{diagnostic.code}</code>
                </article>
              ))}
            </div>
          )}
        </>
      ) : null}
    </main>
  );
}
