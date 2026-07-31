import { useEffect, useMemo, useState } from "react";

import { Badge, Button, Card, FormField, StatusMessage } from "../../components/ui";
import type { BadgeTone } from "../../components/ui";

import { useStudio } from "../../hooks";
import { mediaUrl } from "../../api/media";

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

import {
  buildCharacterContinuityCards,
  resolveAnimationDirections,
  resolveCharacterPortraitTakeId,
  resolveReels,
  resolveReelStoryboard,
} from "./animationProfile";
import type { AnimationDirectionView, CharacterContinuityCard, StoryboardFrame } from "./animationProfile";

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

/** v1.18.0 -- "Cinematic Animation Studio". The production pipeline
 * this Reel's own frames already passed through before reaching
 * Animation Studio -- purely illustrative wayfinding (no click
 * targets, no fabricated per-stage status beyond what's already
 * shown elsewhere in this same page), reinforcing that Direction is
 * the second-to-last stop before Export, never a story/artwork/voice
 * editing surface itself. */
const PRODUCTION_PIPELINE_STAGES = [
  "Story",
  "Scene Planning",
  "Artwork",
  "Voice",
  "Animation",
  "Direction",
  "Export",
];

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
 * v1.18.0 -- "Cinematic Animation Studio". Restructures the same
 * read-only-browse-then-real-action shape around a Storyboard hero
 * (per-frame Artwork/Voice/Continuity chips, all derived from data
 * this Foundation already computes -- see `animationProfile.ts`'s own
 * `resolveReelStoryboard()`), visual per-Character continuity cards
 * (real drift entries, not a flat pass/fail list), an
 * always-current Production Readiness panel (the same
 * `previewAnimationDirection()` readiness diagnostics this Studio
 * already had, now fetched automatically rather than gated behind a
 * button), a frame-based Preview panel (the real resolved frame
 * image -- explicitly not full video playback, which this release
 * does not add), and card-based Timeline/Camera editing. No new
 * backend capability was fabricated to support any of this -- every
 * visual element traces to a real, already-existing field or
 * endpoint; see `docs/architecture/CINEMATIC_ANIMATION_STUDIO.md` for
 * the full accounting of what was deliberately deferred (multi-format
 * export, multi-provider export, true video playback, drag-and-drop
 * timeline reordering) rather than faked.
 */
