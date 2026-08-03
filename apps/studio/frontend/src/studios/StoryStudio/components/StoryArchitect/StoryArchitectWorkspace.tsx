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
  duplicateScene,
  educationalJourneyStageForBeat,
  listHeroOptions,
  listLocationOptions,
  mergeScenes,
  removeScene,
  reorderScenes,
  resolveGradeBandName,
  splitScene,
  updateScene,
} from "../../storyArchitectProfile";

import BlueprintProgress from "./components/BlueprintProgress/BlueprintProgress";
import EducationalJourney from "./components/EducationalJourney/EducationalJourney";
import SceneCard from "./components/SceneCard/SceneCard";
import StoryFlowRail from "./components/StoryFlowRail/StoryFlowRail";
import StoryPreview from "./components/StoryPreview/StoryPreview";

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
 * v4.10.0 -- "Visual Story Blueprint". The Scene Outline is no longer
 * a wall of always-open forms: each Scene renders as a calm
 * `SceneCard` (Overview by default, Edit on demand -- Progressive
 * Disclosure, only one open at a time via `expandedIndex`), the old
 * "Story Arc" text list becomes a clickable `StoryFlowRail`, the
 * eight-line health checklist collapses into one `BlueprintProgress`
 * bar, an `EducationalJourney` strip shows Introduce/Practice/
 * Challenge/Master with the actively-edited Scene's stage
 * highlighted, and a "Preview Story" button steps through the
 * Blueprint like a storyboard via `StoryPreview`. This is a
 * presentation redesign only -- every mutation still flows through
 * the same `storyArchitectProfile.ts` helpers (`updateScene()`,
 * `reorderScenes()`, `mergeScenes()`, `splitScene()`, `removeScene()`,
 * now also `duplicateScene()`), and `handleGenerate()`/
 * `handleApprove()` are untouched. */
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

  const [expandedIndex, setExpandedIndex] = useState<number | null>(null);
  const [previewOpen, setPreviewOpen] = useState(false);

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

  const activeStageKey = useMemo(() => {
    if (expandedIndex === null) return null;
    const scene = scenes[expandedIndex];
    return scene ? educationalJourneyStageForBeat(scene.narrative_beat) : null;
  }, [expandedIndex, scenes]);

  function handleSelectFlowNode(index: number) {
    setExpandedIndex(index);
    requestAnimationFrame(() => {
      document
        .getElementById(`story-architect-scene-${index}`)
        ?.scrollIntoView({ behavior: "smooth", block: "center" });
    });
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
    <div className="story-architect-workspace" role="dialog" aria-label="AI Story Architect">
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
        <div className="story-architect-blueprint">
          <Card title="Grounded In" padding="small">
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
              <TextArea value={summary} rows={2} onChange={(event) => setSummary(event.target.value)} />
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

          <Card title="Story Flow" description="The whole shape of the story, at a glance -- click any beat to jump to it.">
            <StoryFlowRail scenes={scenes} activeIndex={expandedIndex} onSelect={handleSelectFlowNode} />
            <EducationalJourney activeStageKey={activeStageKey} />
          </Card>

          <Card
            title="Scene Outline"
            description="Tap a Scene to focus on it. Everything else stays out of the way."
            action={
              <Button variant="ghost" onClick={() => setPreviewOpen(true)} disabled={scenes.length === 0}>
                ▶ Preview Story
              </Button>
            }
          >
            <div
              className={`story-architect-scene-list ${
                expandedIndex !== null ? "has-active-scene" : ""
              }`}
            >
              {scenes.map((scene, index) => (
                <SceneCard
                  key={index}
                  scene={scene}
                  index={index}
                  previousSceneTitle={index > 0 ? scenes[index - 1].title || null : null}
                  resolvedHeroId={resolvedHeroId}
                  resolvedHeroName={resolvedHeroName}
                  heroOptions={heroOptions}
                  locationOptions={locationOptions}
                  entitiesById={entitiesById}
                  expanded={expandedIndex === index}
                  onToggleExpand={() =>
                    setExpandedIndex((current) => (current === index ? null : index))
                  }
                  onUpdate={(patch) => setScenes(updateScene(scenes, index, patch))}
                  onMoveUp={() => setScenes(reorderScenes(scenes, index, index - 1))}
                  onMoveDown={() => setScenes(reorderScenes(scenes, index, index + 1))}
                  onDuplicate={() => setScenes(duplicateScene(scenes, index))}
                  onDelete={() => {
                    setScenes(removeScene(scenes, index));
                    setExpandedIndex((current) => (current === index ? null : current));
                  }}
                  onMerge={() => {
                    setScenes(mergeScenes(scenes, index));
                    setExpandedIndex(null);
                  }}
                  onSplit={() => {
                    setScenes(splitScene(scenes, index));
                    setExpandedIndex(null);
                  }}
                  canMoveUp={index > 0}
                  canMoveDown={index < scenes.length - 1}
                  canMerge={index < scenes.length - 1}
                  canDelete={scenes.length > 1}
                />
              ))}
            </div>

            <Button variant="ghost" onClick={() => setScenes(addScene(scenes, scenes.length - 1))}>
              + Add Scene
            </Button>
          </Card>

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

          {publishError && <div className="story-architect-error">{publishError}</div>}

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
