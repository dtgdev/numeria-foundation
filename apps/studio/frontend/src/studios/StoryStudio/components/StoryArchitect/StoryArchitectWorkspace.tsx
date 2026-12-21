import { useEffect, useMemo, useState } from "react";

import type { CanonEntity } from "../../../../api";
import {
  generateStoryBlueprint,
  validateStoryBlueprint,
} from "../../../../api/storyArchitect";
import type { StoryBlueprintPublishRequest } from "../../../../api/storyArchitect";
import DraftStatus from "../../../../drafts/DraftStatus";
import { useDraftLane } from "../../../../drafts/useDraftLane";
import type {
  StoryArchitectSceneDraft,
  StoryBlueprintDraftResponse,
  StoryBlueprintPublishResult,
} from "../../../../api/storyArchitect";

import { Badge, Button, Card, FormField, StatusMessage, TextArea, TextInput } from "../../../../components/ui";

import {
  addScene,
  buildPublishScenes,
  computeBlueprintHealth,
  computeBlueprintProgress,
  computeCoPilotNotes,
  computeDirectorSuggestions,
  computeInitialSceneStage,
  computeSceneCompleteness,
  computeSpeakingRoles,
  computeStoryboardStageSummary,
  duplicateScene,
  listHeroOptions,
  listLocationOptions,
  mergeScenes,
  removeScene,
  reorderScenes,
  resolveGradeBandName,
  splitScene,
  updateScene,
} from "../../storyArchitectProfile";
import type { SceneLifecycleStage } from "../../storyArchitectProfile";

import { hasVisionDrifted, pushAlignmentHistory } from "./blueprintAlignment";
import type { AlignmentHistoryEntry, VisionSnapshot } from "./blueprintAlignment";

import {
  buildJourneySteps,
  computeBookProgress,
  countApprovedScenes,
  qualityBandForHealthPercent,
} from "./storyJourney";

import BlueprintAlignmentBanner from "./components/BlueprintAlignmentBanner/BlueprintAlignmentBanner";
import BlueprintProgress from "./components/BlueprintProgress/BlueprintProgress";
import BookCompletionCelebration from "./components/BookCompletionCelebration/BookCompletionCelebration";
import EducationalJourney from "./components/EducationalJourney/EducationalJourney";
import SceneCard from "./components/SceneCard/SceneCard";
import SceneImpactReview from "./components/SceneImpactReview/SceneImpactReview";
import StoryArcRibbon from "./components/StoryArcRibbon/StoryArcRibbon";
import StoryboardFilmstrip from "./components/StoryboardFilmstrip/StoryboardFilmstrip";
import StoryPreview from "./components/StoryPreview/StoryPreview";
import StoryReviewStudio from "./components/StoryReviewStudio/StoryReviewStudio";
import WriteHeroCompanion from "./components/WriteHeroCompanion/WriteHeroCompanion";
import BookSummaryCoPilot from "./components/BookSummaryCoPilot/BookSummaryCoPilot";
import StoryDnaRibbon from "./components/StoryDnaRibbon/StoryDnaRibbon";
import { scenesNeedingFirstDraft } from "./storyReview";

import "./StoryArchitectWorkspace.css";

interface StoryArchitectWorkspaceProps {
  entities: CanonEntity[];
  initialHeroId?: string | null;
  /** v4.14.0 -- "Story Mission Control". The free-text idea an author
   * typed into the new Stories landing page's "Describe your idea"
   * box before choosing "Build with AI" -- prefills the Vision
   * stage's brief field so that text isn't lost, but every field
   * (including this one) stays fully editable; nothing is written to
   * Canon until Approve & Publish, same as always. */
  initialBrief?: string | null;
  onClose: () => void;
  onPublished: (
    result: StoryBlueprintPublishResult,
    heroEntity: CanonEntity | null,
    title: string,
  ) => void;
}

type Stage = "vision" | "blueprint" | "review-studio" | "publishing";

/** Studio Draft Lane: the workspace's lasting state, saved as one draft
 * (one draft, one transaction for the whole batch). At promotion the
 * publish request's fields are added at the top level. */
interface ArchitectSnapshot {
  stage: Exclude<Stage, "publishing">;
  brief: string;
  heroId: string;
  blueprintProposal: StoryBlueprintDraftResponse | null;
  title: string;
  summary: string;
  learningGoal: string;
  targetAgeMin: number;
  targetAgeMax: number;
  resolvedHeroId: string;
  resolvedHeroName: string;
  primaryConceptId: string;
  primaryConceptName: string;
  rationale: string;
  scenes: StoryArchitectSceneDraft[];
  activeIndex: number | null;
  reviewDraftVersion: number;
  sceneStageOverrides: Record<number, SceneLifecycleStage>;
  lastAlignedVision: VisionSnapshot | null;
  alignmentHistory: AlignmentHistoryEntry[];
}

type ArchitectDraftContent = Partial<StoryBlueprintPublishRequest> & { _ui: ArchitectSnapshot };

// v4.13.1 -- must match `StoryBlueprintDraftRequest.brief`'s
// `max_length` in `app/models/story_architect.py` (backend previously
// capped this at 2000, too small for a pasted multi-paragraph vision
// -- raised to 8000 alongside this frontend guard/counter).
const BRIEF_MAX_LENGTH = 8000;

