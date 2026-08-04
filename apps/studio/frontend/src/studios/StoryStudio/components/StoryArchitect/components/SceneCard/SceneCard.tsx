import { useMemo, useState } from "react";

import type { CanonEntity } from "../../../../../../api";
import type { StoryArchitectSceneDraft } from "../../../../../../api/storyArchitect";
import { Badge, Button, FormField, TextArea, TextInput } from "../../../../../../components/ui";
import GeometricAvatar from "../../../../../../components/ui/GeometricAvatar/GeometricAvatar";
import { getEntityAccent } from "../../../../../../theme/characterAccent";
import { NARRATIVE_BEATS } from "../../../../storyProfile";
import {
  computeSceneReviewNotes,
  SCENE_LIFECYCLE_STAGES,
} from "../../../../storyArchitectProfile";
import type {
  DirectorSuggestion,
  HeroOption,
  LocationOption,
  SceneCompleteness,
  SceneLifecycleStage,
  SpeakingRole,
} from "../../../../storyArchitectProfile";

import {
  buildContinuityChecklist,
  buildNextScenePreview,
  buildPreviousSceneRecap,
  buildSceneCompletionSummary,
  buildWritingMission,
  computeSceneReadiness,
} from "../../storyJourney";
import type { JourneyStep } from "../../storyJourney";

import SceneCompletionPanel from "../SceneCompletionPanel/SceneCompletionPanel";
import SceneOpeningBriefing from "../SceneOpeningBriefing/SceneOpeningBriefing";
import SceneReadingMode from "../SceneReadingMode/SceneReadingMode";
import StoryEditorChat from "../StoryEditorChat/StoryEditorChat";
import WriteCoPilotMenu from "../WriteCoPilotMenu/WriteCoPilotMenu";

import "./SceneCard.css";

interface SceneCardProps {
  scene: StoryArchitectSceneDraft;
  index: number;
  totalScenes: number;
  previousSceneTitle: string | null;
  nextSceneTitle: string | null;
  completeness: SceneCompleteness;
  stage: SceneLifecycleStage;
  onChangeStage: (stage: SceneLifecycleStage) => void;
  speakingRoleById: Map<string, SpeakingRole>;
  directorSuggestions: DirectorSuggestion[];
  resolvedHeroId: string;
  resolvedHeroName: string;
  /** v4.11.2 -- grounds the floating Co-Pilot's "Ground in the Symbol"
   * and "Simplify for Age" actions in the same real Blueprint fields
   * the rest of the Story Architect already uses -- never invented. */
  primaryConceptName: string;
  targetAgeLabel: string;
  heroOptions: HeroOption[];
  locationOptions: LocationOption[];
  entitiesById: Map<string, CanonEntity>;
  /** v4.15.0 -- "Guided Story Journey". The full scene list (so this
   * card can build its own real previous-recap/next-preview/
   * continuity without a second data layer), the audience band, a
   * resolved id->name map for continuity/completion-summary cast
   * mentions, the shared per-scene journey state for the embedded
   * compact timeline, whether the previous scene is Approved (Scene
   * Readiness's "Previous Scene" check), and the callbacks a
   * completed scene's forward action needs. */
  scenes: StoryArchitectSceneDraft[];
  targetAgeMin: number;
  targetAgeMax: number;
  castNameById: Map<string, string>;
  journeySteps: JourneyStep[];
  previousSceneApproved: boolean;
  onSelectScene: (index: number) => void;
  onAdvanceToNextScene: () => void;
  expanded: boolean;
  /** v4.11.2 -- when true, this SceneCard is rendered inside the
   * Focus Writing layout (wider canvas, taller manuscript textarea).
   * Purely a CSS hook -- no behavior changes. */
  focusMode?: boolean;
  onToggleExpand: () => void;
  onUpdate: (patch: Partial<StoryArchitectSceneDraft>) => void;
  onMoveUp: () => void;
  onMoveDown: () => void;
  onDuplicate: () => void;
  onDelete: () => void;
  onMerge: () => void;
  onSplit: () => void;
  canMoveUp: boolean;
  canMoveDown: boolean;
  canMerge: boolean;
  canDelete: boolean;
}

