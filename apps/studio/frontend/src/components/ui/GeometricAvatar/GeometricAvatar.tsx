import type { CSSProperties } from "react";

import "./GeometricAvatar.css";

interface GeometricAvatarProps {
  size?: number;
  /** A character's accent (theme/characterAccent.ts) -- tints the
   * outer edge only; the facets themselves stay silver so the mark
   * reads as material, not as the character's actual portrait. */
  accent?: string;
  className?: string;
}

/**
 * v0.59 -- "Instead of Portrait Coming Soon... a silver geometric
 * avatar. Very abstract. Almost Pixar concept art." Replaces the
 * literal person-silhouette icon everywhere a portrait doesn't exist
 * yet (Hero banner, Character Library casting cards): a faceted
 * hexagonal gem, six flat-shaded silver triangles catching light
 * differently, with a thin accent-tinted outline as the only nod to
 * whose card this is. No real portrait art exists for any character
 * yet, so this is the honest, deliberately-designed normal state, not
 * a degraded fallback.
 */
export default function GeometricAvatar({
  size = 64,
  accent,
  className = "",
}: GeometricAvatarProps) {
  const classes = [
    "numeria-geometric-avatar",
    className,
  ]
    .filter(Boolean)
    .join(" ");

  const style = accent
    ? ({ "--avatar-accent": accent } as CSSProperties)
    : undefined;

  return (
    <svg
      width={size}
      height={size}
      viewBox="-32 -36 64 72"
      className={classes}
      style={style}
      aria-hidden="true"
    >
      <polygon
        className="numeria-geometric-avatar-facet numeria-geometric-avatar-facet-1"
        points="0,0 0,-32 28,-16"
      />
      <polygon
        className="numeria-geometric-avatar-facet numeria-geometric-avatar-facet-2"
        points="0,0 28,-16 28,16"
      />
      <polygon
        className="numeria-geometric-avatar-facet numeria-geometric-avatar-facet-3"
        points="0,0 28,16 0,32"
      />
      <polygon
        className="numeria-geometric-avatar-facet numeria-geometric-avatar-facet-4"
        points="0,0 0,32 -28,16"
      />
      <polygon
        className="numeria-geometric-avatar-facet numeria-geometric-avatar-facet-5"
        points="0,0 -28,16 -28,-16"
      />
      <polygon
        className="numeria-geometric-avatar-facet numeria-geometric-avatar-facet-6"
        points="0,0 -28,-16 0,-32"
      />
      <polygon
        className="numeria-geometric-avatar-outline"
        points="0,-32 28,-16 28,16 0,32 -28,16 -28,-16"
      />
    </svg>
  );
}
