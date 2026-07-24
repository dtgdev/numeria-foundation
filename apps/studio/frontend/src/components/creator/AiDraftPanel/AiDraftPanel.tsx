import { useEffect, useState } from "react";

import {
  generateAiDraft,
  getAiStatus,
} from "../../../api/ai";

import type { AiEntityType } from "../../../api/ai";

import { Button, Card, StatusMessage, TextArea } from "../../ui";

import "./AiDraftPanel.css";

interface AiDraftPanelProps {
  entityType: AiEntityType;
  /** The dialog's current field values, keyed the same as the real
   * *Draft model (e.g. CharacterDraft's `name`/`role`/...). Fields
   * the person has already filled in are sent as context and always
   * win over whatever the model drafts for that same field -- see
   * app/services/ai_assist_service.py's merge step. */
  partial: Record<string, unknown>;
  onApply: (fields: Record<string, unknown>) => void;
  disabled?: boolean;
  disabledReason?: string;
}

/** Shared "Creative Assistant" panel (v0.31.0 -- "AI-Assisted
 * Authoring", Phase 3), dropped into every creator dialog. Drafting
 * only ever fills the dialog's own React state -- it never calls
 * validate/publish itself, so every field it suggests still goes
 * through the exact same real-time Canon validation and explicit
 * human Validate/Publish step a hand-typed draft would. */
export default function AiDraftPanel({
  entityType,
  partial,
  onApply,
  disabled = false,
  disabledReason,
}: AiDraftPanelProps) {
  const [brief, setBrief] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [rationale, setRationale] = useState("");
  const [contextEntities, setContextEntities] = useState<string[]>([]);
  const [status, setStatus] = useState<{
    configured: boolean;
    detail: string;
  } | null>(null);

  useEffect(() => {
    let cancelled = false;

    getAiStatus()
      .then((result) => {
        if (!cancelled) {
          setStatus(result);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setStatus({
            configured: false,
            detail: "Could not reach the AI drafting service.",
          });
        }
      });

    return () => {
      cancelled = true;
    };
  }, []);

  async function handleGenerate() {
    setError("");
    setRationale("");
    setContextEntities([]);

    if (brief.trim().length < 3) {
      setError("Describe what you want in a sentence or two first.");
      return;
    }

    setBusy(true);

    try {
      const result = await generateAiDraft({
        entity_type: entityType,
        brief: brief.trim(),
        partial,
      });

      onApply(result.draft);
      setRationale(result.rationale);
      setContextEntities(result.context_entities);
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "AI draft generation failed.",
      );
    } finally {
      setBusy(false);
    }
  }

  const isDisabled = disabled || busy || status?.configured === false;

  return (
    <Card
      title="✨ AI Draft Assistant"
      description="Describe what you want and the Creative Assistant will draft a starting point, grounded in the real Canon. You still review, validate, and publish."
      className="ai-draft-panel"
    >
      {status && !status.configured && (
        <StatusMessage tone="info" title="AI drafting is off">
          {status.detail}
        </StatusMessage>
      )}

      {disabled && disabledReason && (
        <StatusMessage tone="info" title="Not ready yet">
          {disabledReason}
        </StatusMessage>
      )}

      <TextArea
        value={brief}
        onChange={(event) => setBrief(event.target.value)}
        placeholder="A character who explores fractions through baking..."
        rows={2}
        disabled={isDisabled}
      />

      <Button
        variant="secondary"
        onClick={handleGenerate}
        disabled={isDisabled}
        className="ai-draft-panel-button"
      >
        {busy ? "Drafting..." : "Draft with AI"}
      </Button>

      {error && (
        <StatusMessage tone="danger" title="Could not draft">
          {error}
        </StatusMessage>
      )}

      {rationale && (
        <StatusMessage tone="success" title="Draft applied">
          <p>{rationale}</p>

          {contextEntities.length > 0 && (
            <p className="ai-draft-panel-context">
              Grounded in: {contextEntities.join(", ")}
            </p>
          )}
        </StatusMessage>
      )}
    </Card>
  );
}
