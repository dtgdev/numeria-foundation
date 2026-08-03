import { useEffect, useState } from "react";
import type { KeyboardEvent } from "react";

import { generateAiDraft, getAiStatus } from "../../../../../api/ai";
import type { MarginSuggestion } from "../../copilotProfile";
import { nextSuggestionId } from "../../copilotProfile";

import { Button, StatusMessage, TextArea } from "../../../../ui";

import "./StoryCoPilot.css";

interface StoryCoPilotProps {
  /** Same shape `StoryCompanion` already sent as `partial` --
   * whatever's already filled in always wins over what the model
   * drafts for that same field (see app/services/ai_assist_service.py's
   * merge step, unchanged by this release). */
  partial: Record<string, unknown>;
  /** Unlike `StoryCompanion`'s `onApply`, this never touches the
   * manuscript. Every result -- a Story Coach rewrite, an Age Lens
   * pass, or a free-text ask -- becomes a margin suggestion the
   * author reviews in `MarginNotes`. */
  onSuggest: (suggestion: MarginSuggestion) => void;
}

interface RewriteOption {
  label: string;
  prompt: string;
}

// v4.0.0 -- "Story Co-Pilot" (Task 1, "Story Coach"). The PRD's own
// five rewrite directions.
const STORY_COACH_OPTIONS: RewriteOption[] = [
  { label: "Improve Flow", prompt: "Improve the flow and pacing of this chapter." },
  { label: "Raise Suspense", prompt: "Raise the suspense and tension in this chapter." },
  { label: "More Humor", prompt: "Make this chapter funnier." },
  { label: "Simpler Language", prompt: "Simplify the language in this chapter." },
  { label: "More Emotional", prompt: "Make this chapter more emotionally resonant." },
];

// v4.0.0 -- "Story Co-Pilot" (Task 5, "Reader Age Lens"). Same story,
// only the language changes -- the prompt says so explicitly so the
// model doesn't invent new plot beats.
const READER_AGE_OPTIONS: RewriteOption[] = [
  {
    label: "Age 5-7",
    prompt: "Rewrite this chapter's language for readers aged 5-7. Keep the same story and events, just simpler words and shorter sentences.",
  },
  {
    label: "Age 8-10",
    prompt: "Rewrite this chapter's language for readers aged 8-10. Keep the same story and events.",
  },
  {
    label: "Middle School",
    prompt: "Rewrite this chapter's language for a middle school reading level. Keep the same story and events.",
  },
  {
    label: "High School",
    prompt: "Rewrite this chapter's language for a high school reading level. Keep the same story and events.",
  },
  {
    label: "College",
    prompt: "Rewrite this chapter's language for a college reading level. Keep the same story and events.",
  },
  {
    label: "Adult",
    prompt: "Rewrite this chapter's language for an adult reading level. Keep the same story and events.",
  },
];

/** v4.0.0 -- "Story Co-Pilot". Supersedes v3.9.2's `StoryCompanion`
 * (left in place, unmounted, per this project's own precedent of
 * never deleting a superseded component -- see `SceneCreatorDialog`
 * in v3.9.2). Same real backend (`generateAiDraft`/`getAiStatus`,
 * `entity_type: "Scene"`) -- Task 9's "reuse the AI provider
 * abstraction without modification" rule still applies, so this is a
 * re-skin plus a changed *destination* for results, not a new
 * pipeline. The one real behavior change from `StoryCompanion`: no
 * result ever overwrites the manuscript directly. Every rewrite
 * becomes a margin suggestion via `onSuggest` -- the signature
 * feature the PRD itself calls out ("place suggestions in the
 * margin... the manuscript remains entirely under the author's
 * control"). */
