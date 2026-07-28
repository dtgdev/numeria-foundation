import type { ReactNode } from "react";

import "./Bible.css";

import { Badge, Button, Icon, StatusMessage } from "../ui";
import type { BibleListItem } from "./types";

interface BibleRailProps {
  title: string;
  description: ReactNode;
  items: BibleListItem[];
  selectedId: string | null;
  isCreating: boolean;
  loading: boolean;
  error: string | null;
  onSelect: (id: string) => void;
  onCreate: () => void;
  createLabel?: string;
}

/** The shared "browse" half of every Bible Studio -- a title, one
 * line of orienting description, a "+ New" action, and a selectable
 * list of records with a status badge and an optional "Default"
 * badge. Kept intentionally dumb (no data-fetching of its own): the
 * owning Studio page fetches and passes `items` down, same division
 * of responsibility every other Studio in this codebase already
 * follows. */
export function BibleRail({
  title,
  description,
  items,
  selectedId,
  isCreating,
  loading,
  error,
  onSelect,
  onCreate,
  createLabel = "New",
}: BibleRailProps) {
  return (
    <aside className="bible-rail">
      <header className="bible-rail-header">
        <h1>{title}</h1>
        <Button variant="secondary" onClick={onCreate}>
          <Icon name="plus" size={14} /> {createLabel}
        </Button>
      </header>
      <p className="bible-rail-description">{description}</p>

      {loading && <p className="bible-status">Loading...</p>}
      {error && <StatusMessage tone="danger">{error}</StatusMessage>}

      <ul className="bible-list">
        {items.map((item) => (
          <li key={item.id}>
            <button
              type="button"
              className={
                "bible-list-item" +
                (item.id === selectedId && !isCreating ? " bible-list-item-active" : "")
              }
              onClick={() => onSelect(item.id)}
            >
              <span className="bible-list-name">{item.name}</span>
              {item.subtitle && <span className="bible-list-subtitle">{item.subtitle}</span>}
              <span className="bible-list-meta">
                <Badge tone={item.status === "CANON" ? "success" : "neutral"}>
                  {item.status}
                </Badge>
                {item.isDefault && <Badge tone="brand">Default</Badge>}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </aside>
  );
}

export default BibleRail;
