import { useState } from "react";

import type { CanonEntity } from "../../../../../../api";
import type { StoryArchitectSceneDraft } from "../../../../../../api/storyArchitect";
import { Button, FormField, TextArea, TextInput } from "../../../../../../components/ui";
import GeometricAvatar from "../../../../../../components/ui/GeometricAvatar/GeometricAvatar";
import { getEntityAccent } from "../../../../../../theme/characterAccent";
import { NARRATIVE_BEATS } from "../../../../storyProfile";
import type { HeroOption, LocationOption } from "../../../../storyArchitectProfile";

import "./SceneCard.css";

interface SceneCardProps {
  scene: StoryArchitectSceneDraft;
  index: number;
  previousSceneTitle: string | null;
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

/** v4.10.0 -- "Visual Story Blueprint". Replaces the old always-open
 * form block with a two-mode card: Overview (title, beat, one-line
 * purpose, emotion, hero avatars, location, an inert illustration
 * placeholder, "Continues from Scene N") and Edit (every field from
 * the v4.8.0 form, unchanged -- same `onUpdate()` -> `updateScene()`
 * call, same Canon-editable data). Nothing about *what* is editable
 * or *how* it's saved changed; only when the fields are visible. */
export default function SceneCard({
  scene,
  index,
  previousSceneTitle,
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

  return (
    <div
      id={`story-architect-scene-${index}`}
      className={`scene-card ${expanded ? "scene-card-active" : ""}`}
    >
      <div className="scene-card-toolbar">
        <span className="scene-card-eyebrow">Scene {index + 1}</span>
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

      <button
        type="button"
        className="scene-card-overview"
        onClick={onToggleExpand}
        aria-expanded={expanded}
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
            return (
              <span key={id} className="scene-card-cast-member">
                <GeometricAvatar
                  size={22}
                  accent={entity ? getEntityAccent(entity) : undefined}
                />
                {name}
              </span>
            );
          })}
        </div>

        {scene.location_name && (
          <p className="scene-card-location">📍 {scene.location_name}</p>
        )}

        {previousSceneTitle && (
          <p className="scene-card-dependency">
            Continues from <strong>{previousSceneTitle}</strong>
          </p>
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

        <span className="scene-card-toggle-hint">
          {expanded ? "Tap to collapse" : "Tap to edit"}
        </span>
      </button>

      {expanded && (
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

          <FormField label="Summary">
            <TextArea
              value={scene.summary}
              rows={3}
              onChange={(event) => onUpdate({ summary: event.target.value })}
            />
          </FormField>
        </div>
      )}
    </div>
  );
}
