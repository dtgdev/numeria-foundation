import { useState } from "react";

import { getAiStatus } from "../../../../../../api/ai";
import type { AiStatusResponse } from "../../../../../../api/ai";
import {
  alignStoryBlueprint,
  generateStoryBlueprint,
} from "../../../../../../api/storyArchitect";
import type {
  StoryAlignmentSceneResult,
  StoryBlueprintDraftResponse,
} from "../../../../../../api/storyArchitect";
import type { StoryArchitectSceneDraft } from "../../../../../../api/storyArchitect";
import { Button, StatusMessage, TextArea } from "../../../../../../components/ui";

import type { AlignmentHistoryEntry, VisionSnapshot } from "../../blueprintAlignment";
import {
  ALIGNMENT_MODES,
  alignmentModeDescription,
  alignmentModeLabel,
  buildRebuildBrief,
  diffScenes,
  statusIcon,
  statusLabel,
  toAlignmentSceneInputs,
  toAlignmentVision,
} from "../../blueprintAlignment";
import type { AlignmentMode } from "../../../../../../api/storyArchitect";

import "./SceneImpactReview.css";

interface SceneUpdate {
  index: number;
  patch: Partial<StoryArchitectSceneDraft>;
}

interface SceneImpactReviewProps {
  previousVision: VisionSnapshot;
  currentVision: VisionSnapshot;
  scenes: StoryArchitectSceneDraft[];
  resolvedHeroId: string;
  history: AlignmentHistoryEntry[];
  onClose: () => void;
  onApplyScenes: (updates: SceneUpdate[], label: string) => void;
  onFinishReview: () => void;
  onRebuildApply: (draft: StoryBlueprintDraftResponse, label: string) => void;
  onEditManually: (index: number) => void;
  onRestoreHistory: (entryId: string) => void;
}

type Phase = "setup" | "assessing" | "align-results" | "rebuilding" | "rebuild-results";

/** v4.13.0 -- "Blueprint Alignment". The reviewable, non-destructive
 * heart of the feature: compares the current story vision against
 * what the scenes were last aligned to, and lets the author choose
 * exactly how (and whether) to act on each scene -- never a silent
 * bulk rewrite. Three alignment paths, each reusing real backend AI
 * calls rather than fabricating classifications:
 *
 * - "preserve"/"adapt" modes call the new `/api/story-architect/align`
 *   endpoint (see `story_architect_service.align_blueprint()`), which
 *   classifies every existing scene and optionally proposes a
 *   revision -- applied only when the author clicks a specific action.
 * - "Rebuild Blueprint" reuses the existing `generateStoryBlueprint()`
 *   call with a brief synthesized from the updated vision, and shows
 *   an added/removed/kept comparison before anything is committed.
 */