const BEAT_LABEL_BY_KEY: Record<string, string> = Object.fromEntries(
  NARRATIVE_BEATS.map((beat) => [beat.key, beat.label]),
);

const ROLE_LABEL: Record<SpeakingRole, string> = {
  lead: "Lead",
  supporting: "Supporting",
  cameo: "Cameo",
};

const ROLE_TONE: Record<SpeakingRole, "brand" | "learning" | "neutral"> = {
  lead: "brand",
  supporting: "learning",
  cameo: "neutral",
};

function wordCount(text: string): number {
  const trimmed = text.trim();
  return trimmed.length === 0 ? 0 : trimmed.split(/\s+/).filter(Boolean).length;
}

/** v4.11.0 -- "Architect as Primary Workspace". A small stepper of the
 * four `SceneLifecycleStage`s -- clickable in either direction (never
 * hard-gated; an author who wants to jump straight to Review or back
 * to Blueprint always can), with the current stage highlighted. Sits
 * where the old Draft/Ready `Badge` used to (that 2-state signal is
 * now subsumed: Blueprint stage still uses `completeness` internally
 * to decide whether "Start Writing" is ready to enable). */
function StageStepper({
  stage,
  onChangeStage,
}: {
  stage: SceneLifecycleStage;
  onChangeStage: (stage: SceneLifecycleStage) => void;
}) {
  return (
    <div className="scene-card-stage-stepper" role="tablist" aria-label="Scene stage">
      {SCENE_LIFECYCLE_STAGES.map((entry) => (
        <button
          key={entry.key}
          type="button"
          role="tab"
          aria-selected={stage === entry.key}
          className={`scene-card-stage-pill scene-card-stage-pill-${entry.key} ${
            stage === entry.key ? "scene-card-stage-pill-active" : ""
          }`}
          onClick={() => onChangeStage(entry.key)}
        >
          {entry.label}
        </button>
      ))}
    </div>
  );
}

/** v4.10.0 -- "Visual Story Blueprint". Replaces the old always-open
 * form block with a two-mode card: Overview (title, beat, one-line
 * purpose, emotion, hero avatars, location, an inert illustration
 * placeholder, "Continues from Scene N") and Edit (every field from
 * the v4.8.0 form, unchanged -- same `onUpdate()` -> `updateScene()`
 * call, same Canon-editable data). Nothing about *what* is editable
 * or *how* it's saved changed; only when the fields are visible.
 *
 * v4.10.1 -- "Living Storyboard". Now doubles as the single large
 * "canvas" panel below the Filmstrip (only the active scene ever
 * renders this component). Adds: a speaking-role Badge per cast
 * member (`computeSpeakingRoles()`), a "Leads to Scene N" line beside
 * the existing "Continues from", a Draft/Ready status Badge
 * (`computeSceneCompleteness()`), and a non-intrusive AI Director
 * Suggestions list (`computeDirectorSuggestions()`, max 3) shown only
 * in Overview mode so it never sits on top of the edit form.
 *
 * v4.11.0 -- "Architect as Primary Workspace". The canvas now carries
 * a real per-scene lifecycle: Blueprint (this component's original
 * Overview/Edit pair, unchanged) -> Write (a large manuscript
 * textarea bound to the new `scene.draft` field -- the "write right
 * here" real estate the author asked for, replacing the illustration
 * placeholder/Director's Notes for the duration of this stage only)
 * -> Review (the same draft text plus `computeSceneReviewNotes()`
 * coaching, reusing `copilotProfile.ts`'s existing Story Coach
 * heuristics) -> Approved (a calm read-only confirmation). The
 * `StageStepper` above replaces the old Draft/Ready `Badge`; nothing
 * about Blueprint-stage editing changed -- it's reachable at every
 * stage via the same title-click-to-edit toggle this component
 * already had.
 *
 * v4.11.2 -- "Living Writing Experience". Two changes inside the
 * manuscript view: a floating `WriteCoPilotMenu` (Write stage only --
 * a single consolidated AI entry point instead of a row of buttons)
 * and a "Read" trigger (Write/Review/Approved) that opens
 * `SceneReadingMode`, a distraction-free single-scene overlay. The
 * toolbar also declutters once a scene leaves Blueprint: Move/
 * Duplicate/Delete fold into the existing "More" menu so only the
 * stage stepper and Read/More stay visible on the manuscript surface
 * -- the PRD's "only one primary action visible at any moment." */
