/** v5.0.0 -- "Numeria Production Pipeline".
 *
 * Scene-native production progress (Story/Artwork/Voice, resolved
 * directly off `Scene.draft` + `SceneArtwork.scene`/`Narration.scene`
 * pointers -- works for a manuscript Book, unlike the older `"publish"`
 * tab's `STAGE_ORDER`/`resolve_book()` rollup, which only ever sees a
 * `BookPage`-shaped Book) plus the governed Release Ceremony: four
 * gates (Story always-required; Artwork/Voice required only if
 * started; Canon-valid), re-evaluated fresh, and a real write --
 * `release_book()` -- that records a version on the Production entity
 * itself. Distinct from the existing "Publish" tab in this same file,
 * which is an older, compiler/STAGE_ORDER-based readiness checklist;
 * this panel is the actual governed release action the v5.0.0 PRD
 * asks for, so it never touches or duplicates that tab's own state.
 *
 * v8.0.0 -- "Creative Story Studio" additions: a "Scene changed" flag
 * on any scene row whose published artwork was generated from an
 * earlier `content_revision` (surfaces the same
 * `production.scene-artwork-stale` diagnostic `scene.diagnostics`
 * already carries, via a tooltip -- no new navigation plumbing was
 * added, since this component has no router/navigate prop reaching it
 * today; see docs/architecture/CREATIVE_STORY_STUDIO.md's Declined
 * section), and a Publication History list on the Release Ceremony
 * card reading `readiness.release_history` (every past release on
 * this Production, newest first).
 */

import { useEffect, useState } from "react";

import { Badge, Button, Card, StatusMessage } from "../../../components/ui";
import type { BadgeTone } from "../../../components/ui";

import {
  getBookDepartmentProgress,
  getReleaseReadiness,
  releaseProduction,
} from "../../../api/productionStudio";
import type {
  BookDepartmentProgress,
  ReleaseReadiness,
} from "../../../api/productionStudio";

import "./ProductionPipelinePanel.css";

function stageTone(state: string): BadgeTone {
  if (state === "ready") return "success";
  if (state === "in_progress") return "warning";
  return "neutral";
}

function stageLabel(state: string): string {
  if (state === "ready") return "Ready";
  if (state === "in_progress") return "In progress";
  return "Not started";
}

function gateTone(passed: boolean, required: boolean): BadgeTone {
  if (!required) return "neutral";
  return passed ? "success" : "danger";
}

