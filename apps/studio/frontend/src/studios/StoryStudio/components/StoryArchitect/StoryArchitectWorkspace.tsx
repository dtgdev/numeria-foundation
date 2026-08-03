import { useMemo, useState } from "react";

import type { CanonEntity } from "../../../../api";
import {
  generateStoryBlueprint,
  publishStoryBlueprint,
  validateStoryBlueprint,
} from "../../../../api/storyArchitect";
import type {
  StoryArchitectSceneDraft,
  StoryBlueprintPublishResult,
} from "../../../../api/storyArchitect";

import { Badge, Button, Card, FormField, TextArea, TextInput } from "../../../../components/ui";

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

import BlueprintProgress from "./components/BlueprintProgress/BlueprintProgress";
import EducationalJourney from "./components/EducationalJourney/EducationalJourney";
import SceneCard from "./components/SceneCard/SceneCard";
import StoryArcRibbon from "./components/StoryArcRibbon/StoryArcRibbon";
import StoryboardFilmstrip from "./components/StoryboardFilmstrip/StoryboardFilmstrip";
import StoryPreview from "./components/StoryPreview/StoryPreview";
import WriteHeroCompanion from "./components/WriteHeroCompanion/WriteHeroCompanion";
import BookSummaryCoPilot from "./components/BookSummaryCoPilot/BookSummaryCoPilot";
import StoryDnaRibbon from "./components/StoryDnaRibbon/StoryDnaRibbon";

import "./StoryArchitectWorkspace.css";

interface StoryArchitectWorkspaceProps {
  entities: CanonEntity[];
  initialHeroId?: string | null;
  onClose: () => void;
  onPublished: (
    result: StoryBlueprintPublishResult,
    heroEntity: CanonEntity | null,
    title: string,
  ) => void;
}

type Stage = "vision" | "blueprint" | "publishing";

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
  onClose,
  onPublished,
}: StoryArchitectWorkspaceProps) {
  const [stage, setStage] = useState<Stage>("vision");
  const [brief, setBrief] = useState("");
  const [heroId, setHeroId] = useState(initialHeroId ?? "");
  const [generating, setGenerating] = useState(false);
  const [generateError, setGenerateError] = useState("");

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

  const heroOptions = useMemo(() => listHeroOptions(entities), [entities]);
  const locationOptions = useMemo(() => listLocationOptions(entities), [entities]);
  const entitiesById = useMemo(
    () => new Map(entities.map((entity) => [entity.id, entity])),
    [entities],
  );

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
      setStage("blueprint");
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

  async function handleApprove() {
    setPublishing(true);
    setPublishError("");
    setStage("publishing");

    const request = {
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

      const result = await publishStoryBlueprint(request);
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
        <Button variant="ghost" onClick={onClose} disabled={publishing}>
          Close
        </Button>
      </div>

      {stage === "vision" && (
        <Card title="Story Vision" description="Begin with a simple prompt -- the Story Architect grounds itself in real Canon before proposing anything.">
          <FormField label="What's this story about?">
            <TextArea
              value={brief}
              placeholder="Teach vectors to children. / Create Detective Derivative's origin story. / Explain fractions using baking."
              onChange={(event) => setBrief(event.target.value)}
              rows={3}
            />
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

          {generateError && (
            <div className="story-architect-error">{generateError}</div>
          )}

          <Button onClick={handleGenerate} disabled={generating || !brief.trim()}>
            {generating ? "Grounding in Canon…" : "Ground & Propose Blueprint"}
          </Button>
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

          {layoutMode === "focus" && activeScene && displayIndex !== null ? (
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
                <Button variant="ghost" onClick={() => setPreviewOpen(true)} disabled={scenes.length === 0}>
                  ▶ Play Storyboard
                </Button>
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
            <Button onClick={handleApprove} disabled={publishing || scenes.length === 0}>
              {publishing ? "Creating Story…" : "Approve Blueprint & Create Story"}
            </Button>
          </div>
        </div>
      )}

      {previewOpen && <StoryPreview scenes={scenes} onClose={() => setPreviewOpen(false)} />}
    </div>
  );
}