export default function SceneCard({
  scene,
  index,
  totalScenes,
  previousSceneTitle,
  nextSceneTitle,
  completeness,
  stage,
  onChangeStage,
  speakingRoleById,
  directorSuggestions,
  resolvedHeroId,
  resolvedHeroName,
  primaryConceptName,
  targetAgeLabel,
  heroOptions,
  locationOptions,
  entitiesById,
  scenes,
  targetAgeMin,
  targetAgeMax,
  castNameById,
  journeySteps,
  previousSceneApproved,
  onSelectScene,
  onAdvanceToNextScene,
  expanded,
  focusMode = false,
  onToggleExpand,
  onUpdate,
  onMoveUp,
  onMoveDown,
  onDuplicate,
  onDelete,
  onMerge,
  onSplit,
  canMoveUp,
  canMoveDown,
  canMerge,
  canDelete,
}: SceneCardProps) {
  const [moreOpen, setMoreOpen] = useState(false);
  const [readingOpen, setReadingOpen] = useState(false);

  const beatLabel = BEAT_LABEL_BY_KEY[scene.narrative_beat] ?? scene.narrative_beat;
  const castIds = [resolvedHeroId, ...scene.characters].filter(Boolean);
  const isBlueprintStage = stage === "blueprint";

  const reviewNotes = useMemo(
    () => computeSceneReviewNotes(scene.draft),
    [scene.draft],
  );

  // v4.15.0 -- "Guided Story Journey". Every value below traces back
  // to a real field on `scenes`/`scene` (or an author's own stage
  // clicks) -- see `storyJourney.ts`'s own doc comment for the "no
  // fabricated observations" discipline this follows.
  const nextScenePreview = useMemo(
    () => buildNextScenePreview(scenes, index),
    [scenes, index],
  );

  const previousRecap = useMemo(
    () => buildPreviousSceneRecap(scenes, index),
    [scenes, index],
  );

  const writingMission = useMemo(() => buildWritingMission(scene), [scene]);

  const continuityItems = useMemo(
    () =>
      buildContinuityChecklist(
        scenes,
        index,
        resolvedHeroName,
        targetAgeMin,
        targetAgeMax,
        castNameById,
      ),
    [scenes, index, resolvedHeroName, targetAgeMin, targetAgeMax, castNameById],
  );

  const readiness = useMemo(
    () =>
      computeSceneReadiness(scene, resolvedHeroId, index, previousSceneApproved, continuityItems),
    [scene, resolvedHeroId, index, previousSceneApproved, continuityItems],
  );

  const completionSummary = useMemo(() => {
    const castNames = scene.characters
      .filter((id) => id !== resolvedHeroId)
      .map((id) => castNameById.get(id))
      .filter((name): name is string => Boolean(name));
    return buildSceneCompletionSummary(scene, resolvedHeroName, castNames);
  }, [scene, resolvedHeroId, resolvedHeroName, castNameById]);

  return (
    <div
      id={`story-architect-scene-${index}`}
      className={`scene-card scene-card-canvas ${focusMode ? "scene-card-canvas-focus" : ""} ${
        expanded ? "scene-card-active" : ""
      }`}
    >
      <div className="scene-card-toolbar">
        <div className="scene-card-toolbar-lead">
          <span className="scene-card-eyebrow">Scene {index + 1}</span>
          <StageStepper stage={stage} onChangeStage={onChangeStage} />
        </div>
        <div className="scene-card-toolbar-actions">
          {isBlueprintStage && (
            <>
              <Button variant="ghost" disabled={!canMoveUp} onClick={onMoveUp} title="Move up">
                ↑
              </Button>
              <Button variant="ghost" disabled={!canMoveDown} onClick={onMoveDown} title="Move down">
                ↓
              </Button>
              <Button variant="ghost" onClick={onDuplicate} title="Duplicate">
                Duplicate
              </Button>
              <Button variant="ghost" disabled={!canDelete} onClick={onDelete} title="Delete">
                Delete
              </Button>
            </>
          )}
          {!isBlueprintStage && (
            <Button variant="ghost" onClick={() => setReadingOpen(true)} title="Reading Mode">
              👁 Read
            </Button>
          )}
          <div
            className="scene-card-more"
            onBlur={(event) => {
              if (!event.currentTarget.contains(event.relatedTarget as Node)) {
                setMoreOpen(false);
              }
            }}
          >
            <Button
              variant="ghost"
              aria-haspopup="true"
              aria-expanded={moreOpen}
              onClick={() => setMoreOpen((value) => !value)}
            >
              More ⋯
            </Button>
            {moreOpen && (
              <div className="scene-card-more-menu" role="menu">
                {!isBlueprintStage && (
                  <>
                    <button
                      type="button"
                      role="menuitem"
                      disabled={!canMoveUp}
                      onClick={() => {
                        onMoveUp();
                        setMoreOpen(false);
                      }}
                    >
                      Move up ↑
                    </button>
                    <button
                      type="button"
                      role="menuitem"
                      disabled={!canMoveDown}
                      onClick={() => {
                        onMoveDown();
                        setMoreOpen(false);
                      }}
                    >
                      Move down ↓
                    </button>
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => {
                        onDuplicate();
                        setMoreOpen(false);
                      }}
                    >
                      Duplicate
                    </button>
                    <button
                      type="button"
                      role="menuitem"
                      disabled={!canDelete}
                      onClick={() => {
                        onDelete();
                        setMoreOpen(false);
                      }}
                    >
                      Delete
                    </button>
                  </>
                )}
                <button
                  type="button"
                  role="menuitem"
                  disabled={!canMerge}
                  onClick={() => {
                    onMerge();
                    setMoreOpen(false);
                  }}
                >
                  Merge with next ↓
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    onSplit();
                    setMoreOpen(false);
                  }}
                >
                  Split scene
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      {expanded ? (
        <div className="scene-card-edit">
          <FormField label="Title">
            <TextInput
              value={scene.title}
              onChange={(event) => onUpdate({ title: event.target.value })}
            />
          </FormField>

          <div className="scene-card-edit-fields">
            <FormField label="Narrative Purpose">
              <TextInput
                value={scene.narrative_purpose}
                onChange={(event) => onUpdate({ narrative_purpose: event.target.value })}
              />
            </FormField>
            <FormField label="Educational Purpose">
              <TextInput
                value={scene.educational_purpose}
                onChange={(event) => onUpdate({ educational_purpose: event.target.value })}
              />
            </FormField>
            <FormField label="Narrative Beat">
              <select
                className="numeria-text-input"
                value={scene.narrative_beat}
                onChange={(event) => onUpdate({ narrative_beat: event.target.value })}
              >
                {NARRATIVE_BEATS.map((beat) => (
                  <option key={beat.key} value={beat.key}>
                    {beat.label}
                  </option>
                ))}
              </select>
            </FormField>
            <FormField label="Emotion">
              <TextInput
                value={scene.emotion ?? ""}
                onChange={(event) => onUpdate({ emotion: event.target.value || null })}
              />
            </FormField>
          </div>

          <div className="scene-card-edit-fields">
            <FormField
              label="Characters"
              description={`${resolvedHeroName || "Hero"} is always included.`}
            >
              <select
                className="numeria-text-input"
                multiple
                value={scene.characters}
                onChange={(event) =>
                  onUpdate({
                    characters: Array.from(event.target.selectedOptions)
                      .map((option) => option.value)
                      .filter((id) => id !== resolvedHeroId),
                  })
                }
              >
                {heroOptions
                  .filter((hero) => hero.id !== resolvedHeroId)
                  .map((hero) => (
                    <option key={hero.id} value={hero.id}>
                      {hero.name}
                    </option>
                  ))}
              </select>
            </FormField>
            <FormField label="Location">
              <select
                className="numeria-text-input"
                value={scene.location_id ?? ""}
                onChange={(event) => {
                  const selectedId = event.target.value || null;
                  const selected = locationOptions.find(
                    (location) => location.id === selectedId,
                  );
                  onUpdate({
                    location_id: selectedId,
                    location_name: selected?.name ?? null,
                  });
                }}
              >
                <option value="">No location set</option>
                {locationOptions.map((location) => (
                  <option key={location.id} value={location.id}>
                    {location.name}
                  </option>
                ))}
              </select>
            </FormField>
          </div>

          <FormField label="Summary" description="A short synopsis -- not the manuscript. Write the scene's prose in the Write stage.">
            <TextArea
              value={scene.summary}
              rows={3}
              onChange={(event) => onUpdate({ summary: event.target.value })}
            />
          </FormField>

          <Button variant="ghost" onClick={onToggleExpand}>
            Done editing
          </Button>
        </div>
      ) : (
        <>
          {stage === "blueprint" && (
            <div
              className="scene-card-overview"
              role="button"
              tabIndex={0}
              aria-expanded={expanded}
              onClick={onToggleExpand}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  onToggleExpand();
                }
              }}
            >
              <h4 className="scene-card-title">{scene.title || "Untitled scene"}</h4>

              <div className="scene-card-meta-row">
                <span className="scene-card-beat">{beatLabel}</span>
                {scene.emotion && <span className="scene-card-emotion">{scene.emotion}</span>}
              </div>

              {scene.narrative_purpose && (
                <p className="scene-card-purpose">{scene.narrative_purpose}</p>
              )}

              <div className="scene-card-cast">
                {castIds.map((id) => {
                  const entity = entitiesById.get(id);
                  const name = entity?.name ?? heroOptions.find((h) => h.id === id)?.name ?? "";
                  if (!name) return null;
                  const role = speakingRoleById.get(id);
                  return (
                    <span key={id} className="scene-card-cast-member">
                      <GeometricAvatar
                        size={22}
                        accent={entity ? getEntityAccent(entity) : undefined}
                      />
                      {name}
                      {role && (
                        <Badge tone={ROLE_TONE[role]} className="scene-card-role-badge">
                          {ROLE_LABEL[role]}
                        </Badge>
                      )}
                    </span>
                  );
                })}
              </div>

              {scene.location_name && (
                <p className="scene-card-location">📍 {scene.location_name}</p>
              )}

              {(previousSceneTitle || nextSceneTitle) && (
                <div className="scene-card-dependencies">
                  {previousSceneTitle && (
                    <p className="scene-card-dependency">
                      Continues from <strong>{previousSceneTitle}</strong>
                    </p>
                  )}
                  {nextSceneTitle && (
                    <p className="scene-card-dependency">
                      Leads to <strong>{nextSceneTitle}</strong>
                    </p>
                  )}
                </div>
              )}

              <div className="scene-card-illustration">
                <span className="scene-card-illustration-label">Scene Illustration</span>
                <span className="scene-card-illustration-status">Not generated yet</span>
                <span
                  className="scene-card-illustration-cta"
                  title="Available once this story is published to Artwork Studio"
                >
                  Generate Concept Art
                </span>
              </div>

              {directorSuggestions.length > 0 && (
                <div className="scene-card-director-suggestions">
                  <span className="scene-card-director-suggestions-label">Director's Notes</span>
                  <ul>
                    {directorSuggestions.map((suggestion) => (
                      <li key={suggestion.id}>{suggestion.message}</li>
                    ))}
                  </ul>
                </div>
              )}

              <span className="scene-card-toggle-hint">
                {expanded ? "Tap to collapse" : "Tap to edit"}
              </span>
            </div>
          )}

          {stage === "blueprint" && (
            <div className="scene-card-stage-footer">
              <Button
                onClick={() => onChangeStage("write")}
                disabled={completeness !== "ready"}
                title={
                  completeness === "ready"
                    ? undefined
                    : "Fill in the Blueprint fields above (title, purposes, emotion, summary) before writing the scene."
                }
              >
                Start Writing →
              </Button>
            </div>
          )}

          {(stage === "write" || stage === "review" || stage === "approved") && (
            <div className="scene-card-manuscript">
              <h4 className="scene-card-title scene-card-manuscript-title">
                {scene.title || "Untitled scene"}
              </h4>
              <div className="scene-card-meta-row">
                <span className="scene-card-beat">{beatLabel}</span>
                {scene.emotion && <span className="scene-card-emotion">{scene.emotion}</span>}
              </div>

              {stage === "write" && (
                <>
                  <SceneOpeningBriefing
                    sceneNumber={index + 1}
                    previousRecap={previousRecap}
                    mission={writingMission}
                    continuityItems={continuityItems}
                    readiness={readiness}
                  />
                  <StoryEditorChat
                    context={{
                      heroName: resolvedHeroName,
                      sceneTitle: scene.title,
                      narrativePurpose: scene.narrative_purpose,
                      educationalPurpose: scene.educational_purpose,
                      emotion: scene.emotion ?? "",
                    }}
                  />
                  <TextArea
                    className="scene-card-manuscript-textarea"
                    value={scene.draft}
                    rows={14}
                    placeholder="Write this scene's real prose here -- as long as it needs to be."
                    onChange={(event) => onUpdate({ draft: event.target.value })}
                  />
                  <div className="scene-card-manuscript-footer-row">
                    <p className="scene-card-manuscript-wordcount">
                      {wordCount(scene.draft)} words
                    </p>
                    <WriteCoPilotMenu
                      context={{
                        heroName: resolvedHeroName,
                        conceptName: primaryConceptName,
                        sceneEmotion: scene.emotion ?? "",
                        targetAgeLabel,
                        manuscriptText: scene.draft,
                      }}
                      onApply={(nextText) => onUpdate({ draft: nextText })}
                      onCheckLearning={() => onChangeStage("review")}
                    />
                  </div>
                  <div className="scene-card-stage-footer">
                    <Button variant="secondary" onClick={() => onChangeStage("blueprint")}>
                      ← Back to Blueprint
                    </Button>
                    <Button
                      onClick={() => onChangeStage("review")}
                      disabled={scene.draft.trim().length === 0}
                    >
                      Ready for Review →
                    </Button>
                  </div>
                </>
              )}

              {stage === "review" && (
                <>
                  <TextArea
                    className="scene-card-manuscript-textarea"
                    value={scene.draft}
                    rows={10}
                    onChange={(event) => onUpdate({ draft: event.target.value })}
                  />
                  <p className="scene-card-manuscript-wordcount">
                    {wordCount(scene.draft)} words
                  </p>

                  {reviewNotes.length > 0 && (
                    <div className="scene-card-director-suggestions">
                      <span className="scene-card-director-suggestions-label">Review Notes</span>
                      <ul>
                        {reviewNotes.map((note) => (
                          <li key={note.id}>{note.message}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  <div className="scene-card-stage-footer">
                    <Button variant="secondary" onClick={() => onChangeStage("write")}>
                      ← Back to Write
                    </Button>
                    <Button onClick={() => onChangeStage("approved")}>Approve Scene ✓</Button>
                  </div>
                </>
              )}

              {stage === "approved" && (
                <SceneCompletionPanel
                  sceneNumber={index + 1}
                  totalScenes={totalScenes}
                  summary={completionSummary}
                  nextScene={nextScenePreview}
                  journeySteps={journeySteps}
                  onSelectScene={onSelectScene}
                  onContinueNext={onAdvanceToNextScene}
                  onRevise={() => onChangeStage("write")}
                />
              )}
            </div>
          )}
        </>
      )}

      {readingOpen && (
        <SceneReadingMode
          scene={scene}
          sceneNumber={index + 1}
          totalScenes={totalScenes}
          onClose={() => setReadingOpen(false)}
        />
      )}
    </div>
  );
}
