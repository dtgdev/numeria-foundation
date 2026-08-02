import { Badge } from "../../../../ui";

import "./StoryContinuityPanel.css";

interface StoryContinuityPanelProps {
  heroName: string;
  bookTitle: string | null;
  mathematicalTopic: string;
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
          <dd>{heroName}</dd>
        </div>

        <div className="story-continuity-row">
          <dt>Current Book</dt>
          <dd>{bookTitle || "Not yet in a Book"}</dd>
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
