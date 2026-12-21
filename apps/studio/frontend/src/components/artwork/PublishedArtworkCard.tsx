import { useState } from "react";

import type { ArtworkDetail } from "../../api/artwork-authoring";
import { mediaUrl } from "../../api/media";
import { Badge, Button, Card } from "../ui";
import {
  attemptNumber,
  findPublishedTake,
  heroStatusLabel,
  heroStatusTone,
} from "../../shared/artwork/artworkTakeProfile";
import VersionHistoryDots from "./VersionHistoryDots";
import Lightbox from "./Lightbox";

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
 * and deciding what "View All Takes" and "Explore Another Version" do.
 *
 * v7.10.0 -- "The Art Department". Button label was "Generate New
 * Version" -- product feedback's own words, "This wording still
 * sounds technical." Renamed to "Explore Another Version" rather than
 * `ArtworkGenerationPanel.tsx`'s own "Create Another Illustration":
 * this card is shared across every artwork kind (Character Artwork,
 * Turnaround, Scene Illustration, ...), so a generic "Version" avoids
 * mislabeling a Character portrait as an "Illustration". */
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
  const [lightboxTakeId, setLightboxTakeId] = useState<string | null>(null);

  if (takes.length === 0) {
    return (
      <Card title="Current Published Illustration" className="published-artwork-card">
        {/* v1.15.0 -- "Creative Interaction & Gallery Experience".
            "Page 2 currently shows a very large blank box before the
            artwork appears... use an illustration placeholder." A
            small decorative frame-and-mountains glyph rather than
            just silence, so the empty state reads as "nothing here
            yet" instead of "something's broken." */}
        <div className="published-artwork-empty">
          <svg
            className="published-artwork-empty-illustration"
            viewBox="0 0 120 90"
            aria-hidden="true"
          >
            <rect x="4" y="4" width="112" height="82" rx="10" fill="none" stroke="currentColor" strokeWidth="3" strokeDasharray="6 6" />
            <circle cx="38" cy="30" r="9" fill="currentColor" opacity="0.35" />
            <path d="M10 74 L42 46 L64 64 L82 40 L110 74 Z" fill="currentColor" opacity="0.25" />
          </svg>
          <p>No illustration generated yet.</p>
          <Button requires="media.generate" onClick={onGenerateNew} disabled={generating}>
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
      {/* v1.15.0 -- "Creative Interaction & Gallery Experience". The
          review's own framing: "The image should dominate the page...
          the page should feel like Lightroom, Figma, or Midjourney."
          Click opens the take gallery (unchanged v1.14.2 behavior);
          double-click jumps straight to the full-screen Lightbox --
          the hover overlay now names both. A large, color-coded
          status badge sits directly over the image's corner instead
          of only below it, so the take's actual lifecycle state
          (Published / Approved / Generated / Rejected) reads before a
          producer's eye even reaches the caption. */}
      <div className="published-artwork-image-frame">
        <button
          type="button"
          className="published-artwork-image-button"
          onClick={onViewTakes}
          onDoubleClick={(event) => {
            event.preventDefault();
            setLightboxTakeId(current.id);
          }}
          aria-label={`View all takes for ${targetName}`}
        >
          <img
            className="published-artwork-image"
            src={mediaUrl("artwork-take", current.id)}
            alt={current.name}
          />
          <span className="published-artwork-hover">
            <span aria-hidden="true">🔍</span> View Gallery &middot; Double-click for full screen
          </span>
        </button>

        <span className="published-artwork-corner-badge">
          <Badge tone={heroStatusTone(current)}>{heroStatusLabel(current)}</Badge>
        </span>
      </div>

      <div className="published-artwork-summary">
        <p className="published-artwork-take-id">
          Take {current.id.split("-").pop()}
          {attempt !== null && ` · Attempt ${attempt}`}
        </p>

        <VersionHistoryDots
          takes={takes}
          activeTakeId={current.id}
          onSelect={(takeId) => setLightboxTakeId(takeId)}
        />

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
        <Button requires="media.generate" variant="secondary" onClick={onGenerateNew} disabled={generating}>
          {generating ? "Generating..." : "Explore Another Version"}
        </Button>
      </div>

      <Lightbox
        open={lightboxTakeId !== null}
        takes={takes}
        activeTakeId={lightboxTakeId ?? current.id}
        targetName={targetName}
        onSelect={setLightboxTakeId}
        onClose={() => setLightboxTakeId(null)}
      />
    </Card>
  );
}
