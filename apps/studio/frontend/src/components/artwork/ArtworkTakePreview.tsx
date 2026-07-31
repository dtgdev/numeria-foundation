import type { ArtworkTakeSummary } from "../../api/artwork-authoring";
import { mediaUrl } from "../../api/media";
import { Badge, Button } from "../ui";
import {
  canPublish,
  formatGeneratedAt,
  providerLabel,
  qualityTone,
  statusLabel,
  statusTone,
} from "../../shared/artwork/artworkTakeProfile";
import QualityStatusPanel from "./QualityStatusPanel";

import "./ArtworkTakePreview.css";

/** v1.14.2 -- "Artwork Take Gallery & Published Image Replacement".
 * The full-size preview a gallery thumbnail opens into, with the
 * spec's own status-based action set:
 *   Draft     -> Approve / Reject
 *   Approved  -> Publish (+ still Reject, in case it was approved by
 *                mistake)
 *   Published -> nothing to do here (it already is what everything
 *                else is compared against)
 *   Rejected  -> Regenerate
 * "Compare with Published" only appears for a take that isn't itself
 * the published one and a published take actually exists -- nothing
 * to compare against otherwise. Publish is only ever enabled for an
 * approved, not-yet-published take (`canPublish()`), matching the
 * acceptance criteria's "Do not allow a draft or rejected take to be
 * published directly." */
export interface ArtworkTakePreviewProps {
  take: ArtworkTakeSummary;
  attempt: number | null;
  hasPublished: boolean;
  busy: boolean;
  onApprove: () => void;
  onReject: () => void;
  onRegenerate: () => void;
  onPublishClick: () => void;
  onCompare: () => void;
  // v1.14.3 -- "Artwork Quality Evaluation Transparency". Gives the
  // gallery preview the same evaluator-error / checks-failed detail
  // the Result Card has, instead of just a bare "Quality: FAIL" badge
  // with no way to tell which of the two it actually was.
  qualityBusy: boolean;
  onReevaluateQuality: () => void;
  onRequestManualReview: (reason: string) => void;
}

export default function ArtworkTakePreview({
  take,
  attempt,
  hasPublished,
  busy,
  onApprove,
  onReject,
  onRegenerate,
  onPublishClick,
  onCompare,
  qualityBusy,
  onReevaluateQuality,
  onRequestManualReview,
}: ArtworkTakePreviewProps) {
  const publishable = canPublish(take);

  return (
    <div className="artwork-take-preview">
      <img
        className="artwork-take-preview-image"
        src={mediaUrl("artwork-take", take.id)}
        alt={take.name}
      />

      <div className="artwork-take-preview-body">
        <p className="artwork-take-preview-title">
          Take {take.id.split("-").pop()}
          {attempt !== null && ` · Attempt ${attempt}`}
        </p>

        <div className="artwork-take-preview-badges">
          <Badge tone={statusTone(take.approval_status)}>
            {statusLabel(take.approval_status)}
          </Badge>
          {take.published && <Badge tone="success">★ Published</Badge>}
          {take.quality?.status && (
            <Badge tone={qualityTone(take.quality.status)}>
              Quality: {take.quality.status}
            </Badge>
          )}
        </div>

        <dl className="artwork-take-preview-meta">
          <div>
            <dt>Generated</dt>
            <dd>{formatGeneratedAt(take.generation.requested_at)}</dd>
          </div>
          <div>
            <dt>Provider</dt>
            <dd>{providerLabel(take)}</dd>
          </div>
        </dl>

        <QualityStatusPanel
          quality={take.quality}
          busy={qualityBusy}
          onReevaluate={onReevaluateQuality}
          onRequestManualReview={onRequestManualReview}
        />

        <div className="artwork-take-preview-actions">
          {take.published ? (
            <p className="artwork-take-preview-note">
              This is the currently published take -- it's what every Book, Reel,
              and Animation consuming this Target sees right now.
            </p>
          ) : (
            <>
              {take.approval_status === "draft" && (
                <>
                  <Button variant="secondary" disabled={busy} onClick={onApprove}>
                    Approve
                  </Button>
                  <Button variant="secondary" disabled={busy} onClick={onReject}>
                    Reject
                  </Button>
                </>
              )}
              {take.approval_status === "approved" && (
                <>
                  <Button disabled={busy || !publishable} onClick={onPublishClick}>
                    Publish
                  </Button>
                  <Button variant="secondary" disabled={busy} onClick={onReject}>
                    Reject
                  </Button>
                </>
              )}
              {take.approval_status === "rejected" && (
                <Button variant="secondary" disabled={busy} onClick={onRegenerate}>
                  Regenerate
                </Button>
              )}
            </>
          )}

          {hasPublished && !take.published && (
            <Button variant="ghost" disabled={busy} onClick={onCompare}>
              Compare with Published
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}
