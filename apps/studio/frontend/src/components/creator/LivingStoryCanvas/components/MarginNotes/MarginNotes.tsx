import { useState } from "react";

import type { MarginSuggestion } from "../../copilotProfile";

import { Badge, Button, TextArea } from "../../../../ui";
import type { BadgeTone } from "../../../../ui";

import "./MarginNotes.css";

interface MarginNotesProps {
  suggestions: MarginSuggestion[];
  /** Applies a suggestion's proposed change (whether a full rewrite
   * or a targeted word swap) verbatim, then removes it from the
   * list. */
  onApply: (id: string) => void;
  /** Applies a suggestion using author-edited text instead of the
   * original proposal -- still the author's own words, the
   * suggestion just started the sentence. */
  onApplyEdited: (id: string, editedText: string) => void;
  onIgnore: (id: string) => void;
}

const SOURCE_LABEL: Record<MarginSuggestion["source"], string> = {
  coach: "Story Coach",
  ageLens: "Reader Age Lens",
  ask: "Story Co-Pilot",
  guardian: "Character Guardian",
  educational: "Educational Coach",
  title: "Title Co-Pilot",
  opening: "Opening Co-Pilot",
  dialogue: "Dialogue Co-Pilot",
  refine: "Refine Co-Pilot",
};

const TONE_BADGE: Record<MarginSuggestion["tone"], BadgeTone> = {
  info: "neutral",
  success: "learning",
  warning: "creative",
};

/** v4.0.0 -- "Story Co-Pilot". The PRD's own signature feature:
 * suggestions never touch the manuscript on their own. Each one
 * shows up here, in the margin, like a handwritten note from a
 * trusted editor -- the author decides what happens next: Apply the
 * suggestion as written, Edit First (tweak it, then apply their own
 * version), or Ignore. Suggestions with neither `proposedSummary`
 * nor `wordSwap` (Story Coach's and Educational Coach's *passive*
 * observations) have nothing to apply -- they only offer Ignore, so
 * the note never implies an action that doesn't exist. */
export default function MarginNotes({
  suggestions,
  onApply,
  onApplyEdited,
  onIgnore,
}: MarginNotesProps) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draftText, setDraftText] = useState("");

  if (suggestions.length === 0) {
    return null;
  }

  function beginEdit(suggestion: MarginSuggestion) {
    const seed =
      suggestion.proposedSummary ??
      (suggestion.wordSwap ? suggestion.wordSwap.replaceWith : "");
    setDraftText(seed);
    setEditingId(suggestion.id);
  }

  function cancelEdit() {
    setEditingId(null);
    setDraftText("");
  }

  function confirmEdit(id: string) {
    onApplyEdited(id, draftText);
    setEditingId(null);
    setDraftText("");
  }

  return (
    <div className="margin-notes">
      <h4 className="margin-notes-heading">Margin notes</h4>

      {suggestions.map((suggestion) => {
        const canApply = Boolean(
          suggestion.proposedSummary || suggestion.wordSwap,
        );
        const isEditing = editingId === suggestion.id;

        return (
          <div key={suggestion.id} className="margin-note">
            <div className="margin-note-header">
              <Badge tone={TONE_BADGE[suggestion.tone]}>
                {SOURCE_LABEL[suggestion.source]}
              </Badge>
            </div>

            <p className="margin-note-text">{suggestion.note}</p>

            {isEditing ? (
              <div className="margin-note-edit">
                <TextArea
                  value={draftText}
                  onChange={(event) => setDraftText(event.target.value)}
                  rows={3}
                />
                <div className="margin-note-actions">
                  <Button
                    variant="primary"
                    onClick={() => confirmEdit(suggestion.id)}
                  >
                    Apply
                  </Button>
                  <Button variant="ghost" onClick={cancelEdit}>
                    Cancel
                  </Button>
                </div>
              </div>
            ) : (
              <div className="margin-note-actions">
                {canApply && (
                  <button
                    type="button"
                    className="margin-note-action margin-note-action-apply"
                    onClick={() => onApply(suggestion.id)}
                  >
                    ✓ Apply
                  </button>
                )}
                {canApply && (
                  <button
                    type="button"
                    className="margin-note-action"
                    onClick={() => beginEdit(suggestion)}
                  >
                    ✏️ Edit First
                  </button>
                )}
                <button
                  type="button"
                  className="margin-note-action"
                  onClick={() => onIgnore(suggestion.id)}
                >
                  ✕ Ignore
                </button>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
