/** Canon-Safe Story Workspace (D2/D3): a duplicate-ID record shown in a
 * list (bookshelf, Dashboard productions, galaxy grid, Continue
 * Creating). One tile per duplicated ID, never clickable, listing every
 * declaring path -- never a selectable-looking entry per file. */
import { DUPLICATE_ID_WARNING } from "../../workflow/canonSafeSelection";

import "./AmbiguousSelectionNotice.css";

interface DuplicateIdTileProps {
  id: string;
  title: string;
  paths: string[];
  as?: "li" | "div";
  className?: string;
}

export default function DuplicateIdTile({ id, title, paths, as = "div", className }: DuplicateIdTileProps) {
  const Tag = as;
  return (
    <Tag
      className={`duplicate-id-tile${className ? ` ${className}` : ""}`}
      aria-disabled="true"
      title={paths.join("\n")}
    >
      <strong>{title}</strong> <code>{id}</code>
      <span className="duplicate-id-tile-warning">
        {DUPLICATE_ID_WARNING}. Not openable until the duplicate is resolved.
      </span>
      <span className="duplicate-id-tile-paths">{paths.join(", ")}</span>
    </Tag>
  );
}
