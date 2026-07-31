import { useEffect, useMemo, useState } from "react";

import { Badge, Button, Card, FormField, StatusMessage } from "../../components/ui";
import type { BadgeTone } from "../../components/ui";

import { useStudio } from "../../hooks";

import {
  CAMERA_MODES,
  CAPTION_POSITIONS,
  TRANSITION_TYPES,
  animationArtifactUrl,
  compileReelForAnimation,
  createAnimationDirection,
  exportAnimationDirection,
  getReelContinuityReport,
  previewAnimationDirection,
  updateAnimationDirection,
} from "../../api/animationStudio";
import type {
  AnimationCompileResult,
  AnimationExportResult,
  AnimationPreviewResult,
  CameraPlanEntry,
  ReelContinuityReportResponse,
  TransitionPlanEntry,
} from "../../api/animationStudio";

import { resolveAnimationDirections, resolveReels } from "./animationProfile";
import type { AnimationDirectionView } from "./animationProfile";

import "./AnimationStudio.css";

function diagnosticTone(severity: string): BadgeTone {
  if (severity === "ERROR") return "danger";
  if (severity === "WARNING") return "warning";
  return "neutral";
}

/** v1.16.0 -- "Character Identity Consistency for Production". Reads
 * a `ReelContinuityReportResponse`/`ScenePageContinuityStatus`
 * `status` value -- mirrors `identityTone()` in `shared/artwork/
 * artworkTakeProfile.ts`, duplicated locally rather than imported
 * since Animation Studio has no other dependency on the Artwork
 * Studio's own shared module. */
function continuityTone(status: string): BadgeTone {
  if (status === "passed") return "success";
  if (status === "needs_review") return "warning";
  if (status === "overridden") return "warning";
  if (status === "failed" || status === "evaluation_error") return "danger";
  return "neutral";
}

const EMPTY_DIRECTION_STATE = (): AnimationDirectionView => ({
  id: "",
  name: "",
  reelId: "",
  camera_plan: [],
  transition_plan: [],
  caption: {},
  music: {},
  title_cards: {},
  export_defaults: {},
});

/**
 * v0.84.0 -- "Animation Studio Foundation". A creator-facing
 * workspace over the already-governed Reel/export pipeline
 * (v0.75.0-v0.77.0): direct an existing Reel's camera, transitions,
 * captions, music, and title cards without ever touching the story,
 * artwork, or voice content underneath it -- "Animation Studio never
 * edits the Canon directly. It configures how an already-governed
 * Reel is directed, then hands that direction to the existing export
 * pipeline."
 *
 * Read-only browsing (which Reels/Directions exist, and what a
 * direction's own authored fields currently are) is entirely
 * client-side, derived from `entities` (see `animationProfile.ts`).
 * The real backend actions are: compiling a Reel (if it hasn't been
 * yet), saving edits to a direction's blocks, resolving a preview
 * (readiness + resolved per-frame plan, no render), and exporting a
 * real MP4 -- the same "read-only browse first, real action second"
 * shape `BookStudio`/`ArtworkStudio` established.
 */
