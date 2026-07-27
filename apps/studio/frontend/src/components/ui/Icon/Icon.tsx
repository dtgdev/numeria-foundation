import type { ReactNode, SVGAttributes } from "react";

/**
 * Numeria's icon system (v0.53.0). Before this, every icon in Studio
 * was a raw emoji inlined directly in JSX -- inconsistent glyph
 * styles, the same emoji doing double or triple duty for unrelated
 * meanings (see docs/architecture/DESIGN_SYSTEM.md's icon audit), and
 * no way to control weight/size/color independently of the platform
 * emoji font.
 *
 * This is a small, deliberately curated set of inline-SVG line icons
 * -- monochrome, `stroke="currentColor"`, sized in `em`-relative px --
 * covering Studio navigation and the handful of action glyphs
 * (refresh, sparkle, check, ...) that get reused across Hero/Card
 * surfaces. It does NOT attempt to replace every decorative emoji in
 * the app (region-type icons in World Studio, entity-type icons in
 * Universe Explorer) -- those are cataloged as deliberately deferred
 * in DESIGN_SYSTEM.md, the same "scoped core first" precedent this
 * project has followed all along.
 */

export type IconName =
  | "dashboard"
  | "explorer"
  | "characters"
  | "stories"
  | "world"
  | "canon"
  | "relationships"
  | "build"
  | "artwork"
  | "books"
  | "refresh"
  | "sparkle"
  | "check"
  | "circle"
  | "search"
  | "close"
  | "plus"
  | "arrow-right"
  | "walk"
  | "entrance"
  | "transformation"
  | "voice"
  | "gestures"
  | "effects"
  | "catchphrases"
  | "expressions"
  | "play"
  | "location"
  | "production";

interface IconProps extends Omit<SVGAttributes<SVGSVGElement>, "name"> {
  name: IconName;
  size?: number;
}

