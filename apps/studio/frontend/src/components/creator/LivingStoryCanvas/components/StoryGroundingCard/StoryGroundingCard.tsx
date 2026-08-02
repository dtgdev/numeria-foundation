import { Badge, Button } from "../../../../ui";
import type { StoryMathGrounding } from "../../storyGrounding";

import "./StoryGroundingCard.css";

interface StoryGroundingCardProps {
  grounding: StoryMathGrounding;
  onChooseHero: (heroId: string) => void;
}

/** v4.3.0 -- "Mathematical Story Grounding" (Task 1, "Story Grounding
 * Card"). Sits above Story Continuity and answers the PRD's own
 * framing directly: which hero leads this story, which real symbol
 * anchors it, and which age it's written for -- resolved by
 * `resolveGroundingHero()`/`buildStoryMathGrounding()` from real Canon
 * (a Book's `primary_characters`, a Concept's `guardian`), never
 * inferred display text. When resolution is ambiguous (more than one
 * real candidate hero), this card *is* the "Choose what this story
 * teaches" surface the PRD's Task 2 asks for -- a chooser of real
 * candidates, not a placeholder message. */
export default function StoryGroundingCard({
  grounding,
  onChooseHero,
}: StoryGroundingCardProps) {
  const hasHero = Boolean(grounding.heroId);
  const hasCandidates = grounding.candidateHeroes.length > 0;

  return (
    <div className="story-grounding-card">
      <Badge tone="brand">Story Grounding</Badge>

      {hasHero ? (
        <dl className="story-grounding-list">
          <div className="story-grounding-row">
            <dt>Hero</dt>
            <dd>{grounding.heroName}</dd>
          </div>

          <div className="story-grounding-row">
            <dt>Symbol</dt>
            <dd>{grounding.symbol || "Not yet set in DNA"}</dd>
          </div>

          <div className="story-grounding-row">
            <dt>Concept</dt>
            <dd>
              {grounding.conceptNames.length > 0
                ? grounding.conceptNames.join(", ")
                : "Not yet linked"}
            </dd>
          </div>

          <div className="story-grounding-row">
            <dt>Learning Focus</dt>
            <dd>{grounding.learningFocus || "Not yet authored"}</dd>
          </div>

          <div className="story-grounding-row">
            <dt>Audience</dt>
            <dd>{grounding.targetAge || "Not yet set"}</dd>
          </div>
        </dl>
      ) : hasCandidates ? (
        <div className="story-grounding-empty">
          <p className="story-grounding-empty-title">Who leads this chapter?</p>
          <p className="story-grounding-empty-body">
            This Book has more than one real hero -- pick who this chapter
            follows so Co-Pilot can ground its suggestions.
          </p>
          <div className="story-grounding-chooser">
            {grounding.candidateHeroes.map((hero) => (
              <Button
                key={hero.id}
                variant="secondary"
                onClick={() => onChooseHero(hero.id)}
              >
                {hero.name}
              </Button>
            ))}
          </div>
        </div>
      ) : (
        <div className="story-grounding-empty">
          <p className="story-grounding-empty-title">
            Choose what this story teaches
          </p>
          <p className="story-grounding-empty-body">
            No hero or mathematical concept is resolved yet -- Title,
            Opening, Dialogue, and Refine Co-Pilot need one before they
            can ground a suggestion. Select a hero for this Scene's
            Participants below to get started.
          </p>
        </div>
      )}
    </div>
  );
}