export default function SceneImpactReview({
  previousVision,
  currentVision,
  scenes,
  resolvedHeroId,
  history,
  onClose,
  onApplyScenes,
  onFinishReview,
  onRebuildApply,
  onEditManually,
  onRestoreHistory,
}: SceneImpactReviewProps) {
  const [mode, setMode] = useState<AlignmentMode>("preserve");
  const [customInstruction, setCustomInstruction] = useState("");
  const [showCustomInput, setShowCustomInput] = useState(false);
  const [showHistory, setShowHistory] = useState(false);

  const [phase, setPhase] = useState<Phase>("setup");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [aiStatus, setAiStatus] = useState<AiStatusResponse | null>(null);

  const [alignResults, setAlignResults] = useState<StoryAlignmentSceneResult[]>([]);
  const [overallNote, setOverallNote] = useState("");
  const [appliedIndices, setAppliedIndices] = useState<Set<number>>(new Set());

  const [rebuildDraft, setRebuildDraft] = useState<StoryBlueprintDraftResponse | null>(
    null,
  );

  function ensureAiStatus() {
    if (aiStatus) return;
    getAiStatus()
      .then(setAiStatus)
      .catch(() =>
        setAiStatus({
          configured: false,
          model: null,
          detail: "AI review is unavailable.",
          reachable: false,
        }),
      );
  }

  ensureAiStatus();
  const aiUnavailable = aiStatus !== null && !aiStatus.configured;

  async function runAssessment() {
    setBusy(true);
    setError("");

    try {
      const response = await alignStoryBlueprint({
        previous_vision: toAlignmentVision(previousVision),
        current_vision: toAlignmentVision(currentVision),
        alignment_mode: mode,
        custom_instruction: customInstruction.trim() || null,
        scenes: toAlignmentSceneInputs(scenes),
      });

      setAlignResults(response.scenes);
      setOverallNote(response.overall_note);
      setAppliedIndices(new Set());
      setPhase("align-results");
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "Couldn't reach the AI backend to review the blueprint.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function runRebuild() {
    setBusy(true);
    setError("");

    try {
      const draft = await generateStoryBlueprint({
        brief: buildRebuildBrief(currentVision),
        hero_id: resolvedHeroId || null,
      });

      setRebuildDraft(draft);
      setPhase("rebuild-results");
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "Couldn't reach the AI backend to rebuild the blueprint.",
      );
    } finally {
      setBusy(false);
    }
  }

  function markApplied(index: number) {
    setAppliedIndices((current) => new Set(current).add(index));
  }

  function handleKeepAsIs(index: number) {
    markApplied(index);
  }

  function handleUpdatePurpose(index: number, result: StoryAlignmentSceneResult) {
    const scene = scenes[index];
    if (!scene) return;

    onApplyScenes(
      [
        {
          index,
          patch: {
            narrative_purpose: result.revised_narrative_purpose || scene.narrative_purpose,
            educational_purpose:
              result.revised_educational_purpose || scene.educational_purpose,
          },
        },
      ],
      `Updated purpose for "${scene.title}"`,
    );
    markApplied(index);
  }

  function handleUpdateSummary(index: number, result: StoryAlignmentSceneResult) {
    const scene = scenes[index];
    if (!scene) return;

    onApplyScenes(
      [{ index, patch: { summary: result.revised_summary || scene.summary } }],
      `Updated summary for "${scene.title}"`,
    );
    markApplied(index);
  }

  function handleRegenerateScene(index: number, result: StoryAlignmentSceneResult) {
    const scene = scenes[index];
    if (!scene) return;

    onApplyScenes(
      [
        {
          index,
          patch: {
            narrative_purpose: result.revised_narrative_purpose || scene.narrative_purpose,
            educational_purpose:
              result.revised_educational_purpose || scene.educational_purpose,
            summary: result.revised_summary || scene.summary,
          },
        },
      ],
      `Regenerated "${scene.title}"`,
    );
    markApplied(index);
  }

  function handleEditManually(index: number) {
    markApplied(index);
    onEditManually(index);
  }

  function handleApplyAll() {
    const updates: SceneUpdate[] = [];

    for (const result of alignResults) {
      if (result.status === "aligned") continue;
      if (appliedIndices.has(result.index)) continue;

      const scene = scenes[result.index];
      if (!scene) continue;

      updates.push({
        index: result.index,
        patch: {
          narrative_purpose:
            result.revised_narrative_purpose || scene.narrative_purpose,
          educational_purpose:
            result.revised_educational_purpose || scene.educational_purpose,
          summary: result.revised_summary || scene.summary,
        },
      });
    }

    if (updates.length > 0) {
      onApplyScenes(updates, "Applied all Blueprint Alignment revisions");
    }

    onFinishReview();
  }

  const nonAlignedResults = alignResults.filter((r) => r.status !== "aligned");
  const allHandled =
    nonAlignedResults.length > 0 &&
    nonAlignedResults.every((r) => appliedIndices.has(r.index));

  const rebuildDiff = rebuildDraft
    ? diffScenes(
        scenes.map((s) => ({
          title: s.title,
          narrative_purpose: s.narrative_purpose,
          educational_purpose: s.educational_purpose,
          characters: s.characters,
        })),
        rebuildDraft.scenes.map((s) => ({
          title: s.title,
          narrative_purpose: s.narrative_purpose,
          educational_purpose: s.educational_purpose,
          characters: s.characters,
        })),
      )
    : [];

  return (
    <div className="scene-impact-backdrop" onClick={onClose} aria-hidden="true">
      <div
        className="scene-impact-review"
        role="dialog"
        aria-label="Review Scene Impact"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="scene-impact-header">
          <div>
            <p className="scene-impact-eyebrow">Blueprint Alignment</p>
            <h3 className="scene-impact-title">Review Scene Impact</h3>
          </div>
          <button
            type="button"
            className="scene-impact-close"
            aria-label="Close Review Scene Impact"
            onClick={onClose}
          >
            ×
          </button>
        </div>

        <div className="scene-impact-body">
          {aiUnavailable && (
            <StatusMessage tone={aiStatus?.reachable ? "warning" : "danger"}>
              {aiStatus?.detail || "AI review isn't configured yet."}
            </StatusMessage>
          )}
          {error && <StatusMessage tone="danger">{error}</StatusMessage>}

          {history.length > 0 && (
            <div className="scene-impact-history">
              <button
                type="button"
                className="scene-impact-history-toggle"
                onClick={() => setShowHistory((v) => !v)}
              >
                {showHistory ? "Hide" : "Show"} version history ({history.length})
              </button>
              {showHistory && (
                <ul className="scene-impact-history-list">
                  {history.map((entry) => (
                    <li key={entry.id} className="scene-impact-history-item">
                      <span>{entry.label}</span>
                      <Button variant="ghost" onClick={() => onRestoreHistory(entry.id)}>
                        Restore
                      </Button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          {phase === "setup" && (
            <div className="scene-impact-setup">
              <p className="scene-impact-vision-note">
                Previous vision: "{previousVision.summary || previousVision.title || "(none)"}"
              </p>
              <p className="scene-impact-vision-note scene-impact-vision-note-current">
                Current vision: "{currentVision.summary || currentVision.title || "(none)"}"
              </p>

              <div className="scene-impact-mode-row">
                {ALIGNMENT_MODES.map((option) => (
                  <button
                    key={option}
                    type="button"
                    className={`scene-impact-mode-chip ${
                      option === mode ? "scene-impact-mode-chip-active" : ""
                    }`}
                    aria-pressed={option === mode}
                    onClick={() => setMode(option)}
                  >
                    <span className="scene-impact-mode-chip-label">
                      {alignmentModeLabel(option)}
                    </span>
                    <span className="scene-impact-mode-chip-description">
                      {alignmentModeDescription(option)}
                    </span>
                  </button>
                ))}
              </div>

              <button
                type="button"
                className="scene-impact-custom-toggle"
                onClick={() => setShowCustomInput((v) => !v)}
              >
                {showCustomInput ? "Hide" : "Or write your own direction"}
              </button>

              {showCustomInput && (
                <TextArea
                  value={customInstruction}
                  rows={3}
                  placeholder={
                    'Preserve: my plot, the Arrow Bird, Vector losing his direction, the rescue scene.\nImprove: pacing, emotional impact, mathematical grounding, language for ages 5-8.'
                  }
                  onChange={(event) => setCustomInstruction(event.target.value)}
                />
              )}

              <div className="scene-impact-setup-actions">
                <Button
                  variant="primary"
                  onClick={runAssessment}
                  disabled={busy || aiUnavailable}
                >
                  {busy ? "Assessing…" : "Assess Impact"}
                </Button>
                <Button
                  variant="secondary"
                  onClick={runRebuild}
                  disabled={busy || aiUnavailable}
                >
                  Rebuild Blueprint Instead
                </Button>
              </div>
            </div>
          )}

          {phase === "align-results" && (
            <div className="scene-impact-results">
              {overallNote && <p className="scene-impact-overall-note">{overallNote}</p>}

              <ul className="scene-impact-scene-list">
                {alignResults.map((result) => {
                  const scene = scenes[result.index];
                  if (!scene) return null;
                  const handled = appliedIndices.has(result.index);

                  return (
                    <li key={result.index} className="scene-impact-scene-card">
                      <div className="scene-impact-scene-header">
                        <span
                          className={`scene-impact-status-icon scene-impact-status-${result.status}`}
                        >
                          {statusIcon(result.status)}
                        </span>
                        <span className="scene-impact-scene-title">
                          Scene {result.index + 1} — {scene.title}
                        </span>
                        <span className="scene-impact-status-label">
                          {statusLabel(result.status)}
                        </span>
                      </div>

                      {result.reasoning && (
                        <p className="scene-impact-reasoning">{result.reasoning}</p>
                      )}

                      {result.status !== "aligned" &&
                        (result.revised_narrative_purpose ||
                          result.revised_summary) && (
                          <div className="scene-impact-compare">
                            <div className="scene-impact-compare-column">
                              <p className="scene-impact-compare-label">Current</p>
                              <p className="scene-impact-compare-text">{scene.summary}</p>
                            </div>
                            <div className="scene-impact-compare-column">
                              <p className="scene-impact-compare-label">Proposed</p>
                              <p className="scene-impact-compare-text">
                                {result.revised_summary || scene.summary}
                              </p>
                            </div>
                          </div>
                        )}

                      {handled ? (
                        <p className="scene-impact-handled-note">✓ Reviewed</p>
                      ) : (
                        <div className="scene-impact-actions">
                          <Button variant="ghost" onClick={() => handleKeepAsIs(result.index)}>
                            Keep Current Scene
                          </Button>
                          {result.status !== "aligned" && (
                            <>
                              <Button
                                variant="secondary"
                                onClick={() => handleUpdatePurpose(result.index, result)}
                              >
                                Update Purpose
                              </Button>
                              <Button
                                variant="secondary"
                                onClick={() => handleUpdateSummary(result.index, result)}
                              >
                                Update Summary
                              </Button>
                              <Button
                                variant="primary"
                                onClick={() => handleRegenerateScene(result.index, result)}
                              >
                                Regenerate Scene
                              </Button>
                            </>
                          )}
                          <Button variant="ghost" onClick={() => handleEditManually(result.index)}>
                            Edit Manually
                          </Button>
                        </div>
                      )}
                    </li>
                  );
                })}
              </ul>

              <div className="scene-impact-footer">
                <Button variant="primary" onClick={handleApplyAll}>
                  Apply All
                </Button>
                <Button variant="secondary" onClick={onFinishReview}>
                  Keep Current Blueprint
                </Button>
                {allHandled && (
                  <Button variant="ghost" onClick={onFinishReview}>
                    Finish Review
                  </Button>
                )}
              </div>
            </div>
          )}

          {phase === "rebuild-results" && rebuildDraft && (
            <div className="scene-impact-results">
              <p className="scene-impact-overall-note">
                {rebuildDraft.rationale || "A fresh scene outline from the updated vision."}
              </p>

              <ul className="scene-impact-diff-list">
                {rebuildDiff.map((entry, i) => (
                  <li key={i} className={`scene-impact-diff-row scene-impact-diff-${entry.kind}`}>
                    <span className="scene-impact-diff-kind">
                      {entry.kind === "added"
                        ? "+ Added"
                        : entry.kind === "removed"
                          ? "− Removed"
                          : "Kept"}
                    </span>
                    <span className="scene-impact-diff-title">{entry.title}</span>
                    {entry.kind === "kept" && (
                      <span className="scene-impact-diff-tags">
                        {entry.changedPurpose && "changed purpose "}
                        {entry.changedLearningFocus && "changed learning focus "}
                        {entry.changedCharacters && "changed characters "}
                        {entry.changedOrder && "changed order"}
                      </span>
                    )}
                  </li>
                ))}
              </ul>

              <div className="scene-impact-footer">
                <Button
                  variant="primary"
                  onClick={() =>
                    onRebuildApply(rebuildDraft, `Rebuilt Blueprint: "${rebuildDraft.title}"`)
                  }
                >
                  Apply All
                </Button>
                <Button variant="secondary" onClick={() => setPhase("setup")}>
                  Keep Current Blueprint
                </Button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
