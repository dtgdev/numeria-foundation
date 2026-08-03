import { Button } from "../../../../../../components/ui";

import "./StoryDnaRibbon.css";

interface StoryDnaRibbonProps {
  heroName: string;
  conceptName: string;
  gradeBandName: string;
  targetAgeMin: number;
  targetAgeMax: number;
  title: string;
  onExpand: () => void;
}

/** v4.12.0 -- "Living Story Workspace". The user's own "biggest
 * recommendation": once a Blueprint exists, "Grounded In" and "Book
 * Blueprint" don't need a full Card's worth of vertical space -- the
 * grounding is still essential context, just not something that
 * needs re-reading on every glance. Collapses both into one compact,
 * single-line "Story DNA" pill row (real Hero/Concept/Age/Title
 * fields only -- no invented "Direction" field, since Story
 * Architect has no book-level narrative-direction concept to draw
 * one from honestly). Clicking it (or the explicit "Edit Blueprint"
 * button) reveals the original, fully editable Grounded In + Book
 * Blueprint Cards -- nothing is removed, only deferred until asked
 * for, per this release's Progressive Disclosure principle.
 *
 * The outer element is a `<div role="button">` (not a native
 * `<button>`) so the real `Edit Blueprint` `Button` can legally nest
 * inside it -- same pattern `SceneCard`'s Blueprint overview already
 * established for the same reason (v4.10.0). */
export default function StoryDnaRibbon({
  heroName,
  conceptName,
  gradeBandName,
  targetAgeMin,
  targetAgeMax,
  title,
  onExpand,
}: StoryDnaRibbonProps) {
  return (
    <div
      className="story-dna-ribbon"
      role="button"
      tabIndex={0}
      onClick={onExpand}
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          onExpand();
        }
      }}
    >
      <span className="story-dna-ribbon-item">
        <span aria-hidden="true">🧭</span> {heroName || "Hero"}
        {conceptName && <> → {conceptName}</>}
      </span>
      <span className="story-dna-ribbon-divider" aria-hidden="true">
        ·
      </span>
      <span className="story-dna-ribbon-item">
        <span aria-hidden="true">👦</span> Ages {targetAgeMin}–{targetAgeMax}
        {gradeBandName && ` (${gradeBandName})`}
      </span>
      {title && (
        <>
          <span className="story-dna-ribbon-divider" aria-hidden="true">
            ·
          </span>
          <span className="story-dna-ribbon-item story-dna-ribbon-title">
            <span aria-hidden="true">📖</span> {title}
          </span>
        </>
      )}
      <span className="story-dna-ribbon-spacer" />
      <Button
        variant="ghost"
        className="story-dna-ribbon-edit"
        onClick={(event) => {
          event.stopPropagation();
          onExpand();
        }}
      >
        Edit Blueprint
      </Button>
    </div>
  );
}
