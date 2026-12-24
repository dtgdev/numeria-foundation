import {
  useEffect,
  type PropsWithChildren,
  type ReactNode,
} from "react";

import { createPortal } from "react-dom";

import Button from "../Button/Button";
import "./Dialog.css";

interface DialogProps {
  open: boolean;
  title: string;
  description?: string;
  onClose: () => void;
  footer?: ReactNode;
  width?: "small" | "medium" | "large";
}

export default function Dialog({
  open,
  title,
  description,
  onClose,
  footer,
  width = "medium",
  children,
}: PropsWithChildren<DialogProps>) {
  useEffect(() => {
    if (!open) {
      return;
    }

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        onClose();
      }
    }

    document.addEventListener("keydown", handleKeyDown);
    document.body.style.overflow = "hidden";

    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.body.style.overflow = "";
    };
  }, [open, onClose]);

  if (!open) {
    return null;
  }

  // Rendered into <body>: an ancestor with `backdrop-filter` (the Studio
  // header has one) would otherwise become the containing block of this
  // `position: fixed` backdrop and push the dialog off-screen.
  return createPortal(
    <div
      className="numeria-dialog-backdrop"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) {
          onClose();
        }
      }}
    >
      <section
        className={`numeria-dialog numeria-dialog-${width}`}
        role="dialog"
        aria-modal="true"
        aria-labelledby="numeria-dialog-title"
      >
        <header className="numeria-dialog-header">
          <div>
            <h2 id="numeria-dialog-title">{title}</h2>

            {description && <p>{description}</p>}
          </div>

          <Button
            variant="ghost"
            className="numeria-dialog-close"
            onClick={onClose}
            aria-label="Close dialog"
          >
            ×
          </Button>
        </header>

        <div className="numeria-dialog-body">
          {children}
        </div>

        {footer && (
          <footer className="numeria-dialog-footer">
            {footer}
          </footer>
        )}
      </section>
    </div>,
    document.body,
  );
}
