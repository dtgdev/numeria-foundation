import type {
  ForwardedRef,
  TextareaHTMLAttributes,
} from "react";
import { forwardRef, useLayoutEffect, useRef } from "react";

import "./TextArea.css";

interface TextAreaProps
  extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  invalid?: boolean;
  /** Grows the textarea's height to fit its content as the person
   * types, instead of scrolling/truncating inside a fixed-height
   * box with a manual drag-handle. Opt-in and off by default so
   * every existing caller (Learning Goal, Co-Pilot preview panels,
   * etc.) keeps its current fixed-height behavior unless it asks
   * for this explicitly. */
  autoGrow?: boolean;
}

function TextAreaComponent(
  {
    invalid = false,
    className = "",
    rows = 4,
    autoGrow = false,
    value,
    ...props
  }: TextAreaProps,
  forwardedRef: ForwardedRef<HTMLTextAreaElement>,
) {
  const innerRef = useRef<HTMLTextAreaElement | null>(null);

  // Recompute height before paint whenever the content changes, so an
  // auto-grow textarea never flashes at its old (too-short) height
  // first. Runs on mount too, so a field that already has a long
  // value (e.g. loaded from an existing draft) opens at full height
  // instead of starting truncated.
  useLayoutEffect(() => {
    if (!autoGrow) return;
    const el = innerRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${el.scrollHeight}px`;
  }, [autoGrow, value]);

  function setRefs(node: HTMLTextAreaElement | null) {
    innerRef.current = node;
    if (typeof forwardedRef === "function") {
      forwardedRef(node);
    } else if (forwardedRef) {
      forwardedRef.current = node;
    }
  }

  const classes = [
    "numeria-text-area",
    autoGrow ? "numeria-text-area-autogrow" : "",
    invalid ? "numeria-text-area-invalid" : "",
    className,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <textarea
      ref={setRefs}
      rows={rows}
      value={value}
      className={classes}
      aria-invalid={invalid || undefined}
      {...props}
    />
  );
}

const TextArea = forwardRef(TextAreaComponent);

export default TextArea;
