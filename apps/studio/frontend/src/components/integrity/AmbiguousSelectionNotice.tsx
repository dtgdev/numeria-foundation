/** Canon-Safe Story Workspace (D2, spec §2.1/§2.3): app-wide notice
 * shown in every Studio when the selected Canon ID is declared by more
 * than one entity file. The selection is never resolved to one of the
 * records (`StudioContext.selectedEntity` stays `null`); this explains
 * why and lists every declaring path. Clearing only resets the UI
 * selection -- no Canon record changes. */
import { useStudio } from "../../hooks";
import { Button } from "../ui";

import "./AmbiguousSelectionNotice.css";

export default function AmbiguousSelectionNotice() {
  const { ambiguousSelection, selectEntity } = useStudio();
  if (!ambiguousSelection) return null;

  return (
    <section className="ambiguous-selection-notice" role="alert">
      <strong>
        Duplicate ID — declared by more than one file: <code>{ambiguousSelection.id}</code>
      </strong>
      <p>
        This record won&apos;t be opened until the duplicate is resolved, because opening it would
        mean treating one file as authoritative.
      </p>
      <ul>
        {ambiguousSelection.paths.map((path) => (
          <li key={path}>
            <code>{path}</code>
          </li>
        ))}
      </ul>
      <Button variant="secondary" onClick={() => selectEntity(null)}>
        Clear selection
      </Button>
    </section>
  );
}
