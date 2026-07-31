import type { ArtworkTakeSummary } from "../../api/artwork-authoring";
import { mediaUrl } from "../../api/media";
import { Badge, Button } from "../ui";
import { canPublish, statusLabel, statusTone } from "../../shared/artwork/artworkTakeProfile";

import "./ArtworkTakeComparison.css";

/** v1.14.2 -- "Artwork Take Gallery & Published Image Replacement".
 * The spec's own "Take comparison view" mockup: Current Published
 * side by side with a Candidate, each labeled with its own status and
 * attempt number, so a producer never has to publish blind to see
 * whether a new take actually looks better. `published` is `null`
 * when this Target has never published anything yet -- the left
 * column then reads "Nothing published yet" instead of rendering an
 * empty image slot. */
export interface ArtworkTakeComparisonProps {
  published: ArtworkTakeSummary | null;
  publishedAttempt: number | null;
  candidate: ArtworkTakeSummary;
  candidateAttempt: number | null;
  busy: boolean;
  onBack: () => void;
  onPublishCandidate: () => void;
}

export default function ArtworkTakeComparison({
  published,
  publishedAttempt,
  candidate,
  candidateAttempt,
  busy,
  onBack,
  onPublishCandidate,
}: ArtworkTakeComparisonProps) {
  return (
    <div className="artwork-take-comparison">
      <button type="button" className="artwork-take-comparison-back" onClick={onBack}>
        &lsaquo; Back to gallery
      </button>

      <div className="artwork-take-comparison-grid">
        <div className="artwork-take-comparison-column">
          <p className="artwork-take-comparison-label">Current Published</p>
          {published ? (
            <>
              <img
                className="artwork-take-comparison-image"
                src={mediaUrl("artwork-take", published.id)}
                alt={published.name}
              />
              <div className="artwork-take-comparison-meta">
                <Badge tone="success">★ Published</Badge>
                {publishedAttempt !== null && <span>Attempt {publishedAttempt}</span>}
              </div>
            </>
          ) : (
            <p className="artwork-take-comparison-empty">Nothing published yet.</p>
          )}
        </div>

        <div className="artwork-take-comparison-column">
          <p className="artwork-take-comparison-label">Candidate</p>
          <img
            className="artwork-take-comparison-image"
            src={mediaUrl("artwork-take", candidate.id)}
            alt={candidate.name}
          />
          <div className="artwork-take-comparison-meta">
            <Badge tone={statusTone(candidate.approval_status)}>
              {statusLabel(candidate.approval_status)}
            </Badge>
            {candidateAttempt !== null && <span>Attempt {candidateAttempt}</span>}
          </div>
        </div>
      </div>

      <div className="artwork-take-comparison-actions">
        <Button disabled={busy || !canPublish(candidate)} onClick={onPublishCandidate}>
          Publish Candidate
        </Button>
      </div>
    </div>
  );
}
