import "./SpaceNavigation.css";

import { useEffect, useState } from "react";

import { getStudio, type StudioSection } from "../../../app/StudioRegistry";
import {
  SECTION_PLACEMENT,
  crossLinksIn,
  getSpace,
  sectionsIn,
  spaceOf,
  type SpaceItem,
} from "../../../app/StudioSpaces";

/** The same key the rail's former "Recently visited" strip used
 * (v4.26.0), so an author's existing history carries over. Client-side
 * preference only -- never Canon data. */
const RECENTS_KEY = "numeria.nav.recentStudios";

function readRecents(): StudioSection[] {
  try {
    const raw = window.localStorage.getItem(RECENTS_KEY);
    if (raw) {
      const parsed: unknown = JSON.parse(raw);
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

interface SpaceNavigationProps {
  activeSection: StudioSection;
  onSelect: (section: StudioSection) => void;
}

/**
 * Studio Navigation Consolidation: the sub-navigation of the current
 * space, shown in the shell header. Main sections first, then the
 * space's Settings area, then any cross-links (plain links to another
 * space's canonical section, marked with an arrow). Every section is
 * therefore at most two clicks from the rail: the space, then the item.
 * In Home only, a "Recently visited" row of shortcuts follows (moved
 * here from the rail so the rail stays at exactly five spaces). Home's
 * items each open their own existing, unchanged screen -- nothing here
 * combines screens.
 */
export default function SpaceNavigation({
  activeSection,
  onSelect,
}: SpaceNavigationProps) {
  const [recents, setRecents] = useState<StudioSection[]>(() => readRecents());

  // Remember the author's path through every space (as the rail did,
  // last four kept); the shortcuts themselves are shown only in Home.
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

  const space = spaceOf(activeSection);
  const main = sectionsIn(space.id, "main");
  const settings = sectionsIn(space.id, "settings");
  const links = crossLinksIn(space.id);
  // "Recently visited" lives within Home: up to three other sections,
  // wherever they are, excluding the one already open.
  const recentChips =
    space.id === "home"
      ? recents
          .filter((id) => id !== activeSection)
          .slice(0, 3)
          .map((id) => getStudio(id))
          .filter((studio): studio is NonNullable<typeof studio> => Boolean(studio))
      : [];

  const renderItem = (item: SpaceItem) => {
    const isCurrent = item.section === activeSection;
    return (
      <button
        key={item.section}
        type="button"
        data-section={item.section}
        className={["space-navigation-item", isCurrent ? "active" : ""]
          .filter(Boolean)
          .join(" ")}
        aria-current={isCurrent ? "page" : undefined}
        onClick={() => onSelect(item.section)}
      >
        {item.label}
      </button>
    );
  };

  return (
    <nav
      className="space-navigation"
      aria-label={`${space.title} sections`}
    >
      <div className="space-navigation-row">
        {main.map(renderItem)}

        {settings.length > 0 && (
          <div className="space-navigation-group" role="group" aria-label="Settings">
            <span className="space-navigation-group-label" aria-hidden="true">
              Settings
            </span>
            {settings.map(renderItem)}
          </div>
        )}

        {links.map((link) => {
          const home = getSpace(SECTION_PLACEMENT[link.target].space);
          return (
            <button
              key={`link-${link.target}`}
              type="button"
              data-cross-link={link.target}
              className="space-navigation-item space-navigation-crosslink"
              title={`Opens in ${home.title}`}
              onClick={() => onSelect(link.target)}
            >
              {link.label}
              <span className="space-navigation-crosslink-where"> in {home.title}</span>
              <span aria-hidden="true"> ↗</span>
            </button>
          );
        })}
      </div>

      {recentChips.length > 0 && (
        <div
          className="space-navigation-recents"
          role="group"
          aria-label="Recently visited"
        >
          <span className="space-navigation-group-label" aria-hidden="true">
            Recently visited
          </span>
          {recentChips.map((studio) => (
            <button
              key={studio.id}
              type="button"
              data-recent={studio.id}
              className="space-navigation-recent"
              onClick={() => onSelect(studio.id)}
            >
              {studio.title}
            </button>
          ))}
        </div>
      )}
    </nav>
  );
}
