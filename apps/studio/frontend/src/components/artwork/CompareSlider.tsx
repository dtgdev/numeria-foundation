import { useRef, useState } from "react";
import type { PointerEvent as ReactPointerEvent } from "react";

import { mediaUrl } from "../../api/media";

import "./CompareSlider.css";

/** v1.15.0 -- "Creative Interaction & Gallery Experience". The
 * review's own request: "Compare mode. Should be one click. Drag
 * divider. Before / After." `ArtworkTakeComparison` already renders a
 * side-by-side grid (v1.14.2) -- this is a second, purely visual mode
 * over the exact same two take ids, not a new data source. `beforeId`
 * is the published take (left/under), `afterId` is the candidate
 * (right/on top, revealed as the divider moves right). Implemented
 * with a clip-path on the "after" image rather than a canvas or
 * external library -- one absolutely-positioned image stack, one
 * draggable handle, pointer events do the rest. */
export interface CompareSliderProps {
  beforeId: string;
  beforeAlt: string;
  afterId: string;
  afterAlt: string;
}

export default function CompareSlider({
  beforeId,
  beforeAlt,
  afterId,
  afterAlt,
}: CompareSliderProps) {
  const [position, setPosition] = useState(50);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const dragging = useRef(false);

  function updateFromClientX(clientX: number) {
    const container = containerRef.current;
    if (!container) return;
    const rect = container.getBoundingClientRect();
    const ratio = ((clientX - rect.left) / rect.width) * 100;
    setPosition(Math.min(100, Math.max(0, ratio)));
  }

  function handlePointerDown(event: ReactPointerEvent<HTMLDivElement>) {
    dragging.current = true;
    (event.target as HTMLElement).setPointerCapture(event.pointerId);
    updateFromClientX(event.clientX);
  }

  function handlePointerMove(event: ReactPointerEvent<HTMLDivElement>) {
    if (!dragging.current) return;
    updateFromClientX(event.clientX);
  }

  function handlePointerUp() {
    dragging.current = false;
  }

  return (
    <div
      className="compare-slider"
      ref={containerRef}
      onPointerDown={handlePointerDown}
      onPointerMove={handlePointerMove}
      onPointerUp={handlePointerUp}
      onPointerLeave={handlePointerUp}
    >
      <img className="compare-slider-image compare-slider-before" src={mediaUrl("artwork-take", beforeId)} alt={beforeAlt} />
      <div className="compare-slider-after-wrap" style={{ clipPath: `inset(0 ${100 - position}% 0 0)` }}>
        <img className="compare-slider-image" src={mediaUrl("artwork-take", afterId)} alt={afterAlt} />
      </div>

      <div className="compare-slider-handle" style={{ left: `${position}%` }}>
        <span className="compare-slider-handle-grip" aria-hidden="true">
          &lsaquo;&rsaquo;
        </span>
      </div>

      <span className="compare-slider-label compare-slider-label-before">Published</span>
      <span className="compare-slider-label compare-slider-label-after">Candidate</span>
    </div>
  );
}