export default function AnimationStudio() {
  // v0.93.0 -- "scopedEntities" instead of "entities": when a Canon Summary chip's project filter is active, narrows to just that Project's ids -- a no-op otherwise.
  const { scopedEntities: entities } = useStudio();

  const reels = useMemo(() => resolveReels(entities), [entities]);
  const [selectedReelId, setSelectedReelId] = useState<string>(() => reels[0]?.id ?? "");
  const selectedReel = reels.find((reel) => reel.id === selectedReelId) ?? null;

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
  // v1.18.3 -- `exportResult.output_path` is deterministic
  // ("animations/{directionId}.mp4"), so re-exporting the same
  // Direction writes to the exact same URL every time. A bare
  // `<video src={url}>` never notices that: React sees an unchanged
  // `src` string and never re-fetches, so the element keeps showing
  // whatever bytes it loaded from the *previous* export even though
  // the file on disk has since been overwritten -- "stale image
  // while it's playing." This counter changes on every successful
  // export and is threaded into both a cache-busting query string and
  // the video element's own `key`, forcing a real reload each time.
  const [exportVersion, setExportVersion] = useState(0);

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

  // v1.18.0 -- "Cinematic Animation Studio". Which Storyboard frame
  // is currently focused, driving both the highlighted storyboard
  // card and the frame Preview panel. Reset to frame 1 whenever the
  // Storyboard itself changes shape (a different Reel selected, or
  // the same Reel's page count changed).
  const [selectedFrameNumber, setSelectedFrameNumber] = useState<number>(1);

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

  // v1.18.0 -- "Cinematic Animation Studio". Production Readiness
  // needs to be visible the moment a Direction is selected, not only
  // after a producer explicitly clicks "Preview (no export)" --
  // reuses the exact same `previewAnimationDirection()` call the
  // manual Preview button already made; this just also fires it
  // automatically on selection, same as the continuity fetch above.
  useEffect(() => {
    if (!selectedDirection) return;
    let cancelled = false;
    previewAnimationDirection(selectedDirection.id)
      .then((result) => {
        if (!cancelled) setPreviewResult(result);
      })
      .catch(() => {
        // Silent -- the manual "Preview (no export)" button already
        // surfaces this same failure through `actionError` when a
        // producer explicitly asks for it; an automatic background
        // refresh failing (e.g. a Reel that hasn't compiled yet)
        // shouldn't itself interrupt the page with an error banner.
      });
    return () => {
      cancelled = true;
    };
  }, [selectedDirection]);

  const storyboard = useMemo<StoryboardFrame[]>(
    () =>
      selectedReel
        ? resolveReelStoryboard(entities, selectedReel.bookId, continuityReport?.pages ?? [])
        : [],
    [entities, selectedReel, continuityReport],
  );

  useEffect(() => {
    setSelectedFrameNumber(1);
  }, [selectedReelId]);

  const selectedFrame =
    storyboard.find((frame) => frame.frameNumber === selectedFrameNumber) ?? storyboard[0] ?? null;

  const characterCards = useMemo<CharacterContinuityCard[]>(
    () => buildCharacterContinuityCards(continuityReport?.pages ?? [], storyboard),
    [continuityReport, storyboard],
  );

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
      setExportVersion((version) => version + 1);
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
    storyboard.length > 0
      ? storyboard.map((frame) => frame.frameNumber)
      : (previewResult?.frames.map((frame) => frame.frame_number) ??
        draft.camera_plan.map((entry) => entry.frame));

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

      {/* v1.18.0 -- "Cinematic Animation Studio". */}
      <nav className="numeria-animation-pipeline" aria-label="Production pipeline">
        {PRODUCTION_PIPELINE_STAGES.map((stage, index) => (
          <div key={stage} className="numeria-animation-pipeline-stage-group">
            <span
              className={
                stage === "Animation" || stage === "Direction"
                  ? "numeria-animation-pipeline-stage is-current"
                  : "numeria-animation-pipeline-stage"
              }
            >
              {stage}
            </span>
            {index < PRODUCTION_PIPELINE_STAGES.length - 1 && (
              <span className="numeria-animation-pipeline-arrow" aria-hidden="true">
                &rarr;
              </span>
            )}
          </div>
        ))}
      </nav>

      {actionError && <StatusMessage tone="danger">{actionError}</StatusMessage>}

      {/* v1.18.0 -- "Cinematic Animation Studio". The Reel itself,
          front and center: every frame this direction ultimately
          governs, with at-a-glance Artwork/Voice/Continuity chips --
          replaces the old plain-text "frame numbers only" table
          header with something a producer can actually scan. */}
      <Card className="numeria-animation-storyboard">
        <h2>Storyboard</h2>
        {storyboard.length === 0 ? (
          <StatusMessage tone="info">
            This Reel's Book has no composed pages yet -- nothing to
            storyboard until Book Studio has at least one ready page.
          </StatusMessage>
        ) : (
          <div className="numeria-animation-storyboard-strip">
            {storyboard.map((frame) => (
              <button
                key={frame.pageId}
                type="button"
                className={
                  frame.frameNumber === selectedFrameNumber
                    ? "numeria-animation-storyboard-frame is-active"
                    : "numeria-animation-storyboard-frame"
                }
                onClick={() => setSelectedFrameNumber(frame.frameNumber)}
              >
                <span className="numeria-animation-storyboard-frame-number">
                  {frame.frameNumber}
                </span>
                <span className="numeria-animation-storyboard-frame-thumb">
                  {frame.artworkTakeId ? (
                    <img src={mediaUrl("artwork-take", frame.artworkTakeId)} alt="" />
                  ) : (
                    <span className="numeria-animation-storyboard-frame-placeholder">
                      {"\u{1F5BC}"}
                    </span>
                  )}
                </span>
                <span className="numeria-animation-storyboard-frame-title">{frame.sceneName}</span>
                <span className="numeria-animation-storyboard-frame-chips">
                  <Badge tone={frame.artworkReady ? "success" : "neutral"}>
                    {frame.artworkReady ? "Artwork" : "Artwork pending"}
                  </Badge>
                  <Badge tone={frame.voicePresent ? "success" : "neutral"}>
                    {frame.voicePresent ? "Voice" : "No voice"}
                  </Badge>
                  {frame.continuityStatus && frame.continuityStatus !== "skipped" && (
                    <Badge tone={continuityTone(frame.continuityStatus)}>
                      {frame.continuityStatus}
                    </Badge>
                  )}
                </span>
              </button>
            ))}
          </div>
        )}
      </Card>

      {/* v1.16.0 -- "Character Identity Consistency for Production",
          redesigned in v1.18.0 into per-Character cards -- reference
          artwork vs. this Reel's own scene frame, side by side, with
          the real drift entries the evaluator recorded (never a
          fabricated per-trait checklist -- only traits this take
          actually drifted on are ever listed; see
          `animationProfile.ts`'s own `buildCharacterContinuityCards()`
          docstring). Never edits anything here -- fixing a drifted
          page means going back to Artwork Studio's own "Regenerate
          with Identity Lock" action on that take. */}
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
            {characterCards.length === 0 ? (
              <p className="numeria-animation-continuity-empty">
                Nothing evaluated yet for this Reel's pages.
              </p>
            ) : (
              <div className="numeria-animation-continuity-cards">
                {characterCards.map((card) => {
                  const portraitTakeId = resolveCharacterPortraitTakeId(
                    entities,
                    card.characterId,
                  );
                  return (
                    <div key={card.characterId} className="numeria-animation-continuity-card">
                      <div className="numeria-animation-continuity-card-header">
                        <h3>{card.characterName}</h3>
                        <Badge tone={continuityTone(card.worstStatus)}>{card.worstStatus}</Badge>
                      </div>
                      <div className="numeria-animation-continuity-card-thumbs">
                        <figure>
                          {portraitTakeId ? (
                            <img src={mediaUrl("artwork-take", portraitTakeId)} alt="" />
                          ) : (
                            <span className="numeria-animation-continuity-card-thumb-empty">
                              {"\u{1F464}"}
                            </span>
                          )}
                          <figcaption>Published Artwork</figcaption>
                        </figure>
                        <figure>
                          {card.sampleFrame?.artworkTakeId ? (
                            <img
                              src={mediaUrl("artwork-take", card.sampleFrame.artworkTakeId)}
                              alt=""
                            />
                          ) : (
                            <span className="numeria-animation-continuity-card-thumb-empty">
                              {"\u{1F3AC}"}
                            </span>
                          )}
                          <figcaption>Scene Frame</figcaption>
                        </figure>
                      </div>
                      {card.drift.length === 0 ? (
                        <p className="numeria-animation-continuity-card-clean">
                          {"✓"} No identity drift detected
                        </p>
                      ) : (
                        <ul className="numeria-animation-continuity-card-drift">
                          {card.drift.map((entry, index) => (
                            <li key={index}>
                              {"⚠"} {entry.message}
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  );
                })}
              </div>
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
                  <span className="numeria-animation-direction-item-name">{direction.name}</span>
                  {storyboard.length > 0 && (
                    <span className="numeria-animation-direction-item-meta">
                      {storyboard.length} scene{storyboard.length === 1 ? "" : "s"}
                    </span>
                  )}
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
            {/* v1.18.0 -- "Cinematic Animation Studio". Production
                Readiness, kept live: reuses the exact same
                `previewAnimationDirection()` diagnostics the old
                "Preview (no export)" result already produced, just
                fetched automatically on selection (see the
                `useEffect` above) so a producer sees where they stand
                before ever clicking a button. */}
            <Card className="numeria-animation-readiness-panel">
              <h2>Production Readiness</h2>
              {previewResult ? (
                <>
                  <p
                    className={
                      previewResult.ready
                        ? "numeria-animation-readiness-banner is-ready"
                        : "numeria-animation-readiness-banner is-not-ready"
                    }
                  >
                    {previewResult.ready ? "Ready to Export" : "Not Ready to Export"}
                  </p>
                  {previewResult.readiness.length > 0 ? (
                    <ul className="numeria-animation-readiness-list">
                      {previewResult.readiness.map((diagnostic, index) => (
                        <li key={index}>
                          <Badge tone={diagnosticTone(diagnostic.severity)}>
                            {diagnostic.severity}
                          </Badge>{" "}
                          {diagnostic.message}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="numeria-animation-continuity-empty">
                      No readiness issues -- every governed check passed.
                    </p>
                  )}
                </>
              ) : (
                <StatusMessage tone="info">Checking readiness...</StatusMessage>
              )}
            </Card>

            {/* v1.18.0 -- "Cinematic Animation Studio". A frame
                preview -- the real resolved image for whichever
                Storyboard frame is selected, plus that frame's own
                camera direction. Deliberately not full video
                playback (this release adds no video decode/compose
                capability to the browser) -- see the module docstring
                above for what's still MP4-export-only. */}
            <Card className="numeria-animation-frame-preview">
              <h2>Frame Preview</h2>
              {selectedFrame ? (
                <>
                  <div className="numeria-animation-frame-preview-image">
                    {selectedFrame.artworkTakeId ? (
                      <img src={mediaUrl("artwork-take", selectedFrame.artworkTakeId)} alt="" />
                    ) : (
                      <span className="numeria-animation-storyboard-frame-placeholder">
                        {"\u{1F5BC}"}
                      </span>
                    )}
                  </div>
                  <div className="numeria-animation-frame-preview-controls">
                    <Button
                      variant="secondary"
                      disabled={selectedFrameNumber <= 1}
                      onClick={() => setSelectedFrameNumber((n) => Math.max(1, n - 1))}
                    >
                      {"⏮"} Prev
                    </Button>
                    <span className="numeria-animation-frame-preview-label">
                      Frame {selectedFrame.frameNumber} of {storyboard.length} --{" "}
                      {selectedFrame.sceneName}
                    </span>
                    <Button
                      variant="secondary"
                      disabled={selectedFrameNumber >= storyboard.length}
                      onClick={() =>
                        setSelectedFrameNumber((n) => Math.min(storyboard.length, n + 1))
                      }
                    >
                      Next {"⏭"}
                    </Button>
                  </div>
                </>
              ) : (
                <StatusMessage tone="info">
                  Select a Storyboard frame above to preview it here.
                </StatusMessage>
              )}
            </Card>

            <Card>
              <h2>Timeline &amp; Camera</h2>
              <p className="numeria-animation-hint">
                Per-scene camera direction. A frame with no entry uses the
                global default (static).
              </p>

              <div className="numeria-animation-camera-cards">
                {(frameNumbers.length > 0 ? frameNumbers : [1, 2, 3]).map((frameNumber) => {
                  const entry = draft.camera_plan.find((e) => e.frame === frameNumber);
                  const mode = entry?.mode ?? "";
                  return (
                    <div
                      key={frameNumber}
                      className={
                        frameNumber === selectedFrameNumber
                          ? "numeria-animation-camera-card is-active"
                          : "numeria-animation-camera-card"
                      }
                    >
                      <div className="numeria-animation-camera-card-header">
                        <span>Frame {frameNumber}</span>
                        {entry && (
                          <button
                            type="button"
                            className="numeria-animation-remove-row"
                            onClick={() => removeCameraEntry(frameNumber)}
                          >
                            Clear
                          </button>
                        )}
                      </div>

                      <div className="numeria-animation-camera-radio-group">
                        <label>
                          <input
                            type="radio"
                            name={`camera-${frameNumber}`}
                            checked={mode === ""}
                            onChange={() => removeCameraEntry(frameNumber)}
                          />
                          (global default)
                        </label>
                        {CAMERA_MODES.map((cameraMode) => (
                          <label key={cameraMode}>
                            <input
                              type="radio"
                              name={`camera-${frameNumber}`}
                              checked={mode === cameraMode}
                              onChange={() =>
                                upsertCameraEntry({
                                  frame: frameNumber,
                                  mode: cameraMode,
                                  zoom: entry?.zoom,
                                })
                              }
                            />
                            {cameraMode.replace(/_/g, " ")}
                          </label>
                        ))}
                      </div>

                      {entry && entry.mode !== "static" && (
                        <label className="numeria-animation-camera-zoom">
                          Zoom
                          <input
                            type="range"
                            min={1}
                            max={3}
                            step={0.05}
                            value={entry.zoom ?? 1}
                            onChange={(event) =>
                              upsertCameraEntry({ ...entry, zoom: Number(event.target.value) })
                            }
                          />
                          <span>{(entry.zoom ?? 1).toFixed(2)}x</span>
                        </label>
                      )}
                    </div>
                  );
                })}
              </div>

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

            <Card className="numeria-animation-export-card">
              <h2>Export</h2>

              {/* v1.18.0 -- "Cinematic Animation Studio". These
                  fields already existed on `AnimationDirection.export_
                  defaults` (v0.84.0) but were never actually exposed
                  in this Studio's own UI -- MP4 remains the only
                  export target this release ships (no GIF/PDF/JSON/
                  YouTube output, no alternate provider selection --
                  see the module docstring's own "deliberately
                  deferred" list), but the real resolution/frame-rate/
                  encoder fields this pipeline has honored since
                  v0.76.0-v0.77.0 are now something a producer can
                  actually see and set. */}
              <div className="numeria-animation-form-grid">
                <FormField label="Width (px)">
                  <input
                    type="number"
                    min={1}
                    placeholder="1920"
                    value={draft.export_defaults.width ?? ""}
                    onChange={(event) =>
                      setDraft((prev) => ({
                        ...prev,
                        export_defaults: {
                          ...prev.export_defaults,
                          width: event.target.value === "" ? undefined : Number(event.target.value),
                        },
                      }))
                    }
                  />
                </FormField>
                <FormField label="Height (px)">
                  <input
                    type="number"
                    min={1}
                    placeholder="1080"
                    value={draft.export_defaults.height ?? ""}
                    onChange={(event) =>
                      setDraft((prev) => ({
                        ...prev,
                        export_defaults: {
                          ...prev.export_defaults,
                          height: event.target.value === "" ? undefined : Number(event.target.value),
                        },
                      }))
                    }
                  />
                </FormField>
                <FormField label="Frame rate (fps)">
                  <input
                    type="number"
                    min={1}
                    placeholder="30"
                    value={draft.export_defaults.fps ?? ""}
                    onChange={(event) =>
                      setDraft((prev) => ({
                        ...prev,
                        export_defaults: {
                          ...prev.export_defaults,
                          fps: event.target.value === "" ? undefined : Number(event.target.value),
                        },
                      }))
                    }
                  />
                </FormField>
                <FormField label="Encoder preset">
                  <input
                    type="text"
                    placeholder="e.g. medium"
                    value={draft.export_defaults.preset ?? ""}
                    onChange={(event) =>
                      setDraft((prev) => ({
                        ...prev,
                        export_defaults: {
                          ...prev.export_defaults,
                          preset: event.target.value,
                        },
                      }))
                    }
                  />
                </FormField>
              </div>

              <div className="numeria-animation-actions-row">
                <Button onClick={handleSave} disabled={busy === "save"}>
                  {busy === "save" ? "Saving..." : "Save Direction"}
                </Button>
                <Button variant="secondary" onClick={handlePreview} disabled={busy === "preview"}>
                  {busy === "preview" ? "Resolving..." : "Refresh Readiness"}
                </Button>
                <Button
                  onClick={handleExport}
                  disabled={busy === "export" || (previewResult ? !previewResult.ready : false)}
                >
                  {busy === "export" ? "Exporting..." : "Export MP4"}
                </Button>
              </div>

              {exportResult && (
                <div className="numeria-animation-export-result">
                  <StatusMessage tone="success">
                    Exported {exportResult.frame_count} frame(s),{" "}
                    {exportResult.duration_seconds.toFixed(1)}s,{" "}
                    {(exportResult.file_size_bytes / 1_000_000).toFixed(1)} MB
                  </StatusMessage>
                  <video
                    key={`${exportResult.output_path}-${exportVersion}`}
                    controls
                    src={`${animationArtifactUrl(exportResult.reel_id, exportResult.output_path)}?v=${exportVersion}`}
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
