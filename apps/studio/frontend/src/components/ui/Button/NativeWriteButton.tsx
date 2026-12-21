import type { ButtonHTMLAttributes } from "react";

import type { CanonCapability } from "../../../api/canonAccess";
import useWriteAccess from "../../../hooks/useWriteAccess";

/** A plain `<button>` (keeps the screen's own styling) that's disabled,
 * with the reason as its tooltip, while access is loading or when the
 * session lacks `requires` (C3). For screens that don't use `Button`. */
export default function NativeWriteButton({
  requires,
  disabled,
  title,
  type = "button",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { requires: CanonCapability | readonly CanonCapability[] }) {
  const reason = useWriteAccess().reason(requires);
  return (
    <button
      type={type}
      {...props}
      disabled={Boolean(disabled) || reason !== null}
      title={reason ?? title}
      data-requires={typeof requires === "string" ? requires : requires.join(" ")}
    />
  );
}
