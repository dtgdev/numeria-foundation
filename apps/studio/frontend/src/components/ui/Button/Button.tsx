import type {
  ButtonHTMLAttributes,
  PropsWithChildren,
} from "react";

import type { CanonCapability } from "../../../api/canonAccess";
import useWriteAccess from "../../../hooks/useWriteAccess";

import "./Button.css";

export type ButtonVariant =
  | "primary"
  /** The one main action on a screen: solid canon blue (white text, 5.1:1). */
  | "accent"
  | "secondary"
  | "danger"
  | "ghost";

interface ButtonProps
  extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  fullWidth?: boolean;
  /** C3 (Canon Write Access Hardening): the capability this control's
   * write needs. The button is disabled, with the reason as its tooltip,
   * while access is loading or when the session lacks it. */
  requires?: CanonCapability | readonly CanonCapability[];
}

export default function Button({ requires, ...props }: PropsWithChildren<ButtonProps>) {
  if (requires) return <WriteButton requires={requires} {...props} />;
  return <PlainButton {...props} />;
}

function WriteButton({
  requires,
  disabled,
  title,
  ...props
}: PropsWithChildren<ButtonProps> & { requires: CanonCapability | readonly CanonCapability[] }) {
  const access = useWriteAccess();
  const reason = access.reason(requires);
  return (
    <PlainButton
      {...props}
      disabled={Boolean(disabled) || reason !== null}
      title={reason ?? title}
      data-requires={typeof requires === "string" ? requires : requires.join(" ")}
    />
  );
}

function PlainButton({
  children,
  variant = "primary",
  fullWidth = false,
  className = "",
  type = "button",
  ...props
}: PropsWithChildren<Omit<ButtonProps, "requires">>) {
  const classes = [
    "numeria-button",
    `numeria-button-${variant}`,
    fullWidth ? "numeria-button-full-width" : "",
    className,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <button
      type={type}
      className={classes}
      {...props}
    >
      {children}
    </button>
  );
}
