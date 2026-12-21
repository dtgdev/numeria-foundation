import { useEffect, useMemo, useRef, useState } from "react";

import { Badge, Button, Card, FormField, StatusMessage } from "../../components/ui";
import type { BadgeTone } from "../../components/ui";

import { useStudio } from "../../hooks";
import { mediaUrl } from "../../api/media";

import WhatsNextCard from "../../components/workflow/WhatsNextCard/WhatsNextCard";
import { resolveReelWorkflow } from "../../workflow/reelWorkflow";
import type { WorkflowRecommendation } from "../../workflow/types";

import {
  CAMERA_MODES,
  CAPTION_POSITIONS,
  CAPTION_POSITION_LABELS,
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
  CAMERA_MODE_META,
  DIRECTION_PRESETS,
  EXPORT_PLATFORM_PRESETS,
  TRANSITION_TYPE_META,
  buildCharacterContinuityCards,
  buildDirectorNotes,
  buildStoryBeatContexts,
  formatTimecode,
  readinessCategories,
  readinessSummary,
  resolveAnimationDirections,
  resolveCharacterPortraitTakeId,
  resolveReels,
  resolveReelStoryboard,
} from "./animationProfile";
import type {
  AnimationDirectionView,
  CharacterContinuityCard,
  DirectionPreset,
  DirectorNote,
  ExportPlatformPreset,
  ReadinessCategory,
  ReadinessCategoryStatus,
  StoryBeatContext,
  StoryboardFrame,
} from "./animationProfile";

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

function readinessStatusIcon(status: ReadinessCategoryStatus): string {
  if (status === "pass") return "✓";
  if (status === "warn") return "⚠";
  if (status === "fail") return "✕";
  return "…";
}

/** v1.19.0 -- "Timeline-Centric Redesign". A lightweight, purely
 * decorative overlay drawn over the Animatic Player's frame image --
 * an arrow for a pan direction, a nested-rectangle glyph for a zoom
 * direction -- reflecting whichever camera mode the resolver already
 * assigned this frame (`PreviewFrame.camera_mode`, real, never
 * recomputed here). Renders nothing for `"static"` or an unknown
 * mode; this is signage, not a new camera capability. */
