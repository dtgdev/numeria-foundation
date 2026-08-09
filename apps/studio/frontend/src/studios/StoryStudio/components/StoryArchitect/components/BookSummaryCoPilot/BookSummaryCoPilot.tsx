import { useEffect, useRef, useState } from "react";

import { generateAiDraft, getAiStatus } from "../../../../../../api/ai";
import { Button, StatusMessage, TextArea } from "../../../../../../components/ui";
import FieldCoPilot from "../../../../../../components/creator/LivingStoryCanvas/components/FieldCoPilot/FieldCoPilot";
import type { RefineFocus } from "../../bookSummaryCoPilot";
import {
  REFINE_FOCUSES,
  buildBookSummaryCustomRefineBrief,
  buildBookSummaryGroundingLabel,
  buildBookSummaryRefineBrief,
  focusLabel,
} from "../../bookSummaryCoPilot";
import type { BookSummaryContext } from "../../bookSummaryCoPilot";

import "./BookSummaryCoPilot.css";

interface BookSummaryCoPilotProps {
  context: BookSummaryContext;
  onApply: (nextSummary: string) => void;
}

interface AiStatus {
  configured: boolean;
  reachable: boolean;
  detail: string;
}

function getRecognitionCtor(): (new () => SpeechRecognitionLike) | null {
  if (typeof window === "undefined") return null;
  return window.SpeechRecognition ?? window.webkitSpeechRecognition ?? null;
}

/** v4.11.3 -- the Book Blueprint Summary field's own small toolbar:
 * a "Refine" trigger (`FieldCoPilot` shell around a real
 * `generateAiDraft()` rewrite, grounded in Hero/Concept/Audience --
 * the same fields already visible in the "Grounded In" card) and a
 * plain dictation button. Dictation here is deliberately *not*
 * `VoiceCoPilotPanel`'s full cinematic overlay (waveform, voice
 * commands, session history, cursor-aware insert modes) -- a whole-
 * book synopsis is a single short paragraph, not a manuscript being
 * dictated over many minutes, so the honest scope is "record, show
 * me the transcript, let me choose to use it," reusing the same
 * `SpeechRecognitionLike` browser shim Voice Storytelling already
 * declared rather than inventing a second one. */