/** v4.8.0 -- "AI Story Architect". The Story Development Pipeline's
 * first stage: Idea -> AI Story Architect -> Book Blueprint -> Scene
 * Breakdown, all inside one workspace, before a single Scene entity
 * exists. Consolidates the PRD's Task 2 ("Story Vision" grounding)
 * and Task 3 ("AI Story Blueprint") into one AI call rather than two
 * round trips -- `generateStoryBlueprint()`'s response already
 * carries both the resolved grounding (real Hero/Concept IDs) and
 * the proposed blueprint atomically, so a second call would only add
 * latency without adding honesty. Every field below remains editable
 * (Task 3/4), nothing is written to Canon until "Approve Blueprint &
 * Create Story" (Task 11).
 *
 * v4.10.0 -- "Visual Story Blueprint". The Scene Outline became a
 * vertical stack of calm `SceneCard`s (Overview by default, Edit on
 * demand), navigated by a `StoryFlowRail`.
 *
 * v4.10.1 -- "Living Storyboard". Superseded the vertical stack with a
 * film-production-board layout: a `StoryboardFilmstrip` of scene
 * thumbnails across the top (replaces `StoryFlowRail`, now retired),
 * a `StoryArcRibbon` (real per-scene emotion progression) and an
 * enhanced `EducationalJourney` (per-scene ticks) beneath it, and a
 * single large `SceneCard` "canvas" showing only the active scene --
 * `activeIndex`/`canvasEditing` replace v4.10.0's `expandedIndex`,
 * since there is now only ever one Scene Card on screen at a time
 * (Focus Mode dimming is no longer needed and was removed). Every
 * mutation still flows through the same `storyArchitectProfile.ts`
 * helpers, and `handleGenerate()`/`handleApprove()` are untouched.
 *
 * v4.11.0 -- "Architect as Primary Workspace". Adds `sceneStageOverrides`
 * (per-scene Blueprint/Write/Review/Approved state, index-keyed like
 * `activeIndex` already was) so the whole Vision -> Blueprint -> Write
 * -> Review -> Approve -> Publish flow happens without leaving this
 * workspace. `handleApprove()`/"Approve Blueprint & Create Story" are
 * still completely unchanged -- per-scene Approved status is a soft
 * writing-progress signal only, never a publish gate.
 *
 * v4.11.2 -- "Living Writing Experience". Adds a second axis on top of
 * per-scene stage: `layoutMode` ("storyboard" | "focus"). Blueprint
 * stays the full Storyboard (Filmstrip/Ribbon/Journey/Grounded-In/
 * Book-Blueprint/Progress/Co-Pilot-Notes, unchanged); Write/Review/
 * Approved default to Focus, which hides all of that chrome and
 * renders only a compact header (`WriteHeroCompanion` + "Back to
 * Storyboard") plus a widened `SceneCard` so the manuscript textarea
 * genuinely dominates the screen. `manualLayoutOverride` lets an
 * author step out of that automatic mapping in either direction
 * without changing the scene's real lifecycle stage, and resets
 * whenever they pick a different scene or explicitly change stage. */
