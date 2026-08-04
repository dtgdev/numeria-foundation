import { useState } from "react";
import type { KeyboardEvent } from "react";

import { generateAiDraft, getAiStatus } from "../../../../../../api/ai";
import { Button, StatusMessage, TextArea } from "../../../../../../components/ui";

import "./StoryEditorChat.css";

interface StoryEditorChatContext {
  heroName: string;
  sceneTitle: string;
  narrativePurpose: string;
  educationalPurpose: string;
  emotion: string;
}

interface StoryEditorChatProps {
  context: StoryEditorChatContext;
}

interface ChatExchange {
  id: string;
  question: string;
  answer: string;
}

let exchangeCounter = 0;
function nextExchangeId(): string {
  exchangeCounter += 1;
  return `story-editor-chat-${exchangeCounter}`;
}

/** v4.15.0 -- "Guided Story Journey" (Task 9, "AI Conversation Before
 * Writing"). Reuses the exact same real backend
 * `generateAiDraft()`/`getAiStatus()` pair every other Co-Pilot in
 * this app already calls (see `StoryCoPilot.tsx`'s own doc comment)
 * -- genuinely AI-backed when the optional backend is configured,
 * honestly unavailable when it isn't, never a scripted fake
 * conversation. Strictly advisory (PRD requirement): the response's
 * `rationale` is displayed as the editor's answer; nothing here ever
 * writes to the scene -- there is no "apply" action, unlike
 * `StoryCoPilot`'s margin suggestions, because a spoken answer to
 * "should the river feel dangerous?" isn't a text edit to accept or
 * reject in the first place. */
export default function StoryEditorChat({ context }: StoryEditorChatProps) {
  const [expanded, setExpanded] = useState(false);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [exchanges, setExchanges] = useState<ChatExchange[]>([]);
  const [status, setStatus] = useState<{ configured: boolean; detail: string } | null>(null);

  async function ensureStatus() {
    if (status) return status;
    try {
      const result = await getAiStatus();
      setStatus(result);
      return result;
    } catch {
      const fallback = { configured: false, detail: "Could not reach the Story Editor." };
      setStatus(fallback);
      return fallback;
    }
  }

  async function askQuestion() {
    const trimmed = question.trim();
    if (trimmed.length < 3) {
      setError("Ask a real question first.");
      return;
    }

    setError("");
    setBusy(true);

    try {
      const currentStatus = await ensureStatus();
      if (!currentStatus.configured) {
        setError(currentStatus.detail);
        return;
      }

      const result = await generateAiDraft({
        entity_type: "Scene",
        brief: `An author writing "${context.sceneTitle}" (${context.heroName}'s story, purpose: ${
          context.narrativePurpose || "not yet set"
        }, teaching: ${context.educationalPurpose || "not yet set"}, feeling: ${
          context.emotion || "not yet set"
        }) is asking their Story Editor: ${trimmed}. Answer conversationally in 2-3 sentences -- don't write scene prose, just advise.`,
        partial: {
          title: context.sceneTitle,
          narrative_purpose: context.narrativePurpose,
          educational_purpose: context.educationalPurpose,
          emotion: context.emotion,
        },
      });

      setExchanges((current) => [
        ...current,
        {
          id: nextExchangeId(),
          question: trimmed,
          answer: result.rationale || "The Story Editor didn't have anything to add that time.",
        },
      ]);
      setQuestion("");
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "The Story Editor couldn't answer that.",
      );
    } finally {
      setBusy(false);
    }
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== "Enter" || event.shiftKey) return;
    event.preventDefault();
    if (!busy) askQuestion();
  }

  async function handleToggle() {
    const next = !expanded;
    setExpanded(next);
    if (next) await ensureStatus();
  }

  return (
    <div className="story-editor-chat">
      <button
        type="button"
        className="story-editor-chat-toggle"
        onClick={handleToggle}
        aria-expanded={expanded}
      >
        <span>💬 Talk with your Story Editor</span>
        <span className="story-editor-chat-toggle-hint">
          {expanded ? "Hide" : "Advisory only -- nothing changes automatically"}
        </span>
      </button>

      {expanded && (
        <div className="story-editor-chat-body">
          {status && !status.configured && (
            <StatusMessage tone="info" title="Story Editor is off">
              {status.detail}
            </StatusMessage>
          )}

          {exchanges.length > 0 && (
            <ul className="story-editor-chat-history">
              {exchanges.map((exchange) => (
                <li key={exchange.id}>
                  <p className="story-editor-chat-question">You: {exchange.question}</p>
                  <p className="story-editor-chat-answer">Editor: {exchange.answer}</p>
                </li>
              ))}
            </ul>
          )}

          <TextArea
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={`"What should happen in this scene?" (Enter to ask, Shift+Enter for a new line)`}
            rows={2}
            disabled={busy || status?.configured === false}
          />
          {error && <p className="story-editor-chat-error">{error}</p>}
          <Button
            variant="secondary"
            onClick={askQuestion}
            disabled={busy || status?.configured === false}
          >
            {busy ? "Thinking…" : "Ask"}
          </Button>
        </div>
      )}
    </div>
  );
}
