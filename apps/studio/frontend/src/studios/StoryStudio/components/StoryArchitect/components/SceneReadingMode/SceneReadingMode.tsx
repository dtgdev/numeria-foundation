import type { StoryArchitectSceneDraft } from "../../../../../../api/storyArchitect";

import "./SceneReadingMode.css";

interface SceneReadingModeProps {
  scene: StoryArchitectSceneDraft;
  sceneNumber: number;
  totalScenes: number;
  onClose: () => void;
}

/** v4.11.2 -- "Living Writing Experience" (Reading Mode). A
 * distraction-free overlay for one Scene's actual manuscript prose
 * (`scene.draft`), reusing `StoryPreview.css`'s fixed-overlay/fade-in
 * conventions but scoped to the single scene the author is working on
 * rather than the whole story -- satisfies the PRD's "Reading Mode
 * hides all editing controls" acceptance criterion directly: no
 * textarea, no buttons other than Close, nothing editable rendered at
 * all. If the scene has no draft yet, says so honestly rather than
 * showing the short `summary` synopsis as if it were finished prose --
 * those are different fields with different purposes (see
 * `storyArchitectProfile.ts`'s v4.11.0 `draft`/`summary` distinction). */
export default function SceneReadingMode({
  scene,
  sceneNumber,
  totalScenes,
  onClose,
}: SceneReadingModeProps) {
  const paragraphs = scene.draft
    .split(/\n{2,}/)
    .map((paragraph) => paragraph.trim())
    .filter(Boolean);

  return (
    <div className="scene-reading-overlay" role="dialog" aria-modal="true" aria-label="Reading mode">
      <div className="scene-reading">
        <div className="scene-reading-header">
          <span className="scene-reading-eyebrow">
            Scene {sceneNumber} of {totalScenes} · Reading Mode
          </span>
          <button type="button" className="scene-reading-close" onClick={onClose} aria-label="Close reading mode">
            ✕
          </button>
        </div>

        <div className="scene-reading-body">
          <h3 className="scene-reading-title">{scene.title || "Untitled scene"}</h3>

          {paragraphs.length > 0 ? (
            paragraphs.map((paragraph, index) => (
              <p key={index} className="scene-reading-paragraph">
                {paragraph}
              </p>
            ))
          ) : (
            <p className="scene-reading-empty">
              There's no manuscript prose written for this scene yet.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