export default function AnimationStudio() {
  // v0.93.0 -- "scopedEntities" instead of "entities": when a Canon Summary chip's project filter is active, narrows to just that Project's ids -- a no-op otherwise.
  const { scopedEntities: entities } = useStudio();

  const reels = useMemo(() => resolveReels(entities), [entities]);
  const [selectedReelId, setSelectedReelId] = useState<string>(() => reels[0]?.id ?? "");

  const directions = useMemo(
    () => resolveAnimationDirections(entities, selectedReelId),
    [entities, selectedReelId],
  );
  const [selectedDirectionId, setSelectedDirectionId] = useState<string>("");

  const selectedDirection =
    directions.find((direction) => direction.id === selectedDirectionId) ?? null;

  const [draft, setDraft] = useState<AnimationDirectionView>(EMPTY_DIRECTION_STATE);
  const [creatingName, setCreatingName] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [compileResult, setCompileResult] = useState<AnimationCompileResult | null>(null);
  const [previewResult, setPreviewResult] = useState<AnimationPreviewResult | null>(null);
  const [exportResult, setExportResult] = useState<AnimationExportResult | null>(null);

  // v1.16.0 -- "Character Identity Consistency for Production". A
  // Reel-wide rollup of the per-page Character Identity Continuity
  // results this Reel's own published takes carry -- fetched fresh
  // whenever the selected Reel changes, read-only (no mutation of
  // any take's own `identity_evaluation:` block happens here).
  const [continuityReport, setContinuityReport] = useState<ReelContinuityReportResponse | null>(
    null,
  );
  const [continuityLoading, setContinuityLoading] = useState(false);
  const [continuityError, setContinuityError] = useState<string | null>(null);

  useEffect(() => {
    if (selectedDirection) {
      setDraft(selectedDirection);
    } else {
      setDraft(EMPTY_DIRECTION_STATE());
    }
    setPreviewResult(null);
    setExportResult(null);
    setActionError(null);
  }, [selectedDirection]);

  useEffect(() => {
    setSelectedDirectionId("");
    setCompileResult(null);
  }, [selectedReelId]);

  useEffect(() => {
    if (!selectedReelId) {
      setContinuityReport(null);
      return;
    }
    let cancelled = false;
    setContinuityLoading(true);
    setContinuityError(null);
    getReelContinuityReport(selectedReelId)
      .then((report) => {
        if (!cancelled) setContinuityReport(report);
      })
      .catch((error) => {
        if (!cancelled) {
          setContinuityError(
            error instanceof Error ? error.message : "Failed to load continuity report.",
          );
        }
      })
      .finally(() => {
        if (!cancelled) setContinuityLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedReelId]);

  if (reels.length === 0) {
    return (
      <StatusMessage tone="info">
        No Reels yet -- Animation Studio directs an existing Reel's
        camera, transitions, captions, music, and title cards. Create a
        Reel in Story Reel first.
      </StatusMessage>
    );
  }

  async function handleCreateDirection() {
    setBusy("create");
    setActionError(null);
    try {
      const summary = await createAnimationDirection(selectedReelId, creatingName || undefined);
      setCreatingName("");
      setSelectedDirectionId(summary.id);
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "Failed to create direction.");
    } finally {
      setBusy(null);
    }
  }

  async function handleCompile() {
    setBusy("compile");
    setActionError(null);
    try {
      const result = await compileReelForAnimation(selectedReelId);
      setCompileResult(result);
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "Compile failed.");
    } finally {
      setBusy(null);
    }
  }

  async function handleSave() {
    if (!selectedDirection) return;
    setBusy("save");
    setActionError(null);
    try {
      await updateAnimationDirection(selectedDirection.id, {
        name: draft.name,
        camera_plan: draft.camera_plan,
        transition_plan: draft.transition_plan,
        caption: draft.caption,
        music: draft.music,
        title_cards: draft.title_cards,
        export_defaults: draft.export_defaults,
      });
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "Save failed.");
    } finally {
      setBusy(null);
    }
  }

  async function handlePreview() {
    if (!selectedDirection) return;
    setBusy("preview");
    setActionError(null);
    setExportResult(null);
    try {
      const result = await previewAnimationDirection(selectedDirection.id);
      setPreviewResult(result);
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "Preview failed.");
    } finally {
      setBusy(null);
    }
  }

  async function handleExport() {
    if (!selectedDirection) return;
    setBusy("export");
    setActionError(null);
    try {
      const result = await exportAnimationDirection(selectedDirection.id);
      setExportResult(result);
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "Export failed.");
    } finally {
      setBusy(null);
    }
  }

  function upsertCameraEntry(entry: CameraPlanEntry) {
    setDraft((prev) => ({
      ...prev,
      camera_plan: [
        ...prev.camera_plan.filter((existing) => existing.frame !== entry.frame),
        entry,
      ].sort((a, b) => a.frame - b.frame),
    }));
  }

  function removeCameraEntry(frame: number) {
    setDraft((prev) => ({
      ...prev,
      camera_plan: prev.camera_plan.filter((existing) => existing.frame !== frame),
    }));
  }

  function upsertTransitionEntry(entry: TransitionPlanEntry) {
    setDraft((prev) => ({
      ...prev,
      transition_plan: [
        ...prev.transition_plan.filter((existing) => existing.after_frame !== entry.after_frame),
        entry,
      ].sort((a, b) => a.after_frame - b.after_frame),
    }));
  }

  function removeTransitionEntry(afterFrame: number) {
    setDraft((prev) => ({
      ...prev,
      transition_plan: prev.transition_plan.filter(
        (existing) => existing.after_frame !== afterFrame,
      ),
    }));
  }

  const frameNumbers =
    previewResult?.frames.map((frame) => frame.frame_number) ??
    draft.camera_plan.map((entry) => entry.frame);

  return (
    <div className="numeria-animation-studio">
      <header className="numeria-animation-studio-header">
        <div>
          <h1>Animation Studio</h1>
          <p>
            Direct an existing Reel -- camera, transitions, captions, music,
            title cards. No story, artwork, or voice editing here; every
            direction only ever references the Reel's existing frames.
          </p>
        </div>

        <FormField label="Reel" htmlFor="animation-reel-select">
          <select
            id="animation-reel-select"
            value={selectedReelId}
            onChange={(event) => setSelectedReelId(event.target.value)}
          >
            {reels.map((reel) => (
              <option key={reel.id} value={reel.id}>
                {reel.name}
              </option>
            ))}
          </select>
        </FormField>
      </header>

      {actionError && <StatusMessage tone="danger">{actionError}</StatusMessage>}

      {/* v1.16.0 -- "Character Identity Consistency for Production".
          A Reel-wide rollup, read-only: which pages' published takes
          drifted from the Character identity currently governing
          them, worst-status-wins. Never edits anything here --
          fixing a drifted page means going back to Artwork Studio's
          own "Regenerate with Identity Lock" action on that take. */}
      <Card className="numeria-animation-continuity-panel">
        <h2>Character Identity Continuity</h2>
        {continuityLoading && <StatusMessage tone="info">Checking continuity...</StatusMessage>}
        {continuityError && <StatusMessage tone="danger">{continuityError}</StatusMessage>}
        {continuityReport && !continuityLoading && (
          <>
            <p className="numeria-animation-continuity-summary">
              Overall:{" "}
              <Badge tone={continuityTone(continuityReport.status)}>
                {continuityReport.status}
              </Badge>
            </p>
            {continuityReport.pages.length === 0 ? (
              <p className="numeria-animation-continuity-empty">
                This Reel has no resolvable pages yet.
              </p>
            ) : (
              <ul className="numeria-animation-continuity-pages">
                {continuityReport.pages
                  .filter((page) => page.status !== "skipped")
                  .map((page) => (
                    <li key={page.page_id}>
                      <Badge tone={continuityTone(page.status)}>{page.status}</Badge>
                      {page.scene_name ?? page.scene_id ?? page.page_id}
                    </li>
                  ))}
                {continuityReport.pages.every((page) => page.status === "skipped") && (
                  <li className="numeria-animation-continuity-empty">
                    Nothing evaluated yet for this Reel's pages.
                  </li>
                )}
              </ul>
            )}
          </>
        )}
      </Card>

      <div className="numeria-animation-studio-layout">
        <Card className="numeria-animation-directions-panel">
          <h2>Directions</h2>

          {directions.length === 0 && (
            <StatusMessage tone="info">
              No AnimationDirection yet for this Reel.
            </StatusMessage>
          )}

          <ul className="numeria-animation-direction-list">
            {directions.map((direction) => (
              <li key={direction.id}>
                <button
                  type="button"
                  className={
                    direction.id === selectedDirectionId
                      ? "numeria-animation-direction-item is-active"
                      : "numeria-animation-direction-item"
                  }
                  onClick={() => setSelectedDirectionId(direction.id)}
                >
                  {direction.name}
                </button>
              </li>
            ))}
          </ul>

          <div className="numeria-animation-create-row">
            <input
              type="text"
              placeholder="New direction name (optional)"
              value={creatingName}
              onChange={(event) => setCreatingName(event.target.value)}
            />
            <Button onClick={handleCreateDirection} disabled={busy === "create"}>
              {busy === "create" ? "Creating..." : "+ New Direction"}
            </Button>
          </div>

          <div className="numeria-animation-compile-row">
            <Button variant="secondary" onClick={handleCompile} disabled={busy === "compile"}>
              {busy === "compile" ? "Compiling..." : "Compile Reel"}
            </Button>
            {compileResult && (
              <Badge tone={compileResult.success ? "success" : "danger"}>
                {compileResult.success
                  ? `${compileResult.frame_count} frame(s) compiled`
                  : "Compile failed"}
              </Badge>
            )}
          </div>
        </Card>

        {selectedDirection ? (
          <div className="numeria-animation-inspector">
            <Card>
              <h2>Timeline &amp; Camera</h2>
              <p className="numeria-animation-hint">
                Per-scene camera direction. A frame with no entry uses the
                global default (static).
              </p>

              <table className="numeria-animation-table">
                <thead>
                  <tr>
                    <th>Frame</th>
                    <th>Camera</th>
                    <th>Zoom</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {(frameNumbers.length > 0 ? frameNumbers : [1, 2, 3]).map((frameNumber) => {
                    const entry = draft.camera_plan.find((e) => e.frame === frameNumber);
                    return (
                      <tr key={frameNumber}>
                        <td>{frameNumber}</td>
                        <td>
                          <select
                            value={entry?.mode ?? ""}
                            onChange={(event) => {
                              const mode = event.target.value;
                              if (!mode) {
                                removeCameraEntry(frameNumber);
                              } else {
                                upsertCameraEntry({
                                  frame: frameNumber,
                                  mode,
                                  zoom: entry?.zoom,
                                });
                              }
                            }}
                          >
                            <option value="">(global default)</option>
                            {CAMERA_MODES.map((mode) => (
                              <option key={mode} value={mode}>
                                {mode}
                              </option>
                            ))}
                          </select>
                        </td>
                        <td>
                          <input
                            type="number"
                            step="0.01"
                            min={0}
                            placeholder="default"
                            value={entry?.zoom ?? ""}
                            disabled={!entry || entry.mode === "static"}
                            onChange={(event) => {
                              if (!entry) return;
                              const value = event.target.value;
                              upsertCameraEntry({
                                ...entry,
                                zoom: value === "" ? undefined : Number(value),
                              });
                            }}
                          />
                        </td>
                        <td>
                          {entry && (
                            <button
                              type="button"
                              className="numeria-animation-remove-row"
                              onClick={() => removeCameraEntry(frameNumber)}
                            >
                              Clear
                            </button>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>

              <h3>Transitions</h3>
              <p className="numeria-animation-hint">
                Per-scene-join transition override -- applies to the join
                right after that frame number. Intro/outro/credits joins
                always use the global default below.
              </p>

              <table className="numeria-animation-table">
                <thead>
                  <tr>
                    <th>After frame</th>
                    <th>Type</th>
                    <th>Duration (s)</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {draft.transition_plan.map((entry) => (
                    <tr key={entry.after_frame}>
                      <td>{entry.after_frame}</td>
                      <td>
                        <select
                          value={entry.type}
                          onChange={(event) =>
                            upsertTransitionEntry({ ...entry, type: event.target.value })
                          }
                        >
                          {TRANSITION_TYPES.map((type) => (
                            <option key={type} value={type}>
                              {type}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td>
                        <input
                          type="number"
                          step="0.25"
                          min={0}
                          value={entry.duration_s ?? ""}
                          onChange={(event) =>
                            upsertTransitionEntry({
                              ...entry,
                              duration_s:
                                event.target.value === "" ? undefined : Number(event.target.value),
                            })
                          }
                        />
                      </td>
                      <td>
                        <button
                          type="button"
                          className="numeria-animation-remove-row"
                          onClick={() => removeTransitionEntry(entry.after_frame)}
                        >
                          Remove
                        </button>
                      </td>
                    </tr>
                  ))}
                  <tr>
                    <td colSpan={4}>
                      <Button
                        variant="secondary"
                        onClick={() =>
                          upsertTransitionEntry({
                            after_frame: (frameNumbers[0] ?? 1),
                            type: "fade",
                            duration_s: 0.5,
                          })
                        }
                      >
                        + Add transition override
                      </Button>
                    </td>
                  </tr>
                </tbody>
              </table>
            </Card>

            <Card>
              <h2>Captions &amp; Music</h2>
              <div className="numeria-animation-form-grid">
                <FormField label="Caption position">
                  <select
                    value={draft.caption.position ?? "bottom"}
                    onChange={(event) =>
                      setDraft((prev) => ({
                        ...prev,
                        caption: { ...prev.caption, position: event.target.value },
                      }))
                    }
                  >
                    {CAPTION_POSITIONS.map((position) => (
                      <option key={position} value={position}>
                        {position}
                      </option>
                    ))}
                  </select>
                </FormField>

                <FormField label="Caption fade (s)">
                  <input
                    type="number"
                    step="0.1"
                    min={0}
                    value={draft.caption.fade_s ?? ""}
                    onChange={(event) =>
                      setDraft((prev) => ({
                        ...prev,
                        caption: {
                          ...prev.caption,
                          fade_s: event.target.value === "" ? undefined : Number(event.target.value),
                        },
                      }))
                    }
                  />
                </FormField>

                <FormField label="Music path">
                  <input
                    type="text"
                    placeholder="e.g. adventure.mp3"
                    value={draft.music.path ?? ""}
                    onChange={(event) =>
                      setDraft((prev) => ({
                        ...prev,
                        music: { ...prev.music, path: event.target.value },
                      }))
                    }
                  />
                </FormField>

                <FormField label="Music volume">
                  <input
                    type="number"
                    step="0.05"
                    min={0}
                    max={1}
                    value={draft.music.volume ?? ""}
                    onChange={(event) =>
                      setDraft((prev) => ({
                        ...prev,
                        music: {
                          ...prev.music,
                          volume: event.target.value === "" ? undefined : Number(event.target.value),
                        },
                      }))
                    }
                  />
                </FormField>
              </div>
            </Card>

            <Card>
              <h2>Title Cards</h2>
              <div className="numeria-animation-form-grid">
                <FormField label="Intro title">
                  <input
                    type="text"
                    value={draft.title_cards.intro_title ?? ""}
                    onChange={(event) =>
                      setDraft((prev) => ({
                        ...prev,
                        title_cards: { ...prev.title_cards, intro_title: event.target.value },
                      }))
                    }
                  />
                </FormField>

                <FormField label="Outro title">
                  <input
                    type="text"
                    value={draft.title_cards.outro_title ?? ""}
                    onChange={(event) =>
                      setDraft((prev) => ({
                        ...prev,
                        title_cards: { ...prev.title_cards, outro_title: event.target.value },
                      }))
                    }
                  />
                </FormField>

                <FormField
                  label="Credits (one per line)"
                  description="Each line becomes one end-credits line."
                >
                  <textarea
                    rows={4}
                    value={(draft.title_cards.credits_lines ?? []).join("\n")}
                    onChange={(event) =>
                      setDraft((prev) => ({
                        ...prev,
                        title_cards: {
                          ...prev.title_cards,
                          credits_lines: event.target.value
                            .split("\n")
                            .map((line) => line.trim())
                            .filter(Boolean),
                        },
                      }))
                    }
                  />
                </FormField>
              </div>
            </Card>

            <Card className="numeria-animation-actions">
              <div className="numeria-animation-actions-row">
                <Button onClick={handleSave} disabled={busy === "save"}>
                  {busy === "save" ? "Saving..." : "Save Direction"}
                </Button>
                <Button variant="secondary" onClick={handlePreview} disabled={busy === "preview"}>
                  {busy === "preview" ? "Resolving..." : "Preview (no export)"}
                </Button>
                <Button
                  onClick={handleExport}
                  disabled={busy === "export" || (previewResult ? !previewResult.ready : false)}
                >
                  {busy === "export" ? "Exporting..." : "Export MP4"}
                </Button>
              </div>

              {previewResult && (
                <div className="numeria-animation-readiness">
                  <h3>Readiness</h3>
                  <ul>
                    {previewResult.readiness.map((diagnostic, index) => (
                      <li key={index}>
                        <Badge tone={diagnosticTone(diagnostic.severity)}>
                          {diagnostic.severity}
                        </Badge>{" "}
                        {diagnostic.message}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {exportResult && (
                <div className="numeria-animation-export-result">
                  <StatusMessage tone="success">
                    Exported {exportResult.frame_count} frame(s),{" "}
                    {exportResult.duration_seconds.toFixed(1)}s,{" "}
                    {(exportResult.file_size_bytes / 1_000_000).toFixed(1)} MB
                  </StatusMessage>
                  <video
                    controls
                    src={animationArtifactUrl(exportResult.reel_id, exportResult.output_path)}
                  />
                </div>
              )}
            </Card>
          </div>
        ) : (
          <StatusMessage tone="info">
            Select or create a Direction to configure this Reel's camera,
            transitions, captions, music, and title cards.
          </StatusMessage>
        )}
      </div>
    </div>
  );
}