const STROKE_PATHS: Partial<Record<IconName, ReactNode>> = {
  dashboard: (
    <>
      <rect x="3" y="3" width="8" height="8" rx="2" />
      <rect x="13" y="3" width="8" height="8" rx="2" />
      <rect x="3" y="13" width="8" height="8" rx="2" />
      <rect x="13" y="13" width="8" height="8" rx="2" />
    </>
  ),
  explorer: (
    <>
      <circle cx="10.5" cy="10.5" r="6.5" />
      <line x1="15.5" y1="15.5" x2="21" y2="21" />
    </>
  ),
  search: (
    <>
      <circle cx="10.5" cy="10.5" r="6.5" />
      <line x1="15.5" y1="15.5" x2="21" y2="21" />
    </>
  ),
  characters: (
    <>
      <circle cx="12" cy="8" r="3.5" />
      <path d="M4.5 20c0-4.142 3.358-7 7.5-7s7.5 2.858 7.5 7" />
    </>
  ),
  stories: (
    <>
      <path d="M12 6c-1.5-1.2-4-2-8-2v14c4 0 6.5.8 8 2 1.5-1.2 4-2 8-2V4c-4 0-6.5.8-8 2Z" />
      <line x1="12" y1="6" x2="12" y2="20" />
    </>
  ),
  world: (
    <>
      <circle cx="12" cy="12" r="8.5" />
      <ellipse cx="12" cy="12" rx="3.6" ry="8.5" />
      <line x1="3.5" y1="12" x2="20.5" y2="12" />
    </>
  ),
  canon: (
    <>
      <rect x="4" y="4" width="16" height="4" rx="1.5" />
      <rect x="4" y="10" width="16" height="4" rx="1.5" />
      <rect x="4" y="16" width="10" height="4" rx="1.5" />
    </>
  ),
  relationships: (
    <>
      <rect x="3" y="8" width="10" height="8" rx="4" />
      <rect x="11" y="8" width="10" height="8" rx="4" />
    </>
  ),
  build: (
    <path d="M21 7.5a5.5 5.5 0 0 1-7.44 5.16L6 20.2 3.8 18l7.54-7.56A5.5 5.5 0 1 1 21 7.5Z" />
  ),
  artwork: (
    <>
      <rect x="3" y="4" width="18" height="16" rx="2" />
      <circle cx="8.5" cy="9.5" r="1.75" />
      <path d="M3.5 17 9 11.5l3.5 3.5L16 11l4.5 5" />
    </>
  ),
  /* v0.71.0 -- "Book Studio". An open book, two pages meeting at a
   * center spine -- distinct from `artwork`'s framed-picture glyph
   * even though both are "content in a rectangle," since a nav rail
   * scanned quickly needs the two to read as different disciplines. */
  books: (
    <>
      <path d="M12 6.5c-1.8-1.3-4-2-6.5-2v13c2.5 0 4.7.7 6.5 2 1.8-1.3 4-2 6.5-2v-13c-2.5 0-4.7.7-6.5 2Z" />
      <line x1="12" y1="6.5" x2="12" y2="19.5" />
    </>
  ),
  /* v0.85.0 -- "Production Foundation". A clapperboard -- the
   * status-board/roll-up concept Production Studio is, distinct from
   * `books`' open-book glyph and `play`'s triangle even though all
   * three sit in the "author -> visualize -> direct -> produce"
   * region of the rail. */
  production: (
    <>
      <rect x="3" y="8" width="18" height="12" rx="1.5" />
      <path d="M3 8l1.5-4h4l-1.5 4Z" />
      <path d="M8.5 8l1.5-4h4l-1.5 4Z" />
      <path d="M14 8l1.5-4h4l-1.5 4Z" />
    </>
  ),
  refresh: (
    <>
      <path d="M4 12a8 8 0 0 1 14.5-4.5" />
      <path d="M20 12a8 8 0 0 1-14.5 4.5" />
      <polyline points="18.5 3 18.5 7.5 14 7.5" />
      <polyline points="5.5 21 5.5 16.5 10 16.5" />
    </>
  ),
  check: <polyline points="4 12.5 9.5 18 20 6" />,
  circle: <circle cx="12" cy="12" r="8" />,
  close: (
    <>
      <line x1="6" y1="6" x2="18" y2="18" />
      <line x1="18" y1="6" x2="6" y2="18" />
    </>
  ),
  plus: (
    <>
      <line x1="12" y1="5" x2="12" y2="19" />
      <line x1="5" y1="12" x2="19" y2="12" />
    </>
  ),
  "arrow-right": (
    <>
      <line x1="4" y1="12" x2="19" y2="12" />
      <polyline points="13 6 19 12 13 18" />
    </>
  ),

  /* v0.57 -- the eight Animation Canon cards (walk/entrance/
   * transformation/voice/gestures/effects/catchphrases), so each
   * scans by icon instead of by reading every heading -- same
   * conservative primitives-only construction as the rest of this
   * set. (v0.59 -- "portrait" removed: both its call sites were
   * replaced by GeometricAvatar, the abstract silver placeholder.) */
  walk: (
    <>
      <circle cx="12" cy="4" r="2" />
      <line x1="12" y1="6" x2="12" y2="13" />
      <line x1="12" y1="9" x2="8" y2="7" />
      <line x1="12" y1="9" x2="16.5" y2="11" />
      <line x1="12" y1="13" x2="8.5" y2="20" />
      <line x1="12" y1="13" x2="15.5" y2="18" />
    </>
  ),
  entrance: (
    <>
      <rect x="9" y="3" width="10" height="18" rx="1" />
      <line x1="3" y1="12" x2="9" y2="12" />
      <polyline points="6 9 9 12 6 15" />
    </>
  ),
  transformation: (
    <>
      <path d="M12 3 20 12 12 21 4 12Z" />
      <circle cx="12" cy="12" r="2.5" />
    </>
  ),
  voice: (
    <>
      <rect x="3" y="5" width="18" height="12" rx="3" />
      <polyline points="7 21 8 17 12 17" />
      <line x1="7" y1="9.5" x2="17" y2="9.5" />
      <line x1="7" y1="13" x2="13" y2="13" />
    </>
  ),
  gestures: (
    <>
      <rect x="7" y="12" width="10" height="9" rx="3" />
      <line x1="9" y1="12" x2="8" y2="4" />
      <line x1="11.3" y1="12" x2="10.8" y2="3" />
      <line x1="13.7" y1="12" x2="14.2" y2="3" />
      <line x1="16" y1="12" x2="17" y2="5" />
    </>
  ),
  effects: (
    <>
      <line x1="12" y1="2" x2="12" y2="7" />
      <line x1="12" y1="17" x2="12" y2="22" />
      <line x1="2" y1="12" x2="7" y2="12" />
      <line x1="17" y1="12" x2="22" y2="12" />
      <line x1="5.5" y1="5.5" x2="9" y2="9" />
      <line x1="15" y1="15" x2="18.5" y2="18.5" />
      <line x1="18.5" y1="5.5" x2="15" y2="9" />
      <line x1="9" y1="15" x2="5.5" y2="18.5" />
    </>
  ),
  catchphrases: (
    <>
      <rect x="4" y="6" width="5" height="7" rx="2" />
      <rect x="14" y="6" width="5" height="7" rx="2" />
      <line x1="6.5" y1="13" x2="5" y2="18" />
      <line x1="16.5" y1="13" x2="15" y2="18" />
    </>
  ),
  expressions: (
    <>
      <circle cx="12" cy="12" r="9" />
      <circle cx="8.5" cy="10" r="1" />
      <circle cx="15.5" cy="10" r="1" />
      <path d="M8 15c1.2 1 2.6 1.5 4 1.5s2.8-.5 4-1.5" />
    </>
  ),

  /* v0.63.0 -- "Story Cinematics", for the Story Atmosphere banner's
   * location marker. */
  location: (
    <>
      <path d="M12 21s7-7.58 7-12A7 7 0 0 0 5 9c0 4.42 7 12 7 12Z" />
      <circle cx="12" cy="9" r="2.5" />
    </>
  ),
};

/** `sparkle` is a filled glyph, not a stroked one -- at icon sizes a
 * 4-point star reads far crisper filled than outlined. */
const SPARKLE_PATH =
  "M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3Z";

/** `play` is also a filled glyph, same reasoning as `sparkle` -- a
 * stroked triangle reads as an empty outline at 14-16px, not a
 * recognizable play button. v0.61.0 -- "Character Voice Canon", for
 * the Hero's "Hear {name}" control. */
const PLAY_PATH = "M7 4.5v15l13 -7.5Z";

export default function Icon({
  name,
  size = 18,
  strokeWidth = 1.75,
  className = "",
  ...props
}: IconProps) {
  const classes = ["numeria-icon", className].filter(Boolean).join(" ");

  if (name === "sparkle" || name === "play") {
    return (
      <svg
        width={size}
        height={size}
        viewBox="0 0 24 24"
        fill="currentColor"
        className={classes}
        aria-hidden="true"
        {...props}
      >
        <path d={name === "sparkle" ? SPARKLE_PATH : PLAY_PATH} />
      </svg>
    );
  }

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={classes}
      aria-hidden="true"
      {...props}
    >
      {STROKE_PATHS[name]}
    </svg>
  );
}
