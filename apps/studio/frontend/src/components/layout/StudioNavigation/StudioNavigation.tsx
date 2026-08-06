import "./StudioNavigation.css";

import { useEffect, useMemo, useState } from "react";
import type { CSSProperties } from "react";

import { Icon } from "../../ui";

import {
  NAV_GROUP_ACCENTS,
  NAV_GROUP_ICONS,
  NAV_GROUP_LABELS,
  NAV_GROUP_ORDER,
  STUDIOS,
  getStudio,
  type NavGroup,
  type StudioSection,
} from "../../../app/StudioRegistry";

export type { StudioSection };

interface StudioNavigationProps {
  activeSection: StudioSection;
  onSelect: (section: StudioSection) => void;
}

/** v4.26.0 -- "Creative Campus" workspace memory keys. Client-side
 * preferences only (collapsed departments, recently visited
 * studios) -- never Canon data. */
const COLLAPSED_KEY = "numeria.nav.collapsedDepartments";
const RECENTS_KEY = "numeria.nav.recentStudios";

function readCollapsed(): Partial<Record<NavGroup, boolean>> {
  try {
    const raw = window.localStorage.getItem(COLLAPSED_KEY);
    if (raw) return JSON.parse(raw) as Partial<Record<NavGroup, boolean>>;
  } catch {
    /* storage unavailable -- fall through to default */
  }
  // Operations starts collapsed: fully available, deliberately
  // de-emphasized (PRD item 1).
  return { operations: true };
}

function readRecents(): StudioSection[] {
  try {
    const raw = window.localStorage.getItem(RECENTS_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed)) {
        return parsed.filter(
          (id): id is StudioSection =>
            typeof id === "string" && Boolean(getStudio(id as StudioSection)),
        );
      }
    }
  } catch {
    /* storage unavailable */
  }
  return [];
}

/** v4.26.0 -- "Creative Campus Navigation". The rail is a campus of
 * creative departments (Create / Produce / Discover / Universe /
 * Operations), rendered in `NAV_GROUP_ORDER` regardless of the
 * registry's own historical array order. Departments collapse (with
 * localStorage memory; Operations starts collapsed), each carries
 * its accent tint, and a small "Recently visited" strip remembers
 * the author's last three studios. Pure presentation: routing keys
 * (`StudioSection` ids) are untouched. */
export default function StudioNavigation({
  activeSection,
  onSelect,
}: StudioNavigationProps) {
  const [collapsed, setCollapsed] = useState<Partial<Record<NavGroup, boolean>>>(
    () => readCollapsed(),
  );
  const [recents, setRecents] = useState<StudioSection[]>(() => readRecents());

  // Remember the author's path through the campus.
  useEffect(() => {
    setRecents((current) => {
      const next = [
        activeSection,
        ...current.filter((id) => id !== activeSection),
      ].slice(0, 4);
      try {
        window.localStorage.setItem(RECENTS_KEY, JSON.stringify(next));
      } catch {
        /* storage unavailable */
      }
      return next;
    });
  }, [activeSection]);

  function toggleGroup(group: NavGroup) {
    setCollapsed((current) => {
      const next = { ...current, [group]: !current[group] };
      try {
        window.localStorage.setItem(COLLAPSED_KEY, JSON.stringify(next));
      } catch {
        /* storage unavailable */
      }
      return next;
    });
  }

  const departments = useMemo(
    () =>
      NAV_GROUP_ORDER.map((group) => ({
        group,
        studios: STUDIOS.filter((studio) => studio.group === group),
      })).filter((department) => department.studios.length > 0),
    [],
  );

  // Recently visited, excluding wherever the author already is.
  const recentChips = recents
    .filter((id) => id !== activeSection)
    .slice(0, 3)
    .map((id) => getStudio(id))
    .filter((studio): studio is NonNullable<typeof studio> => Boolean(studio));

  return (
    <nav className="studio-navigation">
      <header className="studio-navigation-header">
        <span className="studio-navigation-mark">N</span>

        <div>
          <h2>Numeria Studio</h2>
          <p>Creative Operating System</p>
        </div>
      </header>

      {recentChips.length > 0 && (
        <div className="studio-navigation-recents">
          <p>Recently visited</p>
          <div className="studio-navigation-recents-row">
            {recentChips.map((studio) => (
              <button
                key={studio.id}
                type="button"
                onClick={() => onSelect(studio.id)}
              >
                {studio.title}
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="studio-navigation-list">
        {departments.map(({ group, studios }) => {
          const isCollapsed = Boolean(collapsed[group]);

          return (
            <div
              key={group}
              className={`studio-navigation-department studio-navigation-department-${group}`}
              style={
                { "--nav-accent": NAV_GROUP_ACCENTS[group] } as CSSProperties
              }
            >
              <button
                type="button"
                className="studio-navigation-group-label"
                aria-expanded={!isCollapsed}
                onClick={() => toggleGroup(group)}
              >
                <span
                  className="studio-navigation-group-icon"
                  aria-hidden="true"
                >
                  {NAV_GROUP_ICONS[group]}
                </span>
                {NAV_GROUP_LABELS[group]}
                <span
                  className="studio-navigation-group-caret"
                  aria-hidden="true"
                >
                  {isCollapsed ? "▸" : "▾"}
                </span>
              </button>

              {(!isCollapsed ||
                studios.some((studio) => studio.id === activeSection)) &&
                studios.map((studio) => {
                  // A collapsed department still shows its *active*
                  // studio, so collapsing never hides where you are.
                  if (isCollapsed && studio.id !== activeSection) {
                    return null;
                  }
                  return (
                    <button
                      key={studio.id}
                      type="button"
                      className={[
                        "studio-navigation-item",
                        activeSection === studio.id ? "active" : "",
                      ]
                        .filter(Boolean)
                        .join(" ")}
                      onClick={() => onSelect(studio.id)}
                    >
                      <span className="studio-navigation-icon">
                        <Icon name={studio.icon} size={18} />
                      </span>

                      <div>
                        <strong>{studio.title}</strong>
                        <small>{studio.description}</small>
                      </div>
                    </button>
                  );
                })}
            </div>
          );
        })}
      </div>
    </nav>
  );
}