function MotionPathOverlay({ mode }: { mode: string }) {
  if (!mode || mode === "static") return null;

  if (mode === "zoom_in" || mode === "zoom_out") {
    const outer = mode === "zoom_in" ? { x: 12, y: 12, w: 76, h: 76 } : { x: 30, y: 30, w: 40, h: 40 };
    const inner = mode === "zoom_in" ? { x: 30, y: 30, w: 40, h: 40 } : { x: 12, y: 12, w: 76, h: 76 };
    return (
      <svg className="numeria-animation-motion-overlay" viewBox="0 0 100 100" aria-hidden="true">
        <rect x={outer.x} y={outer.y} width={outer.w} height={outer.h} fill="none" stroke="currentColor" strokeWidth="2" strokeDasharray="4 3" opacity="0.6" />
        <rect x={inner.x} y={inner.y} width={inner.w} height={inner.h} fill="none" stroke="currentColor" strokeWidth="2.5" />
      </svg>
    );
  }

  const arrowPaths: Record<string, string> = {
    pan_left: "M 74 50 L 26 50 M 40 36 L 26 50 L 40 64",
    pan_right: "M 26 50 L 74 50 M 60 36 L 74 50 L 60 64",
    pan_up: "M 50 74 L 50 26 M 36 40 L 50 26 L 64 40",
    pan_down: "M 50 26 L 50 74 M 36 60 L 50 74 L 64 60",
  };
  const path = arrowPaths[mode];
  if (!path) return null;
  return (
    <svg className="numeria-animation-motion-overlay" viewBox="0 0 100 100" aria-hidden="true">
      <path d={path} fill="none" stroke="currentColor" strokeWidth="4.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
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
 * artwork, or voice content underneath it.
 *
 * v1.18.0 -- "Cinematic Animation Studio". Restructures the same
 * read-only-browse-then-real-action shape around a Storyboard hero,
 * visual per-Character continuity cards, an always-current Production
 * Readiness panel, a frame-based Preview panel, and card-based
 * Timeline/Camera editing.
 *
 * v1.19.0 -- "Timeline-Centric Redesign". A second creative-director
 * pass (8.8/10 -> target 9.7+): the Storyboard and frame-by-frame
 * Preview merge into one Animatic Player (real per-frame images
 * sequenced by each frame's own real `duration_ms` off the compiled
 * manifest -- see `animationProfile.ts`'s own docstring for why this
 * is still not video decode), camera editing becomes icon buttons for
 * whichever frame is currently selected (not a long per-frame grid),
 * transitions become a visual chain, Storyboard cards gain real
 * status chips (Artwork/Voice/Camera/Caption/Transition/Duration),
 * Direction Style and Export Platform become one-click presets over
 * fields this Foundation already persists, Production Readiness
 * becomes a percent dashboard over the real diagnostic categories the
 * resolver already reports, and "Compile Reel" moves behind an
 * Advanced disclosure now that Export always recompiles automatically
 * (v1.18.4). No new backend capability was fabricated -- every visual
 * element traces to a real, already-existing field or endpoint; see
 * `docs/architecture/TIMELINE_CENTRIC_ANIMATION_STUDIO.md`.
 */
export default function AnimationStudio() {
  // v0.93.0 -- "scopedEntities" instead of "entities": when a Canon Summary chip's project filter is active, narrows to just that Project's ids -- a no-op otherwise.
  const { scopedEntities: entities, selectedId, selectedEntity, selectEntity } = useStudio();

  const reels = useMemo(() => resolveReels(entities), [entities]);
  const [selectedReelId, setSelectedReelId] = useState<string>(() => reels[0]?.id ?? "");
  const selectedReel = reels.find((reel) => reel.id === selectedReelId) ?? null;

  // v5.1.0 -- "Intent-Driven Navigation & One-Click Production". Until
  // this release, `selectedReelId` only ever defaulted to `reels[0]`
  // -- a cross-Studio deep link (Book Studio's "Direct the Animation"
  // action, or `reelWorkflow.ts`'s own recommendation) landed here and
  // was silently ignored, showing whichever Reel happened to sort
  // first instead of the one the producer actually came to direct.
  // Mirrors the exact `selectedId`-consuming pattern
  // `ArtworkGenerationPanel.tsx` (v1.9.2) already established: keyed
  // on `selectedId` (fires once per incoming navigation, not on every
  // unrelated `selectedEntity` change), only acts when the incoming
  // entity really is a Reel this Studio actually has, and clears the
  // selection immediately after consuming it.
  useEffect(() => {
    if (!selectedId || !selectedEntity) return;
    if (selectedEntity.type !== "Reel") return;
    if (!reels.some((reel) => reel.id === selectedEntity.id)) return;
    setSelectedReelId(selectedEntity.id);
    selectEntity(null);
  }, [selectedId, selectedEntity, reels, selectEntity]);

  const selectedReelEntity = useMemo(
    () => entities.find((entity) => entity.type === "Reel" && entity.id === selectedReelId) ?? null,
    [entities, selectedReelId],
  );
  const reelRecommendation: WorkflowRecommendation | null = selectedReelEntity
    ? resolveReelWorkflow(selectedReelEntity, entities)
    : null;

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
  // v1.18.3 -- forces a real reload of the exported <video> on every
  // export, since `output_path` is deterministic per Direction.
  const [exportVersion, setExportVersion] = useState(0);

  const [continuityReport, setContinuityReport] = useState<ReelContinuityReportResponse | null>(
    null,
  );
  const [continuityLoading, setContinuityLoading] = useState(false);
  const [continuityError, setContinuityError] = useState<string | null>(null);

  const [selectedFrameNumber, setSelectedFrameNumber] = useState<number>(1);

  // v1.19.0 -- Animatic Player playback clock. `elapsedMs` is a
  // client-side running clock (advanced by a fixed-tick timer while
  // `isPlaying`); which frame is "current" is derived from it against
  // each frame's own real `duration_ms` (`cumulativeStartMs` below) --
  // never against a fabricated fixed-length-per-frame assumption.
  const [isPlaying, setIsPlaying] = useState(false);
  const [elapsedMs, setElapsedMs] = useState(0);

  useEffect(() => {
    if (selectedDirection) {
      setDraft(selectedDirection);
    } else {
      setDraft(EMPTY_DIRECTION_STATE());
    }
    setPreviewResult(null);
    setExportResult(null);
    setActionError(null);
    setIsPlaying(false);
    setElapsedMs(0);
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

  useEffect(() => {
    if (!selectedDirection) return;
    let cancelled = false;
    previewAnimationDirection(selectedDirection.id)
      .then((result) => {
        if (!cancelled) setPreviewResult(result);
      })
      .catch(() => {
        // Silent -- the manual "Refresh Readiness" button already
        // surfaces this same failure through `actionError`.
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
    setIsPlaying(false);
    setElapsedMs(0);
  }, [selectedReelId]);

  const frameNumbers = useMemo(
    () =>
      storyboard.length > 0
        ? storyboard.map((frame) => frame.frameNumber)
        : (previewResult?.frames.map((frame) => frame.frame_number) ??
          draft.camera_plan.map((entry) => entry.frame)),
    [storyboard, previewResult, draft.camera_plan],
  );

  // v1.19.0 -- real per-frame length off `PreviewFrame.duration_ms`
  // (the compiled manifest's own timing); a frame this Reel hasn't
  // resolved a preview for yet (e.g. before the first automatic
  // readiness fetch completes) falls back to a fixed 3s so the Player
  // still has *something* to advance by -- never claimed as the real
  // export-time duration, purely a placeholder scrub speed.
  const frameDurations = useMemo(
    () =>
      frameNumbers.map((frameNumber) => {
        const previewFrame = previewResult?.frames.find((f) => f.frame_number === frameNumber);
        return previewFrame && previewFrame.duration_ms > 0 ? previewFrame.duration_ms : 3000;
      }),
    [frameNumbers, previewResult],
  );

  const cumulativeStartMs = useMemo(() => {
    let running = 0;
    return frameDurations.map((duration) => {
      const start = running;
      running += duration;
      return start;
    });
  }, [frameDurations]);

  const totalDurationMs = useMemo(
    () => frameDurations.reduce((sum, duration) => sum + duration, 0),
    [frameDurations],
  );

  useEffect(() => {
    if (!isPlaying) return;
    const tickMs = 100;
    const timer = window.setInterval(() => {
      setElapsedMs((previous) => {
        const next = previous + tickMs;
        if (next >= totalDurationMs) {
          setIsPlaying(false);
          return totalDurationMs;
        }
        return next;
      });
    }, tickMs);
    return () => window.clearInterval(timer);
  }, [isPlaying, totalDurationMs]);

  useEffect(() => {
    if (frameNumbers.length === 0) return;
    let index = 0;
    for (let i = 0; i < cumulativeStartMs.length; i += 1) {
      if (elapsedMs >= cumulativeStartMs[i]) index = i;
    }
    const frameNumber = frameNumbers[index];
    if (frameNumber !== undefined && frameNumber !== selectedFrameNumber) {
      setSelectedFrameNumber(frameNumber);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [elapsedMs, cumulativeStartMs, frameNumbers]);

  const selectedFrame =
    storyboard.find((frame) => frame.frameNumber === selectedFrameNumber) ?? storyboard[0] ?? null;

  const selectedPreviewFrame = previewResult?.frames.find(
    (frame) => frame.frame_number === selectedFrameNumber,
  );

  // v1.21.0 -- "Narration Playback". The Animatic Player advances
  // frames on a real per-frame `duration_ms` clock (v1.19.0) but never
  // played the narration those durations are timed against -- a
  // silent player when every frame chip says "Voice" reads as broken,
  // not as a deliberate choice. `narrationAudioRef` holds one real
  // `<audio>` element whose `src` is swapped to the current frame's
  // own real `mediaUrl("voice-take", voice_take_id)` -- the same
  // Canon-backed media endpoint the Take Gallery's own review player
  // already uses, never a guessed path. `narrationEnabled` mutes by
  // pausing the element (not by silencing bytes that are still
  // "playing" invisibly), so its state always matches what's audible.
  const narrationAudioRef = useRef<HTMLAudioElement | null>(null);
  const [narrationEnabled, setNarrationEnabled] = useState(true);
  const [captionsEnabled, setCaptionsEnabled] = useState(true);
  const [narrationLoading, setNarrationLoading] = useState(false);
  const [narrationError, setNarrationError] = useState(false);

  const currentFrameIndexForAudio = frameNumbers.indexOf(selectedFrameNumber);
  const selectedFrameVoiceTakeId = selectedPreviewFrame?.voice_take_id ?? null;
  const reelHasAnyVoice = (previewResult?.frames ?? []).some((frame) => !!frame.voice_take_id);

  useEffect(() => {
    const el = narrationAudioRef.current;
    if (!el) return;

    if (!narrationEnabled || !selectedFrameVoiceTakeId) {
      el.pause();
      return;
    }

    if (el.dataset.takeId !== selectedFrameVoiceTakeId) {
      // New frame (or narration just re-enabled onto a new frame) --
      // load this take's own audio fresh from the start.
      el.dataset.takeId = selectedFrameVoiceTakeId;
      el.src = mediaUrl("voice-take", selectedFrameVoiceTakeId);
      el.currentTime = 0;
      setNarrationError(false);
    } else {
      // Same take, but Play/Pause or the Narration toggle changed --
      // resync to roughly where the visual clock already is (e.g.
      // after narration was muted mid-frame and re-enabled) rather
      // than leaving it at wherever it was paused. A >1.5s gap is
      // treated as "needs resync"; smaller drift is left alone so the
      // audio element's own clock isn't fought every render.
      const frameStartMs = cumulativeStartMs[currentFrameIndexForAudio] ?? 0;
      const offsetS = Math.max(0, (elapsedMs - frameStartMs) / 1000);
      if (Math.abs(el.currentTime - offsetS) > 1.5) {
        el.currentTime = offsetS;
      }
    }

    if (isPlaying) {
      el.play().catch(() => {
        // Autoplay can still be blocked by the browser even after a
        // user gesture on a different element -- fail silently. The
        // visual player keeps advancing on its own real-duration
        // clock either way; `narrationError` (set by the element's
        // own `onError`) is the signal for genuine load failures.
      });
    } else {
      el.pause();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedFrameVoiceTakeId, isPlaying, narrationEnabled]);

  const characterCards = useMemo<CharacterContinuityCard[]>(
    () => buildCharacterContinuityCards(continuityReport?.pages ?? [], storyboard),
    [continuityReport, storyboard],
  );

  const readinessCats = useMemo(
    () => readinessCategories(previewResult?.readiness, continuityReport?.status),
    [previewResult, continuityReport],
  );
  const readiness = readinessSummary(readinessCats);

  // v1.23.0 -- "Story-Aware Director's Assistant". Real per-frame
  // narrative signals (narrative_beat/participants/concepts, already
  // authored on each Scene) -- the single computation both the
  // Director's Assistant notes below and the Camera editor's Story
  // Context strip read, so they can never disagree.
  const storyBeatContexts = useMemo(
    () => buildStoryBeatContexts(storyboard, entities),
    [storyboard, entities],
  );

  // v1.20.0 -- "Director's Notes" (renamed "Director's Assistant" in
  // v1.23.0). Rule-based, over real already-resolved data only -- see
  // buildDirectorNotes()'s own docstring for why there is deliberately
  // no confidence score here.
  const directorNotes = useMemo(
    () =>
      buildDirectorNotes({
        storyboard,
        previewFrames: previewResult?.frames ?? [],
        draft,
        continuityPages: continuityReport?.pages ?? [],
        storyBeatContexts,
      }),
    [storyboard, previewResult, draft, continuityReport, storyBeatContexts],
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

  function jumpToFrame(frameNumber: number | undefined) {
    if (frameNumber === undefined) return;
    setIsPlaying(false);
    const index = frameNumbers.indexOf(frameNumber);
    setElapsedMs(index >= 0 ? cumulativeStartMs[index] : 0);
    setSelectedFrameNumber(frameNumber);
  }

  function togglePlay() {
    if (frameNumbers.length === 0) return;
    if (isPlaying) {
      setIsPlaying(false);
      return;
    }
    if (elapsedMs >= totalDurationMs) {
      setElapsedMs(0);
    }
    setIsPlaying(true);
  }

  function applyPreset(preset: DirectionPreset) {
    setDraft((prev) => ({
      ...prev,
      camera_plan: frameNumbers.map((frame) => ({
        frame,
        mode: preset.cameraMode,
        zoom: preset.zoom,
      })),
      export_defaults: {
        ...prev.export_defaults,
        transition_type: preset.transitionType,
        transition_s: preset.transitionS,
      },
      caption: {
        ...prev.caption,
        position: preset.captionPosition,
        fade_s: preset.captionFadeS,
      },
    }));
  }

  function applyExportPreset(preset: ExportPlatformPreset) {
    setDraft((prev) => ({
      ...prev,
      export_defaults: {
        ...prev.export_defaults,
        width: preset.width,
        height: preset.height,
        fps: preset.fps,
      },
    }));
  }

  function frameChips(frame: StoryboardFrame): Array<{ label: string; tone: BadgeTone }> {
    const previewFrame = previewResult?.frames.find((f) => f.frame_number === frame.frameNumber);
    const hasCustomCamera = draft.camera_plan.some((entry) => entry.frame === frame.frameNumber);
    const isLastFrame = frame.frameNumber === frameNumbers[frameNumbers.length - 1];
    const hasTransitionOverride = draft.transition_plan.some(
      (entry) => entry.after_frame === frame.frameNumber,
    );
    const chips: Array<{ label: string; tone: BadgeTone }> = [
      { label: frame.artworkReady ? "Artwork" : "Artwork pending", tone: frame.artworkReady ? "success" : "neutral" },
      { label: frame.voicePresent ? "Voice" : "No voice", tone: frame.voicePresent ? "success" : "neutral" },
      { label: hasCustomCamera ? "Custom camera" : "Default camera", tone: hasCustomCamera ? "success" : "neutral" },
      { label: previewFrame?.caption_text ? "Caption" : "No caption", tone: previewFrame?.caption_text ? "success" : "neutral" },
      { label: previewFrame?.duration_source === "voice" ? "Voice-timed" : "Default length", tone: previewFrame?.duration_source === "voice" ? "success" : "neutral" },
    ];
    if (!isLastFrame) {
      chips.push({
        label: hasTransitionOverride ? "Custom transition" : "Default transition",
        tone: hasTransitionOverride ? "success" : "neutral",
      });
    }
    return chips;
  }

  const selectedCameraEntry = draft.camera_plan.find((entry) => entry.frame === selectedFrameNumber);
  const selectedStoryBeatContext: StoryBeatContext | null =
    storyBeatContexts.get(selectedFrameNumber) ?? null;
  const effectiveCameraMode =
    selectedPreviewFrame?.camera_mode ?? selectedCameraEntry?.mode ?? "static";

  const selectedFrameIndex = frameNumbers.indexOf(selectedFrameNumber);
  const prevFrameNumber = selectedFrameIndex > 0 ? frameNumbers[selectedFrameIndex - 1] : undefined;
  const nextFrameNumber =
    selectedFrameIndex >= 0 && selectedFrameIndex < frameNumbers.length - 1
      ? frameNumbers[selectedFrameIndex + 1]
      : undefined;

  const transitionJoins = frameNumbers.slice(0, -1).map((after, index) => {
    const to = frameNumbers[index + 1];
    const entry = draft.transition_plan.find((e) => e.after_frame === after);
    return {
      after,
      to,
      entry,
      effectiveType: entry?.type ?? previewResult?.transition_type ?? "fade",
      effectiveS: entry?.duration_s ?? previewResult?.transition_s ?? 0.5,
    };
  });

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

      {reelRecommendation && (
        <WhatsNextCard
          recommendation={reelRecommendation}
          onExecute={(rec) => {
            // Same-Studio recommendation: the "deep link" is already
            // where the producer is standing (this Reel is already
            // selected -- the v5.1.0 fix above made sure of that), so
            // executing it scrolls/focuses the real control that
            // performs the action instead of navigating nowhere.
            if (rec.actionId === "reel.animate") {
              document.getElementById("animation-new-direction-name")?.focus();
              document
                .getElementById("animation-new-direction-name")
                ?.scrollIntoView({ behavior: "smooth", block: "center" });
            } else {
              document
                .getElementById("animation-direction-list")
                ?.scrollIntoView({ behavior: "smooth", block: "center" });
            }
          }}
        />
      )}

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

      {/* v1.19.0 -- "Timeline-Centric Redesign". The Animatic Player:
          Storyboard and frame-by-frame Preview merged into one
          dominant surface, with real Play/Pause driven by each
          frame's own real duration_ms. */}
      <Card className="numeria-animation-player">
        <div className="numeria-animation-player-header">
          <h2>Animatic Player</h2>
          {totalDurationMs > 0 && (
            <span className="numeria-animation-player-timecode">
              {formatTimecode(elapsedMs)} / {formatTimecode(totalDurationMs)}
            </span>
          )}
        </div>

        {storyboard.length === 0 ? (
          <StatusMessage tone="info">
            This Reel's Book has no composed pages yet -- nothing to
            play until Book Studio has at least one ready page.
          </StatusMessage>
        ) : (
          <>
            <div className="numeria-animation-player-stage">
              {selectedFrame?.artworkTakeId ? (
                <img src={mediaUrl("artwork-take", selectedFrame.artworkTakeId)} alt="" />
              ) : (
                <span className="numeria-animation-storyboard-frame-placeholder">{"\u{1F5BC}"}</span>
              )}
              <MotionPathOverlay mode={effectiveCameraMode} />
              {captionsEnabled &&
                selectedPreviewFrame?.caption_text &&
                selectedPreviewFrame.caption_position !== "hidden" && (
                  // v1.22.0 -- "Caption Safe Zone". `caption_position`
                  // here is the backend's already-resolved, per-frame
                  // effective position (`_resolve_caption_position()`,
                  // the exact same helper a real MP4 export calls) --
                  // never recomputed client-side, so this preview box
                  // can't show a placement a real export wouldn't
                  // produce. See AnimationStudio.css for the
                  // `--top`/`--bottom`/`--middle`/`--bottom-safe`
                  // position variants.
                  <span
                    className={`numeria-animation-player-caption numeria-animation-player-caption--${selectedPreviewFrame.caption_position}`}
                  >
                    {selectedPreviewFrame.caption_text}
                  </span>
                )}
              {/* v1.21.0 -- real narration audio, not a video element:
                  the Player still sequences real still images on a
                  real duration_ms clock (v1.19.0's own "not decoded
                  video" limitation stands), this just adds the real
                  audio track that clock was always timed against. */}
              <audio
                ref={narrationAudioRef}
                onWaiting={() => setNarrationLoading(true)}
                onCanPlay={() => setNarrationLoading(false)}
                onPlaying={() => setNarrationLoading(false)}
                onError={() => {
                  setNarrationLoading(false);
                  setNarrationError(true);
                }}
                style={{ display: "none" }}
              />
            </div>

            {isPlaying && narrationEnabled && selectedFrameVoiceTakeId && narrationLoading && (
              <StatusMessage tone="info">{"\u{1F507} Loading narration..."}</StatusMessage>
            )}
            {narrationError && (
              <StatusMessage tone="warning">
                {"\u{1F507} Narration failed to load for this frame's voice take."}
              </StatusMessage>
            )}
            {previewResult && storyboard.length > 0 && !reelHasAnyVoice && (
              <StatusMessage tone="warning">
                {"\u{1F507} Narration unavailable -- this Reel has no published voice takes yet."}
              </StatusMessage>
            )}
            {previewResult &&
              reelHasAnyVoice &&
              !selectedFrameVoiceTakeId &&
              narrationEnabled && (
                <StatusMessage tone="info">
                  {"\u{1F507} No narration for this specific frame (using its default timing)."}
                </StatusMessage>
              )}

            <div className="numeria-animation-player-transport">
              <Button
                variant="secondary"
                disabled={prevFrameNumber === undefined}
                onClick={() => jumpToFrame(prevFrameNumber)}
              >
                {"⏮"}
              </Button>
              <Button onClick={togglePlay}>
                {isPlaying ? "⏸ Pause" : "▶ Play"}
              </Button>
              <Button
                variant="secondary"
                disabled={nextFrameNumber === undefined}
                onClick={() => jumpToFrame(nextFrameNumber)}
              >
                {"⏭"}
              </Button>
              <span className="numeria-animation-player-label">
                Frame {selectedFrame?.frameNumber ?? "-"} of {storyboard.length}
                {selectedFrame ? ` -- ${selectedFrame.sceneName}` : ""}
              </span>
              {/* v1.21.0 -- independent audio-layer controls. Music
                  has no checkbox: this pass plays real narration
                  audio through the existing `voice-take` media
                  endpoint, but there is no equivalent servable media
                  type for an arbitrary `music.path` file yet (see
                  `media_service.py`'s own "never accepts a file path
                  from the caller" design boundary) and no real music
                  asset in this Foundation to prove playback against --
                  so Music stays a real status readout (configured or
                  not, from the same `music_path`/readiness data
                  Director's Notes already uses), not a toggle wired to
                  nothing. */}
              <label className="numeria-animation-player-audio-toggle">
                <input
                  type="checkbox"
                  checked={narrationEnabled}
                  onChange={(event) => setNarrationEnabled(event.target.checked)}
                />
                {narrationEnabled ? "\u{1F50A}" : "\u{1F507}"} Narration
              </label>
              <label className="numeria-animation-player-audio-toggle">
                <input
                  type="checkbox"
                  checked={captionsEnabled}
                  onChange={(event) => setCaptionsEnabled(event.target.checked)}
                />
                {"\u{1F4AC}"} Captions
              </label>
              <span
                className="numeria-animation-player-audio-status"
                title={
                  previewResult?.music_path
                    ? "Music track configured -- mixed into the exported MP4, not played in this preview."
                    : "No music track configured for this direction."
                }
              >
                {previewResult?.music_path ? "♪" : "\u{1F507}"} Music
              </span>
            </div>

            {/* v1.20.0 -- "Director Timeline". Replaces the flat
                thumbnail filmstrip with a horizontal track whose
                segment widths are proportional to each frame's own
                real `duration_ms` (the same value driving playback
                above) -- edit a scene by clicking its segment
                directly, rather than scrolling a long list of cards.
                Intro/Outro get fixed-width markers (this Foundation
                has no per-title-card duration surfaced to the client
                to size them proportionally, so their width is
                deliberately not claimed as duration-accurate). The
                currently active segment is highlighted, with a subtle
                pulse while playing -- no separate playhead line is
                drawn, since a flex-grow layout with a min-width floor
                can't guarantee pixel-accurate proportional placement
                for very short frames; the active-segment highlight is
                always exactly correct because it's driven by the same
                `selectedFrameNumber` the playback clock already
                derives. */}
            <div className="numeria-animation-timeline">
              <div className="numeria-animation-timeline-track">
                {draft.title_cards.intro_title && (
                  <div className="numeria-animation-timeline-fixed-segment" title="Intro title card">
                    {"\u{1F3AC}"} Intro
                  </div>
                )}
                {storyboard.map((frame, index) => {
                  const previewFrame = previewResult?.frames.find(
                    (f) => f.frame_number === frame.frameNumber,
                  );
                  const cameraEntry = draft.camera_plan.find((e) => e.frame === frame.frameNumber);
                  const effectiveMode = cameraEntry?.mode ?? previewFrame?.camera_mode ?? "static";
                  const join = transitionJoins.find((j) => j.after === frame.frameNumber);
                  return (
                    <div key={frame.pageId} className="numeria-animation-timeline-segment-group">
                      <button
                        type="button"
                        className={
                          frame.frameNumber === selectedFrameNumber
                            ? "numeria-animation-timeline-segment is-active" +
                              (isPlaying ? " is-playing" : "")
                            : "numeria-animation-timeline-segment"
                        }
                        style={{ flexGrow: frameDurations[index] || 1 }}
                        onClick={() => jumpToFrame(frame.frameNumber)}
                        title={`${frame.sceneName} -- ${formatTimecode(frameDurations[index] || 0)}`}
                      >
                        <span className="numeria-animation-timeline-segment-thumb">
                          {frame.artworkTakeId ? (
                            <img src={mediaUrl("artwork-take", frame.artworkTakeId)} alt="" />
                          ) : (
                            <span className="numeria-animation-storyboard-frame-placeholder">
                              {"\u{1F5BC}"}
                            </span>
                          )}
                        </span>
                        <span className="numeria-animation-timeline-segment-meta">
                          <span className="numeria-animation-timeline-segment-number">
                            {frame.frameNumber}
                          </span>
                          <span className="numeria-animation-timeline-segment-icon" aria-hidden="true">
                            {CAMERA_MODE_META[effectiveMode]?.icon ?? ""}
                          </span>
                          {previewFrame?.caption_text && (
                            <span
                              className="numeria-animation-timeline-segment-caption-dot"
                              aria-hidden="true"
                              title="Has caption"
                            />
                          )}
                          {frame.continuityStatus && frame.continuityStatus !== "skipped" && (
                            <span
                              className={`numeria-animation-timeline-segment-continuity-dot is-${continuityTone(frame.continuityStatus)}`}
                              aria-hidden="true"
                              title={`Continuity: ${frame.continuityStatus}`}
                            />
                          )}
                        </span>
                      </button>
                      {index < storyboard.length - 1 && (
                        <span
                          className="numeria-animation-timeline-transition-dot"
                          aria-hidden="true"
                          title={
                            join
                              ? `${TRANSITION_TYPE_META[join.effectiveType]?.label ?? join.effectiveType} transition`
                              : "Default transition"
                          }
                        >
                          {TRANSITION_TYPE_META[join?.effectiveType ?? "fade"]?.icon ?? "\u2192"}
                        </span>
                      )}
                    </div>
                  );
                })}
                {draft.title_cards.outro_title && (
                  <div className="numeria-animation-timeline-fixed-segment" title="Outro title card">
                    {"\u{1F3AC}"} Outro
                  </div>
                )}
              </div>
              <p className="numeria-animation-timeline-caption">
                Segment width reflects each scene's real length (voice-timed
                where narration exists, a default length otherwise). Click a
                segment to select it below.
              </p>
              {selectedFrame && (
                <div className="numeria-animation-timeline-selected-chips">
                  <span className="numeria-animation-timeline-selected-label">
                    Frame {selectedFrame.frameNumber}:
                  </span>
                  {frameChips(selectedFrame).map((chip) => (
                    <Badge key={chip.label} tone={chip.tone}>
                      {chip.label}
                    </Badge>
                  ))}
                  {selectedFrame.continuityStatus && selectedFrame.continuityStatus !== "skipped" && (
                    <Badge tone={continuityTone(selectedFrame.continuityStatus)}>
                      {selectedFrame.continuityStatus}
                    </Badge>
                  )}
                </div>
              )}
            </div>
          </>
        )}
      </Card>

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

          <ul id="animation-direction-list" className="numeria-animation-direction-list">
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
              id="animation-new-direction-name"
              type="text"
              placeholder="New direction name (optional)"
              value={creatingName}
              onChange={(event) => setCreatingName(event.target.value)}
            />
            <Button requires="canon.write" onClick={handleCreateDirection} disabled={busy === "create"}>
              {busy === "create" ? "Creating..." : "+ New Direction"}
            </Button>
          </div>

          {/* v1.19.0 -- Export always recompiles the Reel first
              (v1.18.4), so a manual compile is no longer part of the
              everyday flow -- kept here, collapsed, for producers who
              want to inspect a compile result in isolation. */}
          <details className="numeria-animation-advanced">
            <summary>Advanced</summary>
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
            <p className="numeria-animation-hint">
              Exporting a Direction already recompiles this Reel
              automatically -- this is only for inspecting a compile
              result on its own.
            </p>
          </details>
        </Card>

        {selectedDirection ? (
          <div className="numeria-animation-inspector">
            <Card className="numeria-animation-readiness-panel">
              <h2>Production Readiness</h2>
              {readiness ? (
                <div className="numeria-animation-readiness-dashboard">
                  <div className="numeria-animation-readiness-percent">
                    <div className="numeria-animation-readiness-bar">
                      <div
                        className="numeria-animation-readiness-bar-fill"
                        style={{ width: `${readiness.percent}%` }}
                      />
                    </div>
                    <span className="numeria-animation-readiness-percent-label">
                      {readiness.percent}% ({readiness.passing}/{readiness.total})
                    </span>
                  </div>
                  <ul className="numeria-animation-readiness-categories">
                    {readinessCats.map((category: ReadinessCategory) => (
                      <li key={category.label} className={`is-${category.status}`} title={category.detail}>
                        <span className="numeria-animation-readiness-category-icon">
                          {readinessStatusIcon(category.status)}
                        </span>
                        {category.label}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : (
                <StatusMessage tone="info">Checking readiness...</StatusMessage>
              )}
              {previewResult && (
                <details className="numeria-animation-advanced">
                  <summary>View all diagnostics</summary>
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
                </details>
              )}
            </Card>

            <Card>
              <h2>Director's Assistant</h2>
              <p className="numeria-animation-hint">
                A production checklist over this direction's real, already-
                resolved data -- Scene timing and continuity, plus (v1.23.0)
                the Book/Character/Concept story graph this Foundation
                already governs. Not an AI suggestion engine, so there is no
                confidence score -- every note names the one real fact it
                traces to. Only the zoom notes have a one-click Apply;
                everything else is worth a manual look.
              </p>
              {directorNotes.length === 0 ? (
                <p className="numeria-animation-hint">No notes right now -- nothing stood out.</p>
              ) : (
                <ul className="numeria-animation-director-notes">
                  {directorNotes.map((note: DirectorNote) => (
                    <li key={note.id} className="numeria-animation-director-note">
                      <div className="numeria-animation-director-note-body">
                        <span className="numeria-animation-director-note-message">{note.message}</span>
                        {note.reason && (
                          <span className="numeria-animation-director-note-reason">Why: {note.reason}</span>
                        )}
                      </div>
                      {note.applyFrame !== undefined && note.applyMode && (
                        <Button
                          variant="secondary"
                          onClick={() =>
                            upsertCameraEntry({
                              frame: note.applyFrame as number,
                              mode: note.applyMode as string,
                              zoom: note.applyZoom,
                            })
                          }
                        >
                          Apply
                        </Button>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            <Card>
              <h2>Direction Style</h2>
              <p className="numeria-animation-hint">
                One-click camera, transition, and caption defaults for
                every frame -- fine-tune any individual frame below
                afterward. Applies to the draft; click Save Direction
                to keep it.
              </p>
              <div className="numeria-animation-preset-row">
                {DIRECTION_PRESETS.map((preset) => (
                  <button
                    key={preset.id}
                    type="button"
                    className="numeria-animation-preset-card"
                    onClick={() => applyPreset(preset)}
                  >
                    <strong>{preset.name}</strong>
                    <span>{preset.description}</span>
                  </button>
                ))}
              </div>
            </Card>

            <Card>
              <h2>Camera -- Frame {selectedFrameNumber}</h2>
              <p className="numeria-animation-hint">
                Editing the camera for whichever frame is selected in
                the Animatic Player above. A frame with no entry uses
                the global default (static).
              </p>
              {selectedStoryBeatContext &&
                (selectedStoryBeatContext.narrativeBeatLabel ||
                  selectedStoryBeatContext.firstAppearanceNames.length > 0 ||
                  selectedStoryBeatContext.introducedConceptNames.length > 0) && (
                  <div className="numeria-animation-story-context">
                    {selectedStoryBeatContext.narrativeBeatLabel && (
                      <Badge
                        tone={selectedStoryBeatContext.importance === "critical" ? "warning" : "neutral"}
                      >
                        {selectedStoryBeatContext.narrativeBeatLabel} beat
                        {selectedStoryBeatContext.importance === "critical" ? " -- critical" : ""}
                      </Badge>
                    )}
                    {selectedStoryBeatContext.firstAppearanceNames.length > 0 && (
                      <span className="numeria-animation-story-context-line">
                        First appearance: {selectedStoryBeatContext.firstAppearanceNames.join(", ")}
                      </span>
                    )}
                    {selectedStoryBeatContext.introducedConceptNames.length > 0 && (
                      <span className="numeria-animation-story-context-line">
                        Introduces: {selectedStoryBeatContext.introducedConceptNames.join(", ")}
                      </span>
                    )}
                  </div>
                )}
              <div className="numeria-animation-camera-icon-row">
                <button
                  type="button"
                  className={
                    !selectedCameraEntry
                      ? "numeria-animation-camera-icon-button is-active"
                      : "numeria-animation-camera-icon-button"
                  }
                  onClick={() => removeCameraEntry(selectedFrameNumber)}
                >
                  <span className="numeria-animation-camera-icon-glyph">{"⭘"}</span>
                  <span>Default</span>
                </button>
                {CAMERA_MODES.map((mode) => (
                  <button
                    key={mode}
                    type="button"
                    className={
                      selectedCameraEntry?.mode === mode
                        ? "numeria-animation-camera-icon-button is-active"
                        : "numeria-animation-camera-icon-button"
                    }
                    onClick={() =>
                      upsertCameraEntry({
                        frame: selectedFrameNumber,
                        mode,
                        zoom: selectedCameraEntry?.zoom,
                      })
                    }
                  >
                    <span className="numeria-animation-camera-icon-glyph">
                      {CAMERA_MODE_META[mode]?.icon ?? mode}
                    </span>
                    <span>{CAMERA_MODE_META[mode]?.label ?? mode}</span>
                  </button>
                ))}
              </div>

              {selectedCameraEntry && selectedCameraEntry.mode !== "static" && (
                <label className="numeria-animation-camera-zoom">
                  Zoom
                  <input
                    type="range"
                    min={1}
                    max={3}
                    step={0.05}
                    value={selectedCameraEntry.zoom ?? 1}
                    onChange={(event) =>
                      upsertCameraEntry({ ...selectedCameraEntry, zoom: Number(event.target.value) })
                    }
                  />
                  <span>{(selectedCameraEntry.zoom ?? 1).toFixed(2)}x</span>
                </label>
              )}
            </Card>

            <Card>
              <h2>Transitions</h2>
              <p className="numeria-animation-hint">
                Per-scene-join transition override -- applies to the join
                right after that frame number. A join with no override
                uses the global default below.
              </p>

              {transitionJoins.length === 0 ? (
                <p className="numeria-animation-continuity-empty">
                  Need at least two frames to have a join to configure.
                </p>
              ) : (
                <div className="numeria-animation-transition-chain">
                  {transitionJoins.map((join) => (
                    <div key={join.after} className="numeria-animation-transition-join">
                      <span className="numeria-animation-transition-frame">Frame {join.after}</span>
                      <div className="numeria-animation-transition-link">
                        <span className="numeria-animation-transition-icon" aria-hidden="true">
                          {TRANSITION_TYPE_META[join.effectiveType]?.icon ?? "→"}
                        </span>
                        <select
                          value={join.effectiveType}
                          onChange={(event) =>
                            upsertTransitionEntry({
                              after_frame: join.after,
                              type: event.target.value,
                              duration_s: join.effectiveS,
                            })
                          }
                        >
                          {TRANSITION_TYPES.map((type) => (
                            <option key={type} value={type}>
                              {TRANSITION_TYPE_META[type]?.label ?? type}
                            </option>
                          ))}
                        </select>
                        <input
                          type="number"
                          step="0.1"
                          min={0}
                          value={join.effectiveS}
                          onChange={(event) =>
                            upsertTransitionEntry({
                              after_frame: join.after,
                              type: join.effectiveType,
                              duration_s: Number(event.target.value),
                            })
                          }
                        />
                        <span className="numeria-animation-transition-unit">s</span>
                        {join.entry && (
                          <button
                            type="button"
                            className="numeria-animation-remove-row"
                            onClick={() => removeTransitionEntry(join.after)}
                          >
                            Reset
                          </button>
                        )}
                      </div>
                      <span className="numeria-animation-transition-frame">Frame {join.to}</span>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            <Card>
              <h2>Captions &amp; Music</h2>
              <div className="numeria-animation-form-grid">
                <FormField label="Caption position">
                  {/* v1.22.0 -- "Caption Safe Zone". Default fallback
                      changed from "bottom" to "bottom-safe", matching
                      `animation.resolver`'s own new code-level default
                      for a Direction that omits `caption.position`
                      entirely -- this <select> just reflects what the
                      backend will actually resolve, never guesses
                      differently from it. */}
                  <select
                    value={draft.caption.position ?? "bottom-safe"}
                    onChange={(event) =>
                      setDraft((prev) => ({
                        ...prev,
                        caption: { ...prev.caption, position: event.target.value },
                      }))
                    }
                  >
                    {CAPTION_POSITIONS.map((position) => (
                      <option key={position} value={position}>
                        {CAPTION_POSITION_LABELS[position]}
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
              <p className="numeria-animation-hint">
                Pick a platform preset, or open Advanced for exact
                resolution/frame-rate/encoder control.
              </p>

              <div className="numeria-animation-preset-row">
                {EXPORT_PLATFORM_PRESETS.map((preset) => (
                  <button
                    key={preset.id}
                    type="button"
                    className="numeria-animation-preset-card"
                    onClick={() => applyExportPreset(preset)}
                  >
                    <strong>{preset.name}</strong>
                    <span>{preset.description}</span>
                  </button>
                ))}
              </div>

              <details className="numeria-animation-advanced">
                <summary>Advanced (resolution, frame rate, encoder)</summary>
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
                  <FormField label="Quality (CRF, lower = higher quality)">
                    <input
                      type="number"
                      min={0}
                      max={51}
                      placeholder="23"
                      value={draft.export_defaults.crf ?? ""}
                      onChange={(event) =>
                        setDraft((prev) => ({
                          ...prev,
                          export_defaults: {
                            ...prev.export_defaults,
                            crf: event.target.value === "" ? undefined : Number(event.target.value),
                          },
                        }))
                      }
                    />
                  </FormField>
                </div>
              </details>

              <div className="numeria-animation-actions-row">
                <Button requires="canon.write" onClick={handleSave} disabled={busy === "save"}>
                  {busy === "save" ? "Saving..." : "Save Direction"}
                </Button>
                <Button variant="secondary" onClick={handlePreview} disabled={busy === "preview"}>
                  {busy === "preview" ? "Resolving..." : "Refresh Readiness"}
                </Button>
                <Button
                  onClick={handleExport}
                  disabled={busy === "export" || (previewResult ? !previewResult.ready : false)}
                >
                  {busy === "export" ? "Exporting..." : "Export Movie"}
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
