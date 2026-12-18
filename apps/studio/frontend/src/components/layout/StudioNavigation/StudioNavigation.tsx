import "./StudioNavigation.css";

import { Icon } from "../../ui";

import type { StudioSection } from "../../../app/StudioRegistry";
import {
  SPACES,
  spaceOf,
  type SpaceDefinition,
} from "../../../app/StudioSpaces";

export type { StudioSection };

interface StudioNavigationProps {
  activeSection: StudioSection;
  onSelect: (section: StudioSection) => void;
}

/**
 * Studio Navigation Consolidation (requirements revision 2): the main
 * rail shows exactly five spaces -- Home, Story, Characters & World,
 * Production, and Library (visually secondary, set apart at the
 * bottom). Selecting a space opens its default section; each space's
 * own sections are reached from the sub-navigation in the shell
 * header (`SpaceNavigation`). The current space is derived from the
 * active section's one canonical placement (`StudioSpaces.ts`), so
 * every existing route and in-app jump marks the right space without
 * any call site changing.
 *
 * Replaces the v4.26.0 department list (24 entries in 5 collapsible
 * groups); its collapse-state key is no longer used. Its "Recently
 * visited" strip moved into Home's sub-navigation (`SpaceNavigation`),
 * keeping the same storage key, so the rail stays at five spaces.
 */
export default function StudioNavigation({
  activeSection,
  onSelect,
}: StudioNavigationProps) {
  const current = spaceOf(activeSection).id;
  const creative = SPACES.filter((space) => !space.secondary);
  const secondary = SPACES.filter((space) => space.secondary);

  const renderSpace = (space: SpaceDefinition) => {
    const isCurrent = space.id === current;
    return (
      <button
        key={space.id}
        type="button"
        data-space={space.id}
        className={[
          "studio-navigation-item",
          isCurrent ? "active" : "",
          space.secondary ? "studio-navigation-item-secondary" : "",
        ]
          .filter(Boolean)
          .join(" ")}
        aria-current={isCurrent ? "page" : undefined}
        onClick={() => onSelect(space.defaultSection)}
      >
        <span className="studio-navigation-icon">
          <Icon name={space.icon} size={18} />
        </span>

        <div>
          <strong>{space.title}</strong>
          <small>{space.description}</small>
        </div>
      </button>
    );
  };

  return (
    <nav className="studio-navigation" aria-label="Studio spaces">
      <header className="studio-navigation-header">
        <span className="studio-navigation-mark">N</span>

        <div>
          <h2>Numeria Studio</h2>
          <p>Creative Operating System</p>
        </div>
      </header>

      <div className="studio-navigation-list studio-navigation-spaces">
        {creative.map(renderSpace)}
      </div>

      {secondary.length > 0 && (
        <div className="studio-navigation-list studio-navigation-spaces-secondary">
          {secondary.map(renderSpace)}
        </div>
      )}
    </nav>
  );
}
