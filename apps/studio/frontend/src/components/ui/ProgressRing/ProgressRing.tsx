import type { CSSProperties, ReactNode } from "react";

import "./ProgressRing.css";

interface ProgressRingProps {
  /** 0-1. Values outside that range are clamped, not fabricated into
   * a fake overflow state. */
  value: number;
  size?: number;
  strokeWidth?: number;
  /** Hex color driving the ring fill -- typically a character's own
   * accent (theme/characterAccent.ts), so the same "Living Canon"
   * motif reads consistently everywhere it appears. */
  accent?: string;
  /** Centered content, usually the raw "N/M" the ring visualizes --
   * the ring is a second, glanceable read of a real number already
   * shown as text, never a replacement for the real number. */
  children?: ReactNode;
  className?: string;
}

/**
 * v1.24.0 -- "Hero Command Deck". A small circular completion
 * indicator: an SVG ring (not `conic-gradient`, for broader browser
 * support) whose fill animates via `stroke-dashoffset` transition
 * whenever `value` changes. Introduced to replace the plain "N/8
 * authored" badge-only readout on the Hero with something that reads
 * at a glance as "how alive is this Canon record" -- the vision doc's
 * "Living Canon Ring" -- while still showing the real fraction as
 * text inside it, so nothing is lost, only added to.
 */
export default function ProgressRing({
  value,
  size = 48,
  strokeWidth = 4,
  accent = "var(--numeria-canon-blue)",
  children,
  className = "",
}: ProgressRingProps) {
  const clamped = Math.max(0, Math.min(1, value));
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference * (1 - clamped);

  const style = {
    "--progress-ring-accent": accent,
  } as CSSProperties;

  return (
    <span
      className={["numeria-progress-ring", className].filter(Boolean).join(" ")}
      style={{ ...style, width: size, height: size }}
    >
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`}>
        <circle
          className="numeria-progress-ring-track"
          cx={size / 2}
          cy={size / 2}
          r={radius}
          strokeWidth={strokeWidth}
          fill="none"
        />

        <circle
          className="numeria-progress-ring-fill"
          cx={size / 2}
          cy={size / 2}
          r={radius}
          strokeWidth={strokeWidth}
          fill="none"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          transform={`rotate(-90 ${size / 2} ${size / 2})`}
        />
      </svg>

      {children && (
        <span className="numeria-progress-ring-label">{children}</span>
      )}
    </span>
  );
}