export default function StoryArchitectWorkspace({
  entities,
  initialHeroId,
  initialBrief,
  onClose,
  onPublished,
}: StoryArchitectWorkspaceProps) {
  const [stage, setStage] = useState<Stage>("vision");
  const [brief, setBrief] = useState(initialBrief ?? "");
  const [heroId, setHeroId] = useState(initialHeroId ?? "");
  const [generating, setGenerating] = useState(false);
  const [generateError, setGenerateError] = useState("");

  // v4.16.1 -- "Review Before Building". `handleGenerate()` used to
  // apply the AI's proposal straight into live state and jump to the
  // Storyboard in the same tick -- an author who'd just typed a brief
  // had no moment to actually look at what the AI proposed before
  // being swept into the full editing workspace. The proposal now
  // lands here first, stage stays "vision", and nothing is committed
  // until `handleAcceptBlueprintProposal()` runs.
  const [blueprintProposal, setBlueprintProposal] = useState<StoryBlueprintDraftResponse | null>(
    null,
  );

  const [title, setTitle] = useState("");
  const [summary, setSummary] = useState("");
  const [learningGoal, setLearningGoal] = useState("");
  const [targetAgeMin, setTargetAgeMin] = useState(7);
  const [targetAgeMax, setTargetAgeMax] = useState(9);
  const [resolvedHeroId, setResolvedHeroId] = useState("");
  const [resolvedHeroName, setResolvedHeroName] = useState("");
  const [primaryConceptId, setPrimaryConceptId] = useState("");
  const [primaryConceptName, setPrimaryConceptName] = useState("");
  const [rationale, setRationale] = useState("");
  const [scenes, setScenes] = useState<StoryArchitectSceneDraft[]>([]);

  const [publishError, setPublishError] = useState("");
  const [publishing, setPublishing] = useState(false);

  const [activeIndex, setActiveIndex] = useState<number | null>(null);
  const [canvasEditing, setCanvasEditing] = useState(false);
  const [previewOpen, setPreviewOpen] = useState(false);

  // v4.16.0 -- "AI Story Review & Refinement Studio". A session-local
  // draft-version counter ("Draft 1", "Draft 2", ...) -- there is no
  // backend persistence for Story Architect drafts (consistent with
  // v4.14.0's precedent that re-opening the Architect starts fresh),
  // so this only means something within one open workspace session.
  // Starts at 1 the first time Review Studio is opened.
  const [reviewDraftVersion, setReviewDraftVersion] = useState(0);

  // v4.18.0 -- "Direct to Draft." The author's own complaint: after
  // generating a blueprint, the app was still asking them to be a
  // project manager (Narrative Purpose, Educational Purpose,
  // Characters, Location, Summary...) before ever experiencing the
  // story. This one-shot flag tells the freshly-opened Review Studio
  // to immediately write the whole first draft itself, so the very
  // next thing the author sees after accepting a blueprint is the
  // actual story -- not an empty Storyboard full of forms. Consumed
  // (set back to false) by Review Studio once the auto-draft run
  // starts, so re-opening Review Studio later never re-triggers it.
  const [autoDraftPending, setAutoDraftPending] = useState(false);

  // v4.11.0 -- "Architect as Primary Workspace". Each scene's real
  // current lifecycle stage (Blueprint -> Write -> Review ->
  // Approved), keyed by index -- the same convention `activeIndex`
  // already uses, so reorder/duplicate/merge/split carry the same
  // accepted index-drift caveat those already have. A scene not yet
  // present in this map falls back to `computeInitialSceneStage()`,
  // computed from real field state rather than defaulting blindly.
  const [sceneStageOverrides, setSceneStageOverrides] = useState<
    Record<number, SceneLifecycleStage>
  >({});

  function getSceneStage(sceneIndex: number, sceneDraft: StoryArchitectSceneDraft) {
    return sceneStageOverrides[sceneIndex] ?? computeInitialSceneStage(sceneDraft);
  }

  function setSceneStage(sceneIndex: number, next: SceneLifecycleStage) {
    setSceneStageOverrides((current) => ({ ...current, [sceneIndex]: next }));
  }

  // v4.11.2 -- "Living Writing Experience". Blueprint stays the full
  // Storyboard layout; Write/Review/Approved switch to a chrome-light
  // Focus layout so the manuscript textarea can genuinely dominate the
  // screen. `manualLayoutOverride` lets an author step out of that
  // automatic mapping in either direction ("Back to Storyboard" while
  // writing, or "Focus writing" while still on Blueprint) without
  // changing the scene's actual lifecycle stage -- purely a view
  // choice, reset whenever they pick a different scene or explicitly
  // change stage so each scene always starts in its natural layout.
  const [manualLayoutOverride, setManualLayoutOverride] = useState<
    "storyboard" | "focus" | null
  >(null);

  // v4.12.0 -- "Living Story Workspace" (Story DNA Ribbon). Once a
  // Blueprint exists, "Grounded In" + "Book Blueprint" collapse into
  // a single-line ribbon by default -- the user's own "biggest
  // recommendation." Starts collapsed (a Blueprint always exists by
  // the time this component can render the storyboard at all, since
  // this app generates grounding + scenes atomically in one AI
  // call), and expands back to the full editable Cards on request.
  const [blueprintDetailsExpanded, setBlueprintDetailsExpanded] = useState(false);

  // v4.13.0 -- "Blueprint Alignment". The story vision the scenes were
  // last deliberately aligned to -- set on a fresh `handleGenerate()`,
  // and again whenever the author explicitly resolves a drift (Finish
  // Review / Keep Scenes As They Are / Rebuild's Apply All / restoring
  // history). Never updated by editing Book Summary/Learning Goal/
  // audience/Hero/Concept themselves -- that's exactly the drift this
  // feature exists to surface, never silently absorb.
  const [lastAlignedVision, setLastAlignedVision] = useState<VisionSnapshot | null>(
    null,
  );
  const [alignmentReviewOpen, setAlignmentReviewOpen] = useState(false);
  const [alignmentHistory, setAlignmentHistory] = useState<AlignmentHistoryEntry[]>([]);

  // Studio Draft Lane (Release 1). Opening the Architect with a new idea
  // from the Stories landing page starts a fresh draft; otherwise the
  // newest open draft is reopened.
  const lane = useDraftLane<ArchitectDraftContent>({
    kind: "story-blueprint",
    scope: "story-architect",
    enabled: true,
    resumeOpen: !initialBrief,
    title: (content) => content._ui.title.trim() || content._ui.brief.trim().slice(0, 60) || "Untitled story",
    isEmpty: (content) =>
      content._ui.stage === "vision" &&
      !content._ui.blueprintProposal &&
      content._ui.scenes.length === 0 &&
      content._ui.brief === (initialBrief ?? "") &&
      content._ui.heroId === (initialHeroId ?? ""),
  });

  const snapshot = useMemo<ArchitectSnapshot>(
    () => ({
      stage: stage === "publishing" ? "blueprint" : stage,
      brief,
      heroId,
      blueprintProposal,
      title,
      summary,
      learningGoal,
      targetAgeMin,
      targetAgeMax,
      resolvedHeroId,
      resolvedHeroName,
      primaryConceptId,
      primaryConceptName,
      rationale,
      scenes,
      activeIndex,
      reviewDraftVersion,
      sceneStageOverrides,
      lastAlignedVision,
      alignmentHistory,
    }),
    [
      stage, brief, heroId, blueprintProposal, title, summary, learningGoal, targetAgeMin, targetAgeMax,
      resolvedHeroId, resolvedHeroName, primaryConceptId, primaryConceptName, rationale, scenes, activeIndex,
      reviewDraftVersion, sceneStageOverrides, lastAlignedVision, alignmentHistory,
    ],
  );

  const { update: updateLaneDraft, restored, ackRestored } = lane;

  useEffect(() => {
    if (stage !== "publishing") updateLaneDraft({ _ui: snapshot });
  }, [stage, snapshot, updateLaneDraft]);

  useEffect(() => {
    if (!restored) return;
    const ui = restored._ui;
    setStage(ui.stage);
    setBrief(ui.brief);
    setHeroId(ui.heroId);
    setBlueprintProposal(ui.blueprintProposal);
    setTitle(ui.title);
    setSummary(ui.summary);
    setLearningGoal(ui.learningGoal);
    setTargetAgeMin(ui.targetAgeMin);
    setTargetAgeMax(ui.targetAgeMax);
    setResolvedHeroId(ui.resolvedHeroId);
    setResolvedHeroName(ui.resolvedHeroName);
    setPrimaryConceptId(ui.primaryConceptId);
    setPrimaryConceptName(ui.primaryConceptName);
    setRationale(ui.rationale);
    setScenes(ui.scenes);
    setActiveIndex(ui.activeIndex);
    setReviewDraftVersion(ui.reviewDraftVersion);
    setSceneStageOverrides(ui.sceneStageOverrides);
    setLastAlignedVision(ui.lastAlignedVision);
    setAlignmentHistory(ui.alignmentHistory);
    ackRestored();
  }, [restored, ackRestored]);

  const heroOptions = useMemo(() => listHeroOptions(entities), [entities]);

  // v4.19.0 -- Hero/Vision mismatch check. Deterministic and
  // advisory-only: if the author selected a Hero whose name never
  // appears in their Story Vision text, but another known Hero's name
  // does (case-sensitive, word-boundary -- character names are
  // capitalized, which keeps common words like "function"/"constant"
  // in lowercase prose from false-positiving), surface a warning with
  // a one-click switch. Never blocks generation -- naming a different
  // character than the story's hero is unusual but legitimate.
  const heroMismatch = useMemo(() => {
    if (!heroId || !brief.trim()) return null;
    const selected = heroOptions.find((hero) => hero.id === heroId);
    if (!selected) return null;
    const mentions = (name: string) =>
      new RegExp(`\\b${name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`).test(brief);
    if (mentions(selected.name)) return null;
    const mentioned = heroOptions.filter(
      (hero) => hero.id !== heroId && mentions(hero.name),
    );
    if (mentioned.length === 0) return null;
    return { selected, mentioned };
  }, [heroId, brief, heroOptions]);
  const locationOptions = useMemo(() => listLocationOptions(entities), [entities]);
  const entitiesById = useMemo(
    () => new Map(entities.map((entity) => [entity.id, entity])),
    [entities],
  );

  /** v4.17.0 -- "Audience & Refinement Controls." The Story Review
   * Studio's Math Depth readout needs the book's primary concept's own
   * real Canon `mathematicalDomain` field (Concepts are modeled as
   * `Character` entities carrying concept-specific fields -- see
   * `knowledge/concepts/*\/entity.yaml`). Resolved here, once, from the
   * same `entitiesById` map the rest of this workspace already uses,
   * rather than duplicating entity lookup inside the Review Studio. */
  const conceptMathematicalDomain = useMemo(() => {
    const conceptEntity = entitiesById.get(primaryConceptId);
    const domain = conceptEntity?.data?.mathematicalDomain;
    return typeof domain === "string" ? domain : null;
  }, [entitiesById, primaryConceptId]);

  const gradeBandName = useMemo(
    () => resolveGradeBandName(targetAgeMin, targetAgeMax),
    [targetAgeMin, targetAgeMax],
  );

  const healthChecks = useMemo(
    () =>
      computeBlueprintHealth({
        heroId: resolvedHeroId,
        primaryConceptId,
        learningGoal,
        targetAgeMin,
        targetAgeMax,
        scenes,
      }),
    [resolvedHeroId, primaryConceptId, learningGoal, targetAgeMin, targetAgeMax, scenes],
  );

  const blueprintProgress = useMemo(
    () => computeBlueprintProgress(healthChecks),
    [healthChecks],
  );

  const coPilotNotes = useMemo(() => computeCoPilotNotes(scenes), [scenes]);

  const speakingRoleById = useMemo(
    () => computeSpeakingRoles(scenes, resolvedHeroId),
    [scenes, resolvedHeroId],
  );

  // Falls back to Scene 1 once scenes exist and clamps automatically if
  // the active scene is deleted/merged out from under it -- no effect
  // needed to keep this in sync with `scenes`.
  const displayIndex =
    activeIndex !== null && activeIndex < scenes.length
      ? activeIndex
      : scenes.length > 0
        ? 0
        : null;

  const activeScene = displayIndex !== null ? scenes[displayIndex] : null;

  const directorSuggestions = useMemo(
    () => (activeScene ? computeDirectorSuggestions(activeScene) : []),
    [activeScene],
  );

  const stageByIndex = useMemo(() => {
    const map = new Map<number, SceneLifecycleStage>();
    scenes.forEach((scene, index) => {
      map.set(index, getSceneStage(index, scene));
    });
    return map;
  }, [scenes, sceneStageOverrides]);

  const activeStage: SceneLifecycleStage =
    displayIndex !== null && activeScene ? getSceneStage(displayIndex, activeScene) : "blueprint";

  const stageSummary = useMemo(
    () => computeStoryboardStageSummary(Array.from(stageByIndex.values())),
    [stageByIndex],
  );

  const targetAgeLabel = `Ages ${targetAgeMin}-${targetAgeMax}`;

  // v4.15.0 -- "Guided Story Journey". `castNameById` resolves cast
  // member ids to names for the Continuity Checklist/Completion
  // Summary -- reuses `heroOptions` (already every castable Character
  // in this Canon) rather than re-deriving a second id->name map.
  // `journeySteps`/`bookProgress` are the same real per-scene stage
  // signal `stageByIndex` already computes, just reshaped for the
  // Timeline/Progress/Celebration components. `allScenesApproved`
  // gates the Celebration screen -- see `BookCompletionCelebration`'s
  // own doc comment for why it replaces the canvas entirely rather
  // than being just another scene state.
  const castNameById = useMemo(
    () => new Map(heroOptions.map((hero) => [hero.id, hero.name])),
    [heroOptions],
  );

  const journeySteps = useMemo(
    () => buildJourneySteps(scenes, stageByIndex, displayIndex),
    [scenes, stageByIndex, displayIndex],
  );

  const bookProgress = useMemo(
    () => computeBookProgress(scenes, stageByIndex),
    [scenes, stageByIndex],
  );

  const continuityQuality = qualityBandForHealthPercent(blueprintProgress.percent);

  const allScenesApproved =
    scenes.length > 0 && countApprovedScenes(stageByIndex, scenes.length) === scenes.length;

  const previousSceneApproved =
    displayIndex === null || displayIndex === 0
      ? true
      : stageByIndex.get(displayIndex - 1) === "approved";

  // v4.15.0 -- "Guided Story Journey" (Task 1, the forward action out
  // of a completed scene). Advances to the next scene, and -- only if
  // that scene hasn't been started yet -- moves it out of Blueprint
  // into Write, exactly the same transition the "Start Writing ->"
  // button already performs; a scene an author already progressed
  // further (e.g. jumped ahead and wrote it) is left exactly as it
  // was.
  function handleAdvanceToNextScene() {
    if (displayIndex === null) return;
    const nextIndex = displayIndex + 1;
    if (nextIndex >= scenes.length) return;

    setActiveIndex(nextIndex);
    if (getSceneStage(nextIndex, scenes[nextIndex]) === "blueprint") {
      setSceneStage(nextIndex, "write");
    }
    setManualLayoutOverride(null);
    setCanvasEditing(false);
  }

  // v4.13.0 -- "Blueprint Alignment". A snapshot of the live story
  // vision, compared each render against `lastAlignedVision` to decide
  // whether the drift banner should show.
  const liveVision: VisionSnapshot = useMemo(
    () => ({
      title,
      summary,
      learningGoal,
      targetAgeMin,
      targetAgeMax,
      heroId: resolvedHeroId,
      heroName: resolvedHeroName,
      conceptId: primaryConceptId,
      conceptName: primaryConceptName,
    }),
    [
      title,
      summary,
      learningGoal,
      targetAgeMin,
      targetAgeMax,
      resolvedHeroId,
      resolvedHeroName,
      primaryConceptId,
      primaryConceptName,
    ],
  );

  const visionDrifted = useMemo(
    () => hasVisionDrifted(lastAlignedVision, liveVision),
    [lastAlignedVision, liveVision],
  );

  function pushCurrentAlignmentSnapshot(label: string) {
    setAlignmentHistory((history) =>
      pushAlignmentHistory(history, {
        id: `align-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
        label,
        timestamp: Date.now(),
        title,
        summary,
        learningGoal,
        targetAgeMin,
        targetAgeMax,
        scenes,
      }),
    );
  }

  function handleKeepScenesAsIs() {
    setLastAlignedVision(liveVision);
  }

  function handleFinishAlignmentReview() {
    setLastAlignedVision(liveVision);
    setAlignmentReviewOpen(false);
  }

  function handleAlignmentApplyScenes(
    updates: { index: number; patch: Partial<StoryArchitectSceneDraft> }[],
    label: string,
  ) {
    pushCurrentAlignmentSnapshot(label);
    setScenes((current) =>
      updates.reduce(
        (acc, update) => updateScene(acc, update.index, update.patch),
        current,
      ),
    );
  }

  function handleRebuildApply(draft: StoryBlueprintDraftResponse, label: string) {
    pushCurrentAlignmentSnapshot(label);
    setScenes(draft.scenes);
    setLastAlignedVision(liveVision);
    setAlignmentReviewOpen(false);
    setActiveIndex(null);
    setCanvasEditing(false);
  }

  function handleAlignmentEditManually(index: number) {
    setActiveIndex(index);
    setCanvasEditing(true);
    setManualLayoutOverride("focus");
    setAlignmentReviewOpen(false);
  }

  function handleRestoreAlignmentHistory(entryId: string) {
    const entry = alignmentHistory.find((item) => item.id === entryId);
    if (!entry) return;

    setTitle(entry.title);
    setSummary(entry.summary);
    setLearningGoal(entry.learningGoal);
    setTargetAgeMin(entry.targetAgeMin);
    setTargetAgeMax(entry.targetAgeMax);
    setScenes(entry.scenes);
    setLastAlignedVision({
      title: entry.title,
      summary: entry.summary,
      learningGoal: entry.learningGoal,
      targetAgeMin: entry.targetAgeMin,
      targetAgeMax: entry.targetAgeMax,
      heroId: resolvedHeroId,
      heroName: resolvedHeroName,
      conceptId: primaryConceptId,
      conceptName: primaryConceptName,
    });
    setAlignmentReviewOpen(false);
  }

  // v4.11.2 -- "Living Writing Experience". Blueprint -> full
  // Storyboard; Write/Review/Approved -> Focus. `manualLayoutOverride`
  // (set by the "Back to Storyboard" / "Focus writing" controls) wins
  // when present.
  const layoutMode: "storyboard" | "focus" =
    manualLayoutOverride ?? (activeStage === "blueprint" ? "storyboard" : "focus");

  function handleSelectScene(index: number) {
    setActiveIndex(index);
    setCanvasEditing(false);
    setManualLayoutOverride(null);
  }

  function handleAddScene() {
    const insertIndex = scenes.length;
    setScenes(addScene(scenes, scenes.length - 1));
    setActiveIndex(insertIndex);
    setCanvasEditing(true);
  }

  // v4.16.0 -- "AI Story Review & Refinement Studio". Opens the new
  // manuscript-first review screen -- an *optional* stop between
  // Blueprint (scene planning) and per-scene Write, reachable any
  // time scenes exist. Never overwrites manuscript text an author
  // already wrote; scenes still missing a `draft` are offered an
  // "AI Writes the Rest" action inside Review Studio itself.
  function handleOpenReviewStudio() {
    setReviewDraftVersion((value) => Math.max(1, value));
    setStage("review-studio");
  }

  function handleUpdateSceneDraft(sceneIndex: number, nextDraftText: string) {
    setScenes((current) => updateScene(current, sceneIndex, { draft: nextDraftText }));
  }

  // v4.16.0 -- "Approve Story -> Lock Draft -> Begin Guided Scene
  // Journey" (the PRD's own words). Deliberately NOT the real Canon
  // publish gate -- `handleApprove()` below is unchanged and still the
  // only thing that ever writes to Canon. This just moves every scene
  // that hasn't been started yet out of Blueprint into Write (the same
  // transition `handleAdvanceToNextScene()` already performs one scene
  // at a time), pre-loaded with whatever draft prose now exists, and
  // returns to the Storyboard so the existing per-scene Guided Story
  // Journey (v4.11.0/v4.15.0) takes over from here.
  function handleApproveReview() {
    setSceneStageOverrides((current) => {
      const next = { ...current };
      scenes.forEach((scene, index) => {
        const stage = current[index] ?? computeInitialSceneStage(scene);
        if (stage === "blueprint" && scene.draft.trim().length > 0) {
          next[index] = "write";
        }
      });
      return next;
    });
    setReviewDraftVersion((value) => value + 1);
    setStage("blueprint");
  }

  async function handleGenerate() {
    if (!brief.trim()) {
      return;
    }

    setGenerating(true);
    setGenerateError("");

    try {
      const draft = await generateStoryBlueprint({
        brief,
        hero_id: heroId || null,
      });

      // v4.16.1 -- park the proposal for review instead of committing
      // it immediately; `handleAcceptBlueprintProposal()` does the
      // actual commit + navigation once the author has looked at it.
      // Not cleared before the call so "Regenerate" keeps showing the
      // previous proposal (with a disabled/loading button) rather than
      // flashing back to the blank brief form while the new one loads.
      setBlueprintProposal(draft);
    } catch (caughtError) {
      setGenerateError(
        caughtError instanceof Error
          ? caughtError.message
          : "Story Blueprint generation failed.",
      );
    } finally {
      setGenerating(false);
    }
  }

  // v4.16.1 -- "Review Before Building". Commits a reviewed proposal
  // into live state and only now moves to the Storyboard -- the exact
  // body `handleGenerate()` used to run unconditionally.
  function handleAcceptBlueprintProposal() {
    const draft = blueprintProposal;
    if (!draft) return;

    // v4.18.1 -- "Empty Blueprint Guard", second layer. The button that
    // calls this is already disabled when `draft.scenes.length === 0`
    // (and the backend now refuses to hand back a sub-3-scene blueprint
    // as a "success" in the first place), but this function is the one
    // place that actually commits a blueprint into live state and jumps
    // straight into Story Review Studio (v4.18.0) -- it must never do
    // that for a scene-less draft, regardless of how it got called.
    if (draft.scenes.length === 0) {
      setGenerateError(
        "This blueprint has no scenes to write. Try Regenerate, or go back and rephrase your Story Vision.",
      );
      return;
    }

    setTitle(draft.title);
    setSummary(draft.summary);
    setLearningGoal(draft.learning_goal);
    setTargetAgeMin(draft.target_age_min);
    setTargetAgeMax(draft.target_age_max);
    setResolvedHeroId(draft.hero_id);
    setResolvedHeroName(draft.hero_name);
    setPrimaryConceptId(draft.primary_concept_id);
    setPrimaryConceptName(draft.primary_concept_name);
    setRationale(draft.rationale);
    setScenes(draft.scenes);
    setActiveIndex(null);
    setCanvasEditing(false);

    // v4.18.0 -- go straight to the story, not the forms. Accepting a
    // blueprint used to drop the author on the Storyboard, where the
    // first thing they saw was empty per-scene fields (Narrative
    // Purpose, Educational Purpose, Characters, Location, Summary).
    // Now it jumps directly to Story Review Studio and asks it to
    // auto-write the entire first draft, so the author's very next
    // moment is reading a real story. The Storyboard and its fields
    // are still there afterward for anyone who wants them.
    setReviewDraftVersion((value) => Math.max(1, value));
    setAutoDraftPending(true);
    setStage("review-studio");

    // v4.13.0 -- "Blueprint Alignment". A fresh generation always
    // starts scenes and vision perfectly aligned; any prior alignment
    // history belonged to a now-superseded blueprint.
    setLastAlignedVision({
      title: draft.title,
      summary: draft.summary,
      learningGoal: draft.learning_goal,
      targetAgeMin: draft.target_age_min,
      targetAgeMax: draft.target_age_max,
      heroId: draft.hero_id,
      heroName: draft.hero_name,
      conceptId: draft.primary_concept_id,
      conceptName: draft.primary_concept_name,
    });
    setAlignmentHistory([]);
    setAlignmentReviewOpen(false);
    setBlueprintProposal(null);
  }

  // v4.16.1 -- discards the proposal and returns to the editable brief
  // form (the brief text itself is left alone so the author can tweak
  // it rather than retype from scratch).
  function handleDiscardBlueprintProposal() {
    setBlueprintProposal(null);
  }

  async function handleApprove() {
    setPublishing(true);
    setPublishError("");
    setStage("publishing");

    const request: StoryBlueprintPublishRequest = {
      title,
      summary,
      learning_goal: learningGoal,
      grade_band: gradeBandName,
      target_age_min: targetAgeMin,
      target_age_max: targetAgeMax,
      hero_id: resolvedHeroId,
      primary_concept_id: primaryConceptId,
      scenes: buildPublishScenes(scenes, resolvedHeroId, primaryConceptId),
    };

    try {
      const validation = await validateStoryBlueprint(request);

      if (!validation.valid) {
        const errorDiagnostics = validation.diagnostics
          .filter((d) => d.severity === "error")
          .map((d) => d.message);

        throw new Error(
          [...validation.errors, ...errorDiagnostics].join(" ") ||
            "The blueprint isn't ready to publish yet.",
        );
      }

      const promotion = await lane.promote({ ...request, _ui: snapshot });
      const result = promotion.result as StoryBlueprintPublishResult;
      lane.finish();
      const heroEntity =
        entities.find((entity) => entity.id === resolvedHeroId) ?? null;

      onPublished(result, heroEntity, title);
    } catch (caughtError) {
      setPublishError(
        caughtError instanceof Error
          ? caughtError.message
          : "Publishing the Story Blueprint failed.",
      );
      setStage("blueprint");
    } finally {
      setPublishing(false);
    }
  }

  return (
    <div
      className={`story-architect-workspace ${
        stage !== "vision" && layoutMode === "focus" ? "story-architect-workspace-focus" : ""
      }`}
      role="dialog"
      aria-label="AI Story Architect"
    >
      <div className="story-architect-header">
        <div>
          <div className="story-architect-eyebrow">AI STORY ARCHITECT</div>
          <h2>From Idea to Complete Story Blueprint</h2>
        </div>
        <div className="story-architect-header-actions">
          <DraftStatus lane={lane} />
          <Button variant="ghost" onClick={onClose} disabled={publishing}>
            Close
          </Button>
        </div>
      </div>

      {stage === "vision" && !blueprintProposal && (
        <Card title="Story Vision" description="Begin with a simple prompt -- the Story Architect grounds itself in real Canon before proposing anything.">
          <FormField label="What's this story about?">
            <TextArea
              value={brief}
              placeholder="Teach vectors to children. / Create Detective Derivative's origin story. / Explain fractions using baking."
              onChange={(event) => setBrief(event.target.value)}
              rows={3}
              autoGrow
            />
            <p
              className={`story-architect-brief-counter ${
                brief.length > BRIEF_MAX_LENGTH ? "story-architect-brief-counter-over" : ""
              }`}
            >
              {brief.length.toLocaleString()} / {BRIEF_MAX_LENGTH.toLocaleString()}
            </p>
          </FormField>

          <FormField
            label="Hero (optional)"
            description="Leave blank to let the Story Architect propose one from your vision."
          >
            <select
              className="numeria-text-input"
              value={heroId}
              onChange={(event) => setHeroId(event.target.value)}
            >
              <option value="">Let the Architect choose</option>
              {heroOptions.map((hero) => (
                <option key={hero.id} value={hero.id}>
                  {hero.name}
                </option>
              ))}
            </select>
          </FormField>

          {heroMismatch && (
            <StatusMessage tone="warning">
              Your Story Vision mentions{" "}
              <strong>{heroMismatch.mentioned.map((hero) => hero.name).join(", ")}</strong>{" "}
              but the selected Hero is <strong>{heroMismatch.selected.name}</strong>.
              That's allowed -- but if it's a mistake:{" "}
              <Button
                variant="ghost"
                onClick={() => setHeroId(heroMismatch.mentioned[0].id)}
              >
                Use {heroMismatch.mentioned[0].name} instead
              </Button>
            </StatusMessage>
          )}

          {generateError && (
            <div className="story-architect-error">{generateError}</div>
          )}

          <Button
            onClick={handleGenerate}
            disabled={generating || !brief.trim() || brief.length > BRIEF_MAX_LENGTH}
          >
            {generating ? "Grounding in Canon…" : "Ground & Propose Blueprint"}
          </Button>
        </Card>
      )}

      {/* v4.16.1 -- "Review Before Building". The proposal lands here
          first -- stage is still "vision", nothing has been committed
          to live state yet. This is the missing pause the user asked
          for: a real moment to read what the AI made before stepping
          into the full editing workspace. */}
      {stage === "vision" && blueprintProposal && (
        <Card
          title="AI Story Blueprint"
          description="Nothing has been created yet -- review the proposal below, then open it in the Storyboard to start editing."
        >
          <div className="story-architect-grounding-row">
            <Badge tone="brand">Hero: {blueprintProposal.hero_name}</Badge>
            <Badge tone="learning">Concept: {blueprintProposal.primary_concept_name}</Badge>
            <Badge tone="neutral">
              Audience: Ages {blueprintProposal.target_age_min}-{blueprintProposal.target_age_max}
            </Badge>
          </div>

          <h3 className="story-architect-proposal-title">{blueprintProposal.title || "Untitled Story"}</h3>
          <p className="story-architect-proposal-summary">{blueprintProposal.summary}</p>
          {blueprintProposal.learning_goal && (
            <p className="story-architect-proposal-goal">
              <strong>Learning goal:</strong> {blueprintProposal.learning_goal}
            </p>
          )}
          {blueprintProposal.rationale && (
            <p className="story-architect-rationale">{blueprintProposal.rationale}</p>
          )}

          <ol className="story-architect-proposal-scenes">
            {blueprintProposal.scenes.map((scene, index) => (
              <li key={index}>
                <span className="story-architect-proposal-scene-title">
                  {index + 1}. {scene.title || `Scene ${index + 1}`}
                </span>
                <span className="story-architect-proposal-scene-summary">{scene.summary}</span>
              </li>
            ))}
          </ol>

          {/* v4.18.1 -- "Empty Blueprint Guard". The backend now rejects a
           * blueprint with fewer than 3 scenes outright (see
           * generate_blueprint()'s own new validation), so this should be
           * unreachable via the normal AI path -- kept as a second,
           * honest layer of defense rather than trusting that invariant
           * silently. Without this, an empty blueprint could be accepted
           * and land directly in an empty-looking Story Review Studio
           * with 0 scenes and no way back, which is exactly the bug this
           * guard exists to prevent. */}
          {blueprintProposal.scenes.length === 0 && (
            <StatusMessage tone="danger">
              This blueprint came back with no scenes -- there's nothing to write yet. Try
              Regenerate, or go back and rephrase your Story Vision.
            </StatusMessage>
          )}

          {generateError && (
            <div className="story-architect-error">{generateError}</div>
          )}

          <div className="story-architect-proposal-actions">
            <Button variant="ghost" onClick={handleDiscardBlueprintProposal} disabled={generating}>
              ← Try a Different Idea
            </Button>
            <Button variant="secondary" onClick={handleGenerate} disabled={generating}>
              {generating ? "Regenerating…" : "🔄 Regenerate"}
            </Button>
            <Button
              onClick={handleAcceptBlueprintProposal}
              disabled={blueprintProposal.scenes.length === 0}
            >
              Looks Good -- Write My Story
            </Button>
          </div>
        </Card>
      )}

      {(stage === "blueprint" || stage === "publishing") && (
        <div className={`story-architect-blueprint ${layoutMode === "focus" ? "story-architect-blueprint-focus" : ""}`}>
          {layoutMode === "storyboard" && (
            blueprintDetailsExpanded ? (
              <>
                <Card
                  title="Grounded In"
                  padding="small"
                  action={
                    <Button variant="ghost" onClick={() => setBlueprintDetailsExpanded(false)}>
                      Collapse
                    </Button>
                  }
                >
                  <div className="story-architect-grounding-row">
                    <Badge tone="brand">Hero: {resolvedHeroName}</Badge>
                    <Badge tone="learning">Concept: {primaryConceptName}</Badge>
                    <Badge tone="neutral">Audience: Ages {targetAgeMin}-{targetAgeMax} ({gradeBandName})</Badge>
                  </div>
                  {rationale && <p className="story-architect-rationale">{rationale}</p>}
                </Card>

                <Card title="Book Blueprint" description="Every field remains editable.">
                  <FormField label="Title">
                    <TextInput value={title} onChange={(event) => setTitle(event.target.value)} />
                  </FormField>
                  <FormField label="Summary">
                    <TextArea
                    value={summary}
                    rows={2}
                    autoGrow
                    onChange={(event) => setSummary(event.target.value)}
                  />
                    <BookSummaryCoPilot
                      context={{
                        heroName: resolvedHeroName,
                        conceptName: primaryConceptName,
                        learningGoal,
                        targetAgeLabel,
                        summaryText: summary,
                      }}
                      onApply={setSummary}
                    />
                  </FormField>
                  <FormField label="Learning Goal">
                    <TextArea
                      value={learningGoal}
                      rows={2}
                      onChange={(event) => setLearningGoal(event.target.value)}
                    />
                  </FormField>
                  <div className="story-architect-age-row">
                    <FormField label="Age min">
                      <TextInput
                        type="number"
                        value={targetAgeMin}
                        onChange={(event) => setTargetAgeMin(Number(event.target.value) || 0)}
                      />
                    </FormField>
                    <FormField label="Age max">
                      <TextInput
                        type="number"
                        value={targetAgeMax}
                        onChange={(event) => setTargetAgeMax(Number(event.target.value) || 0)}
                      />
                    </FormField>
                  </div>
                </Card>
              </>
            ) : (
              <StoryDnaRibbon
                heroName={resolvedHeroName}
                conceptName={primaryConceptName}
                gradeBandName={gradeBandName}
                targetAgeMin={targetAgeMin}
                targetAgeMax={targetAgeMax}
                title={title}
                onExpand={() => setBlueprintDetailsExpanded(true)}
              />
            )
          )}

          {layoutMode === "storyboard" && scenes.length > 0 && visionDrifted && (
            <BlueprintAlignmentBanner
              onReview={() => setAlignmentReviewOpen(true)}
              onKeep={handleKeepScenesAsIs}
            />
          )}

          {allScenesApproved ? (
            <BookCompletionCelebration
              title={title}
              progress={bookProgress}
              continuityQuality={continuityQuality}
              onReadBook={() => setPreviewOpen(true)}
              onPublish={handleApprove}
              publishing={publishing}
            />
          ) : layoutMode === "focus" && activeScene && displayIndex !== null ? (
            <div className="story-architect-focus">
              <div className="story-architect-focus-header">
                <Button variant="ghost" onClick={() => setManualLayoutOverride("storyboard")}>
                  ◱ Back to Storyboard
                </Button>
                <WriteHeroCompanion heroName={resolvedHeroName} emotion={activeScene.emotion ?? ""} />
                <span className="story-architect-focus-position">
                  Scene {displayIndex + 1} of {scenes.length}
                </span>
              </div>

              <SceneCard
                scene={activeScene}
                index={displayIndex}
                totalScenes={scenes.length}
                previousSceneTitle={displayIndex > 0 ? scenes[displayIndex - 1].title || null : null}
                nextSceneTitle={
                  displayIndex < scenes.length - 1 ? scenes[displayIndex + 1].title || null : null
                }
                completeness={computeSceneCompleteness(activeScene)}
                stage={activeStage}
                onChangeStage={(next) => {
                  setManualLayoutOverride(null);
                  setSceneStage(displayIndex, next);
                }}
                speakingRoleById={speakingRoleById}
                directorSuggestions={directorSuggestions}
                resolvedHeroId={resolvedHeroId}
                resolvedHeroName={resolvedHeroName}
                primaryConceptName={primaryConceptName}
                targetAgeLabel={targetAgeLabel}
                heroOptions={heroOptions}
                locationOptions={locationOptions}
                entitiesById={entitiesById}
                scenes={scenes}
                targetAgeMin={targetAgeMin}
                targetAgeMax={targetAgeMax}
                castNameById={castNameById}
                journeySteps={journeySteps}
                previousSceneApproved={previousSceneApproved}
                onSelectScene={handleSelectScene}
                onAdvanceToNextScene={handleAdvanceToNextScene}
                expanded={canvasEditing}
                focusMode
                onToggleExpand={() => setCanvasEditing((value) => !value)}
                onUpdate={(patch) => setScenes(updateScene(scenes, displayIndex, patch))}
                onMoveUp={() => setScenes(reorderScenes(scenes, displayIndex, displayIndex - 1))}
                onMoveDown={() => setScenes(reorderScenes(scenes, displayIndex, displayIndex + 1))}
                onDuplicate={() => {
                  setScenes(duplicateScene(scenes, displayIndex));
                  setActiveIndex(displayIndex + 1);
                  setCanvasEditing(false);
                }}
                onDelete={() => {
                  setScenes(removeScene(scenes, displayIndex));
                  setCanvasEditing(false);
                }}
                onMerge={() => {
                  setScenes(mergeScenes(scenes, displayIndex));
                  setCanvasEditing(false);
                }}
                onSplit={() => {
                  setScenes(splitScene(scenes, displayIndex));
                  setCanvasEditing(false);
                }}
                canMoveUp={displayIndex > 0}
                canMoveDown={displayIndex < scenes.length - 1}
                canMerge={displayIndex < scenes.length - 1}
                canDelete={scenes.length > 1}
              />
            </div>
          ) : (
            <Card
              title="Storyboard"
              description="A film production board, not a form -- scan the Filmstrip, tap a scene to bring it into the canvas below."
              action={
                <div className="story-architect-storyboard-actions">
                  <Button
                    variant="secondary"
                    onClick={handleOpenReviewStudio}
                    disabled={scenes.length === 0}
                  >
                    {scenesNeedingFirstDraft(scenes).length === scenes.length
                      ? "✨ AI Writes First Draft"
                      : "📖 Review Full Story"}
                  </Button>
                  <Button variant="ghost" onClick={() => setPreviewOpen(true)} disabled={scenes.length === 0}>
                    ▶ Play Storyboard
                  </Button>
                </div>
              }
            >
              <StoryboardFilmstrip
                scenes={scenes}
                activeIndex={displayIndex}
                onSelect={handleSelectScene}
                onAddScene={handleAddScene}
                stageByIndex={stageByIndex}
              />

              {stageSummary.length > 0 && (
                <p className="story-architect-stage-summary">
                  {stageSummary
                    .map((entry) => `${entry.count} ${entry.label}`)
                    .join(" · ")}
                </p>
              )}

              <StoryArcRibbon scenes={scenes} activeIndex={displayIndex} onSelect={handleSelectScene} />

              <EducationalJourney scenes={scenes} activeIndex={displayIndex} onSelect={handleSelectScene} />

              {activeScene && displayIndex !== null && (
                <div className="story-architect-canvas">
                  {activeStage !== "blueprint" && (
                    <div className="story-architect-canvas-focus-hint">
                      <Button variant="ghost" onClick={() => setManualLayoutOverride("focus")}>
                        Focus writing →
                      </Button>
                    </div>
                  )}
                  <SceneCard
                    scene={activeScene}
                    index={displayIndex}
                    totalScenes={scenes.length}
                    previousSceneTitle={displayIndex > 0 ? scenes[displayIndex - 1].title || null : null}
                    nextSceneTitle={
                      displayIndex < scenes.length - 1 ? scenes[displayIndex + 1].title || null : null
                    }
                    completeness={computeSceneCompleteness(activeScene)}
                    stage={activeStage}
                    onChangeStage={(next) => {
                      setManualLayoutOverride(null);
                      setSceneStage(displayIndex, next);
                    }}
                    speakingRoleById={speakingRoleById}
                    directorSuggestions={directorSuggestions}
                    resolvedHeroId={resolvedHeroId}
                    resolvedHeroName={resolvedHeroName}
                    primaryConceptName={primaryConceptName}
                    targetAgeLabel={targetAgeLabel}
                    heroOptions={heroOptions}
                    locationOptions={locationOptions}
                    entitiesById={entitiesById}
                    scenes={scenes}
                    targetAgeMin={targetAgeMin}
                    targetAgeMax={targetAgeMax}
                    castNameById={castNameById}
                    journeySteps={journeySteps}
                    previousSceneApproved={previousSceneApproved}
                    onSelectScene={handleSelectScene}
                    onAdvanceToNextScene={handleAdvanceToNextScene}
                    expanded={canvasEditing}
                    onToggleExpand={() => setCanvasEditing((value) => !value)}
                    onUpdate={(patch) => setScenes(updateScene(scenes, displayIndex, patch))}
                    onMoveUp={() => setScenes(reorderScenes(scenes, displayIndex, displayIndex - 1))}
                    onMoveDown={() => setScenes(reorderScenes(scenes, displayIndex, displayIndex + 1))}
                    onDuplicate={() => {
                      setScenes(duplicateScene(scenes, displayIndex));
                      setActiveIndex(displayIndex + 1);
                      setCanvasEditing(false);
                    }}
                    onDelete={() => {
                      setScenes(removeScene(scenes, displayIndex));
                      setCanvasEditing(false);
                    }}
                    onMerge={() => {
                      setScenes(mergeScenes(scenes, displayIndex));
                      setCanvasEditing(false);
                    }}
                    onSplit={() => {
                      setScenes(splitScene(scenes, displayIndex));
                      setCanvasEditing(false);
                    }}
                    canMoveUp={displayIndex > 0}
                    canMoveDown={displayIndex < scenes.length - 1}
                    canMerge={displayIndex < scenes.length - 1}
                    canDelete={scenes.length > 1}
                  />
                </div>
              )}
            </Card>
          )}

          {layoutMode === "storyboard" && (
            <>
              <Card padding="small">
                <BlueprintProgress progress={blueprintProgress} healthChecks={healthChecks} />
              </Card>

              {coPilotNotes.length > 0 && (
                <Card title="Story Architect Co-Pilot" description="Notes on the overall narrative structure.">
                  <ul className="story-architect-copilot-notes">
                    {coPilotNotes.map((note) => (
                      <li key={note.id}>
                        <p className="story-architect-copilot-message">{note.message}</p>
                        <p className="story-architect-copilot-reasoning">{note.reasoning}</p>
                      </li>
                    ))}
                  </ul>
                </Card>
              )}
            </>
          )}

          {publishError && <div className="story-architect-error">{publishError}</div>}

          {layoutMode === "storyboard" && scenes.length > 0 && stageByIndex.size > 0 && (
            Array.from(stageByIndex.values()).some((stage) => stage !== "approved")
          ) && (
            <p className="story-architect-approval-note">
              Not every scene is marked Approved yet -- that's just a personal writing
              checkpoint, not a Canon requirement, so you can still publish whenever
              you're ready.
            </p>
          )}

          <div className="story-architect-footer">
            <Button variant="secondary" onClick={() => setStage("vision")} disabled={publishing}>
              ← Back to Vision
            </Button>
            <Button requires="canon.write" onClick={handleApprove} disabled={publishing || scenes.length === 0}>
              {publishing ? "Creating Story…" : "Approve Blueprint & Create Story"}
            </Button>
          </div>
        </div>
      )}

      {stage === "review-studio" && (
        <StoryReviewStudio
          scenes={scenes}
          title={title}
          heroId={resolvedHeroId}
          heroName={resolvedHeroName}
          conceptName={primaryConceptName}
          conceptMathematicalDomain={conceptMathematicalDomain}
          learningGoal={learningGoal}
          targetAgeMin={targetAgeMin}
          targetAgeMax={targetAgeMax}
          targetAgeLabel={targetAgeLabel}
          draftVersion={Math.max(1, reviewDraftVersion)}
          autoDraftAll={autoDraftPending}
          onAutoDraftConsumed={() => setAutoDraftPending(false)}
          onClose={() => setStage("blueprint")}
          onUpdateSceneDraft={handleUpdateSceneDraft}
          onApprove={handleApproveReview}
        />
      )}

      {previewOpen && <StoryPreview scenes={scenes} onClose={() => setPreviewOpen(false)} />}

      {alignmentReviewOpen && lastAlignedVision && (
        <SceneImpactReview
          previousVision={lastAlignedVision}
          currentVision={liveVision}
          scenes={scenes}
          resolvedHeroId={resolvedHeroId}
          history={alignmentHistory}
          onClose={() => setAlignmentReviewOpen(false)}
          onApplyScenes={handleAlignmentApplyScenes}
          onFinishReview={handleFinishAlignmentReview}
          onRebuildApply={handleRebuildApply}
          onEditManually={handleAlignmentEditManually}
          onRestoreHistory={handleRestoreAlignmentHistory}
        />
      )}
    </div>
  );
}
