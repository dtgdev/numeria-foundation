import { useEffect, useState } from "react";

import { generateAiDraft, getAiStatus } from "../../../../../api/ai";
import type { MarginSuggestion } from "../../copilotProfile";
import type { TitleContext, TitleIdea, TitleTone } from "../../titleCoPilot";
import {
  TITLE_TONES,
  buildAiTitleIdea,
  buildTitleSuggestion,
  generateCanonTitleIdeas,
} from "../../titleCoPilot";

import { Badge, Button, StatusMessage, TextInput } from "../../../../ui";

import "./TitleCoPilotPanel.css";

interface TitleCoPilotPanelProps {
  context: TitleContext;
  /** Titles already sitting in Margin Notes from an earlier "Save for
   * Later" this session -- part of Task 8's duplicate/conflict list. */
  savedTitleValues: string[];
  /** "Save for Later" -- pushes the suggestion into the shared
   * `suggestions` array so it appears in the existing `MarginNotes`
   * UI with its own real Apply / Edit First / Ignore controls. This
   * is Task 6's own rule: title suggestions use the *same*
   * architecture, never a second one. */
  onSuggest: (suggestion: MarginSuggestion) => void;
  /** "Use Title" -- applies immediately through the very same
   * apply-a-MarginSuggestion codepath `MarginNotes`' own Apply button
   * uses, just without a detour through the visible list first. */
  onApplyNow: (suggestion: MarginSuggestion) => void;
  /** "Edit First" confirm -- same idea, routed through the edited-
   * text apply codepath. */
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

function buildTitleBrief(context: TitleContext, tone: TitleTone): string {
  const parts = [
    'Suggest one short, evocative chapter title for this Scene. Respond with just the title in the "name" field.',
    `Hero: ${context.heroName}${context.heroTitle ? ` (${context.heroTitle})` : ""}.`,
  ];

  if (context.mathematicalDomain) parts.push(`Mathematical domain: ${context.mathematicalDomain}.`);
  // v4.2.0 -- ground the AI-generated idea in the hero's real
  // symbol, not just the domain. Canon-based templates already used
  // `mathematicalSymbol` directly; the AI brief was the one path
  // that could produce a title with no connection to the hero's
  // actual symbol at all.
  if (context.mathematicalSymbol) parts.push(`Hero's mathematical symbol: ${context.mathematicalSymbol} -- weave this in naturally.`);
  if (context.signatureArtifact) parts.push(`Hero's signature artifact: ${context.signatureArtifact}.`);
  if (context.locationName) parts.push(`Location: ${context.locationName}.`);
  if (context.learningGoalLabel) parts.push(`Learning goal: ${context.learningGoalLabel}.`);
  parts.push(`Tone: ${tone}.`);
  if (context.targetAgeLabel) parts.push(`Target reader age: ${context.targetAgeLabel}.`);
  if (context.manuscriptText.trim()) {
    parts.push(`Chapter text so far: ${context.manuscriptText.trim().slice(0, 400)}`);
  }

  return parts.join(" ");
}

/** v4.0.1 -- "Contextual Story Co-Pilot" (Task 3). The Title
 * Co-Pilot's own panel content, rendered inside `FieldCoPilot`'s
 * anchored dialog. Every idea traces to one of two honest sources:
 * `generateCanonTitleIdeas()` (deterministic, always available) fills
 * five of six categories, and one real `generateAiDraft()` call --
 * unmodified, same backend `StoryCoPilot.tsx` already uses -- fills
 * the sixth when the provider is configured. Nothing here invents a
 * second suggestion pipeline: every idea becomes a real
 * `MarginSuggestion` via `buildTitleSuggestion()` before it's ever
 * applied or saved. */
export default function TitleCoPilotPanel({
  context,
  savedTitleValues,
  onSuggest,
  onApplyNow,
  onApplyEditedNow,
  onResultsReady,
  close,
}: TitleCoPilotPanelProps) {
  const [tone, setTone] = useState<TitleTone>(TITLE_TONES[0]);
  const [variant, setVariant] = useState(0);
  const [ideas, setIdeas] = useState<TitleIdea[]>([]);
  const [ignoredTitles, setIgnoredTitles] = useState<Set<string>>(new Set());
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

  async function regenerate(activeTone: TitleTone, activeVariant: number) {
    setBusy(true);
    setError("");

    const canonIdeas = generateCanonTitleIdeas(context, activeTone, activeVariant);
    let finalIdeas: TitleIdea[] = canonIdeas;
    let usedAi = false;

    if (aiStatus?.configured) {
      try {
        const result = await generateAiDraft({
          entity_type: "Scene",
          brief: buildTitleBrief(context, activeTone),
          // `name` is deliberately omitted -- if it were included,
          // the backend's own "fields already filled in always win"
          // merge rule would just echo the current title back
          // instead of drafting a new one.
          partial: { summary: context.manuscriptText },
        });

        const aiTitle =
          typeof result.draft.name === "string" ? result.draft.name.trim() : "";

        if (aiTitle) {
          const aiIdea = buildAiTitleIdea(aiTitle, context, activeTone);
          finalIdeas = canonIdeas.map((idea) =>
            idea.category === "poetic" ? aiIdea : idea,
          );
          usedAi = true;
        }
      } catch {
        // Stay on the canon-only set -- Task 9's fallback still
        // works fully even when the real call fails.
      }
    }

    // Task 8 -- duplicate and conflict protection. Exact duplicates
    // (against Book/Scene titles, saved ideas, the current title, or
    // this session's own rejections) are filtered out entirely.
    // Near-duplicates ("similar") stay visible with a warning badge.
    const seen = new Set<string>();
    const deduped: TitleIdea[] = [];
    const currentNormalized = normalize(context.currentTitle);
    const savedNormalized = savedTitleValues.map(normalize);

    for (const idea of finalIdeas) {
      const normalized = normalize(idea.title);
      if (!normalized) continue;
      if (idea.conflict?.kind === "duplicate") continue;
      if (normalized === currentNormalized) continue;
      if (ignoredTitles.has(normalized)) continue;
      if (savedNormalized.includes(normalized)) continue;
      if (seen.has(normalized)) continue;
      seen.add(normalized);
      deduped.push(idea);
    }

    setIdeas(deduped);
    setPreviewId(null);
    setBusy(false);

    const count = deduped.length;
    onResultsReady(
      `${count} title idea${count === 1 ? "" : "s"} ready${usedAi ? "" : " (Canon-based)"}.`,
    );
  }

  useEffect(() => {
    if (aiStatus === null) return;
    regenerate(tone, variant);
    // Only re-run when the tone changes or the AI status first
    // resolves -- `handleRefresh` drives its own regeneration for
    // the variant counter, so `variant` isn't a dependency here.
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

  function useNow(idea: TitleIdea) {
    onApplyNow(buildTitleSuggestion(idea, context, tone));
    close();
  }

  function beginEdit(idea: TitleIdea) {
    setEditingText(idea.title);
    setEditingActive(true);
  }

  function confirmEdit(idea: TitleIdea) {
    onApplyEditedNow(
      buildTitleSuggestion(idea, context, tone),
      editingText.trim() || idea.title,
    );
    close();
  }

  function saveForLater(idea: TitleIdea) {
    onSuggest(buildTitleSuggestion(idea, context, tone));
    removeIdea(idea.id);
    setPreviewId(null);
  }

  function ignoreIdea(idea: TitleIdea) {
    setIgnoredTitles((current) => {
      const next = new Set(current);
      next.add(normalize(idea.title));
      return next;
    });
    removeIdea(idea.id);
    setPreviewId(null);
  }

  const previewIdea = ideas.find((idea) => idea.id === previewId) ?? null;

  if (previewIdea) {
    return (
      <div className="title-copilot-preview">
        <div className="title-copilot-preview-row">
          <span className="title-copilot-preview-label">Current</span>
          <p className="title-copilot-preview-value">
            {context.currentTitle || "(untitled chapter)"}
          </p>
        </div>
        <div className="title-copilot-preview-row">
          <span className="title-copilot-preview-label">Preview</span>
          <p className="title-copilot-preview-value title-copilot-preview-value-new">
            {previewIdea.title}
          </p>
        </div>

        {previewIdea.conflict && (
          <StatusMessage tone="warning">
            Similar to an existing Book title
            {previewIdea.conflict.matchedTitle ? ` ("${previewIdea.conflict.matchedTitle}")` : ""}.
          </StatusMessage>
        )}

        <p className="title-copilot-why">
          <strong>Why this fits: </strong>
          {previewIdea.reason}
        </p>

        {editingActive ? (
          <div className="title-copilot-edit">
            <TextInput
              value={editingText}
              onChange={(event) => setEditingText(event.target.value)}
              aria-label="Edit this title before applying"
            />
            <div className="title-copilot-preview-actions">
              <Button variant="primary" onClick={() => confirmEdit(previewIdea)}>
                Use This
              </Button>
              <Button variant="ghost" onClick={() => setEditingActive(false)}>
                Cancel
              </Button>
            </div>
          </div>
        ) : (
          <div className="title-copilot-preview-actions">
            <Button variant="primary" onClick={() => useNow(previewIdea)}>
              Use Title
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
          className="title-copilot-back"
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
    <div className="title-copilot-panel-body">
      <p className="title-copilot-intro">
        Title ideas for {context.heroName || "your hero"}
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
          Showing Canon-based title ideas instead.
        </StatusMessage>
      )}

      {error && <StatusMessage tone="danger">{error}</StatusMessage>}

      {busy && <p className="title-copilot-loading">Finding title ideas…</p>}

      {!busy && ideas.length === 0 && !error && (
        <p className="title-copilot-empty">
          No new ideas right now -- try a different tone or Refresh Ideas.
        </p>
      )}

      {!busy && ideas.length > 0 && (
        <ul className="title-copilot-list">
          {ideas.map((idea) => (
            <li key={idea.id} className="title-copilot-idea">
              <button
                type="button"
                className="title-copilot-idea-button"
                onClick={() => setPreviewId(idea.id)}
              >
                <span className="title-copilot-idea-category">{idea.categoryLabel}</span>
                <span className="title-copilot-idea-title">{idea.title}</span>
                <span className="title-copilot-idea-badges">
                  {idea.origin === "ai" ? (
                    <Badge tone="creative">AI</Badge>
                  ) : (
                    <Badge tone="neutral">Canon-based suggestion</Badge>
                  )}
                  {idea.conflict && <Badge tone="warning">Similar to an existing Book title</Badge>}
                </span>
              </button>
              <p className="title-copilot-idea-reason">{idea.reason}</p>
            </li>
          ))}
        </ul>
      )}

      <div className="title-copilot-tone-section">
        <span className="title-copilot-tone-label">Tone</span>
        <div className="title-copilot-tone-chips">
          {TITLE_TONES.map((option) => (
            <button
              key={option}
              type="button"
              className={`title-copilot-tone-chip ${
                option === tone ? "title-copilot-tone-chip-active" : ""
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