export default function BookSummaryCoPilot({ context, onApply }: BookSummaryCoPilotProps) {
  const [focus, setFocus] = useState<RefineFocus>(REFINE_FOCUSES[0]);
  const [idea, setIdea] = useState<{ text: string; label: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [aiStatus, setAiStatus] = useState<AiStatus | null>(null);
  const [editingText, setEditingText] = useState<string | null>(null);
  const [customInstruction, setCustomInstruction] = useState("");

  const [listening, setListening] = useState(false);
  const [dictationError, setDictationError] = useState("");
  const [transcript, setTranscript] = useState<string | null>(null);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const finalTextRef = useRef("");

  useEffect(() => {
    return () => {
      recognitionRef.current?.stop();
    };
  }, []);

  function ensureAiStatus() {
    if (aiStatus) return;
    getAiStatus()
      .then(setAiStatus)
      .catch(() =>
        setAiStatus({
          configured: false,
          reachable: false,
          detail: "AI refinement is unavailable.",
        }),
      );
  }

  async function refine(activeFocus: RefineFocus) {
    if (!context.summaryText.trim()) {
      setError("Write a summary first -- there's nothing to refine yet.");
      return;
    }
    setBusy(true);
    setError("");
    setIdea(null);
    try {
      const result = await generateAiDraft({
        entity_type: "Scene",
        brief: buildBookSummaryRefineBrief(activeFocus, context),
        partial: {},
      });
      const aiText =
        typeof result.draft.summary === "string" ? result.draft.summary.trim() : "";
      if (!aiText) {
        setError("The AI didn't return a rewrite -- try again or pick a different focus.");
        return;
      }
      setIdea({ text: aiText, label: focusLabel(activeFocus) });
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "Couldn't reach the AI backend to refine this -- try again shortly.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function refineCustom(instruction: string) {
    const trimmed = instruction.trim();
    if (!trimmed) return;
    if (!context.summaryText.trim()) {
      setError("Write a summary first -- there's nothing to refine yet.");
      return;
    }
    setBusy(true);
    setError("");
    setIdea(null);
    try {
      const result = await generateAiDraft({
        entity_type: "Scene",
        brief: buildBookSummaryCustomRefineBrief(trimmed, context),
        partial: {},
      });
      const aiText =
        typeof result.draft.summary === "string" ? result.draft.summary.trim() : "";
      if (!aiText) {
        setError("The AI didn't return a rewrite -- try again or adjust your instruction.");
        return;
      }
      setIdea({ text: aiText, label: `"${trimmed}"` });
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "Couldn't reach the AI backend to refine this -- try again shortly.",
      );
    } finally {
      setBusy(false);
    }
  }

  function startDictation() {
    setDictationError("");
    setTranscript(null);
    const RecognitionCtor = getRecognitionCtor();
    if (!RecognitionCtor) {
      setDictationError("This browser doesn't support voice dictation.");
      return;
    }
    const recognition = new RecognitionCtor();
    recognition.lang = "en-US";
    recognition.continuous = true;
    recognition.interimResults = false;
    finalTextRef.current = "";

    recognition.onresult = (event) => {
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const result = event.results[i];
        if (!result.isFinal) continue;
        const text = result[0]?.transcript ?? "";
        finalTextRef.current = finalTextRef.current
          ? `${finalTextRef.current} ${text.trim()}`
          : text.trim();
      }
    };
    recognition.onerror = (event) => {
      if (event.error === "not-allowed" || event.error === "service-not-allowed") {
        setDictationError("Microphone access is disabled.");
      }
      setListening(false);
    };
    recognition.onend = () => {
      setListening(false);
      setTranscript(finalTextRef.current.trim() || null);
    };

    recognitionRef.current = recognition;
    try {
      recognition.start();
      setListening(true);
    } catch {
      setDictationError("Couldn't start the microphone -- try again.");
    }
  }

  function stopDictation() {
    recognitionRef.current?.stop();
  }

  return (
    <div className="book-summary-copilot">
      <FieldCoPilot
        fieldId="book-summary"
        actionLabel="✨ Refine"
        visible
        centered
        panelAriaLabel="Refine Book Summary"
        groundedInLabel={buildBookSummaryGroundingLabel(context)}
        specialistLabel="Story Team"
        renderPanel={({ close }) => {
          ensureAiStatus();
          const aiUnavailable = aiStatus !== null && !aiStatus.configured;

          if (idea) {
            return (
              <div className="book-summary-copilot-preview">
                <p className="book-summary-copilot-preview-label">
                  Refined ({idea.label})
                </p>
                {editingText !== null ? (
                  <>
                    <TextArea
                      value={editingText}
                      rows={4}
                      onChange={(event) => setEditingText(event.target.value)}
                    />
                    <div className="book-summary-copilot-actions">
                      <Button
                        variant="primary"
                        onClick={() => {
                          onApply(editingText.trim() || idea.text);
                          setIdea(null);
                          setEditingText(null);
                          close();
                        }}
                      >
                        Use This
                      </Button>
                      <Button variant="ghost" onClick={() => setEditingText(null)}>
                        Cancel
                      </Button>
                    </div>
                  </>
                ) : (
                  <>
                    <p className="book-summary-copilot-preview-text">{idea.text}</p>
                    <div className="book-summary-copilot-actions">
                      <Button
                        variant="primary"
                        onClick={() => {
                          onApply(idea.text);
                          setIdea(null);
                          close();
                        }}
                      >
                        Use This
                      </Button>
                      <Button variant="secondary" onClick={() => setEditingText(idea.text)}>
                        Edit First
                      </Button>
                      <Button variant="ghost" onClick={() => setIdea(null)}>
                        Discard
                      </Button>
                    </div>
                  </>
                )}
              </div>
            );
          }

          return (
            <div className="book-summary-copilot-body">
              {aiUnavailable && (
                <StatusMessage tone={aiStatus?.reachable ? "warning" : "danger"}>
                  {aiStatus?.detail || "AI refinement isn't configured yet."}
                </StatusMessage>
              )}
              {error && <StatusMessage tone="danger">{error}</StatusMessage>}

              <div className="book-summary-copilot-focus-chips">
                {REFINE_FOCUSES.map((option) => (
                  <button
                    key={option}
                    type="button"
                    className={`book-summary-copilot-focus-chip ${
                      option === focus ? "book-summary-copilot-focus-chip-active" : ""
                    }`}
                    aria-pressed={option === focus}
                    disabled={busy || aiUnavailable}
                    onClick={() => setFocus(option)}
                  >
                    {focusLabel(option)}
                  </button>
                ))}
              </div>

              <Button
                variant="primary"
                onClick={() => refine(focus)}
                disabled={busy || aiUnavailable || !context.summaryText.trim()}
              >
                {busy ? "Refining…" : "✨ Refine This"}
              </Button>

              <div className="book-summary-copilot-custom">
                <p className="book-summary-copilot-custom-label">Or give your own direction</p>
                <div className="book-summary-copilot-custom-row">
                  <input
                    type="text"
                    className="book-summary-copilot-custom-input"
                    placeholder="e.g. make it more dramatic, make it sad"
                    value={customInstruction}
                    disabled={busy || aiUnavailable}
                    onChange={(event) => setCustomInstruction(event.target.value)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" && customInstruction.trim()) {
                        refineCustom(customInstruction);
                      }
                    }}
                  />
                  <Button
                    variant="secondary"
                    onClick={() => refineCustom(customInstruction)}
                    disabled={busy || aiUnavailable || !context.summaryText.trim() || !customInstruction.trim()}
                  >
                    {busy ? "Refining…" : "Apply"}
                  </Button>
                </div>
              </div>
            </div>
          );
        }}
      />

      <div className="book-summary-dictation">
        {!listening && transcript === null && (
          <Button variant="ghost" onClick={startDictation}>
            🎙 Dictate
          </Button>
        )}
        {listening && (
          <Button variant="ghost" onClick={stopDictation}>
            🎙 Listening… (stop)
          </Button>
        )}
        {dictationError && <span className="book-summary-dictation-error">{dictationError}</span>}

        {transcript !== null && (
          <div className="book-summary-dictation-preview">
            <p className="book-summary-dictation-preview-text">
              {transcript || "(No speech was captured.)"}
            </p>
            {transcript && (
              <div className="book-summary-copilot-actions">
                <Button
                  variant="primary"
                  onClick={() => {
                    onApply(transcript);
                    setTranscript(null);
                  }}
                >
                  Replace Summary
                </Button>
                <Button
                  variant="secondary"
                  onClick={() => {
                    const next = context.summaryText.trim()
                      ? `${context.summaryText.trim()} ${transcript}`
                      : transcript;
                    onApply(next);
                    setTranscript(null);
                  }}
                >
                  Append
                </Button>
              </div>
            )}
            <Button variant="ghost" onClick={() => setTranscript(null)}>
              Discard
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}
