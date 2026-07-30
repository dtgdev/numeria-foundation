import { useMemo, useState } from "react";

import useStudio from "../../hooks/useStudio";
import { resolveBooks } from "../../studios/BookStudio/bookProfile";
import {
  buildBookTimeline,
  resolveBookOptions,
} from "../../shared/navigator/navigatorProfile";
import type {
  SceneTimelineNode,
  TimelineNode,
} from "../../shared/navigator/navigatorProfile";
import NavigatorPanel from "../../shared/navigator/NavigatorPanel";

import "./NavigatorRail.css";

/** v1.14.0 -- "Unified Creative Workspace". The spec's core ask:
 * "The Project Navigator becomes persistent across ALL Studios" --
 * v1.13.0 shipped `NavigatorPanel` but only mounted it inline on the
 * Dashboard. This wraps that same component in a collapsible rail
 * mounted once in `StudioShell` (alongside the global `ContextBanner`),
 * so it now renders next to every Studio, not just Dashboard.
 *
 * Self-contained via `useStudio()` -- same pattern as `ContextBanner`
 * (v1.13.0) and `ProductionSidebar`/`ActivityTimeline` (v1.14.0) --
 * so no prop-threading through ~22 Studios. Falls back to the first
 * Book when no `activeBookId` is set yet (rather than rendering
 * nothing), so the rail is useful from a cold start; picking a
 * different Book here is what actually sets `activeBookId` globally. */
export default function NavigatorRail() {
  const {
    entities,
    activeBookId,
    setActiveBookId,
    activeSceneId,
    setActiveSceneId,
    setActiveSection,
    selectEntity,
  } = useStudio();

  const [collapsed, setCollapsed] = useState(false);

  const books = useMemo(() => resolveBooks(entities), [entities]);
  const bookOptions = useMemo(() => resolveBookOptions(entities), [entities]);
  const activeBook = useMemo(
    () => books.find((book) => book.id === activeBookId) ?? books[0] ?? null,
    [books, activeBookId],
  );
  const timeline = useMemo(
    () => (activeBook ? buildBookTimeline(entities, activeBook.id) : null),
    [entities, activeBook],
  );

  if (!activeBook || !timeline) {
    return null;
  }

  function openScene(scene: SceneTimelineNode) {
    if (activeBook) setActiveBookId(activeBook.id);
    if (scene.sceneId) setActiveSceneId(scene.sceneId);
    if (scene.entityId) selectEntity(scene.entityId);
    if (scene.section) setActiveSection(scene.section);
  }

  function openNode(node: TimelineNode) {
    if (activeBook) setActiveBookId(activeBook.id);
    if (node.entityId) selectEntity(node.entityId);
    if (node.section) setActiveSection(node.section);
  }

  if (collapsed) {
    return (
      <div className="navigator-rail navigator-rail-collapsed">
        <button
          type="button"
          className="navigator-rail-toggle"
          onClick={() => setCollapsed(false)}
          aria-label="Expand Project Navigator"
          title="Expand Project Navigator"
        >
          &rsaquo;
        </button>
      </div>
    );
  }

  return (
    <div className="navigator-rail">
      <div className="navigator-rail-head">
        {bookOptions.length > 1 ? (
          <select
            className="navigator-rail-book-select"
            value={activeBook.id}
            onChange={(event) => setActiveBookId(event.target.value)}
            aria-label="Select Book"
          >
            {bookOptions.map((option) => (
              <option key={option.id} value={option.id}>
                {option.title}
              </option>
            ))}
          </select>
        ) : (
          <span />
        )}
        <button
          type="button"
          className="navigator-rail-toggle"
          onClick={() => setCollapsed(true)}
          aria-label="Collapse Project Navigator"
          title="Collapse Project Navigator"
        >
          &lsaquo;
        </button>
      </div>

      <NavigatorPanel
        timeline={timeline}
        activeSceneId={activeSceneId}
        onOpenScene={openScene}
        onOpenNode={openNode}
      />
    </div>
  );
}
