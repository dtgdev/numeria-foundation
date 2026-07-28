import "./StudioNavigation.css";

import { Icon } from "../../ui";

import {
  NAV_GROUP_ICONS,
  NAV_GROUP_LABELS,
  STUDIOS,
  type StudioSection,
} from "../../../app/StudioRegistry";

export type { StudioSection };

interface StudioNavigationProps {
  activeSection: StudioSection;
  onSelect: (section: StudioSection) => void;
}

export default function StudioNavigation({
  activeSection,
  onSelect,
}: StudioNavigationProps) {
  let previousGroup: string | null = null;

  return (
    <nav className="studio-navigation">
      <header className="studio-navigation-header">
        <span className="studio-navigation-mark">N</span>

        <div>
          <h2>Numeria Studio</h2>
          <p>Creative Operating System</p>
        </div>
      </header>

      <div className="studio-navigation-list">
        {STUDIOS.map((studio) => {
          const showGroupLabel = studio.group !== previousGroup;
          previousGroup = studio.group;

          return (
            <div key={studio.id} className="studio-navigation-entry">
              {showGroupLabel && (
                <p className="studio-navigation-group-label">
                  <span
                    className="studio-navigation-group-icon"
                    aria-hidden="true"
                  >
                    {NAV_GROUP_ICONS[studio.group]}
                  </span>
                  {NAV_GROUP_LABELS[studio.group]}
                </p>
              )}
              <button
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
            </div>
          );
        })}
      </div>
    </nav>
  );
}
