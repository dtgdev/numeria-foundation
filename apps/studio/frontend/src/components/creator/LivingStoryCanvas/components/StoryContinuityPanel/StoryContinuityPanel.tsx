import { Badge } from "../../../../ui";

import "./StoryContinuityPanel.css";

interface StoryContinuityPanelProps {
  heroName: string;
  bookTitle: string | null;
  mathematicalTopic: string;
  /** v4.2.0 -- the hero's own governed mathematical symbol (e.g.
   * "d/dx", "∑", "1/2"), resolved from Character DNA the same way
   * Title/Opening/Dialogue Co-Pilot already do. Answers "what
   * mathematical symbol is this story about?" directly, rather than
   * leaving the writer to infer it from `mathematicalTopic` alone. */
  mathematicalSymbol: string;
  relationshipNames: string[];
  locationName: string;
  lessonName: string;
}

/** v3.9.2 -- "The Living Story Canvas" (Task 6, "Story Continuity
 * Panel"). Replaces the old modal's "Book ID" free-text field with a
 * read-only summary of the same real Canon context -- every value
 * here is resolved by the caller (`LivingStoryCanvas`) from fields
 * this Foundation already tracks (the hero's own `relationships:`
 * bonds, the target Book's `primary_location`/`educational_concepts`,
 * the hero's Lesson appearances) rather than typed in by hand. Purely
 * presentational -- no fetching, no state -- so it stays honest about
 * "sourced from existing Canon" with nothing this component could
 * itself get wrong. */
export default function StoryContinuityPanel({
  heroName,
  bookTitle,
  mathematicalTopic,
  mathematicalSymbol,
  relationshipNames,
  locationName,
  lessonName,
}: StoryContinuityPanelProps) {
  return (
    <div className="story-continuity-panel">
      <Badge tone="brand">Story Continuity</Badge>

      <dl className="story-continuity-list">
        <div className="story-continuity-row">
          <dt>Current Hero</dt>
          <dd>{heroName || "No hero selected yet"}</dd>
        </div>

        <div className="story-continuity-row">
          <dt>Current Book</dt>
          <dd>{bookTitle || "Not yet in a Book"}</dd>
        </div>

        {/* v4.2.0 -- surfaces the real symbol every Co-Pilot AI/Canon
            suggestion is already grounded in, so the writer can see
            it up front instead of discovering it only inside a
            Co-Pilot panel's "Why this fits" text. */}
        <div className="story-continuity-row">
          <dt>Mathematical Symbol</dt>
          <dd>{mathematicalSymbol || "Not yet set"}</dd>
        </div>

        <div className="story-continuity-row">
          <dt>Mathematical Topic</dt>
          <dd>{mathematicalTopic || "Not yet set"}</dd>
        </div>

        <div className="story-continuity-row">
          <dt>Current Relationships</dt>
          <dd>
            {relationshipNames.length > 0
              ? relationshipNames.join(", ")
              : "None authored yet"}
          </dd>
        </div>

        <div className="story-continuity-row">
          <dt>Current Location</dt>
          <dd>{locationName || "Not yet set"}</dd>
        </div>

        <div className="story-continuity-row">
          <dt>Current Lesson</dt>
          <dd>{lessonName || "Not yet linked"}</dd>
        </div>
      </dl>
    </div>
  );
}
