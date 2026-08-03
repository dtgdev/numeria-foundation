import { useEffect, useState } from "react";

import { generateAiDraft, getAiStatus } from "../../../../../../api/ai";
import { Button, StatusMessage } from "../../../../../../components/ui";
import {
  ACTION_ICON,
  ACTION_LABEL,
  WRITE_COPILOT_ACTIONS,
  actionAppliesAsAppend,
  buildWriteCoPilotBrief,
} from "../../writeCoPilot";
import type { WriteCoPilotAction, WriteCoPilotContext } from "../../writeCoPilot";

import "./WriteCoPilotMenu.css";

interface WriteCoPilotMenuProps {
  context: WriteCoPilotContext;
  onApply: (nextText: string) => void;
  onCheckLearning: () => void;
}

interface AiStatus {
  configured: boolean;
  reachable: boolean;
  detail: string;
}

/** v4.11.2 -- "Living Writing Experience". One floating "✨ Co-Pilot"
 * button replaces what would otherwise be five-plus separate buttons
 * crowding the manuscript -- consistent with the PRD's "one primary
 * action visible at any moment." Every action is a real
 * `generateAiDraft()` call (see `writeCoPilot.ts`'s module doc for why
 * there's no fabricated fallback); the result is always shown as a
 * preview the author must explicitly accept, never applied silently.
 * "Check Learning" is the one menu item that isn't an AI call at all
 * -- it just hands control back to the Review stage, which already
 * has real coaching notes (`computeSceneReviewNotes()`, built in
 * v4.11.0) for exactly this purpose. */
export default function WriteCoPilotMenu({
  context,
  onApply,
  onCheckLearning,
}: WriteCoPilotMenuProps) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState<WriteCoPilotAction | null>(null);
  const [error, setError] = useState("");
  const [aiStatus, setAiStatus] = useState<AiStatus | null>(null);
  const [preview, setPreview] = useState<{
    action: WriteCoPilotAction;
    text: string;
  } | null>(null);

  useEffect(() => {
    if (!open || aiStatus) return;

    let cancelled = false;
    getAiStatus()
      .then((result) => {
        if (!cancelled) setAiStatus(result);
      })
      .catch(() => {
        if (!cancelled) {
          setAiStatus({
            configured: false,
            reachable: false,
            detail: "AI writing assistance is unavailable.",
          });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [open, aiStatus]);

  async function runAction(action: WriteCoPilotAction) {
    if (!context.manuscriptText.trim() && action !== "continue") {
      setError("Write something first -- there's nothing to work with yet.");
      return;
    }

    setBusy(action);
    setError("");
    setPreview(null);

    try {
      const result = await generateAiDraft({
        entity_type: "Scene",
        brief: buildWriteCoPilotBrief(action, context),
        partial: {},
      });

      const aiText =
        typeof result.draft.summary === "string" ? result.draft.summary.trim() : "";

      if (!aiText) {
        setError("The AI didn't return anything -- try again or pick a different action.");
        setBusy(null);
        return;
      }

      setPreview({ action, text: aiText });
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "Couldn't reach the AI backend -- try again shortly.",
      );
    } finally {
      setBusy(null);
    }
  }

  function acceptPreview() {
    if (!preview) return;

    const nextText = actionAppliesAsAppend(preview.action)
      ? `${context.manuscriptText.trim()} ${preview.text}`.trim()
      : preview.text;

    onApply(nextText);
    setPreview(null);
    setOpen(false);
  }

  return (
    <div className="write-copilot" onBlur={(event) => {
      if (!event.currentTarget.contains(event.relatedTarget as Node)) {
        setOpen(false);
        setPreview(null);
      }
    }}>
      <Button
        variant="primary"
        className="write-copilot-trigger"
        aria-haspopup="true"
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
      >
        ✨ Co-Pilot
      </Button>

      {open && (
        <div className="write-copilot-panel" role="menu">
          {preview ? (
            <div className="write-copilot-preview">
              <span className="write-copilot-preview-label">
                {ACTION_ICON[preview.action]} {ACTION_LABEL[preview.action]}
              </span>
              <p className="write-copilot-preview-text">{preview.text}</p>
              <div className="write-copilot-preview-actions">
                <Button variant="primary" onClick={acceptPreview}>
                  Use This
                </Button>
                <Button variant="ghost" onClick={() => setPreview(null)}>
                  Discard
                </Button>
              </div>
            </div>
          ) : (
            <>
              {aiStatus && !aiStatus.configured && (
                <StatusMessage tone={aiStatus.reachable ? "warning" : "danger"}>
                  {aiStatus.detail || "AI writing assistance isn't configured yet."}
                </StatusMessage>
              )}

              {error && <StatusMessage tone="danger">{error}</StatusMessage>}

              <ul className="write-copilot-actions">
                {WRITE_COPILOT_ACTIONS.map((action) => (
                  <li key={action}>
                    <button
                      type="button"
                      role="menuitem"
                      className="write-copilot-action"
                      disabled={busy !== null || Boolean(aiStatus && !aiStatus.configured)}
                      onClick={() => runAction(action)}
                    >
                      <span aria-hidden="true">{ACTION_ICON[action]}</span>
                      {busy === action ? "Working…" : ACTION_LABEL[action]}
                    </button>
                  </li>
                ))}
                <li>
                  <button
                    type="button"
                    role="menuitem"
                    className="write-copilot-action"
                    onClick={() => {
                      onCheckLearning();
                      setOpen(false);
                    }}
                  >
                    <span aria-hidden="true">📚</span>
                    Check Learning
                  </button>
                </li>
              </ul>
            </>
          )}
        </div>
      )}
    </div>
  );
}
