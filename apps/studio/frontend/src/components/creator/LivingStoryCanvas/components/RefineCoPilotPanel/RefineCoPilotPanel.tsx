import { useEffect, useState } from "react";

import { generateAiDraft, getAiStatus } from "../../../../../api/ai";
import type { MarginSuggestion } from "../../copilotProfile";
import type { RefineContext, RefineFocus, RefineIdea } from "../../refineCoPilot";
import {
  REFINE_FOCUSES,
  buildAiRefineIdea,
  buildRefineSuggestion,
  focusInstruction,
  focusLabel,
} from "../../refineCoPilot";

import { Button, StatusMessage, TextArea } from "../../../../ui";

import "./RefineCoPilotPanel.css";

interface RefineCoPilotPanelProps {
  context: RefineContext;
  onSuggest: (suggestion: MarginSuggestion) => void;
  onApplyNow: (suggestion: MarginSuggestion) => void;
  onApplyEditedNow: (suggestion: MarginSuggestion, editedText: string) => void;
  onResultsReady: (message: string) => void;
  close: () => void;
}

interface AiStatus {
  configured: boolean;
  model: string | null;
  detail: string;
  reachable: boolean;
}

function buildRefineBrief(context: RefineContext, focus: RefineFocus): string {
  const parts = [
    `Rewrite this Scene's text. ${focusInstruction(focus)} Respond with just the rewritten text in the "summary" field.`,
    `Hero: ${context.heroName}${context.heroTitle ? ` (${context.heroTitle})` : ""}.`,
  ];

  if (context.mathematicalDomain) parts.push(`Mathematical domain: ${context.mathematicalDomain}.`);
  if (context.mathematicalSymbol) parts.push(`Hero's mathematical symbol: ${context.mathematicalSymbol}.`);
  if (context.signatureArtifact) parts.push(`Hero's signature artifact: ${context.signatureArtifact}.`);
  if (context.targetAgeLabel) parts.push(`Target reader age: ${context.targetAgeLabel}.`);
  parts.push(`Text to rewrite: ${context.manuscriptText.trim()}`);

  return parts.join(" ");
}

/** v4.2.0 -- "Refine Co-Pilot" (Task 3+4). Fourth concrete use of the
 * `FieldCoPilot` pattern, but unlike Title/Opening/Dialogue this one
 * is AI-only -- see `refineCoPilot.ts`'s module doc for why no
 * Canon-based fallback exists here. When the AI backend isn't
 * configured or reachable, this panel says so plainly and offers no
 * focus chips to press, rather than pretending a deterministic
 * rewrite of the author's own prose is possible. */
