import { useEffect, useState } from "react";

import { generateAiDraft, getAiStatus } from "../../../../../api/ai";
import type { MarginSuggestion } from "../../copilotProfile";
import type { OpeningContext, OpeningIdea, OpeningTone } from "../../openingCoPilot";
import {
  OPENING_TONES,
  buildAiOpeningIdea,
  buildOpeningSuggestion,
  generateCanonOpeningIdeas,
} from "../../openingCoPilot";

import { Badge, Button, StatusMessage, TextArea } from "../../../../ui";

import "./OpeningCoPilotPanel.css";

interface OpeningCoPilotPanelProps {
  context: OpeningContext;
  onSuggest: (suggestion: MarginSuggestion) => void;
  onApplyNow: (suggestion: MarginSuggestion) => void;
  onApplyEditedNow: (suggestion: MarginSuggestion, editedText: string) => void;
  onInsertBelowNow: (suggestion: MarginSuggestion) => void;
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

function buildOpeningBrief(context: OpeningContext, tone: OpeningTone): string {
  const parts = [
    'Write ONE short opening for this Scene -- 1 to 3 sentences only, not a full scene. Respond with just the opening text in the "summary" field.',
    `Hero: ${context.heroName}${context.heroTitle ? ` (${context.heroTitle})` : ""}.`,
  ];

  if (context.mathematicalDomain) parts.push(`Mathematical domain: ${context.mathematicalDomain}.`);
  // v4.2.0 -- same grounding fix as Title Co-Pilot's brief: the
  // Canon-based opening templates already center the real symbol,
  // but the AI-generated "math-discovery-led" idea previously had no
  // guarantee of mentioning it at all.
  if (context.mathematicalSymbol) parts.push(`Hero's mathematical symbol: ${context.mathematicalSymbol} -- weave this in naturally.`);
  if (context.signatureArtifact) parts.push(`Hero's signature artifact: ${context.signatureArtifact}.`);
  if (context.locationName) parts.push(`Location: ${context.locationName}.`);
  if (context.learningGoalLabel) parts.push(`Learning goal: ${context.learningGoalLabel}.`);
  parts.push(`Tone: ${tone}.`);
  if (context.targetAgeLabel) parts.push(`Target reader age: ${context.targetAgeLabel}.`);
  if (context.chapterTitle) parts.push(`Chapter title: "${context.chapterTitle}".`);
  if (context.priorSceneSummary.trim()) {
    parts.push(
      `Previous scene summary, for continuity: ${context.priorSceneSummary.trim().slice(0, 300)}`,
    );
  }
  if (context.manuscriptText.trim()) {
    parts.push(
      `Text already written -- continue its voice, do not repeat it: ${context.manuscriptText.trim().slice(0, 300)}`,
    );
  }

  return parts.join(" ");
}

/** v4.0.2 -- "Contextual Opening Co-Pilot" (Task 3). The Opening
 * Co-Pilot's own panel content, rendered inside `FieldCoPilot`'s
 * anchored dialog -- the second concrete use of the reusable pattern
 * `titleCoPilot.ts`/`TitleCoPilotPanel.tsx` established in v4.0.1.
 * Same two-source design: `generateCanonOpeningIdeas()` (always
 * available) fills five of six categories, one real `generateAiDraft`
 * call fills the sixth when the provider is configured. No duplicate/
 * conflict detection here -- Task 8 doesn't ask for one for openings
 * (unlike Title Co-Pilot's Task 8), so this panel doesn't invent one. */
export default function OpeningCoPilotPanel({
  context,
  onSuggest,
  onApplyNow,
  onApplyEditedNow,
  onInsertBelowNow,
  onResultsReady,
  close,
}: OpeningCoPilotPanelProps) {
  const [tone, setTone] = useState<OpeningTone>(OPENING_TONES[0]);
  const [variant, setVariant] = useState(0);
  const [ideas, setIdeas] = useState<OpeningIdea[]>([]);
  const [ignoredOpenings, setIgnoredOpenings] = useState<Set<string>>(new Set());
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

  async function regenerate(activeTone: OpeningTone, activeVariant: number) {
    setBusy(true);
    setError("");

    const canonIdeas = generateCanonOpeningIdeas(context, activeTone, activeVariant);
    let finalIdeas: OpeningIdea[] = canonIdeas;
    let usedAi = false;

    if (aiStatus?.configured) {
      try {
        const result = await generateAiDraft({
          entity_type: "Scene",
          brief: buildOpeningBrief(context, activeTone),
          // `summary` is deliberately omitted -- it's the target
          // field. The manuscript-so-far is passed inside the brief
          // text instead, the same trick `titleCoPilot.ts` used for
          // `name`.
          partial: context.chapterTitle ? { name: context.chapterTitle } : {},
        });

        const aiText =
          typeof result.draft.summary === "string" ? result.draft.summary.trim() : "";

        if (aiText) {
          const aiIdea = buildAiOpeningIdea(aiText, context, activeTone);
          finalIdeas = canonIdeas.map((idea) =>
            idea.category === "math-discovery-led" ? aiIdea : idea,
          );
          usedAi = true;
        }
      } catch {
        // Stay on the canon-only set -- Task 8's fallback still
        // works fully even when the real call fails.
      }
    }

    const seen = new Set<string>();
    const deduped: OpeningIdea[] = [];

    for (const idea of finalIdeas) {
      const normalized = normalize(idea.text);
      if (!normalized) continue;
      if (ignoredOpenings.has(normalized)) continue;
      if (seen.has(normalized)) continue;
      seen.add(normalized);
      deduped.push(idea);
    }

    setIdeas(deduped);
    setPreviewId(null);
    setBusy(false);

    const count = deduped.length;
    onResultsReady(
      `${count} opening idea${count === 1 ? "" : "s"} ready${usedAi ? "" : " (Canon-based)"}.`,
    );
  }

  useEffect(() => {
    if (aiStatus === null) return;
    regenerate(tone, variant);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tone, aiStatus]);

  function handleRefresh() {
    const next = variant + 1;
    setVariant(next);
    regenerate(tone, next);
  }

  function removeIdea(id: string) {
    setIdeas((current) => current.filter((idea) => idea.id !== id));
  }

  function useNow(idea: OpeningIdea) {
    onApplyNow(buildOpeningSuggestion(idea, context, tone));
    close();
  }

  function beginEdit(idea: OpeningIdea) {
    setEditingText(idea.text);
    setEditingActive(true);
  }

  function confirmEdit(idea: OpeningIdea) {
    onApplyEditedNow(
      buildOpeningSuggestion(idea, context, tone),
      editingText.trim() || idea.text,
    );
    close();
  }

  function insertBelow(idea: OpeningIdea) {
    onInsertBelowNow(buildOpeningSuggestion(idea, context, tone));
    close();
  }

  function saveForLater(idea: OpeningIdea) {
    onSuggest(buildOpeningSuggestion(idea, context, tone));
    removeIdea(idea.id);
    setPreviewId(null);
  }

  function ignoreIdea(idea: OpeningIdea) {
    setIgnoredOpenings((current) => {
      const next = new Set(current);
      next.add(normalize(idea.text));
      return next;
    });
    removeIdea(idea.id);
    setPreviewId(null);
  }

  const previewIdea = ideas.find((idea) => idea.id === previewId) ?? null;

  if (previewIdea) {
    return (
      <div className="opening-copilot-preview">
        <div className="opening-copilot-preview-row">
          <span className="opening-copilot-preview-label">Current opening</span>
          <p className="opening-copilot-preview-value">
            {context.manuscriptText.trim() || "(the page is still blank)"}
          </p>
        </div>
        <div className="opening-copilot-preview-row">
          <span className="opening-copilot-preview-label">Preview</span>
          <p className="opening-copilot-preview-value opening-copilot-preview-value-new">
            {previewIdea.text}
          </p>
        </div>

        <p className="opening-copilot-why">
          <strong>Why this fits: </strong>
          {previewIdea.reason}
        </p>

        {editingActive ? (
          <div className="opening-copilot-edit">
            <TextArea
              value={editingText}
              onChange={(event) => setEditingText(event.target.value)}
              rows={3}
              aria-label="Edit this opening before applying"
            />
            <div className="opening-copilot-preview-actions">
              <Button variant="primary" onClick={() => confirmEdit(previewIdea)}>
                Use This
              </Button>
              <Button variant="ghost" onClick={() => setEditingActive(false)}>
                Cancel
              </Button>
            </div>
          </div>
        ) : (
          <div className="opening-copilot-preview-actions">
            <Button variant="primary" onClick={() => useNow(previewIdea)}>
              Use Opening
            </Button>
            <Button variant="secondary" onClick={() => beginEdit(previewIdea)}>
              Edit First
            </Button>
            <Button variant="secondary" onClick={() => insertBelow(previewIdea)}>
              Insert Below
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
          className="opening-copilot-back"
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
    <div className="opening-copilot-panel-body">
      <p className="opening-copilot-intro">
        Opening ideas for {context.heroName || "your hero"}
      </p>

      {aiStatus && !aiStatus.configured && (
        <StatusMessage
          tone={aiStatus.reachable ? "info" : "warning"}
          title={
            aiStatus.reachable
              ? "AI suggestions are unavailable."
              : "Can't reach the AI backend."
          }
        >
          Showing Canon-based openings instead.
        </StatusMessage>
      )}

      {error && <StatusMessage tone="danger">{error}</StatusMessage>}

      {busy && <p className="opening-copilot-loading">Finding opening ideas…</p>}

      {!busy && ideas.length === 0 && !error && (
        <p className="opening-copilot-empty">
          No new ideas right now -- try a different tone or Refresh Ideas.
        </p>
      )}

      {!busy && ideas.length > 0 && (
        <ul className="opening-copilot-list">
          {ideas.map((idea) => (
            <li key={idea.id} className="opening-copilot-idea">
              <button
                type="button"
                className="opening-copilot-idea-button"
                onClick={() => setPreviewId(idea.id)}
              >
                <span className="opening-copilot-idea-header">
                  <span className="opening-copilot-idea-category">{idea.categoryLabel}</span>
                  {idea.origin === "ai" ? (
                    <Badge tone="creative">AI</Badge>
                  ) : (
                    <Badge tone="neutral">Canon-based suggestion</Badge>
                  )}
                </span>
                <span className="opening-copilot-idea-text">{idea.text}</span>
              </button>
            </li>
          ))}
        </ul>
      )}

      <div className="opening-copilot-tone-section">
        <span className="opening-copilot-tone-label">Tone</span>
        <div className="opening-copilot-tone-chips">
          {OPENING_TONES.map((option) => (
            <button
              key={option}
              type="button"
              className={`opening-copilot-tone-chip ${
                option === tone ? "opening-copilot-tone-chip-active" : ""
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
