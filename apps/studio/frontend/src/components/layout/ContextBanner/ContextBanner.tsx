import { Fragment, useMemo } from "react";

import useStudio from "../../../hooks/useStudio";
import {
  resolveBookOptions,
  resolveBreadcrumbs,
} from "../../../shared/navigator/navigatorProfile";
import type { BreadcrumbSegment } from "../../../shared/navigator/navigatorProfile";
import { resolveBooks } from "../../../studios/BookStudio/bookProfile";

import "./ContextBanner.css";

/** v1.13.0 -- "Project Navigator & Workflow Continuity". Spec:
 * "Every Studio shows [a Context Banner]. Clicking Book opens Book
 * Studio. Clicking Scene opens Scene Planning." Mounted once, always,
 * in `StudioShell` (spec's own acceptance criteria: "the application
 * should... feel like one integrated creative operating system"),
 * not wired individually into each of the ~22 Studios -- a single
 * mount point that reads the same `activeBookId`/`activeSceneId`
 * every Studio can now set (v1.13.0's `StudioContext` additions)
 * carries the same guarantee with far less blast radius than editing
 * every Studio's own layout.
 *
 * The trail itself is built by `navigatorProfile.resolveBreadcrumbs()`
 * -- this also folds the spec's separate "Cross-Studio Breadcrumbs"
 * concept into this one component instead of shipping a second,
 * near-duplicate `BreadcrumbBar`.
 *
 * Renders nothing when no Book context has been chosen yet (first
 * launch, or a Studio like Canon Explorer/Diagnostics where a Book
 * context doesn't apply) -- the spec's mockup always shows a live
 * Project/Book/Scene; this Foundation only has one Workspace/Project
 * pair worth of real content, so "nothing to show yet" is a real,
 * honest state this component has to render, not an edge case to
 * paper over. */
export default function ContextBanner() {
  const {
    entities,
    activeBookId,
    setActiveBookId,
    activeSceneId,
    setActiveSceneId,
    setActiveSection,
    selectEntity,
  } = useStudio();

  const books = useMemo(() => resolveBookOptions(entities), [entities]);

  const activeBook = useMemo(
    () => resolveBooks(entities).find((book) => book.id === activeBookId) ?? null,
    [entities, activeBookId],
  );

  const activeScene = useMemo(() => {
    if (!activeSceneId) return null;
    return entities.find((e) => e.id === activeSceneId && e.type === "Scene") ?? null;
  }, [entities, activeSceneId]);

  const crumbs = useMemo(
    () =>
      resolveBreadcrumbs({
        book: activeBook ? { id: activeBook.id, title: activeBook.title } : null,
        scene: activeScene ? { id: activeScene.id, name: activeScene.name } : null,
      }),
    [activeBook, activeScene],
  );

  function openCrumb(segment: BreadcrumbSegment) {
    if (segment.entityId) selectEntity(segment.entityId);
    if (segment.section) setActiveSection(segment.section);
  }

  function clearScene() {
    setActiveSceneId(null);
  }

  function clearBook() {
    setActiveBookId(null);
    setActiveSceneId(null);
  }

  if (!activeBookId && books.length === 0) {
    return null;
  }

  return (
    <div className="context-banner">
      <span className="context-banner-label">Project</span>

      {activeBook ? (
        <>
          {crumbs.map((segment, index) => (
            <Fragment key={`${segment.section ?? "x"}-${segment.entityId ?? index}`}>
              {index > 0 && <span className="context-banner-sep">&rsaquo;</span>}
              <button
                type="button"
                className="context-banner-crumb"
                onClick={() => openCrumb(segment)}
              >
                {segment.label}
              </button>
            </Fragment>
          ))}

          {activeScene && (
            <button
              type="button"
              className="context-banner-clear"
              onClick={clearScene}
              title="Clear active Scene"
            >
              &times;
            </button>
          )}

          <button
            type="button"
            className="context-banner-clear"
            onClick={clearBook}
            title="Clear active Book"
          >
            &times;
          </button>
        </>
      ) : (
        <select
          className="context-banner-picker"
          value=""
          onChange={(event) => {
            if (event.target.value) setActiveBookId(event.target.value);
          }}
        >
          <option value="" disabled>
            Choose a Book...
          </option>
          {books.map((book) => (
            <option key={book.id} value={book.id}>
              {book.title}
            </option>
          ))}
        </select>
      )}
    </div>
  );
}