export default function RefineCoPilotPanel({
  context,
  onSuggest,
  onApplyNow,
  onApplyEditedNow,
  onResultsReady,
  close,
}: RefineCoPilotPanelProps) {
  const [focus, setFocus] = useState<RefineFocus>(REFINE_FOCUSES[0]);
  const [idea, setIdea] = useState<RefineIdea | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [aiStatus, setAiStatus] = useState<AiStatus | null>(null);
  const [editingActive, setEditingActive] = useState(false);
  const [editingText, setEditingText] = useState("");

  useEffect(() => {
    let cancelled = false;

    getAiStatus()
      .then((result) => {
        if (!cancelled) setAiStatus(result);
      })
      .catch(() => {
        if (!cancelled) {
          setAiStatus({
            configured: false,
            model: null,
            detail: "AI refinement is unavailable.",
            reachable: false,
          });
        }
      });

    return () => {
      cancelled = true;
    };
  }, []);

  async function refine(activeFocus: RefineFocus) {
    if (!context.manuscriptText.trim()) {
      setError("Write something first -- there's nothing to refine yet.");
      return;
    }

    setBusy(true);
    setError("");
    setIdea(null);

    try {
      const result = await generateAiDraft({
        entity_type: "Scene",
        brief: buildRefineBrief(context, activeFocus),
        partial: {},
      });

      const aiText =
        typeof result.draft.summary === "string" ? result.draft.summary.trim() : "";

      if (!aiText) {
        setError("The AI didn't return a rewrite -- try again or pick a different focus.");
        setBusy(false);
        return;
      }

      const nextIdea = buildAiRefineIdea(aiText, context, activeFocus);
      setIdea(nextIdea);
      onResultsReady(`Refined version ready (${focusLabel(activeFocus)}).`);
    } catch (caughtError) {
      // v4.8.3 -- same fix as VoiceCoPilotPanel: surface the real
      // error instead of a hardcoded "unreachable" string that's
      // wrong whenever the backend responded but rejected the
      // request (e.g. a validation error).
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "Couldn't reach the AI backend to refine this text -- try again shortly.",
      );
    } finally {
      setBusy(false);
    }
  }

  function useNow() {
    if (!idea) return;
    onApplyNow(buildRefineSuggestion(idea, context));
    close();
  }

  function beginEdit() {
    if (!idea) return;
    setEditingText(idea.text);
    setEditingActive(true);
  }

  function confirmEdit() {
    if (!idea) return;
    onApplyEditedNow(buildRefineSuggestion(idea, context), editingText.trim() || idea.text);
    close();
  }

  function saveForLater() {
    if (!idea) return;
    onSuggest(buildRefineSuggestion(idea, context));
    setIdea(null);
  }

  function ignoreIdea() {
    setIdea(null);
    setEditingActive(false);
  }

  if (idea) {
    return (
      <div className="refine-copilot-preview">
        <div className="refine-copilot-preview-row">
          <span className="refine-copilot-preview-label">Current text</span>
          <p className="refine-copilot-preview-value">{context.manuscriptText.trim()}</p>
        </div>
        <div className="refine-copilot-preview-row">
          <span className="refine-copilot-preview-label">Refined ({idea.focusLabel})</span>
          <p className="refine-copilot-preview-value refine-copilot-preview-value-new">
            {idea.text}
          </p>
        </div>

        <p className="refine-copilot-why">
          <strong>Why this fits: </strong>
          {idea.reason}
        </p>

        {editingActive ? (
          <div className="refine-copilot-edit">
            <TextArea
              value={editingText}
              onChange={(event) => setEditingText(event.target.value)}
              rows={5}
              aria-label="Edit this refined text before applying"
            />
            <div className="refine-copilot-preview-actions">
              <Button variant="primary" onClick={confirmEdit}>
                Use This
              </Button>
              <Button variant="ghost" onClick={() => setEditingActive(false)}>
                Cancel
              </Button>
            </div>
          </div>
        ) : (
          <div className="refine-copilot-preview-actions">
            <Button variant="primary" onClick={useNow}>
              Use Refined Text
            </Button>
            <Button variant="secondary" onClick={beginEdit}>
              Edit First
            </Button>
            <Button variant="secondary" onClick={saveForLater}>
              Save for Later
            </Button>
            <Button variant="ghost" onClick={ignoreIdea}>
              Ignore
            </Button>
          </div>
        )}

        <button
          type="button"
          className="refine-copilot-back"
          onClick={() => {
            setEditingActive(false);
            setIdea(null);
          }}
        >
          ← Back
        </button>
      </div>
    );
  }

  const aiUnavailable = aiStatus !== null && !aiStatus.configured;

  return (
    <div className="refine-copilot-panel-body">
      <p className="refine-copilot-intro">
        Refine {context.heroName || "your hero"}&rsquo;s writing
      </p>

      {aiUnavailable && (
        <StatusMessage
          tone={aiStatus?.reachable ? "info" : "warning"}
          title={
            aiStatus?.reachable
              ? "Refine needs the AI backend configured."
              : "Can't reach the AI backend."
          }
        >
          Unlike Title/Opening/Dialogue Co-Pilot, Refine has no
          deterministic fallback -- rewriting your own prose honestly
          requires the real AI call.
        </StatusMessage>
      )}

      {error && <StatusMessage tone="danger">{error}</StatusMessage>}

      <div className="refine-copilot-focus-section">
        <span className="refine-copilot-focus-label">Focus</span>
        <div className="refine-copilot-focus-chips">
          {REFINE_FOCUSES.map((option) => (
            <button
              key={option}
              type="button"
              className={`refine-copilot-focus-chip ${
                option === focus ? "refine-copilot-focus-chip-active" : ""
              }`}
              aria-pressed={option === focus}
              disabled={busy || aiUnavailable}
              onClick={() => setFocus(option)}
            >
              {focusLabel(option)}
            </button>
          ))}
        </div>
      </div>

      <Button
        variant="primary"
        onClick={() => refine(focus)}
        disabled={busy || aiUnavailable || !context.manuscriptText.trim()}
      >
        {busy ? "Refining…" : "✨ Refine This"}
      </Button>
    </div>
  );
}
