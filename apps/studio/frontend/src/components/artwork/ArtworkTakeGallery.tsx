import { useMemo, useState } from "react";

import type { ArtworkDetail, ArtworkTakeSummary } from "../../api/artwork-authoring";
import { Dialog } from "../ui";
import {
  attemptNumber,
  filterTakes,
  findPublishedTake,
  takeFilterCounts,
} from "../../shared/artwork/artworkTakeProfile";
import type { TakeFilterKey } from "../../shared/artwork/artworkTakeProfile";
import ArtworkTakeFilters from "./ArtworkTakeFilters";
import ArtworkTakeThumbnail from "./ArtworkTakeThumbnail";
import ArtworkTakePreview from "./ArtworkTakePreview";
import ArtworkTakeComparison from "./ArtworkTakeComparison";

import "./ArtworkTakeGallery.css";

/** v1.14.2 -- "Artwork Take Gallery & Published Image Replacement".
 * The modal the spec's own interaction model opens on
 * "Click the published image": "Derivative Meets Delta -- Illustration
 * Takes / [All] [Published] [Approved] [Draft] [Rejected] / grid of
 * takes." This component owns nothing but presentation and local
 * selection/filter/compare UI state -- `ArtworkGenerationPanel.tsx`
 * still owns the actual `ArtworkDetail` data and every take-action
 * callback (approve/reject/regenerate/publish), same "dumb view,
 * smart parent" split as every other shared component in this
 * codebase (`DependencyPanel`, `ActivityTimeline`, ...). */
export interface ArtworkTakeGalleryProps {
  open: boolean;
  onClose: () => void;
  targetName: string;
  artwork: ArtworkDetail;
  busy: boolean;
  onApprove: (takeId: string) => void;
  onReject: (takeId: string) => void;
  onRegenerate: () => void;
  onPublishClick: (take: ArtworkTakeSummary) => void;
  // v1.14.3 -- "Artwork Quality Evaluation Transparency".
  qualityBusy: boolean;
  onReevaluateQuality: (takeId: string) => void;
  onRequestManualReview: (takeId: string, reason: string) => void;
  // v1.16.0 -- "Character Identity Consistency for Production".
  identityBusy: boolean;
  onReevaluateIdentity: (takeId: string) => void;
  onRequestIdentityOverride: (takeId: string, characterId: string, reason: string) => void;
  onRegenerateWithIdentityLock: (takeId: string) => void;
}

type GalleryMode = { kind: "grid" } | { kind: "preview"; takeId: string } | { kind: "compare"; takeId: string };

export default function ArtworkTakeGallery({
  open,
  onClose,
  targetName,
  artwork,
  busy,
  onApprove,
  onReject,
  onRegenerate,
  onPublishClick,
  qualityBusy,
  onReevaluateQuality,
  onRequestManualReview,
  identityBusy,
  onReevaluateIdentity,
  onRequestIdentityOverride,
  onRegenerateWithIdentityLock,
}: ArtworkTakeGalleryProps) {
  const [filter, setFilter] = useState<TakeFilterKey>("all");
  const [mode, setMode] = useState<GalleryMode>({ kind: "grid" });

  const takes = artwork.takes;
  const counts = useMemo(() => takeFilterCounts(takes), [takes]);
  const visibleTakes = useMemo(() => filterTakes(takes, filter), [takes, filter]);
  const published = useMemo(() => findPublishedTake(takes), [takes]);

  function selectTake(takeId: string) {
    setMode({ kind: "preview", takeId });
  }

  function backToGrid() {
    setMode({ kind: "grid" });
  }

  function handleClose() {
    setMode({ kind: "grid" });
    setFilter("all");
    onClose();
  }

  const activeTake =
    mode.kind !== "grid" ? takes.find((take) => take.id === mode.takeId) ?? null : null;

  return (
    <Dialog
      open={open}
      title={`${targetName} — Illustration Takes`}
      onClose={handleClose}
      width="large"
    >
      {mode.kind === "grid" && (
        <div className="artwork-take-gallery-grid-view">
          <ArtworkTakeFilters active={filter} counts={counts} onChange={setFilter} />

          {visibleTakes.length === 0 ? (
            <p className="artwork-take-gallery-empty">No takes match this filter.</p>
          ) : (
            <div className="artwork-take-gallery-grid">
              {visibleTakes.map((take) => (
                <ArtworkTakeThumbnail
                  key={take.id}
                  take={take}
                  attempt={attemptNumber(takes, take.id)}
                  selected={false}
                  onClick={() => selectTake(take.id)}
                />
              ))}
            </div>
          )}
        </div>
      )}

      {mode.kind === "preview" && activeTake && (
        <ArtworkTakePreview
          take={activeTake}
          attempt={attemptNumber(takes, activeTake.id)}
          hasPublished={published !== null}
          busy={busy}
          onApprove={() => onApprove(activeTake.id)}
          onReject={() => onReject(activeTake.id)}
          onRegenerate={onRegenerate}
          onPublishClick={() => onPublishClick(activeTake)}
          onCompare={() => setMode({ kind: "compare", takeId: activeTake.id })}
          qualityBusy={qualityBusy}
          onReevaluateQuality={() => onReevaluateQuality(activeTake.id)}
          onRequestManualReview={(reason) => onRequestManualReview(activeTake.id, reason)}
          identityBusy={identityBusy}
          onReevaluateIdentity={() => onReevaluateIdentity(activeTake.id)}
          onRequestIdentityOverride={(characterId, reason) =>
            onRequestIdentityOverride(activeTake.id, characterId, reason)
          }
          onRegenerateWithIdentityLock={() => onRegenerateWithIdentityLock(activeTake.id)}
        />
      )}

      {mode.kind === "preview" && (
        <button type="button" className="artwork-take-gallery-back" onClick={backToGrid}>
          &lsaquo; Back to gallery
        </button>
      )}

      {mode.kind === "compare" && activeTake && (
        <ArtworkTakeComparison
          published={published}
          publishedAttempt={published ? attemptNumber(takes, published.id) : null}
          candidate={activeTake}
          candidateAttempt={attemptNumber(takes, activeTake.id)}
          busy={busy}
          onBack={backToGrid}
          onPublishCandidate={() => onPublishClick(activeTake)}
        />
      )}
    </Dialog>
  );
}
