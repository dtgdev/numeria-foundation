import { useEffect, useState } from "react";

import type { ArtworkTakeSummary } from "../../api/artwork-authoring";
import { mediaUrl } from "../../api/media";
import { Badge } from "../ui";
import { heroStatusLabel, heroStatusTone } from "../../shared/artwork/artworkTakeProfile";

import "./Lightbox.css";

/** v1.15.0 -- "Creative Interaction & Gallery Experience". The
 * review's own request, almost verbatim: "Double click: Full screen,"
 * plus a film-strip of every take along the bottom "exactly like a
 * movie editor," left/right arrow keys to step between takes, and a
 * click-to-zoom toggle (a deliberately scoped-down stand-in for full
 * drag-to-pan-and-zoom -- see docs/architecture/
 * CREATIVE_INTERACTION_POLISH.md for why that was cut).
 *
 * Deliberately its own overlay rather than `Dialog`: `Dialog` renders
 * a titled, padded, width-capped card meant for forms and
 * confirmations -- a photo viewer needs an edge-to-edge black canvas
 * instead. It borrows exactly two behaviors from `Dialog` (Escape
 * closes, body scroll is locked while open) and nothing else. */
export interface LightboxProps {
  open: boolean;
  takes: ArtworkTakeSummary[];
  activeTakeId: string;
  targetName: string;
  onSelect: (takeId: string) => void;
  onClose: () => void;
}

export default function Lightbox({
  open,
  takes,
  activeTakeId,
  targetName,
  onSelect,
  onClose,
}: LightboxProps) {
  const [zoomed, setZoomed] = useState(false);

  const activeIndex = takes.findIndex((take) => take.id === activeTakeId);
  const active = activeIndex === -1 ? null : takes[activeIndex];

  useEffect(() => {
    setZoomed(false);
  }, [activeTakeId]);

  useEffect(() => {
    if (!open) {
      return;
    }

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        onClose();
        return;
      }
      if (event.key === "ArrowLeft" && activeIndex > 0) {
        onSelect(takes[activeIndex - 1].id);
        return;
      }
      if (event.key === "ArrowRight" && activeIndex < takes.length - 1) {
        onSelect(takes[activeIndex + 1].id);
      }
    }

    document.addEventListener("keydown", handleKeyDown);
    document.body.style.overflow = "hidden";

    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.body.style.overflow = "";
    };
  }, [open, activeIndex, takes, onSelect, onClose]);

  if (!open || !active) {
    return null;
  }

  return (
    <div
      className="artwork-lightbox-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label={`${targetName} -- full screen view`}
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) {
          onClose();
        }
      }}
    >
      <header className="artwork-lightbox-header">
        <div className="artwork-lightbox-header-title">
          <span>{targetName}</span>
          <Badge tone={heroStatusTone(active)}>{heroStatusLabel(active)}</Badge>
        </div>
        <button
          type="button"
          className="artwork-lightbox-close"
          onClick={onClose}
          aria-label="Close full screen view"
        >
          ✕
        </button>
      </header>

      <div className="artwork-lightbox-stage">
        {activeIndex > 0 && (
          <button
            type="button"
            className="artwork-lightbox-nav artwork-lightbox-nav-prev"
            onClick={() => onSelect(takes[activeIndex - 1].id)}
            aria-label="Previous take"
          >
            &lsaquo;
          </button>
        )}

        <div
          className={
            zoomed
              ? "artwork-lightbox-image-wrap is-zoomed"
              : "artwork-lightbox-image-wrap"
          }
        >
          <img
            className="artwork-lightbox-image"
            src={mediaUrl("artwork-take", active.id)}
            alt={active.name}
            onClick={() => setZoomed((current) => !current)}
          />
        </div>

        {activeIndex < takes.length - 1 && (
          <button
            type="button"
            className="artwork-lightbox-nav artwork-lightbox-nav-next"
            onClick={() => onSelect(takes[activeIndex + 1].id)}
            aria-label="Next take"
          >
            &rsaquo;
          </button>
        )}
      </div>

      <p className="artwork-lightbox-hint">
        Take {activeIndex + 1} of {takes.length} &middot; Click image to{" "}
        {zoomed ? "fit screen" : "zoom"} &middot; &larr; &rarr; to navigate &middot; Esc to close
      </p>

      {takes.length > 1 && (
        <div className="artwork-lightbox-filmstrip" role="tablist" aria-label="All takes">
          {takes.map((take, index) => (
            <button
              key={take.id}
              type="button"
              role="tab"
              aria-selected={take.id === activeTakeId}
              className={
                take.id === activeTakeId
                  ? "artwork-lightbox-filmstrip-item is-active"
                  : "artwork-lightbox-filmstrip-item"
              }
              onClick={() => onSelect(take.id)}
            >
              <img src={mediaUrl("artwork-take", take.id)} alt={`Take ${index + 1}`} loading="lazy" />
              {take.published && <span className="artwork-lightbox-filmstrip-star">★</span>}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
