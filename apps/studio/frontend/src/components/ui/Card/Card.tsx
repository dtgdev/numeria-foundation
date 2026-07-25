import type {
  HTMLAttributes,
  PropsWithChildren,
  ReactNode,
} from "react";

import "./Card.css";

interface CardProps extends HTMLAttributes<HTMLElement> {
  title?: string;
  description?: string;
  action?: ReactNode;
  /**
   * v0.57 -- "Kids and artists scan icons much faster than headings."
   * An optional small icon rendered beside the title -- opt-in, most
   * Cards in Studio don't pass one.
   */
  icon?: ReactNode;
  padding?: "none" | "small" | "medium" | "large";
  /**
   * v0.57 -- "Apple almost never gives every card the same weight."
   * `"featured"` renders a larger title, roomier padding, and a
   * firmer border/shadow than `"standard"` (the default) -- for the
   * one card per section that's the defining characteristic (e.g.
   * Mathematical Power) rather than a peer among equals.
   */
  emphasis?: "standard" | "featured";
}

export default function Card({
  children,
  title,
  description,
  action,
  icon,
  padding = "medium",
  emphasis = "standard",
  className = "",
  ...props
}: PropsWithChildren<CardProps>) {
  const classes = [
    "numeria-card",
    `numeria-card-padding-${padding}`,
    emphasis === "featured" ? "numeria-card-featured" : "",
    className,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <section className={classes} {...props}>
      {(title || description || action) && (
        <header className="numeria-card-header">
          <div className="numeria-card-heading">
            {icon && (
              <span className="numeria-card-icon" aria-hidden="true">
                {icon}
              </span>
            )}

            <div>
              {title && <h2>{title}</h2>}
              {description && <p>{description}</p>}
            </div>
          </div>

          {action && (
            <div className="numeria-card-action">
              {action}
            </div>
          )}
        </header>
      )}

      {children}
    </section>
  );
}
