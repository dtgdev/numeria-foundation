/** A screen host's side of Home "Resume": open the screen that owns a draft. */

import { useEffect, useRef } from "react";

import type { DraftKind } from "../api/drafts";
import { RESUME_EVENT, peekResume } from "./resume";
import type { ResumeRequest } from "./resume";

export function useResumeHost(kinds: DraftKind[], handler: (request: ResumeRequest) => void): void {
  const handlerRef = useRef(handler);
  handlerRef.current = handler;
  const kindsKey = kinds.join(",");

  useEffect(() => {
    const accepts = (request: ResumeRequest | null): request is ResumeRequest =>
      Boolean(request && kindsKey.split(",").includes(request.kind));
    const pending = peekResume();
    if (accepts(pending)) handlerRef.current(pending);
    const onResume = (event: Event) => {
      const request = (event as CustomEvent<ResumeRequest>).detail;
      if (accepts(request)) handlerRef.current(request);
    };
    window.addEventListener(RESUME_EVENT, onResume);
    return () => window.removeEventListener(RESUME_EVENT, onResume);
  }, [kindsKey]);
}
