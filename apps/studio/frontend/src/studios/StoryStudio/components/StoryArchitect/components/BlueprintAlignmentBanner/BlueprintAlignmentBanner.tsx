import { Button } from "../../../../../../components/ui";

import "./BlueprintAlignmentBanner.css";

interface BlueprintAlignmentBannerProps {
  onReview: () => void;
  onKeep: () => void;
}

/** v4.13.0 -- "Blueprint Alignment". Shown only when the live story
 * vision (Book Summary/Learning Goal/audience/Hero/Concept) has
 * diverged from whatever the scenes were last aligned to -- see
 * `blueprintAlignment.ts`'s `hasVisionDrifted()`. Never rewrites
 * anything itself; both actions are explicit and reviewable. */
export default function BlueprintAlignmentBanner({
  onReview,
  onKeep,
}: BlueprintAlignmentBannerProps) {
  return (
    <div className="blueprint-alignment-banner" role="status">
      <div className="blueprint-alignment-banner-text">
        <p className="blueprint-alignment-banner-title">The story vision has changed.</p>
        <p className="blueprint-alignment-banner-subtitle">
          Review how this affects the scene blueprint.
        </p>
      </div>
      <div className="blueprint-alignment-banner-actions">
        <Button variant="primary" onClick={onReview}>
          Review Scene Impact
        </Button>
        <Button variant="ghost" onClick={onKeep}>
          Keep Scenes As They Are
        </Button>
      </div>
    </div>
  );
}
