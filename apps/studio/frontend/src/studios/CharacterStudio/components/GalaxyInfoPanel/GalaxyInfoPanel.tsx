import "./GalaxyInfoPanel.css";

import {
  EXPLORATION_STATE_LABELS,
  GALAXY_LABELS,
  GALAXY_SUBTITLES,
  type GalaxyDiscoverySummary,
  type UniverseGalaxyKey,
} from "../../universeProfile";
import type { GalaxyExplorationState } from "../../../../api/galaxies";

/**
 * v2.7.0 -- "Cosmos Exploration Experience". "Clicking a galaxy
 * should reveal a lightweight information panel... that makes
 * galaxies feel like real places rather than just background
 * decorations." Mounted in `FocusCosmosShell`'s existing
 * `.focus-cosmos-inspector` slot -- the same glass-panel real estate
 * `UniverseHeroInspector` occupies when a hero is selected instead,
 * never both at once (selecting a hero always supersedes a galaxy's
 * own panel). Every number here is real: `summary` comes from
 * `summarizeGalaxyDiscovery()`, counting the same `UniverseStar[]`
 * the map itself renders, and `constellationCount` is the same count
 * `CharacterUniverse`'s own galaxy label already surfaces. Nothing on
 * this panel is a placeholder.
 */
export interface GalaxyInfoPanelProps {
  galaxy: UniverseGalaxyKey;
  explorationState: GalaxyExplorationState | null;
  summary: GalaxyDiscoverySummary;
  constellationCount: number;
  onExploreGalaxy: () => void;
  onClose: () => void;
}

export default function GalaxyInfoPanel({
  galaxy,
  explorationState,
  summary,
  constellationCount,
  onExploreGalaxy,
  onClose,
}: GalaxyInfoPanelProps) {
  const stateLabel = explorationState ? EXPLORATION_STATE_LABELS[explorationState] : "Explored";
  const subtitle = GALAXY_SUBTITLES[galaxy];
  const hasHeroes = summary.heroCount > 0;

  return (
    <div className="galaxy-info-panel">
      <button
        type="button"
        className="galaxy-info-panel-close"
        onClick={onClose}
        aria-label="Close galaxy panel"
      >
        &times;
      </button>

      <p className="galaxy-info-panel-eyebrow">Galaxy</p>
      <h2 className="galaxy-info-panel-title">{GALAXY_LABELS[galaxy]}</h2>
      {subtitle ? <p className="galaxy-info-panel-subtitle">{subtitle}</p> : null}

      <div
        className={[
          "galaxy-info-panel-status",
          `galaxy-info-panel-status-${explorationState ?? "active"}`,
        ].join(" ")}
      >
        {stateLabel}
      </div>

      <dl className="galaxy-info-panel-stats">
        <div className="galaxy-info-panel-stat">
          <dt>Heroes</dt>
          <dd>{summary.heroCount}</dd>
        </div>
        <div className="galaxy-info-panel-stat">
          <dt>Constellations</dt>
          <dd>{constellationCount}</dd>
        </div>
        <div className="galaxy-info-panel-stat">
          <dt>Stories</dt>
          <dd>{summary.storyCount}</dd>
        </div>
        <div className="galaxy-info-panel-stat">
          <dt>Lessons</dt>
          <dd>{summary.lessonCount}</dd>
        </div>
      </dl>

      {hasHeroes ? (
        <button type="button" className="galaxy-info-panel-explore" onClick={onExploreGalaxy}>
          Explore Galaxy
        </button>
      ) : (
        <p className="galaxy-info-panel-empty">
          No heroes have arrived here yet -- future mathematical adventures begin here.
        </p>
      )}
    </div>
  );
}
