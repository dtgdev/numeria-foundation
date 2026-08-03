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

import "./SceneCard.css";

interface SceneCardProps {
  scene: StoryArchitectSceneDraft;
  index: number;
  previousSceneTitle: string | null;
  nextSceneTitle: string | null;
  completeness: SceneCompleteness;
  stage: SceneLifecycleStage;
  onChangeStage: (stage: SceneLifecycleStage) => void;
  speakingRoleById: Map<string, SpeakingRole>;
  directorSuggestions: DirectorSuggestion[];
  resolvedHeroId: string;
  resolvedHeroName: string;
  heroOptions: HeroOption[];
  locationOptions: LocationOption[];
  entitiesById: Map<string, CanonEntity>;
  expanded: boolean;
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
 * already had. */
export default function SceneCard({
  scene,
  index,
  previousSceneTitle,
  nextSceneTitle,
  completeness,
  stage,
  onChangeStage,
  speakingRoleById,
  directorSuggestions,
  resolvedHeroId,
  resolvedHeroName,
  heroOptions,
  locationOptions,
  entitiesById,
  expanded,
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

  const beatLabel = BEAT_LABEL_BY_KEY[scene.narrative_beat] ?? scene.narrative_beat;
  const castIds = [resolvedHeroId, ...scene.characters].filter(Boolean);

  const reviewNotes = useMemo(
    () => computeSceneReviewNotes(scene.draft),
    [scene.draft],
  );

  return (
    <div
      id={`story-architect-scene-${index}`}
      className={`scene-card scene-card-canvas ${expanded ? "scene-card-active" : ""}`}
    >
      <div className="scene-card-toolbar">
        <div className="scene-card-toolbar-lead">
          <span className="scene-card-eyebrow">Scene {index + 1}</span>
          <StageStepper stage={stage} onChangeStage={onChangeStage} />
        </div>
        <div className="scene-card-toolbar-actions">
          <Button variant="ghost" disabled={!canMoveUp} onClick={onMoveUp} title="Move up">
            ↑
          </Button>
          <Button variant="ghost" disabled={!canMoveDown} onClick={onMoveDown} title="Move down">
            ↓
          </Button>
          <Button variant="ghost" onClick={onDuplicate} title="Duplicate">
            Duplicate
          </Button>
          <Button
            variant="ghost"
            disabled={!canDelete}
            onClick={onDelete}
            title="Delete"
          >
            Delete
          </Button>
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
                  <TextArea
                    className="scene-card-manuscript-textarea"
                    value={scene.draft}
                    rows={14}
                    placeholder="Write this scene's real prose here -- as long as it needs to be."
                    onChange={(event) => onUpdate({ draft: event.target.value })}
                  />
                  <p className="scene-card-manuscript-wordcount">
                    {wordCount(scene.draft)} words
                  </p>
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
                <>
                  <p className="scene-card-manuscript-approved-text">{scene.draft}</p>
                  <div className="scene-card-approved-banner">
                    <span aria-hidden="true">✓</span> Approved -- this scene's writing is locked in.
                  </div>
                  <div className="scene-card-stage-footer">
                    <Button variant="secondary" onClick={() => onChangeStage("write")}>
                      Revise
                    </Button>
                  </div>
                </>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
