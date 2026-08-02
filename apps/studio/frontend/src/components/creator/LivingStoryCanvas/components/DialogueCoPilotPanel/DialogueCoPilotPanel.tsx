import { useEffect, useState } from "react";

import { generateAiDraft, getAiStatus } from "../../../../../api/ai";
import type { MarginSuggestion } from "../../copilotProfile";
import { checkCharacterGuardian, checkEducationalCoach } from "../../copilotProfile";
import type { DialogueContext, DialogueIdea, DialogueTone } from "../../dialogueCoPilot";
import {
  DIALOGUE_TONES,
  buildAiDialogueIdea,
  buildDialogueSuggestion,
  generateCanonDialogueIdeas,
} from "../../dialogueCoPilot";

import { Badge, Button, StatusMessage, TextArea } from "../../../../ui";

import "./DialogueCoPilotPanel.css";

export interface DialogueAddresseeOption {
  id: string;
  name: string;
  dynamic: string;
}

interface DialogueCoPilotPanelProps {
  context: DialogueContext;
  selection: { start: number; end: number };
  addresseeOptions: DialogueAddresseeOption[];
  addresseeId: string | null;
  onAddresseeChange: (id: string | null) => void;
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

function normalize(value: string): string {
  return value.toLowerCase().trim();
}

function buildDialogueBrief(context: DialogueContext, tone: DialogueTone): string {
  const parts = [
    'Rewrite this ONE line of dialogue -- keep it to a single spoken line, in quotes, nothing else. Respond with just the line in the "summary" field.',
    `Current line: ${context.selectedDialogue || '"..."'}`,
    `Speaker: ${context.heroName}${context.heroTitle ? ` (${context.heroTitle})` : ""}.`,
  ];

  if (context.voiceArchetype) parts.push(`Voice archetype: ${context.voiceArchetype}.`);
  if (context.voiceEnergy) parts.push(`Energy: ${context.voiceEnergy}.`);
  if (context.voiceWarmth) parts.push(`Warmth: ${context.voiceWarmth}.`);
  if (context.catchphrases.length) {
    parts.push(`Known catchphrases (for voice reference only, don't repeat verbatim): ${context.catchphrases.join(" / ")}.`);
  }
  if (context.addresseeName) {
    parts.push(
      `Speaking with: ${context.addresseeName}${context.addresseeDynamic ? ` (${context.addresseeDynamic})` : ""}.`,
    );
  }
  parts.push(`Tone: ${tone}.`);
  if (context.targetAgeLabel) parts.push(`Target reader age: ${context.targetAgeLabel}.`);
  if (context.mathematicalTopic || context.learningGoalLabel) {
    parts.push(`Mathematical topic in this scene: ${context.mathematicalTopic || context.learningGoalLabel}.`);
  }
  // v4.2.0 -- same grounding fix as Title/Opening Co-Pilot: the
  // dialogue rewrite's brief named the scene's math *topic* but
  // never the hero's own governed *symbol* -- the two are related
  // but not the same field, and only the symbol is guaranteed to be
  // the hero's own signature rather than the scene's general theme.
  if (context.mathematicalSymbol) {
    parts.push(`Hero's mathematical symbol: ${context.mathematicalSymbol} -- weave this in naturally if it fits.`);
  }

  return parts.join(" ");
}

/** v4.1.0 -- "Dialogue Co-Pilot" (Task 1-7 core). The Dialogue
 * Co-Pilot's own panel content, rendered inside `FieldCoPilot`'s
 * anchored dialog -- the third concrete use of the reusable pattern
 * v4.0.1 established. Same two-source design as Title/Opening:
 * `generateCanonDialogueIdeas()` (always available, grounded in real
 * Character DNA/Voice Canon fields) fills seven of eight directions,
 * one real `generateAiDraft()` call fills the eighth ("natural")
 * when the provider is configured. Character Guardian and Educational
 * Coach checks (Tasks 6/5) are the *existing* v4.0.0 heuristics
 * reused directly against the selected dialogue text, not a second
 * personality-judging engine. */
export default function DialogueCoPilotPanel({
  context,
  selection,
  addresseeOptions,
  addresseeId,
  onAddresseeChange,
  onSuggest,
  onApplyNow,
  onApplyEditedNow,
  onResultsReady,
  close,
}: DialogueCoPilotPanelProps) {
  const [tone, setTone] = useState<DialogueTone>(DIALOGUE_TONES[0]);
  const [variant, setVariant] = useState(0);
  const [ideas, setIdeas] = useState<DialogueIdea[]>([]);
  const [ignoredLines, setIgnoredLines] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [aiStatus, setAiStatus] = useState<AiStatus | null>(null);
  const [previewId, setPreviewId] = useState<string | null>(null);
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
            detail: "AI suggestions are unavailable.",
            reachable: false,
          });
        }
      });

    return () => {
      cancelled = true;
    };
  }, []);

  async function regenerate(activeTone: DialogueTone, activeVariant: number) {
    setBusy(true);
    setError("");

    const canonIdeas = generateCanonDialogueIdeas(context, activeTone, activeVariant);
    let finalIdeas: DialogueIdea[] = canonIdeas;
    let usedAi = false;

    if (aiStatus?.configured && context.selectedDialogue.trim()) {
      try {
        const result = await generateAiDraft({
          entity_type: "Scene",
          brief: buildDialogueBrief(context, activeTone),
          partial: {},
        });

        const aiText =
          typeof result.draft.summary === "string" ? result.draft.summary.trim() : "";

        if (aiText) {
          const aiIdea = buildAiDialogueIdea(aiText, context, activeTone);
          finalIdeas = canonIdeas.map((idea) =>
            idea.direction === "natural" ? aiIdea : idea,
          );
          usedAi = true;
        }
      } catch {
        // Stay on the canon-only set.
      }
    }

    const seen = new Set<string>();
    const deduped: DialogueIdea[] = [];

    for (const idea of finalIdeas) {
      const normalized = normalize(idea.text);
      if (!normalized) continue;
      if (ignoredLines.has(normalized)) continue;
      if (seen.has(normalized)) continue;
      seen.add(normalized);
      deduped.push(idea);
    }

    setIdeas(deduped);
    setPreviewId(null);
    setBusy(false);

    const count = deduped.length;
    onResultsReady(
      `${count} dialogue idea${count === 1 ? "" : "s"} ready${usedAi ? "" : " (Canon-based)"}.`,
    );
  }

  useEffect(() => {
    if (aiStatus === null) return;
    regenerate(tone, variant);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tone, aiStatus, addresseeId]);

  function handleRefresh() {
    const next = variant + 1;
    setVariant(next);
    regenerate(tone, next);
  }

  function removeIdea(id: string) {
    setIdeas((current) => current.filter((idea) => idea.id !== id));
  }

  function useNow(idea: DialogueIdea) {
    onApplyNow(buildDialogueSuggestion(idea, context, tone, selection));
    close();
  }

  function beginEdit(idea: DialogueIdea) {
    setEditingText(idea.text);
    setEditingActive(true);
  }

  function confirmEdit(idea: DialogueIdea) {
    onApplyEditedNow(
      buildDialogueSuggestion(idea, context, tone, selection),
      editingText.trim() || idea.text,
    );
    close();
  }

  function saveForLater(idea: DialogueIdea) {
    onSuggest(buildDialogueSuggestion(idea, context, tone, selection));
    removeIdea(idea.id);
    setPreviewId(null);
  }

  function ignoreIdea(idea: DialogueIdea) {
    setIgnoredLines((current) => {
      const next = new Set(current);
      next.add(normalize(idea.text));
      return next;
    });
    removeIdea(idea.id);
    setPreviewId(null);
  }

  const previewIdea = ideas.find((idea) => idea.id === previewId) ?? null;

  // Task 6 -- Character Guardian, reused directly against the
  // selected dialogue text (the same real artifact-word-swap
  // heuristic v4.0.0 built for the whole manuscript).
  const guardianFlags = checkCharacterGuardian(
    context.selectedDialogue,
    context.heroName || "This hero",
    context.signatureArtifact,
  );
  // Task 5 -- Educational Coach, same reuse against the selection.
  const educationalFlags = checkEducationalCoach(
    context.selectedDialogue,
    context.heroName,
  );

  if (previewIdea) {
    return (
      <div className="dialogue-copilot-preview">
        <div className="dialogue-copilot-preview-row">
          <span className="dialogue-copilot-preview-label">Current line</span>
          <p className="dialogue-copilot-preview-value">
            {context.selectedDialogue || "(nothing selected)"}
          </p>
        </div>
        <div className="dialogue-copilot-preview-row">
          <span className="dialogue-copilot-preview-label">Preview</span>
          <p className="dialogue-copilot-preview-value dialogue-copilot-preview-value-new">
            {previewIdea.text}
          </p>
        </div>

        <p className="dialogue-copilot-why">
          <strong>Why this fits: </strong>
          {previewIdea.reason}
        </p>

        {editingActive ? (
          <div className="dialogue-copilot-edit">
            <TextArea
              value={editingText}
              onChange={(event) => setEditingText(event.target.value)}
              rows={3}
              aria-label="Edit this dialogue before applying"
            />
            <div className="dialogue-copilot-preview-actions">
              <Button variant="primary" onClick={() => confirmEdit(previewIdea)}>
                Use This
              </Button>
              <Button variant="ghost" onClick={() => setEditingActive(false)}>
                Cancel
              </Button>
            </div>
          </div>
        ) : (
          <div className="dialogue-copilot-preview-actions">
            <Button variant="primary" onClick={() => useNow(previewIdea)}>
              Use Line
            </Button>
            <Button variant="secondary" onClick={() => beginEdit(previewIdea)}>
              Edit First
            </Button>
            <Button variant="secondary" onClick={() => saveForLater(previewIdea)}>
              Save for Later
            </Button>
            <Button variant="ghost" onClick={() => ignoreIdea(previewIdea)}>
              Ignore
            </Button>
          </div>
        )}

        <button
          type="button"
          className="dialogue-copilot-back"
          onClick={() => {
            setEditingActive(false);
            setPreviewId(null);
          }}
        >
          ← Back to ideas
        </button>
      </div>
    );
  }

  return (
    <div className="dialogue-copilot-panel-body">
      <p className="dialogue-copilot-intro">
        Dialogue ideas for {context.heroName || "your hero"}
      </p>

      {!context.selectedDialogue.trim() && (
        <StatusMessage tone="info">
          Highlight a line of dialogue, or place your cursor inside one, then reopen this panel.
        </StatusMessage>
      )}

      {aiStatus && !aiStatus.configured && (
        <StatusMessage
          tone={aiStatus.reachable ? "info" : "warning"}
          title={
            aiStatus.reachable
              ? "AI suggestions are unavailable."
              : "Can't reach the AI backend."
          }
        >
          Showing Canon-based dialogue instead.
        </StatusMessage>
      )}

      {guardianFlags.length > 0 && (
        <StatusMessage tone="warning" title="Character Guardian">
          {guardianFlags[0].note}
        </StatusMessage>
      )}

      {educationalFlags.length > 0 && (
        <StatusMessage tone="info" title="Educational Coach">
          {educationalFlags[0].note}
        </StatusMessage>
      )}

      {error && <StatusMessage tone="danger">{error}</StatusMessage>}

      {addresseeOptions.length > 0 && (
        <div className="dialogue-copilot-addressee-section">
          <span className="dialogue-copilot-addressee-label">Speaking to</span>
          <div className="dialogue-copilot-addressee-chips">
            <button
              type="button"
              className={`dialogue-copilot-addressee-chip ${
                addresseeId === null ? "dialogue-copilot-addressee-chip-active" : ""
              }`}
              aria-pressed={addresseeId === null}
              onClick={() => onAddresseeChange(null)}
            >
              Anyone
            </button>
            {addresseeOptions.map((option) => (
              <button
                key={option.id}
                type="button"
                className={`dialogue-copilot-addressee-chip ${
                  addresseeId === option.id ? "dialogue-copilot-addressee-chip-active" : ""
                }`}
                aria-pressed={addresseeId === option.id}
                onClick={() => onAddresseeChange(option.id)}
              >
                {option.name}
              </button>
            ))}
          </div>
        </div>
      )}

      {busy && <p className="dialogue-copilot-loading">Finding dialogue ideas…</p>}

      {!busy && ideas.length === 0 && !error && (
        <p className="dialogue-copilot-empty">
          No new ideas right now -- try a different tone or Refresh Ideas.
        </p>
      )}

      {!busy && ideas.length > 0 && (
        <ul className="dialogue-copilot-list">
          {ideas.map((idea) => (
            <li key={idea.id} className="dialogue-copilot-idea">
              <button
                type="button"
                className="dialogue-copilot-idea-button"
                onClick={() => setPreviewId(idea.id)}
              >
                <span className="dialogue-copilot-idea-header">
                  <span className="dialogue-copilot-idea-direction">{idea.directionLabel}</span>
                  {idea.origin === "ai" ? (
                    <Badge tone="creative">AI</Badge>
                  ) : (
                    <Badge tone="neutral">Canon-based suggestion</Badge>
                  )}
                </span>
                <span className="dialogue-copilot-idea-text">{idea.text}</span>
              </button>
            </li>
          ))}
        </ul>
      )}

      <div className="dialogue-copilot-tone-section">
        <span className="dialogue-copilot-tone-label">Tone</span>
        <div className="dialogue-copilot-tone-chips">
          {DIALOGUE_TONES.map((option) => (
            <button
              key={option}
              type="button"
              className={`dialogue-copilot-tone-chip ${
                option === tone ? "dialogue-copilot-tone-chip-active" : ""
              }`}
              aria-pressed={option === tone}
              disabled={busy}
              onClick={() => setTone(option)}
            >
              {option}
            </button>
          ))}
        </div>
      </div>

      <Button variant="secondary" onClick={handleRefresh} disabled={busy}>
        ↻ Refresh Ideas
      </Button>
    </div>
  );
}
