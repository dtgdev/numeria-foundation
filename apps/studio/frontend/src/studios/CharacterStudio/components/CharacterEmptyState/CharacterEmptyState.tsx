import type { ReactNode } from "react";

import "./CharacterEmptyState.css";

interface CharacterEmptyStateProps {
  title: string;
  description: string;
  actions?: ReactNode;
}

/**
 * v1.26.0 -- "Cinematic Hero Experience". One shared, designed empty
 * state used everywhere a tab or panel has nothing to show (Stories,
 * Learning, Voice, Artwork, Animation, Relationships, the Library's
 * no-match state) -- replaces the placeholder-style single italic
 * line ("0 scenes", "No character bonds authored yet.") with a real
 * title, an explanation of *why* it's empty and what would populate
 * it, and, where one exists, a real action into the Studio that would
 * fix it. Never invents an action: `actions` is optional, and every
 * caller only passes a button that leads somewhere real (another tab,
 * another Studio) -- no placeholder "Coming soon" links.
 */
export default function CharacterEmptyState({
  title,
  description,
  actions,
}: CharacterEmptyStateProps) {
  return (
    <div className="character-empty-state-panel">
      <p className="character-empty-state-title">{title}</p>
      <p className="character-empty-state-description">{description}</p>
      {actions && <div className="character-empty-state-actions">{actions}</div>}
    </div>
  );
}
