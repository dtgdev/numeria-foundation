import { useMemo, useState } from "react";

import { Button, EmptyState } from "../../components/ui";
import DuplicateIdTile from "../../components/integrity/DuplicateIdTile";
import BookIdentityMeta from "../../components/integrity/BookIdentityMeta";
import { useStudio } from "../../hooks";

import {
  resolveGreeting,
  resolveProductionCenterEntries,
  type ProductionCenterEntry,
} from "./productionCenterProfile";

import "./ProductionCenter.css";

/** v6.0.0 -- "Producer-First Architecture", extended v7.0.0 --
 * "Numeria Navigates You". Numeria's new front door into the Studio
 * shell (see `app/router.ts` -- `/studio` now resolves here,
 * replacing Mission Control as the default landing section; Mission
 * Control itself is untouched and still reachable at `/dashboard` and
 * from the nav rail).
 *
 * The whole point, straight from the v6.0.0 PRD: "Users create
 * Productions. Studios simply help complete them." This page asks one
 * question -- "What would you like to continue creating?" -- and
 * answers it with one list of Productions (Characters and Books
 * today, see `productionCenterProfile.ts` for why those two and not
 * more) and one Continue action per row that routes into whichever
 * real Studio owns the next step. Nothing here is a new data model:
 * every number on this page is a reprojection of data Artwork
 * Studio's Character Dashboard (v5.7.0) and Dashboard's Current
 * Productions (v1.10.0) already compute and already show elsewhere.
 *
 * v7.0.0 additions, all still zero-extra-fetch:
 * - A real, time-of-day-aware greeting (`resolveGreeting()`) --
 *   never a fabricated "Yesterday you completed..." session log.
 * - The two "New Character" / "New Book" ghost buttons collapse into
 *   one "+ Start New Production" control with a small inline choice,
 *   matching the PRD's own single-entry-point mockup.
 * - Characters at 100% published-artwork coverage get a "Published"
 *   treatment (View, not Continue) -- see `isPublished` on
 *   `ProductionCenterEntry`. Books keep their existing real state;
 *   see `productionCenterProfile.ts` for why an honest Book
 *   "Published" state is declined this pass. */
export default function ProductionCenter() {
  const { scopedEntities: entities, selectEntity, setActiveSection } =
    useStudio();

  const entries = useMemo(
    () => resolveProductionCenterEntries(entities),
    [entities],
  );

  const greeting = useMemo(() => resolveGreeting(), []);

  const [showNewMenu, setShowNewMenu] = useState(false);

  function openEntry(entry: ProductionCenterEntry) {
    selectEntity(entry.id);
    setActiveSection(entry.continueSection);
  }

  if (entries.length === 0) {
    return (
      <div className="production-center-page">
        <EmptyState
          icon="🎬"
          title="Numeria is waiting for its first Production."
          description="Forge a Character or start a Book, and it will show up here as something to continue."
          action={
            <Button
              variant="primary"
              onClick={() => setActiveSection("characters")}
            >
              Forge a Character
            </Button>
          }
        />
      </div>
    );
  }

  return (
    <div className="production-center-page">
      <header className="production-center-header">
        <p className="production-center-eyebrow">NUMERIA</p>
        <h2>{`${greeting}.`}</h2>
        <p className="production-center-subtitle">
          What would you like to continue creating?
        </p>
      </header>

      <ul className="production-center-list">
        {entries.map((entry) => entry.integrityPaths ? (
          <DuplicateIdTile
            key={`duplicate-${entry.kind}-${entry.id}`}
            as="li"
            className="production-center-card"
            id={entry.id}
            title={entry.title}
            paths={entry.integrityPaths}
          />
        ) : (
          <li key={`${entry.kind}-${entry.id}`} className="production-center-card">
            <span className="production-center-card-icon" aria-hidden="true">
              {entry.icon}
            </span>
            <div className="production-center-card-body">
              <h3>
                {entry.title}
                {entry.isPublished && (
                  <span className="production-center-card-badge">Published</span>
                )}
              </h3>
              {entry.kind === "book" && (
                <BookIdentityMeta
                  id={entry.id}
                  similarBookIds={entry.similarBookIds}
                />
              )}
              <p className="production-center-card-status">{entry.statusLabel}</p>
              {entry.lastActivity && (
                <p className="production-center-card-activity">
                  {`Last time, you worked on ${entry.lastActivity.stepLabel} — ${entry.lastActivity.relativeLabel}.`}
                </p>
              )}
              <div
                className="production-center-card-progress-track"
                role="progressbar"
                aria-valuenow={entry.percentComplete}
                aria-valuemin={0}
                aria-valuemax={100}
              >
                <div
                  className="production-center-card-progress-fill"
                  style={{ width: `${entry.percentComplete}%` }}
                />
              </div>
              <span className="production-center-card-percent">
                {entry.percentComplete}% Complete
              </span>
            </div>
            <Button variant="secondary" onClick={() => openEntry(entry)}>
              {`${entry.continueLabel} →`}
            </Button>
          </li>
        ))}
      </ul>

      {/* v7.0.0 -- "Numeria Navigates You": the One Button Rule
          applied to this page's own "start something new" area. Two
          separate ghost buttons ("New Character" / "New Book") used
          to sit side by side, each a plausible primary action.
          Collapsed into one "+ Start New Production" entry point;
          picking a kind is a deliberate second click behind it, not
          two competing first clicks. */}
      <div className="production-center-new">
        <button
          type="button"
          className="production-center-new-trigger"
          onClick={() => setShowNewMenu((value) => !value)}
          aria-expanded={showNewMenu}
        >
          + Start New Production
        </button>
        {showNewMenu && (
          <div className="production-center-new-actions">
            <Button
              variant="ghost"
              onClick={() => {
                setShowNewMenu(false);
                setActiveSection("characters");
              }}
            >
              New Character
            </Button>
            <Button
              variant="ghost"
              onClick={() => {
                setShowNewMenu(false);
                setActiveSection("stories");
              }}
            >
              New Book
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}
