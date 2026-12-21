import { useEffect, useMemo, useState } from "react";

import { publishScene, validateScene } from "../../../api/scenes";

import type {
  PublishedScene,
  SceneDraft,
  SceneValidationResult,
} from "../../../api/scenes";

import {
  Badge,
  Button,
  Card,
  Dialog,
  FormField,
  StatusMessage,
  TextArea,
  TextInput,
} from "../../ui";

import CanonDiagnosticsList from "../CanonDiagnosticsList/CanonDiagnosticsList";
import AiDraftPanel from "../AiDraftPanel/AiDraftPanel";

// Reuses CharacterCreatorDialog's two-column form/preview layout.
import "../CharacterCreatorDialog/CharacterCreatorDialog.css";

interface SceneCreatorDialogProps {
  open: boolean;
  onClose: () => void;
  onPublished: (scene: PublishedScene, draft: SceneDraft) => void;
  /** v3.9.1 -- "Direct Story Forge Entry" (Task 2, "Carry Hero Context
   * Automatically"). Set when this dialog was opened from a hero's own
   * Stories tab rather than the generic "+ Forge Story" toolbar action
   * -- seeds `participants` with this hero so the author never has to
   * type the id back in by hand. */
  initialParticipantId?: string;
  /** The hero's display name, purely for the dialog's own copy (e.g.
   * "Write a new scene featuring Detective Derivative.") -- not sent
   * anywhere, `initialParticipantId` is the real data. */
  contextLabel?: string;
}

interface FieldErrors {
  name?: string;
  summary?: string;
}

const EMPTY_DRAFT: SceneDraft = {
  name: "",
  summary: "",
  book: "",
  participants: [],
  concepts: [],
};

