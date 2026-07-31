import type { ArtworkTakeSummary } from "../../api/artwork-authoring";
import { mediaUrl } from "../../api/media";
import { Badge } from "../ui";
import {
  formatGeneratedAt,
  identityTone,
  providerLabel,
  qualityTone,
  statusLabel,
  statusTone,
} from "../../shared/artwork/artworkTakeProfile";

import "./ArtworkTakeThumbnail.css";

/** v1.14.2 -- "Artwork Take Gallery & Published Image Replacement".
 * One card in the gallery grid: "thumbnail / take number / status /
 * attempt number / generation date / provider / published marker /
 * quality result," per the spec's own field list. Every field it
 * reads is already on `ArtworkTakeSummary` -- no new backend data. */
export interface ArtworkTakeThumbnailProps {
  take: ArtworkTakeSummary;
  attempt: number | null;
  selected: boolean;
  onClick: () => void;
}

export default function ArtworkTakeThumbnail({
  take,
  attempt,
  selected,
  onClick,
}: ArtworkTakeThumbnailProps) {
  return (
    <button
      type="button"
      className={
        selected ? "artwork-take-thumbnail is-selected" : "artwork-take-thumbnail"
      }
      onClick={onClick}
    >
      <span className="artwork-take-thumbnail-image-wrap">
        <img
          className="artwork-take-thumbnail-image"
          src={mediaUrl("artwork-take", take.id)}
          alt={take.name}
          loading="lazy"
        />
        {take.published && <span className="artwork-take-thumbnail-star">★</span>}
      </span>

      <span className="artwork-take-thumbnail-meta">
        <span className="artwork-take-thumbnail-title">
          Take {take.id.split("-").pop()}
          {attempt !== null && ` · Attempt ${attempt}`}
        </span>

        <span className="artwork-take-thumbnail-badges">
          <Badge tone={statusTone(take.approval_status)}>
            {statusLabel(take.approval_status)}
          </Badge>
          {take.quality?.status && (
            <Badge tone={qualityTone(take.quality.status)}>{take.quality.status}</Badge>
          )}
          {take.identity_evaluation?.status &&
            take.identity_evaluation.status !== "skipped" && (
              <Badge tone={identityTone(take.identity_evaluation.status)}>
                Identity: {take.identity_evaluation.status}
              </Badge>
            )}
        </span>

        <span className="artwork-take-thumbnail-detail">
          {formatGeneratedAt(take.generation.requested_at)}
        </span>
        <span className="artwork-take-thumbnail-detail">{providerLabel(take)}</span>
      </span>
    </button>
  );
}