export default function ProductionPipelinePanel({
  bookId,
  productionId,
  onReleased,
}: {
  bookId: string;
  productionId: string;
  onReleased: () => void;
}) {
  const [progress, setProgress] = useState<BookDepartmentProgress | null>(null);
  const [progressError, setProgressError] = useState<string | null>(null);
  const [loadingProgress, setLoadingProgress] = useState(false);

  const [readiness, setReadiness] = useState<ReleaseReadiness | null>(null);
  const [readinessError, setReadinessError] = useState<string | null>(null);
  const [loadingReadiness, setLoadingReadiness] = useState(false);

  const [version, setVersion] = useState("");
  const [releasedBy, setReleasedBy] = useState("");
  const [releasing, setReleasing] = useState(false);
  const [releaseError, setReleaseError] = useState<string | null>(null);
  const [releaseSuccess, setReleaseSuccess] = useState<string | null>(null);

  async function loadProgress() {
    if (!bookId) return;
    setLoadingProgress(true);
    setProgressError(null);
    try {
      setProgress(await getBookDepartmentProgress(bookId));
    } catch (exc) {
      setProgressError(
        exc instanceof Error ? exc.message : "Failed to load production progress.",
      );
    } finally {
      setLoadingProgress(false);
    }
  }

  async function loadReadiness() {
    if (!productionId) return;
    setLoadingReadiness(true);
    setReadinessError(null);
    try {
      setReadiness(await getReleaseReadiness(productionId));
    } catch (exc) {
      setReadinessError(
        exc instanceof Error ? exc.message : "Failed to load release readiness.",
      );
    } finally {
      setLoadingReadiness(false);
    }
  }

  useEffect(() => {
    setProgress(null);
    setProgressError(null);
    void loadProgress();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bookId]);

  useEffect(() => {
    setReadiness(null);
    setReadinessError(null);
    setReleaseSuccess(null);
    setReleaseError(null);
    void loadReadiness();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [productionId]);

  async function handleRelease() {
    if (!productionId || !version.trim() || !releasedBy.trim()) return;
    setReleasing(true);
    setReleaseError(null);
    setReleaseSuccess(null);
    try {
      const result = await releaseProduction(productionId, version.trim(), releasedBy.trim());
      setReadiness(result);
      setReleaseSuccess(
        `Released version "${version.trim()}" -- recorded on this Production's entity.yaml.`,
      );
      setVersion("");
      await loadProgress();
      onReleased();
    } catch (exc) {
      setReleaseError(
        exc instanceof Error ? exc.message : "Release failed.",
      );
    } finally {
      setReleasing(false);
    }
  }

  if (!bookId || !productionId) {
    return (
      <Card className="numeria-pipeline-panel">
        <StatusMessage tone="info">
          Select a Production to see its Scene-native pipeline progress and
          release readiness.
        </StatusMessage>
      </Card>
    );
  }

  const canRelease =
    !!readiness?.ready && version.trim().length > 0 && releasedBy.trim().length > 0 && !releasing;

  return (
    <>
      <Card
        className="numeria-pipeline-panel"
        title="Production Pipeline"
        description="Scene-native Story/Artwork/Voice progress -- resolved directly from each Scene's own draft text and SceneArtwork/Narration pointers, so it works for a manuscript Book too, not only a page-composed one."
      >
        {loadingProgress && !progress && <StatusMessage tone="info">Loading pipeline...</StatusMessage>}
        {progressError && <StatusMessage tone="warning">{progressError}</StatusMessage>}

        {progress && (
          <>
            <div className="numeria-pipeline-departments">
              {progress.departments.map((department) => (
                <div key={department.name} className="numeria-pipeline-department">
                  <div className="numeria-pipeline-department-head">
                    <span className="numeria-pipeline-department-name">{department.name}</span>
                    <Badge tone={department.ready ? "success" : department.started ? "warning" : "neutral"}>
                      {department.ready
                        ? "Ready"
                        : department.started
                          ? "In progress"
                          : "Not started"}
                    </Badge>
                  </div>
                  <div className="numeria-pipeline-department-bar">
                    <div
                      className="numeria-pipeline-department-bar-fill"
                      style={{ width: `${department.percent}%` }}
                    />
                  </div>
                  <span className="numeria-pipeline-department-count">
                    {department.ready_count}/{department.total_count} scenes ({department.percent}%)
                  </span>
                </div>
              ))}
            </div>

            <table className="numeria-pipeline-scene-table">
              <thead>
                <tr>
                  <th>Scene</th>
                  <th>Story</th>
                  <th>Artwork</th>
                  <th>Voice</th>
                </tr>
              </thead>
              <tbody>
                {progress.scenes.map((scene) => (
                  <tr key={scene.scene_id}>
                    <td className="numeria-pipeline-scene-title">{scene.title}</td>
                    <td>
                      <Badge tone={stageTone(scene.story)}>{stageLabel(scene.story)}</Badge>
                    </td>
                    <td>
                      <div className="numeria-pipeline-artwork-cell">
                        <Badge tone={stageTone(scene.artwork)}>{stageLabel(scene.artwork)}</Badge>
                        {scene.artwork_stale && (
                          <span
                            className="numeria-pipeline-stale-flag"
                            title={
                              scene.diagnostics.find(
                                (diagnostic) => diagnostic.code === "production.scene-artwork-stale",
                              )?.message ??
                              "This Scene changed since its published artwork was generated -- consider generating a new take."
                            }
                          >
                            <Badge tone="warning">Scene changed</Badge>
                          </span>
                        )}
                      </div>
                    </td>
                    <td>
                      <Badge tone={stageTone(scene.voice)}>{stageLabel(scene.voice)}</Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </Card>

      <Card
        className="numeria-pipeline-panel"
        title="Release Ceremony"
        description="Four governed gates, re-evaluated fresh right before any write: Story is always required; Artwork and Voice are required only if work has been started for this Book; Canon-valid means no error-severity production diagnostic."
      >
        {loadingReadiness && !readiness && <StatusMessage tone="info">Loading release readiness...</StatusMessage>}
        {readinessError && <StatusMessage tone="warning">{readinessError}</StatusMessage>}

        {readiness && (
          <>
            <div className="numeria-pipeline-release-head">
              <Badge tone={readiness.ready ? "success" : "danger"}>
                {readiness.ready ? "Ready to release" : "Not ready"}
              </Badge>
            </div>

            <ul className="numeria-pipeline-gate-list">
              {readiness.gates.map((gate) => (
                <li key={gate.name} className="numeria-pipeline-gate">
                  <Badge tone={gateTone(gate.passed, gate.required)}>
                    {gate.passed ? "✓" : gate.required ? "✕" : "--"}
                  </Badge>
                  <span className="numeria-pipeline-gate-name">
                    {gate.name}
                    {!gate.required && " (skipped)"}
                  </span>
                  <span className="numeria-pipeline-gate-reason">{gate.reason}</span>
                </li>
              ))}
            </ul>

            {releaseSuccess && (
              <div className="numeria-pipeline-release-success">
                <p>✓ {releaseSuccess}</p>
              </div>
            )}

            {readiness.release_history.length > 0 && (
              <div className="numeria-pipeline-history">
                <h3 className="numeria-pipeline-history-title">Publication History</h3>
                <ul className="numeria-pipeline-history-list">
                  {[...readiness.release_history].reverse().map((entry, index) => (
                    <li key={`${entry.version}-${entry.released_at}-${index}`} className="numeria-pipeline-history-entry">
                      <span className="numeria-pipeline-history-version">v{entry.version}</span>
                      <span className="numeria-pipeline-history-meta">
                        {new Date(entry.released_at).toLocaleDateString(undefined, {
                          year: "numeric",
                          month: "short",
                          day: "numeric",
                        })}
                        {" -- "}
                        {entry.released_by}
                      </span>
                      <span className="numeria-pipeline-history-scenes">
                        {entry.scenes.length} scene{entry.scenes.length === 1 ? "" : "s"} pinned
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {releaseError && <StatusMessage tone="danger">{releaseError}</StatusMessage>}

            <div className="numeria-pipeline-release-form">
              <label>
                Version
                <input
                  value={version}
                  onChange={(event) => setVersion(event.target.value)}
                  placeholder="e.g. 1.0"
                  disabled={!readiness.ready || releasing}
                />
              </label>
              <label>
                Released by
                <input
                  value={releasedBy}
                  onChange={(event) => setReleasedBy(event.target.value)}
                  placeholder="Your name"
                  disabled={!readiness.ready || releasing}
                />
              </label>
              <Button requires="media.publish" onClick={() => void handleRelease()} disabled={!canRelease}>
                {releasing ? "Releasing..." : "Release"}
              </Button>
            </div>
            {!readiness.ready && (
              <p className="numeria-pipeline-hint">
                Resolve the failing required gate(s) above before a release can
                be recorded.
              </p>
            )}
          </>
        )}
      </Card>
    </>
  );
}
