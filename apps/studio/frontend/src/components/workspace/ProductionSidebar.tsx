import { useMemo } from "react";

import useStudio from "../../hooks/useStudio";
import {
  buildBookTimeline,
  resolveSceneWorkspace,
} from "../../shared/navigator/navigatorProfile";
import type { StageState } from "../../studios/DashboardStudio/dashboardProfile";

import "./ProductionSidebar.css";

/** v1.14.0 -- "Unified Creative Workspace". The spec's Production
 * Sidebar: "Every Studio includes a Production Sidebar... Always
 * visible." Mounted once inside `StudioInspector` (the shell's
 * already-global right rail, v0.53.0) rather than plumbed into each
 * of ~22 Studios individually -- same reasoning as `ContextBanner`'s
 * single global mount in v1.13.0.
 *
 * Reuses `navigatorProfile.resolveSceneWorkspace()`/`buildBookTimeline()`
 * (v1.13.0) rather than recomputing status -- no new resolution logic,
 * only a new place to render it. Vocabulary note: the spec's mockup
 * lists a bare "Scene" row, but a Scene's production status isn't a
 * single field in this Foundation's Canon -- it's Illustration status
 * + Voice status + Book placement, each already tracked separately
 * (`resolveSceneWorkspace`'s `artworkState`/`voiceState`/`bookId`).
 * This component shows those three rows instead of inventing a
 * compound "Scene" status field. */

function stateTone(state: StageState): string {
  switch (state) {
    case "ready":
    case "published":
      return "success";
    case "in_progress":
      return "brand";
    case "needs_review":
      return "warning";
    case "blocked":
      return "danger";
    case "not_started":
    default:
      return "neutral";
  }
}

interface Row {
  label: string;
  detail: string;
  state: StageState;
  onClick?: () => void;
}

export default function ProductionSidebar() {
  const { entities, activeBookId, activeSceneId, setActiveSection, selectEntity } = useStudio();

  const sceneWorkspace = useMemo(
    () => (activeSceneId ? resolveSceneWorkspace(entities, activeSceneId) : null),
    [entities, activeSceneId],
  );

  const bookId = sceneWorkspace?.bookId ?? activeBookId ?? null;

  const timeline = useMemo(
    () => (bookId ? buildBookTimeline(entities, bookId) : null),
    [entities, bookId],
  );

  if (!activeBookId && !activeSceneId) {
    return null;
  }

  const rows: Row[] = [];

  if (sceneWorkspace) {
    rows.push({
      label: "Illustration",
      detail: sceneWorkspace.artworkDetail,
      state: sceneWorkspace.artworkState,
      onClick: () => {
        selectEntity(activeSceneId!);
        setActiveSection("artwork");
      },
    });
    rows.push({
      label: "Voice",
      detail: sceneWorkspace.voiceDetail,
      state: sceneWorkspace.voiceState,
      onClick: () => {
        selectEntity(activeSceneId!);
        setActiveSection("artwork");
      },
    });
    rows.push({
      label: "Book",
      detail: sceneWorkspace.bookTitle
        ? sceneWorkspace.pageNumber
          ? `Page ${sceneWorkspace.pageNumber}`
          : sceneWorkspace.bookTitle
        : "Not placed",
      state: sceneWorkspace.bookId ? "ready" : "not_started",
      onClick: sceneWorkspace.bookId
        ? () => {
            selectEntity(sceneWorkspace.bookId!);
            setActiveSection("books");
          }
        : undefined,
    });
  } else if (timeline) {
    const readyScenes = timeline.scenes.filter((s) => s.state === "ready").length;
    rows.push({
      label: "Scenes",
      detail: `${readyScenes} of ${timeline.scenes.length} Ready`,
      state: readyScenes === timeline.scenes.length && timeline.scenes.length > 0 ? "ready" : "in_progress",
      onClick: () => setActiveSection("scene-planning"),
    });
  }

  if (timeline) {
    rows.push({
      label: "Animation",
      detail: timeline.animation.detail,
      state: timeline.animation.state,
      onClick: timeline.animation.section
        ? () => {
            if (timeline.animation.entityId) selectEntity(timeline.animation.entityId);
            setActiveSection(timeline.animation.section!);
          }
        : undefined,
    });
    rows.push({
      label: "Short Video",
      detail: timeline.shortVideo.detail,
      state: timeline.shortVideo.state,
      onClick: timeline.shortVideo.section
        ? () => {
            if (timeline.shortVideo.entityId) selectEntity(timeline.shortVideo.entityId);
            setActiveSection(timeline.shortVideo.section!);
          }
        : undefined,
    });
  }

  if (rows.length === 0) return null;

  return (
    <div className="production-sidebar">
      <p className="production-sidebar-eyebrow">Production Status</p>
      <div className="production-sidebar-rows">
        {rows.map((row) => (
          <button
            key={row.label}
            type="button"
            className="production-sidebar-row"
            onClick={row.onClick}
            disabled={!row.onClick}
          >
            <span className="production-sidebar-row-label">{row.label}</span>
            <span className={`production-sidebar-row-badge production-sidebar-row-badge-${stateTone(row.state)}`}>
              {row.detail}
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}
