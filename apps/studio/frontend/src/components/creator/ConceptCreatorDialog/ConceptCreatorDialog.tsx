import { useMemo, useState } from "react";

import {
  publishConcept,
  validateConcept,
} from "../../../api/concepts";

import type {
  ConceptDraft,
  ConceptValidationResult,
  PublishedConcept,
} from "../../../api/concepts";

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

// Reuses CharacterCreatorDialog's two-column form/preview layout
// classes rather than duplicating them -- Concept's editor follows
// the exact same shape (form column + live-preview column).
import "../CharacterCreatorDialog/CharacterCreatorDialog.css";

interface ConceptCreatorDialogProps {
  open: boolean;
  onClose: () => void;
  onPublished: (concept: PublishedConcept) => void;
}

interface FieldErrors {
  name?: string;
  summary?: string;
  formalDefinition?: string;
  kidFriendlyDefinition?: string;
}

const EMPTY_DRAFT: ConceptDraft = {
  name: "",
  summary: "",
  formal_definition: "",
  kid_friendly_definition: "",
  real_world_examples: [],
  related_concepts: [],
};

function splitList(value: string): string[] {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

function getFieldErrors(draft: ConceptDraft): FieldErrors {
  const errors: FieldErrors = {};

  if (draft.name.trim().length < 2) {
    errors.name = "Concept name must contain at least 2 characters.";
  }

  if (draft.summary.trim().length < 10) {
    errors.summary = "Summary must contain at least 10 characters.";
  }

  if (draft.formal_definition.trim().length < 10) {
    errors.formalDefinition =
      "Formal definition must contain at least 10 characters.";
  }

  if (draft.kid_friendly_definition.trim().length < 10) {
    errors.kidFriendlyDefinition =
      "Kid-friendly definition must contain at least 10 characters.";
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

export default function ConceptCreatorDialog({
  open,
  onClose,
  onPublished,
}: ConceptCreatorDialogProps) {
  const [draft, setDraft] = useState<ConceptDraft>(EMPTY_DRAFT);
  const [examplesText, setExamplesText] = useState("");
  const [relatedText, setRelatedText] = useState("");

  const [validation, setValidation] =
    useState<ConceptValidationResult | null>(null);
  const [published, setPublished] =
    useState<PublishedConcept | null>(null);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [showFieldErrors, setShowFieldErrors] = useState(false);

  const normalizedDraft = useMemo<ConceptDraft>(
    () => ({
      ...draft,
      real_world_examples: splitList(examplesText),
      related_concepts: splitList(relatedText),
    }),
    [draft, examplesText, relatedText],
  );

  const fieldErrors = useMemo(
    () => getFieldErrors(normalizedDraft),
    [normalizedDraft],
  );

  const formIsComplete = Object.keys(fieldErrors).length === 0;

  function updateField(field: keyof ConceptDraft, value: string) {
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
      formal_definition: str(
        fields.formal_definition,
        current.formal_definition,
      ),
      kid_friendly_definition: str(
        fields.kid_friendly_definition,
        current.kid_friendly_definition,
      ),
    }));

    const examples = strArray(fields.real_world_examples);
    if (examples) {
      setExamplesText(examples.join(", "));
    }

    const related = strArray(fields.related_concepts);
    if (related) {
      setRelatedText(related.join(", "));
    }

    setValidation(null);
    setPublished(null);
    setError("");
  }

  function reset() {
    setDraft(EMPTY_DRAFT);
    setExamplesText("");
    setRelatedText("");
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
      const result = await validateConcept(normalizedDraft);
      setValidation(result);
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "Concept validation failed.",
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
      const result = await publishConcept(normalizedDraft);
      setPublished(result);
      onPublished(result);
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "Concept publication failed.",
      );
    } finally {
      setBusy(false);
    }
  }

  const previewName = draft.name.trim() || "Unnamed Concept";

  return (
    <Dialog
      open={open}
      title="Create a Canon Concept"
      description="Define a mathematical idea and validate it against real Canon rules."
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
            entityType="Concept"
            partial={{
              name: draft.name,
              summary: draft.summary,
              formal_definition: draft.formal_definition,
              kid_friendly_definition: draft.kid_friendly_definition,
              real_world_examples: normalizedDraft.real_world_examples,
              related_concepts: normalizedDraft.related_concepts,
            }}
            onApply={applyAiDraft}
          />

          {!formIsComplete && showFieldErrors && (
            <StatusMessage tone="warning" title="Complete the required fields">
              Fix the highlighted fields before validating the draft.
            </StatusMessage>
          )}

          <FormField
            label="Concept name"
            htmlFor="concept-name"
            required
            error={showFieldErrors ? fieldErrors.name : undefined}
          >
            <TextInput
              id="concept-name"
              value={draft.name}
              invalid={showFieldErrors && Boolean(fieldErrors.name)}
              onChange={(event) => updateField("name", event.target.value)}
              placeholder="Derivative"
            />
          </FormField>

          <FormField
            label="Summary"
            htmlFor="concept-summary"
            required
            error={showFieldErrors ? fieldErrors.summary : undefined}
          >
            <TextArea
              id="concept-summary"
              value={draft.summary}
              invalid={showFieldErrors && Boolean(fieldErrors.summary)}
              onChange={(event) => updateField("summary", event.target.value)}
              placeholder="A one or two sentence description of the idea."
              rows={3}
            />
          </FormField>

          <FormField
            label="Formal definition"
            htmlFor="concept-formal-definition"
            required
            error={
              showFieldErrors ? fieldErrors.formalDefinition : undefined
            }
          >
            <TextArea
              id="concept-formal-definition"
              value={draft.formal_definition}
              invalid={
                showFieldErrors && Boolean(fieldErrors.formalDefinition)
              }
              onChange={(event) =>
                updateField("formal_definition", event.target.value)
              }
              placeholder="The precise, mathematically correct definition."
              rows={3}
            />
          </FormField>

          <FormField
            label="Kid-friendly definition"
            htmlFor="concept-kid-definition"
            required
            error={
              showFieldErrors
                ? fieldErrors.kidFriendlyDefinition
                : undefined
            }
          >
            <TextArea
              id="concept-kid-definition"
              value={draft.kid_friendly_definition}
              invalid={
                showFieldErrors &&
                Boolean(fieldErrors.kidFriendlyDefinition)
              }
              onChange={(event) =>
                updateField(
                  "kid_friendly_definition",
                  event.target.value,
                )
              }
              placeholder="How would you explain this to a curious 8-year-old?"
              rows={3}
            />
          </FormField>

          <FormField
            label="Real-world examples"
            htmlFor="concept-examples"
            description="Separate examples with commas."
          >
            <TextInput
              id="concept-examples"
              value={examplesText}
              onChange={(event) => {
                setExamplesText(event.target.value);
                setValidation(null);
                setPublished(null);
              }}
              placeholder="A speedometer, a growth chart"
            />
          </FormField>

          <FormField
            label="Related concept IDs"
            htmlFor="concept-related"
            description="Existing Canon Concept IDs, separated by commas (e.g. NUM-CON-000001)."
          >
            <TextInput
              id="concept-related"
              value={relatedText}
              onChange={(event) => {
                setRelatedText(event.target.value);
                setValidation(null);
                setPublished(null);
              }}
              placeholder="NUM-CON-000001, NUM-CON-000002"
            />
          </FormField>
        </div>

        <aside className="character-preview-column">
          <Card title="Live Preview" description="The concept as you type.">
            <div className="character-preview">
              <div className="character-preview-symbol">🧮</div>

              <Badge tone="brand">Concept</Badge>

              <h3>{previewName}</h3>

              <p>
                {draft.kid_friendly_definition.trim() ||
                  "The kid-friendly definition will appear here."}
              </p>

              {normalizedDraft.real_world_examples.length > 0 && (
                <div className="character-traits">
                  {normalizedDraft.real_world_examples.map((example) => (
                    <Badge key={example}>{example}</Badge>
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
