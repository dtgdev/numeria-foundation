import { useEffect, useState } from "react";

import { generateAiDraft, getAiStatus } from "../../../../../api/ai";

import { Button, StatusMessage, TextArea } from "../../../../ui";

import "./StoryCompanion.css";

interface StoryCompanionProps {
  /** Same shape `AiDraftPanel` already sends as `partial` -- fields
   * already filled in always win over whatever the model drafts for
   * that same field (see app/services/ai_assist_service.py's merge
   * step, unchanged by this release). */
  partial: Record<string, unknown>;
  onApply: (fields: Record<string, unknown>) => void;
}

/** v3.9.2 -- "The Living Story Canvas" (Task 4, "Story Companion").
 * Same real backend `AiDraftPanel.tsx` already calls
 * (`generateAiDraft`/`getAiStatus`, `entity_type: "Scene"`) -- Task 9
 * asks to reuse the AI provider abstraction without modification,
 * so this is a re-skin, not a new pipeline. Two differences from
 * `AiDraftPanel`, both from Task 4's own requirements: (1) collapsed
 * by default behind a "✨ Story Companion" toggle rather than always
 * visible, so it never competes with the manuscript for attention;
 * (2) a row of one-click prompt chips (the PRD's own examples)
 * alongside the free-text brief, so asking for a suggestion doesn't
 * require composing a sentence from scratch. AI still only ever
 * fills this dialog's own draft state -- validate/publish remain a
 * separate, explicit human step, unchanged. */
export default function StoryCompanion({
  partial,
  onApply,
}: StoryCompanionProps) {
  const [expanded, setExpanded] = useState(false);
  const [brief, setBrief] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [rationale, setRationale] = useState("");
  const [status, setStatus] = useState<{
    configured: boolean;
    detail: string;
  } | null>(null);

  useEffect(() => {
    if (!expanded || status) {
      return;
    }

    let cancelled = false;

    getAiStatus()
      .then((result) => {
        if (!cancelled) setStatus(result);
      })
      .catch(() => {
        if (!cancelled) {
          setStatus({
            configured: false,
            detail: "Could not reach the Story Companion.",
          });
        }
      });

    return () => {
      cancelled = true;
    };
  }, [expanded, status]);

  async function askCompanion(prompt: string) {
    setError("");
    setRationale("");

    if (prompt.trim().length < 3) {
      setError("Describe what you'd like help with first.");
      return;
    }

    setBusy(true);

    try {
      const result = await generateAiDraft({
        entity_type: "Scene",
        brief: prompt.trim(),
        partial,
      });

      onApply(result.draft);
      setRationale(result.rationale);
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "The Story Companion couldn't help with that.",
      );
    } finally {
      setBusy(false);
    }
  }

  const isDisabled = busy || status?.configured === false;

  return (
    <div className="story-companion">
      <button
        type="button"
        className="story-companion-toggle"
        onClick={() => setExpanded((current) => !current)}
        aria-expanded={expanded}
      >
        <span>✨ Story Companion</span>
        <span className="story-companion-toggle-hint">
          {expanded ? "Hide" : "Ask for help"}
        </span>
      </button>

      {expanded && (
        <div className="story-companion-body">
          <p className="story-companion-description">
            The Companion assists -- it never writes the story for you.
            Ask for a nudge, and you decide what to keep.
          </p>

          {status && !status.configured && (
            <StatusMessage tone="info" title="Story Companion is off">
              {status.detail}
            </StatusMessage>
          )}

          <div className="story-companion-chips">
            {STORY_COMPANION_PROMPTS.map((prompt) => (
              <button
                key={prompt}
                type="button"
                className="story-companion-chip"
                disabled={isDisabled}
                onClick={() => askCompanion(prompt)}
              >
                {prompt}
              </button>
            ))}
          </div>

          <TextArea
            value={brief}
            onChange={(event) => setBrief(event.target.value)}
            placeholder="Or describe what you'd like help with..."
            rows={2}
            disabled={isDisabled}
          />

          <Button
            variant="secondary"
            onClick={() => askCompanion(brief)}
            disabled={isDisabled}
          >
            {busy ? "Thinking..." : "Ask the Companion"}
          </Button>

          {error && (
            <StatusMessage tone="danger" title="Could not help">
              {error}
            </StatusMessage>
          )}

          {rationale && (
            <StatusMessage tone="success" title="Suggestion applied">
              {rationale}
            </StatusMessage>
          )}
        </div>
      )}
    </div>
  );
}

// v3.9.2 -- the PRD's own worked examples, verbatim.
const STORY_COMPANION_PROMPTS: string[] = [
  "Continue the dialogue",
  "Suggest the next scene",
  "Make this funnier",
  "Explain the math naturally",
  "Increase suspense",
  "Make it suitable for Grade 4",
  "Rewrite for college students",
];
