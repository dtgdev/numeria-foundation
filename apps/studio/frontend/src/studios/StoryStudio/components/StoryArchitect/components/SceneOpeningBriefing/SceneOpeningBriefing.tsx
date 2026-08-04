import { useState } from "react";

import type {
  ContinuityItem,
  PreviousSceneRecap,
  SceneReadiness,
  WritingMission,
} from "../../storyJourney";

import "./SceneOpeningBriefing.css";

interface SceneOpeningBriefingProps {
  sceneNumber: number;
  previousRecap: PreviousSceneRecap | null;
  mission: WritingMission;
  continuityItems: ContinuityItem[];
  readiness: SceneReadiness;
}

/** v4.15.0 -- "Guided Story Journey" (Tasks 5-8). Shown once, at the
 * top of a scene's Write stage, before the manuscript textarea --
 * "Previously" (Task 5, the prior scene's own real `summary`/last
 * written line), "Today's Mission" (Task 6, this scene's own real
 * `narrative_purpose`/`educational_purpose`/`emotion`/`summary`),
 * "Carry Forward" (Task 7, concrete recurring-cast/setting/emotion
 * continuity signals -- see `buildContinuityChecklist()`'s own doc
 * comment for why this deliberately avoids inventing literary
 * motifs), and "Scene Ready" (Task 8, a real Hero/setting/purpose/
 * learning-goal/previous-scene/continuity gate). Collapsible rather
 * than dismissed-forever -- an author who wants to re-check the
 * recap or readiness mid-write can reopen it without losing their
 * place, but it doesn't stay pinned open competing with the
 * manuscript for space once acknowledged. */
export default function SceneOpeningBriefing({
  sceneNumber,
  previousRecap,
  mission,
  continuityItems,
  readiness,
}: SceneOpeningBriefingProps) {
  const [expanded, setExpanded] = useState(true);

  return (
    <div className="scene-opening-briefing">
      <button
        type="button"
        className="scene-opening-briefing-toggle"
        onClick={() => setExpanded((value) => !value)}
        aria-expanded={expanded}
      >
        📋 Scene {sceneNumber} Briefing
        {!expanded && (
          <span className="scene-opening-briefing-toggle-hint">
            {readiness.readyCount}/{readiness.totalCount} ready
          </span>
        )}
        <span aria-hidden="true">{expanded ? "▾" : "▸"}</span>
      </button>

      {expanded && (
        <div className="scene-opening-briefing-body">
          {previousRecap && (
            <div className="scene-opening-briefing-section">
              <p className="scene-opening-briefing-label">Previously</p>
              {previousRecap.recapLines.length > 0 ? (
                <ul className="scene-opening-briefing-recap">
                  {previousRecap.recapLines.map((line) => (
                    <li key={line}>{line}</li>
                  ))}
                </ul>
              ) : (
                <p className="scene-opening-briefing-empty">
                  {previousRecap.previousTitle} hasn't been summarized yet.
                </p>
              )}
              {previousRecap.endingQuote && (
                <p className="scene-opening-briefing-quote">
                  Ending: &ldquo;{previousRecap.endingQuote}&rdquo;
                </p>
              )}
            </div>
          )}

          <div className="scene-opening-briefing-section">
            <p className="scene-opening-briefing-label">Today's Mission</p>
            <p className="scene-opening-briefing-mission-headline">{mission.headline}</p>
            {mission.teaches && (
              <p className="scene-opening-briefing-mission-field">
                <span>Teaches</span> {mission.teaches}
              </p>
            )}
            {mission.feeling && (
              <p className="scene-opening-briefing-mission-field">
                <span>Feeling</span> {mission.feeling}
              </p>
            )}
            {mission.synopsis && (
              <p className="scene-opening-briefing-mission-synopsis">{mission.synopsis}</p>
            )}
          </div>

          {continuityItems.length > 0 && (
            <div className="scene-opening-briefing-section">
              <p className="scene-opening-briefing-label">Carry Forward</p>
              <ul className="scene-opening-briefing-continuity">
                {continuityItems.map((item) => (
                  <li key={item.key}>
                    <span aria-hidden="true">{item.met ? "✓" : "○"}</span> {item.label}
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="scene-opening-briefing-section">
            <p className="scene-opening-briefing-label">
              Scene Ready ({readiness.readyCount}/{readiness.totalCount})
            </p>
            <div className="scene-opening-briefing-readiness">
              {readiness.items.map((item) => (
                <span
                  key={item.key}
                  className={`scene-opening-briefing-readiness-chip ${
                    item.met
                      ? "scene-opening-briefing-readiness-chip-met"
                      : "scene-opening-briefing-readiness-chip-unmet"
                  }`}
                >
                  {item.met ? "✓" : "○"} {item.label}
                </span>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
