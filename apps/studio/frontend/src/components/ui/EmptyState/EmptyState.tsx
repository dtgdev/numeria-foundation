import type { PropsWithChildren, ReactNode } from "react";

import "./EmptyState.css";

interface EmptyStateProps {
  /** A single emoji/glyph -- the "illustration". Decorative. */
  icon?: string;
  /** The inviting headline ("The Story Galaxy is waiting."). Never
   * "No data" / "Nothing found" -- v4.27.0 shared empty-state
   * contract: every empty state invites creation. */
  title: string;
  description?: string;
  /** One primary action (a Button), optional. */
  action?: ReactNode;
}

/** v4.27.0 -- "Creative Campus Polish": the one shared empty-state
 * shape every studio uses. One illustration glyph, one encouraging
 * sentence, one primary action -- consistent padding, rhythm, and
 * tone everywhere. See docs/architecture/STUDIO_IDENTITY_GUIDE.md. */
export default function EmptyState({
  icon,
  title,
  description,
  action,
  children,
}: PropsWithChildren<EmptyStateProps>) {
  return (
    <div className="numeria-empty-state">
      {icon && (
        <span className="numeria-empty-state-icon" aria-hidden="true">
          {icon}
        </span>
      )}
      <p className="numeria-empty-state-title">{title}</p>
      {description && (
        <p className="numeria-empty-state-description">{description}</p>
      )}
      {children}
      {action && <div className="numeria-empty-state-action">{action}</div>}
    </div>
  );
}
