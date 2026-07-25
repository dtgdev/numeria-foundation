import type {
  CSSProperties,
  HTMLAttributes,
  PropsWithChildren,
} from "react";

import "./Badge.css";

export type BadgeTone =
  | "neutral"
  | "brand"
  | "success"
  | "warning"
  | "danger"
  | "learning"
  | "creative";

interface BadgeProps
  extends HTMLAttributes<HTMLSpanElement> {
  tone?: BadgeTone;
  /**
   * v0.55 -- "Progress: Character color". When set, this overrides
   * `tone` entirely: the badge renders in a color-mix() tint of the
   * given hex (typically a Character's own accent, from
   * theme/characterAccent.ts) instead of the semantic success/
   * warning/danger palette. Existing tone-based usages elsewhere
   * (e.g. Artwork approval status) are unaffected -- they never pass
   * this prop.
   */
  accentColor?: string;
}

export default function Badge({
  children,
  tone = "neutral",
  accentColor,
  className = "",
  style,
  ...props
}: PropsWithChildren<BadgeProps>) {
  const classes = [
    "numeria-badge",
    accentColor ? "numeria-badge-accent" : `numeria-badge-${tone}`,
    className,
  ]
    .filter(Boolean)
    .join(" ");

  const mergedStyle: CSSProperties | undefined = accentColor
    ? ({ "--badge-accent": accentColor, ...style } as CSSProperties)
    : style;

  return (
    <span className={classes} style={mergedStyle} {...props}>
      {children}
    </span>
  );
}
