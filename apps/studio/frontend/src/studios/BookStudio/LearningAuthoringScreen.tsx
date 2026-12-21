import { useEffect, useRef, useState } from "react";

import { Button, StatusMessage } from "../../components/ui";

import {
  getLearningBlock,
} from "../../api/bookStudio";
import type { LearningBlock, LearningVocabularyEntry } from "../../api/bookStudio";

import type { BookChapter } from "./bookExperience";

import DraftStatus from "../../drafts/DraftStatus";
import { useDraftLane } from "../../drafts/useDraftLane";

import "./LearningAuthoringScreen.css";

type Stage = "loading" | "form" | "saving" | "success" | "error";

const EMPTY_BLOCK: LearningBlock = {
  mathematical_focus: "",
  learning_objective: "",
  misconception: "",
  vocabulary: [],
};

interface LearningAuthoringScreenProps {
  bookTitle: string;
  chapter: BookChapter;
  /** The next chapter still missing a learning model, for the
   * post-save "Next: Complete Chapter N+1" hand-off -- null once this
   * was the last one. Mirrors `IllustrationProductionScreen`'s own
   * `nextChapter` contract exactly. */
  nextChapter: BookChapter | null;
  /** What Continue Creating would recommend next once every chapter's
   * learning model is complete -- real text computed by the caller
   * from the same resolver `resolveNextStep()` itself uses, never
   * invented here. */
  nextOverallSuggestion: string | null;
  onClose: () => void;
  /** Called once the learning block has actually been saved, so the
   * caller can refresh the shared entity list -- the same
   * `refreshStudio()` hand-off `IllustrationProductionScreen`'s
   * `onPublished` uses. */
  onSaved: () => void;
  onContinueToChapter: (chapter: BookChapter) => void;
}

/** v5.4.0 -- "Book Creation Flow". Closes the Learning Model editing
 * gap `ProductionWorkflowCard` has declined since v5.2.0 ("No
 * Learning Model editing surface exists yet in Numeria Studio"): a
 * real write endpoint now exists
 * (`PUT /api/book-studio/scenes/{id}/learning`), so this screen is
 * the honest destination the Learning row's action can finally point
 * to. Mirrors `IllustrationProductionScreen`'s full-screen overlay
 * shape (topbar -> body -> success) so the two production screens
 * Book Studio opens feel like one family -- Brief/Generate here
 * becomes a plain form, since authoring a learning model is text
 * entry, not generation. */
