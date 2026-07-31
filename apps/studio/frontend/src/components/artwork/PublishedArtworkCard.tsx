import type { ArtworkDetail } from "../../api/artwork-authoring";
import { mediaUrl } from "../../api/media";
import { Badge, Button, Card } from "../ui";
import { attemptNumber, findPublishedTake, statusLabel, statusTone } from "../../shared/artwork/artworkTakeProfile";

import "./PublishedArtworkCard.css";

/** v1.14.2 -- "Artwork Take Gallery & Published Image Replacement".
 * The published image used to be a small thumbnail squeezed next to
 * the Character/Scene selector fields (`.artwork-generation-target-
 * thumb`) -- easy to miss, and nothing about it invited a click. This
 * card makes the current published illustration (or, if nothing's
 * published yet, the most recent take) the visual anchor of the whole
 * page: large, clickable, and the entry point into every other take
 * this Target has ever generated.
 *
 * Deliberately dumb: it renders whatever `ArtworkDetail` it's given
 * and fires callbacks, exactly like `ContinueCard`/`DependencyPanel`
 * (v1.14.0) -- `ArtworkGenerationPanel.tsx` owns loading the artwork
 * and deciding what "View All Takes" and "Generate New Version" do. */
export interface PublishedArtworkCardProps {
  artwork: ArtworkDetail | null;
  targetName: string;
  onViewTakes: () => void;
  onGenerateNew: () => void;
  generating: boolean;
}

export default function PublishedArtworkCard({
  artwork,
  targetName,
  onViewTakes,
  onGenerateNew,
  generating,
}: PublishedArtworkCardProps) {
  const takes = artwork?.takes ?? [];

  if (takes.length === 0) {
    return (
      <Card title="Current Published Illustration" className="published-artwork-card">
        <div className="published-artwork-empty">
          <p>No illustration generated yet.</p>
          <Button onClick={onGenerateNew} disabled={generating}>
            {generating ? "Generating..." : "Generate First Illustration"}
          </Button>
        </div>
      </Card>
    );
  }

  const published = findPublishedTake(takes);
  const current = published ?? takes[takes.length - 1];
  const attempt = attemptNumber(takes, current.id);

  return (
    <Card title="Current Published Illustration" className="published-artwork-card">
      <button
        type="button"
        className="published-artwork-image-button"
        onClick={onViewTakes}
        aria-label={`View all takes for ${targetName}`}
      >
        <img
          className="published-artwork-image"
          src={mediaUrl("artwork-take", current.id)}
          alt={current.name}
        />
        <span className="published-artwork-hover">Click to view takes</span>
      </button>

      <div className="published-artwork-summary">
        <p className="published-artwork-take-id">
          Take {current.id.split("-").pop()}
          {attempt !== null && ` · Attempt ${attempt}`}
        </p>
        <div className="published-artwork-badges">
          <Badge tone={statusTone(current.approval_status)}>
            {statusLabel(current.approval_status)}
          </Badge>
          {current.published && <Badge tone="success">★ Published</Badge>}
        </div>
        <p className="published-artwork-target-name">{targetName}</p>
      </div>

      {takes.length === 1 ? (
        <p className="published-artwork-note">
          1 illustration available. Generate another version to compare.
        </p>
      ) : null}

      <div className="published-artwork-actions">
        <Button variant="secondary" onClick={onViewTakes}>
          View All Takes ({takes.length})
        </Button>
        <Button variant="secondary" onClick={onGenerateNew} disabled={generating}>
          {generating ? "Generating..." : "Generate New Version"}
        </Button>
      </div>
    </Card>
  );
}