export default function StoryCoPilot({ partial, onSuggest }: StoryCoPilotProps) {
  const [expanded, setExpanded] = useState(false);
  const [brief, setBrief] = useState("");
  const [busy, setBusy] = useState(false);
  const [busyLabel, setBusyLabel] = useState("");
  const [error, setError] = useState("");
  const [lastSuggested, setLastSuggested] = useState("");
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
            detail: "Could not reach the Story Co-Pilot.",
          });
        }
      });

    return () => {
      cancelled = true;
    };
  }, [expanded, status]);

  async function requestSuggestion(
    label: string,
    prompt: string,
    source: MarginSuggestion["source"],
  ) {
    setError("");
    setLastSuggested("");

    if (prompt.trim().length < 3) {
      setError("Describe what you'd like help with first.");
      return;
    }

    setBusy(true);
    setBusyLabel(label);

    try {
      const result = await generateAiDraft({
        entity_type: "Scene",
        brief: prompt.trim(),
        partial,
      });

      const proposedSummary =
        typeof result.draft.summary === "string" && result.draft.summary.trim()
          ? result.draft.summary
          : null;

      if (!proposedSummary) {
        setError("The Co-Pilot didn't return a usable rewrite that time.");
        return;
      }

      onSuggest({
        id: nextSuggestionId(),
        source,
        title: label,
        note: result.rationale || `A ${label.toLowerCase()} rewrite, ready to review.`,
        tone: "info",
        proposedSummary,
      });

      setLastSuggested(label);
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "The Story Co-Pilot couldn't help with that.",
      );
    } finally {
      setBusy(false);
      setBusyLabel("");
    }
  }

  const isDisabled = busy || status?.configured === false;

  function handleBriefKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== "Enter" || event.shiftKey) {
      return;
    }
    // v4.8.2 -- "Ask directly" reads like a chat box, so Enter should
    // submit the same way it does everywhere else in the app. A bare
    // <textarea> only inserts a newline on Enter -- without this handler,
    // a person who types their request and hits Enter (instead of
    // reaching for the "Ask the Co-Pilot" button) sees nothing happen at
    // all: no request, no suggestion, no error. Shift+Enter still inserts
    // a newline for anyone drafting a longer, multi-line ask.
    event.preventDefault();
    if (isDisabled || brief.trim().length < 3) {
      return;
    }
    requestSuggestion("Story Co-Pilot", brief, "ask");
  }

  return (
    <div className="story-copilot">
      <button
        type="button"
        className="story-copilot-toggle"
        onClick={() => setExpanded((current) => !current)}
        aria-expanded={expanded}
      >
        <span>✨ Story Co-Pilot</span>
        <span className="story-copilot-toggle-hint">
          {expanded ? "Hide" : "Ask for a second set of eyes"}
        </span>
      </button>

      {expanded && (
        <div className="story-copilot-body">
          <p className="story-copilot-description">
            I'm here whenever you'd like another set of eyes. Every
            suggestion lands in the margin -- nothing changes until you
            say so.
          </p>

          {status && !status.configured && (
            <StatusMessage tone="info" title="Story Co-Pilot is off">
              {status.detail}
            </StatusMessage>
          )}

          <div className="story-copilot-section">
            <h5 className="story-copilot-section-title">Story Coach</h5>
            <div className="story-copilot-chips">
              {STORY_COACH_OPTIONS.map((option) => (
                <button
                  key={option.label}
                  type="button"
                  className="story-copilot-chip"
                  disabled={isDisabled}
                  onClick={() => requestSuggestion(option.label, option.prompt, "coach")}
                >
                  {busy && busyLabel === option.label ? "Thinking..." : option.label}
                </button>
              ))}
            </div>
          </div>

          <div className="story-copilot-section">
            <h5 className="story-copilot-section-title">Reader Age Lens</h5>
            <div className="story-copilot-chips">
              {READER_AGE_OPTIONS.map((option) => (
                <button
                  key={option.label}
                  type="button"
                  className="story-copilot-chip story-copilot-chip-age"
                  disabled={isDisabled}
                  onClick={() => requestSuggestion(option.label, option.prompt, "ageLens")}
                >
                  {busy && busyLabel === option.label ? "Thinking..." : option.label}
                </button>
              ))}
            </div>
          </div>

          <div className="story-copilot-section">
            <h5 className="story-copilot-section-title">Ask directly</h5>
            <TextArea
              value={brief}
              onChange={(event) => setBrief(event.target.value)}
              onKeyDown={handleBriefKeyDown}
              placeholder="Describe what you'd like help with... (Enter to ask, Shift+Enter for a new line)"
              rows={2}
              disabled={isDisabled}
            />
            <Button
              variant="secondary"
              onClick={() => requestSuggestion("Story Co-Pilot", brief, "ask")}
              disabled={isDisabled}
            >
              {busy && busyLabel === "Story Co-Pilot" ? "Thinking..." : "Ask the Co-Pilot"}
            </Button>
          </div>

          {error && (
            <StatusMessage tone="danger" title="Could not help">
              {error}
            </StatusMessage>
          )}

          {lastSuggested && !error && (
            <StatusMessage tone="success" title="Suggestion added to the margin">
              {`Look for it under Margin notes -- Apply, Edit First, or Ignore.`}
            </StatusMessage>
          )}
        </div>
      )}
    </div>
  );
}