export default function LearningAuthoringScreen({
  bookTitle,
  chapter,
  nextChapter,
  nextOverallSuggestion,
  onClose,
  onSaved,
  onContinueToChapter,
}: LearningAuthoringScreenProps) {
  const [stage, setStage] = useState<Stage>("loading");
  const [error, setError] = useState<string | null>(null);
  const [block, setBlock] = useState<LearningBlock>(EMPTY_BLOCK);

  const sceneId = chapter.scene.id;

  // Studio Draft Lane (Release 1): an edit draft of this scene's learning
  // block. Unchanged text never creates a draft; "Save" promotes it.
  const loadedJson = useRef<string | null>(null);
  const lane = useDraftLane<LearningBlock>({
    kind: "learning-block",
    scope: `learning-block:${sceneId}`,
    targetId: sceneId,
    enabled: stage === "form" || stage === "saving",
    title: () => `Learning block · Chapter ${chapter.number} ${chapter.title}`,
    isEmpty: (content) => JSON.stringify(content) === loadedJson.current,
  });
  const { update: updateLaneDraft, restored, ackRestored } = lane;

  useEffect(() => {
    if (stage === "form") updateLaneDraft(block);
  }, [stage, block, updateLaneDraft]);

  useEffect(() => {
    if (!restored) return;
    setBlock(restored);
    ackRestored();
  }, [restored, ackRestored]);

  useEffect(() => {
    let cancelled = false;
    setStage("loading");
    setError(null);

    getLearningBlock(sceneId)
      .then((response) => {
        if (cancelled) return;
        const loaded: LearningBlock = {
          mathematical_focus: response.mathematical_focus,
          learning_objective: response.learning_objective,
          misconception: response.misconception,
          vocabulary:
            response.vocabulary.length > 0
              ? response.vocabulary
              : [{ term: "", definition: "" }],
        };
        loadedJson.current = JSON.stringify(loaded);
        setBlock(loaded);
        setStage("form");
      })
      .catch((caught) => {
        if (cancelled) return;
        setError(
          caught instanceof Error
            ? caught.message
            : "Could not load this chapter's learning model.",
        );
        setStage("error");
      });

    return () => {
      cancelled = true;
    };
  }, [sceneId]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  function updateVocab(index: number, field: keyof LearningVocabularyEntry, value: string) {
    setBlock((current) => ({
      ...current,
      vocabulary: current.vocabulary.map((entry, i) =>
        i === index ? { ...entry, [field]: value } : entry,
      ),
    }));
  }

  function addVocabRow() {
    setBlock((current) => ({
      ...current,
      vocabulary: [...current.vocabulary, { term: "", definition: "" }],
    }));
  }

  function removeVocabRow(index: number) {
    setBlock((current) => ({
      ...current,
      vocabulary: current.vocabulary.filter((_, i) => i !== index),
    }));
  }

  async function handleSave() {
    setStage("saving");
    setError(null);
    try {
      const cleanedVocabulary = block.vocabulary.filter(
        (entry) => entry.term.trim() && entry.definition.trim(),
      );
      await lane.promote({
        ...block,
        vocabulary: cleanedVocabulary,
      });
      lane.finish();
      onSaved();
      setStage("success");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Save failed.");
      setStage("form");
    }
  }

  const canSave =
    block.mathematical_focus.trim() !== "" &&
    block.learning_objective.trim() !== "" &&
    block.misconception.trim() !== "";

  return (
    <div className="learning-screen" role="dialog" aria-modal="true">
      <div className="learning-screen-topbar">
        <div className="learning-screen-topbar-text">
          <strong>{bookTitle}</strong>
          <span>
            Chapter {chapter.number} -- {chapter.title}
          </span>
        </div>
        <button
          type="button"
          className="learning-screen-close"
          onClick={onClose}
        >
          ✕ Close
        </button>
      </div>

      <div className="learning-screen-body">
        {stage === "loading" && (
          <StatusMessage tone="info">Loading this chapter…</StatusMessage>
        )}

        {stage === "error" && (
          <StatusMessage tone="danger">
            {error ?? "Something went wrong."}
          </StatusMessage>
        )}

        {(stage === "form" || stage === "saving") && (
          <div className="learning-form">
            <h2>What This Chapter Teaches</h2>
            <p className="learning-form-intro">
              Fill in the math idea, the learning goal, and the common
              mistake this chapter corrects -- the same fields "Learning
              Readiness" checks for every chapter.
            </p>

            <DraftStatus
              lane={lane}
              onDiscard={() => {
                void lane.discard().then(() => {
                  if (loadedJson.current) setBlock(JSON.parse(loadedJson.current) as LearningBlock);
                });
              }}
            />

            {error && <StatusMessage tone="danger">{error}</StatusMessage>}

            <label className="learning-field">
              <span>The Math Idea</span>
              <input
                type="text"
                value={block.mathematical_focus}
                placeholder="e.g. Comparing measurements to detect patterns of change"
                disabled={stage === "saving"}
                onChange={(event) =>
                  setBlock((current) => ({
                    ...current,
                    mathematical_focus: event.target.value,
                  }))
                }
              />
            </label>

            <label className="learning-field">
              <span>Learning Goal</span>
              <textarea
                value={block.learning_objective}
                placeholder="e.g. Students will explain why understanding change requires comparing at least two observations."
                disabled={stage === "saving"}
                rows={3}
                onChange={(event) =>
                  setBlock((current) => ({
                    ...current,
                    learning_objective: event.target.value,
                  }))
                }
              />
            </label>

            <label className="learning-field">
              <span>Common Mistake it Corrects</span>
              <textarea
                value={block.misconception}
                placeholder="e.g. Students often think a single measurement can tell you how something is changing."
                disabled={stage === "saving"}
                rows={3}
                onChange={(event) =>
                  setBlock((current) => ({
                    ...current,
                    misconception: event.target.value,
                  }))
                }
              />
            </label>

            <div className="learning-vocab">
              <span className="learning-vocab-label">Vocabulary words</span>
              {block.vocabulary.map((entry, index) => (
                <div className="learning-vocab-row" key={index}>
                  <input
                    type="text"
                    placeholder="Term"
                    value={entry.term}
                    disabled={stage === "saving"}
                    onChange={(event) =>
                      updateVocab(index, "term", event.target.value)
                    }
                  />
                  <input
                    type="text"
                    placeholder="Definition"
                    value={entry.definition}
                    disabled={stage === "saving"}
                    onChange={(event) =>
                      updateVocab(index, "definition", event.target.value)
                    }
                  />
                  <button
                    type="button"
                    className="learning-vocab-remove"
                    disabled={stage === "saving"}
                    onClick={() => removeVocabRow(index)}
                    aria-label="Remove word"
                  >
                    ✕
                  </button>
                </div>
              ))}
              <button
                type="button"
                className="learning-vocab-add"
                disabled={stage === "saving"}
                onClick={addVocabRow}
              >
                + Add a word
              </button>
            </div>

            <div className="learning-form-actions">
              <Button requires="canon.write"
                onClick={() => void handleSave()}
                disabled={stage === "saving" || !canSave}
                title={
                  canSave
                    ? undefined
                    : "The Math Idea, Learning Goal, and Common Mistake are all required."
                }
              >
                {stage === "saving" ? "Saving…" : "Save Learning Model"}
              </Button>
            </div>
          </div>
        )}

        {stage === "success" && (
          <div className="learning-success">
            <h2>✓ Chapter {chapter.number} learning complete</h2>
            {nextChapter ? (
              <>
                <p className="learning-success-next">
                  Next: 🎓 Complete Learning for Chapter {nextChapter.number}
                </p>
                <Button onClick={() => onContinueToChapter(nextChapter)}>
                  Continue
                </Button>
              </>
            ) : nextOverallSuggestion ? (
              <>
                <p className="learning-success-next">
                  Next: {nextOverallSuggestion}
                </p>
                <Button onClick={onClose}>Continue</Button>
              </>
            ) : (
              <Button onClick={onClose}>Done</Button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
