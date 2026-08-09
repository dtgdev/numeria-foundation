import { useMemo } from "react";

import { Button, EmptyState } from "../../components/ui";
import { useStudio } from "../../hooks";

import {
  resolveProductionCenterEntries,
  type ProductionCenterEntry,
} from "./productionCenterProfile";

import "./ProductionCenter.css";

/** v6.0.0 -- "Producer-First Architecture". Numeria's new front door
 * into the Studio shell (see `app/router.ts` -- `/studio` now
 * resolves here, replacing Mission Control as the default landing
 * section; Mission Control itself is untouched and still reachable at
 * `/dashboard` and from the nav rail).
 *
 * The whole point, straight from the PRD: "Users create Productions.
 * Studios simply help complete them." This page asks one question --
 * "What would you like to continue creating?" -- and answers it with
 * one list of Productions (Characters and Books today, see
 * `productionCenterProfile.ts` for why those two and not more) and
 * one Continue action per row that routes into whichever real Studio
 * owns the next step. Nothing here is a new data model: every number
 * on this page is a reprojection of data Artwork Studio's Character
 * Dashboard (v5.7.0) and Dashboard's Current Productions (v1.10.0)
 * already compute and already show elsewhere. */
export default function ProductionCenter() {
  const { scopedEntities: entities, selectEntity, setActiveSection } =
    useStudio();

  const entries = useMemo(
    () => resolveProductionCenterEntries(entities),
    [entities],
  );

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
        <h2>Continue Creating</h2>
        <p className="production-center-subtitle">
          Pick a Production. Numeria opens the right Studio for you.
        </p>
      </header>

      <ul className="production-center-list">
        {entries.map((entry) => (
          <li key={`${entry.kind}-${entry.id}`} className="production-center-card">
            <span className="production-center-card-icon" aria-hidden="true">
              {entry.icon}
            </span>
            <div className="production-center-card-body">
              <h3>{entry.title}</h3>
              <p className="production-center-card-status">{entry.statusLabel}</p>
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

      <div className="production-center-new">
        <p>Starting something new?</p>
        <div className="production-center-new-actions">
          <Button
            variant="ghost"
            onClick={() => setActiveSection("characters")}
          >
            New Character
          </Button>
          <Button variant="ghost" onClick={() => setActiveSection("stories")}>
            New Book
          </Button>
        </div>
      </div>
    </div>
  );
}