function splitList(value: string): string[] {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

/** v4.8.5 -- mirrors `SceneDraft.summary`'s backend `max_length`
 * (`app/models/creator.py`) and `LivingStoryCanvas.tsx`'s identical
 * constant, so this form's own `validateScene`/`publishScene` caller
 * warns an author before submit instead of only after a 422. */
const SCENE_SUMMARY_MAX_LENGTH = 20000;

function getFieldErrors(draft: SceneDraft): FieldErrors {
  const errors: FieldErrors = {};

  if (draft.name.trim().length < 2) {
    errors.name = "Scene name must contain at least 2 characters.";
  }

  if (draft.summary.trim().length < 10) {
    errors.summary = "Summary must contain at least 10 characters.";
  } else if (draft.summary.trim().length > SCENE_SUMMARY_MAX_LENGTH) {
    errors.summary = `Summary is too long (${draft.summary.trim().length.toLocaleString()} of ${SCENE_SUMMARY_MAX_LENGTH.toLocaleString()} characters max). Trim it down before validating.`;
  }

  return errors;
}

function str(value: unknown, fallback: string): string {
  return typeof value === "string" ? value : fallback;
}

function strArray(value: unknown): string[] | null {
  return Array.isArray(value)
    ? value.filter((item): item is string => typeof item === "string")
    : null;
}

export default function SceneCreatorDialog({
  open,
  onClose,
  onPublished,
  initialParticipantId,
  contextLabel,
}: SceneCreatorDialogProps) {
  const [draft, setDraft] = useState<SceneDraft>(EMPTY_DRAFT);
  const [participantsText, setParticipantsText] = useState("");
  const [conceptsText, setConceptsText] = useState("");

  const [validation, setValidation] =
    useState<SceneValidationResult | null>(null);
  const [published, setPublished] = useState<PublishedScene | null>(null);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [showFieldErrors, setShowFieldErrors] = useState(false);

  // v3.9.1 -- seeds the Participants field with the hero this dialog
  // was opened for, exactly once per open -- the generic "+ Forge
  // Story" path (no `initialParticipantId`) is completely unaffected.
  useEffect(() => {
    if (!open || !initialParticipantId) {
      return;
    }

    setDraft(EMPTY_DRAFT);
    setParticipantsText(initialParticipantId);
    setConceptsText("");
    setValidation(null);
    setPublished(null);
    setError("");
    setShowFieldErrors(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, initialParticipantId]);

  const normalizedDraft = useMemo<SceneDraft>(
    () => ({
      ...draft,
      book: draft.book?.trim() || undefined,
      participants: splitList(participantsText),
      concepts: splitList(conceptsText),
    }),
    [draft, participantsText, conceptsText],
  );

  const fieldErrors = useMemo(
    () => getFieldErrors(normalizedDraft),
    [normalizedDraft],
  );

  const formIsComplete = Object.keys(fieldErrors).length === 0;

  function updateField(field: keyof SceneDraft, value: string) {
    setDraft((current) => ({ ...current, [field]: value }));
    setValidation(null);
    setPublished(null);
    setError("");
  }

  function applyAiDraft(fields: Record<string, unknown>) {
    setDraft((current) => ({
      ...current,
      name: str(fields.name, current.name),
      summary: str(fields.summary, current.summary),
      book: str(fields.book, current.book ?? ""),
    }));

    const participants = strArray(fields.participants);
    if (participants) {
      setParticipantsText(participants.join(", "));
    }

    const concepts = strArray(fields.concepts);
    if (concepts) {
      setConceptsText(concepts.join(", "));
    }

    setValidation(null);
    setPublished(null);
    setError("");
  }

  function reset() {
    setDraft(EMPTY_DRAFT);
    setParticipantsText("");
    setConceptsText("");
    setValidation(null);
    setPublished(null);
    setError("");
    setBusy(false);
    setShowFieldErrors(false);
  }

  function closeDialog() {
    reset();
    onClose();
  }

  async function handleValidate() {
    setShowFieldErrors(true);
    setError("");
    setPublished(null);

    if (!formIsComplete) {
      return;
    }

    setBusy(true);

    try {
      const result = await validateScene(normalizedDraft);
      setValidation(result);
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "Scene validation failed.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function handlePublish() {
    setShowFieldErrors(true);
    setError("");

    if (!formIsComplete || !validation?.valid) {
      return;
    }

    setBusy(true);

    try {
      const result = await publishScene(normalizedDraft);
      setPublished(result);
      onPublished(result, normalizedDraft);
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "Scene publication failed.",
      );
    } finally {
      setBusy(false);
    }
  }

  const previewName = draft.name.trim() || "Unnamed Scene";

  // v3.9.1 -- when opened from a hero's Stories tab, name that hero in
  // the dialog's own description rather than the generic copy, so the
  // "this is already about your hero" context survives the transition.
  const dialogDescription = contextLabel
    ? `Write a new scene featuring ${contextLabel}, and validate it against real Canon rules.`
    : "Write a new scene and validate it against real Canon rules.";

  return (
    <Dialog
      open={open}
      title="Forge a Story Scene"
      description={dialogDescription}
      width="large"
      onClose={closeDialog}
      footer={
        <>
          <Button variant="secondary" onClick={closeDialog} disabled={busy}>
            Close
          </Button>

          <Button variant="secondary" onClick={handleValidate} disabled={busy}>
            {busy ? "Working..." : "Validate Draft"}
          </Button>

          <Button requires="canon.write"
            onClick={handlePublish}
            disabled={
              busy ||
              !formIsComplete ||
              !validation?.valid ||
              Boolean(published)
            }
          >
            Publish to Canon
          </Button>
        </>
      }
    >
      <div className="character-creator-layout">
        <div className="character-form">
          <AiDraftPanel
            entityType="Scene"
            partial={{
              name: draft.name,
              summary: draft.summary,
              book: draft.book,
              participants: normalizedDraft.participants,
              concepts: normalizedDraft.concepts,
            }}
            onApply={applyAiDraft}
          />

          {!formIsComplete && showFieldErrors && (
            <StatusMessage tone="warning" title="Complete the required fields">
              Fix the highlighted fields before validating the draft.
            </StatusMessage>
          )}

          <FormField
            label="Scene name"
            htmlFor="scene-name"
            required
            error={showFieldErrors ? fieldErrors.name : undefined}
          >
            <TextInput
              id="scene-name"
              value={draft.name}
              invalid={showFieldErrors && Boolean(fieldErrors.name)}
              onChange={(event) => updateField("name", event.target.value)}
              placeholder="Derivative Meets Delta"
            />
          </FormField>

          <FormField
            label="Summary"
            htmlFor="scene-summary"
            required
            error={showFieldErrors ? fieldErrors.summary : undefined}
          >
            <TextArea
              id="scene-summary"
              value={draft.summary}
              invalid={showFieldErrors && Boolean(fieldErrors.summary)}
              onChange={(event) => updateField("summary", event.target.value)}
              placeholder="What happens in this scene?"
              rows={4}
            />
          </FormField>

          <FormField
            label="Book ID"
            htmlFor="scene-book"
            description="The Canon Book this scene belongs to, e.g. NUM-BOOK-000001."
          >
            <TextInput
              id="scene-book"
              value={draft.book ?? ""}
              onChange={(event) => updateField("book", event.target.value)}
              placeholder="NUM-BOOK-000001"
            />
          </FormField>

          <FormField
            label="Participants"
            htmlFor="scene-participants"
            description="Character IDs, separated by commas."
          >
            <TextInput
              id="scene-participants"
              value={participantsText}
              onChange={(event) => {
                setParticipantsText(event.target.value);
                setValidation(null);
                setPublished(null);
              }}
              placeholder="NUM-CHR-000001, NUM-CHR-000002"
            />
          </FormField>

          <FormField
            label="Concepts taught"
            htmlFor="scene-concepts"
            description="Concept IDs, separated by commas."
          >
            <TextInput
              id="scene-concepts"
              value={conceptsText}
              onChange={(event) => {
                setConceptsText(event.target.value);
                setValidation(null);
                setPublished(null);
              }}
              placeholder="NUM-CON-000002"
            />
          </FormField>
        </div>

        <aside className="character-preview-column">
          <Card title="Live Preview" description="The scene as you type.">
            <div className="character-preview">
              <div className="character-preview-symbol">📖</div>

              <Badge tone="brand">Scene</Badge>

              <h3>{previewName}</h3>

              <p>
                {draft.summary.trim() ||
                  "This scene's summary will appear here."}
              </p>

              {normalizedDraft.participants.length > 0 && (
                <div className="character-traits">
                  {normalizedDraft.participants.map((participant) => (
                    <Badge key={participant}>{participant}</Badge>
                  ))}
                </div>
              )}
            </div>
          </Card>

          {error && (
            <StatusMessage tone="danger" title="Creator error">
              {error}
            </StatusMessage>
          )}

          {validation && (
            <StatusMessage
              tone={validation.valid ? "success" : "danger"}
              title={
                validation.valid
                  ? "Draft is ready"
                  : "Draft requires changes"
              }
            >
              {validation.proposed_id && (
                <p>Proposed ID: {validation.proposed_id}</p>
              )}

              {validation.proposed_path && (
                <p>{validation.proposed_path}</p>
              )}

              {validation.errors.map((message) => (
                <p key={message}>{message}</p>
              ))}

              {validation.warnings.map((message) => (
                <p key={message}>Warning: {message}</p>
              ))}
            </StatusMessage>
          )}

          {validation && (
            <CanonDiagnosticsList diagnostics={validation.diagnostics} />
          )}

          {published && (
            <StatusMessage tone="success" title="Published to Canon">
              <p>{published.message}</p>
              <p>
                {published.name} — {published.id}
              </p>
              <p>{published.path}</p>
            </StatusMessage>
          )}
        </aside>
      </div>
    </Dialog>
  );
}
