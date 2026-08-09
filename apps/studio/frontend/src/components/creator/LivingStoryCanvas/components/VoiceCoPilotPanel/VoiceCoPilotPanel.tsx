import { useEffect, useMemo, useRef, useState } from "react";

import { generateAiDraft, getAiStatus } from "../../../../../api/ai";
import { Button, StatusMessage } from "../../../../ui";

import type {
  StorytellingMode,
  VoiceCommand,
  VoiceInsertMode,
  VoiceRecordingState,
  VoiceRefineContext,
  VoiceRefineFocus,
  VoiceRefineIdea,
  VoiceSession,
} from "../../voiceCoPilot";
import {
  CHAPTER_BREAK_MARKER,
  VOICE_REFINE_FOCUSES,
  buildAiVoiceRefineIdea,
  cleanupStorytellingTranscript,
  composeVoiceInsert,
  detectVoiceCommand,
  formatSpokenNarration,
  nextSessionLabel,
  nextVoiceSessionId,
  voiceFocusInstruction,
  voiceFocusLabel,
} from "../../voiceCoPilot";

import "./VoiceCoPilotPanel.css";

interface VoiceCoPilotPanelProps {
  manuscriptText: string;
  /** `LivingStoryCanvas`'s own `dialogueSelection` -- reused, not
   * reimplemented, per Task 5's "Cursor Awareness". `null` when the
   * manuscript has no active selection/cursor tracked. */
  cursorSelection: { start: number; end: number } | null;
  heroName: string;
  mathematicalDomain: string;
  mathematicalSymbol: string;
  targetAgeLabel: string;
  /** Task 6 -- shown verbatim, same "Grounded in: ..." convention
   * `FieldCoPilot` already uses for Title/Opening/Dialogue/Refine. */
  groundedInLabel: string;
  /** v7.1.0 -- "One Guide, Many Agents" (PRD §16). Same optional
   * specialist credit line `FieldCoPilot` gained -- "Voice Director"
   * for this panel, since Voice is its own real ladder step
   * (`characterProductionLadder.ts`) with its own specialist label in
   * `producerVoice.ts`. */
  specialistLabel?: string;
  /** Hands the composed manuscript text to the caller, which applies
   * it through the existing `applySuggestedValue()` -- Voice gets a
   * real, single undo step for free, no new undo plumbing here. */
  onInsert: (composedText: string) => void;
}

interface AiStatus {
  configured: boolean;
  reachable: boolean;
}

const STATE_LABEL: Record<VoiceRecordingState, string> = {
  ready: "🎙 Dictate Story",
  listening: "🎙 Listening…",
  paused: "🎙 Paused",
  processing: "🎙 Processing…",
  finished: "🎙 Finished",
};

function formatElapsed(totalSeconds: number): string {
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${pad(hours)}:${pad(minutes)}:${pad(seconds)}`;
}

function getRecognitionCtor(): (new () => SpeechRecognitionLike) | null {
  if (typeof window === "undefined") return null;
  return window.SpeechRecognition ?? window.webkitSpeechRecognition ?? null;
}

function buildVoiceRefineBrief(context: VoiceRefineContext, focus: VoiceRefineFocus): string {
  const parts = [
    `Rewrite this spoken story transcript. ${voiceFocusInstruction(focus)} Respond with just the rewritten text in the "summary" field.`,
    context.heroName ? `Hero: ${context.heroName}.` : "",
    context.mathematicalDomain ? `Mathematical domain: ${context.mathematicalDomain}.` : "",
    context.mathematicalSymbol ? `Hero's mathematical symbol: ${context.mathematicalSymbol}.` : "",
    context.targetAgeLabel ? `Target reader age: ${context.targetAgeLabel}.` : "",
    `Transcript to rewrite: ${context.transcriptText.trim()}`,
  ].filter(Boolean);
  return parts.join(" ");
}

/**
 * v4.4.0 -- "Voice Storytelling". A bespoke trigger + full cinematic
 * overlay, deliberately *not* built on `FieldCoPilot` -- Task 2 asks
 * for the manuscript to fade behind an immersive recording screen,
 * a different shape of UI than `FieldCoPilot`'s small anchored
 * dropdown every other Co-Pilot uses. Everything this component
 * produces (the composed insert text) still flows back through the
 * exact same `applySuggestedValue()`/undo path as every other
 * Co-Pilot, via `onInsert`.
 */
export default function VoiceCoPilotPanel({
  manuscriptText,
  cursorSelection,
  heroName,
  mathematicalDomain,
  mathematicalSymbol,
  targetAgeLabel,
  groundedInLabel,
  specialistLabel,
  onInsert,
}: VoiceCoPilotPanelProps) {
  const [open, setOpen] = useState(false);
  const [state, setState] = useState<VoiceRecordingState>("ready");
  const [mode, setMode] = useState<StorytellingMode>("storytelling");
  const [micError, setMicError] = useState("");
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [waveformLevels, setWaveformLevels] = useState<number[]>(() => Array(24).fill(4));
  const [finishedTranscript, setFinishedTranscript] = useState<string | null>(null);
  const [insertMode, setInsertMode] = useState<VoiceInsertMode>("insert");
  const [sessions, setSessions] = useState<VoiceSession[]>([]);
  const [commandFlash, setCommandFlash] = useState("");

  const [refineOpen, setRefineOpen] = useState(false);
  const [refineFocus, setRefineFocus] = useState<VoiceRefineFocus>(VOICE_REFINE_FOCUSES[0]);
  const [refineIdea, setRefineIdea] = useState<VoiceRefineIdea | null>(null);
  const [refineBusy, setRefineBusy] = useState(false);
  const [refineError, setRefineError] = useState("");
  const [aiStatus, setAiStatus] = useState<AiStatus | null>(null);

  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const audioContextRef = useRef<AudioContext | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const rafRef = useRef<number | null>(null);
  const timerRef = useRef<number | null>(null);
  const finalTranscriptRef = useRef("");
  const userStoppedRef = useRef(false);
  const stateRef = useRef<VoiceRecordingState>("ready");

  useEffect(() => {
    stateRef.current = state;
  }, [state]);

  // Task 13 -- Safety. Unmounting (e.g. the whole Living Story
  // Canvas closes) must never leave a live microphone stream open.
  useEffect(() => {
    return () => {
      userStoppedRef.current = true;
      recognitionRef.current?.stop();
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
      if (timerRef.current) window.clearInterval(timerRef.current);
      streamRef.current?.getTracks().forEach((track) => track.stop());
      audioContextRef.current?.close().catch(() => undefined);
    };
  }, []);

  function startTimer() {
    if (timerRef.current) return;
    timerRef.current = window.setInterval(() => {
      setElapsedSeconds((current) => current + 1);
    }, 1000);
  }

  function stopTimer() {
    if (timerRef.current) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  }

  function tickWaveform() {
    const analyser = analyserRef.current;
    if (!analyser) return;
    const data = new Uint8Array(analyser.frequencyBinCount);
    analyser.getByteFrequencyData(data);
    const bars = 24;
    const step = Math.max(1, Math.floor(data.length / bars));
    const levels: number[] = [];
    for (let i = 0; i < bars; i += 1) {
      levels.push(Math.max(4, Math.round(((data[i * step] ?? 0) / 255) * 32)));
    }
    setWaveformLevels(levels);
    rafRef.current = requestAnimationFrame(tickWaveform);
  }

  function setupWaveform(stream: MediaStream) {
    try {
      const AudioContextCtor =
        window.AudioContext ??
        (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
      if (!AudioContextCtor) return;
      const audioContext = new AudioContextCtor();
      const source = audioContext.createMediaStreamSource(stream);
      const analyser = audioContext.createAnalyser();
      analyser.fftSize = 64;
      source.connect(analyser);
      audioContextRef.current = audioContext;
      analyserRef.current = analyser;
      tickWaveform();
    } catch {
      // Task 11's waveform is decorative -- if Web Audio setup fails
      // for any reason, recording continues fine without it.
    }
  }

  function teardownWaveform() {
    if (rafRef.current) cancelAnimationFrame(rafRef.current);
    rafRef.current = null;
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    audioContextRef.current?.close().catch(() => undefined);
    audioContextRef.current = null;
    analyserRef.current = null;
    setWaveformLevels(Array(24).fill(4));
  }

  function flashCommand(label: string) {
    setCommandFlash(label);
    window.setTimeout(() => setCommandFlash(""), 1400);
  }

  function handleVoiceCommand(command: VoiceCommand) {
    switch (command) {
      case "new-paragraph":
        finalTranscriptRef.current = finalTranscriptRef.current
          ? `${finalTranscriptRef.current}\n\n`
          : "";
        flashCommand("New paragraph");
        break;
      case "insert-chapter-break":
        finalTranscriptRef.current = finalTranscriptRef.current
          ? `${finalTranscriptRef.current}\n\n${CHAPTER_BREAK_MARKER}\n\n`
          : `${CHAPTER_BREAK_MARKER}\n\n`;
        flashCommand("Chapter break inserted");
        break;
      case "undo-last-sentence": {
        const sentences = finalTranscriptRef.current
          .split(/(?<=[.!?])\s+/)
          .filter(Boolean);
        sentences.pop();
        finalTranscriptRef.current = sentences.join(" ");
        flashCommand("Last sentence undone");
        break;
      }
      case "pause":
        flashCommand("Pausing…");
        pauseRecording();
        break;
      case "resume":
        flashCommand("Resuming…");
        resumeRecording();
        break;
      case "stop-recording":
        flashCommand("Stopping…");
        stopRecording();
        break;
    }
  }

  async function startRecording() {
    setMicError("");

    const RecognitionCtor = getRecognitionCtor();
    if (!RecognitionCtor) {
      setMicError(
        "This browser doesn't support voice dictation. Continue writing normally.",
      );
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      setMicError(
        "Microphone access isn't available in this browser. Continue writing normally.",
      );
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      setupWaveform(stream);
    } catch {
      setMicError("Microphone access is disabled. Continue writing normally.");
      return;
    }

    const recognition = new RecognitionCtor();
    recognition.lang = "en-US";
    recognition.continuous = true;
    recognition.interimResults = true;

    finalTranscriptRef.current = "";
    userStoppedRef.current = false;

    recognition.onresult = (event) => {
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const result = event.results[i];
        if (!result.isFinal) continue;

        const text = result[0]?.transcript ?? "";
        const command = detectVoiceCommand(text);
        if (command) {
          handleVoiceCommand(command);
          continue;
        }

        finalTranscriptRef.current = finalTranscriptRef.current
          ? `${finalTranscriptRef.current} ${text.trim()}`
          : text.trim();
      }
    };

    recognition.onerror = (event) => {
      if (event.error === "not-allowed" || event.error === "service-not-allowed") {
        setMicError("Microphone access is disabled. Continue writing normally.");
        userStoppedRef.current = true;
        stopTimer();
        teardownWaveform();
        setState("ready");
      }
      // Other errors (e.g. transient "no-speech"/"network") often
      // self-recover through `onend`'s own restart below -- an
      // author mid-story shouldn't be interrupted over a blip.
    };

    recognition.onend = () => {
      if (userStoppedRef.current) return;
      if (stateRef.current === "listening") {
        try {
          recognition.start();
        } catch {
          // Already starting -- ignore.
        }
      }
    };

    recognitionRef.current = recognition;
    recognition.start();
    setState("listening");
    startTimer();
  }

  function pauseRecording() {
    userStoppedRef.current = true;
    recognitionRef.current?.stop();
    stopTimer();
    setState("paused");
  }

  function resumeRecording() {
    const recognition = recognitionRef.current;
    if (!recognition) return;
    userStoppedRef.current = false;
    try {
      recognition.start();
    } catch {
      // Already listening -- ignore.
    }
    setState("listening");
    startTimer();
  }

  function stopRecording() {
    userStoppedRef.current = true;
    recognitionRef.current?.stop();
    stopTimer();
    teardownWaveform();
    setState("processing");
    window.setTimeout(finalizeTranscript, 400);
  }

  function finalizeTranscript() {
    const raw = finalTranscriptRef.current.trim();
    const cleaned =
      mode === "storytelling"
        ? formatSpokenNarration(cleanupStorytellingTranscript(raw))
        : raw;

    setFinishedTranscript(cleaned);
    setState("finished");

    if (cleaned) {
      const session: VoiceSession = {
        id: nextVoiceSessionId(),
        label: nextSessionLabel(sessions.length),
        transcript: cleaned,
        mode,
        createdAt: Date.now(),
      };
      setSessions((current) => [session, ...current]);
    }
  }

  function closeOverlay() {
    userStoppedRef.current = true;
    recognitionRef.current?.stop();
    recognitionRef.current = null;
    stopTimer();
    teardownWaveform();
    setOpen(false);
    setState("ready");
    setFinishedTranscript(null);
    setElapsedSeconds(0);
    setMicError("");
    setRefineOpen(false);
    setRefineIdea(null);
    setInsertMode("insert");
  }

  function discardTranscript() {
    setFinishedTranscript(null);
    setState("ready");
    setElapsedSeconds(0);
    setRefineOpen(false);
    setRefineIdea(null);
  }

  function reopenSession(session: VoiceSession) {
    setFinishedTranscript(session.transcript);
    setMode(session.mode);
    setState("finished");
    setOpen(true);
  }

  function discardSession(id: string) {
    setSessions((current) => current.filter((session) => session.id !== id));
  }

  function commitInsert(chosenInsertMode: VoiceInsertMode) {
    if (finishedTranscript === null) return;
    const composed = composeVoiceInsert(
      manuscriptText,
      finishedTranscript,
      chosenInsertMode,
      cursorSelection,
    );
    onInsert(composed);
    closeOverlay();
  }

  const refineContext = useMemo<VoiceRefineContext>(
    () => ({
      heroName,
      mathematicalDomain,
      mathematicalSymbol,
      targetAgeLabel,
      transcriptText: finishedTranscript ?? "",
    }),
    [heroName, mathematicalDomain, mathematicalSymbol, targetAgeLabel, finishedTranscript],
  );

  function openRefine() {
    setRefineOpen(true);
    setRefineIdea(null);
    setRefineError("");
    getAiStatus()
      .then((result) => setAiStatus(result))
      .catch(() =>
        setAiStatus({ configured: false, reachable: false }),
      );
  }

  async function runRefine(focus: VoiceRefineFocus) {
    if (!refineContext.transcriptText.trim()) return;
    setRefineBusy(true);
    setRefineError("");
    setRefineIdea(null);

    try {
      const result = await generateAiDraft({
        entity_type: "Scene",
        brief: buildVoiceRefineBrief(refineContext, focus),
        partial: {},
      });

      const aiText =
        typeof result.draft.summary === "string" ? result.draft.summary.trim() : "";

      if (!aiText) {
        setRefineError("The AI didn't return a rewrite -- try again or pick a different focus.");
        return;
      }

      setRefineIdea(buildAiVoiceRefineIdea(aiText, refineContext, focus));
    } catch (caughtError) {
      // v4.8.3 -- surface the real error (e.g. a validation message
      // from the backend) instead of a hardcoded "unreachable" string
      // that's wrong whenever the backend *did* respond, just
      // rejected the request -- matches `StoryCoPilot.tsx`'s pattern.
      setRefineError(
        caughtError instanceof Error
          ? caughtError.message
          : "Couldn't reach the AI backend to refine this -- try again shortly.",
      );
    } finally {
      setRefineBusy(false);
    }
  }

  function useRefinedTranscript() {
    if (!refineIdea) return;
    setFinishedTranscript(refineIdea.text);
    setRefineOpen(false);
    setRefineIdea(null);
  }

  const hasSelection = Boolean(
    cursorSelection && cursorSelection.start !== cursorSelection.end,
  );
  const aiUnavailable = aiStatus !== null && !aiStatus.configured;

  return (
    <div className="voice-copilot">
      <button
        type="button"
        className={`voice-copilot-trigger voice-copilot-trigger-${state}`}
        onClick={() => {
          setOpen(true);
        }}
      >
        {STATE_LABEL[state]}
      </button>

      {open && (
        <div className="voice-copilot-overlay" role="dialog" aria-label="Dictate Story">
          <button
            type="button"
            className="voice-copilot-overlay-close"
            aria-label="Close Dictate Story"
            onClick={closeOverlay}
          >
            ×
          </button>

          {specialistLabel && (
            <p className="voice-copilot-specialist">{specialistLabel}</p>
          )}

          {groundedInLabel && (
            <p className="voice-copilot-grounding">Grounded in: {groundedInLabel}</p>
          )}

          {state === "finished" && finishedTranscript !== null ? (
            refineOpen ? (
              <div className="voice-copilot-refine">
                <p className="voice-copilot-refine-intro">Refine Voice Story</p>

                {aiUnavailable && (
                  <StatusMessage
                    tone={aiStatus?.reachable ? "info" : "warning"}
                    title={
                      aiStatus?.reachable
                        ? "Voice refinement needs the AI backend configured."
                        : "Can't reach the AI backend."
                    }
                  >
                    Like Refine Co-Pilot, Voice Refinement has no deterministic
                    fallback -- rewriting your spoken words honestly requires the
                    real AI call.
                  </StatusMessage>
                )}

                {refineError && <StatusMessage tone="danger">{refineError}</StatusMessage>}

                {refineIdea ? (
                  <>
                    <div className="voice-copilot-refine-preview-row">
                      <span className="voice-copilot-refine-label">Original</span>
                      <p className="voice-copilot-refine-value">{refineContext.transcriptText}</p>
                    </div>
                    <div className="voice-copilot-refine-preview-row">
                      <span className="voice-copilot-refine-label">
                        Refined ({refineIdea.focusLabel})
                      </span>
                      <p className="voice-copilot-refine-value voice-copilot-refine-value-new">
                        {refineIdea.text}
                      </p>
                    </div>
                    <p className="voice-copilot-refine-why">
                      <strong>Why this fits: </strong>
                      {refineIdea.reason}
                    </p>
                    <div className="voice-copilot-actions">
                      <Button variant="primary" onClick={useRefinedTranscript}>
                        Use Refined Version
                      </Button>
                      <Button variant="ghost" onClick={() => setRefineIdea(null)}>
                        Try a Different Focus
                      </Button>
                    </div>
                  </>
                ) : (
                  <>
                    <div className="voice-copilot-focus-chips">
                      {VOICE_REFINE_FOCUSES.map((focus) => (
                        <button
                          key={focus}
                          type="button"
                          className={`voice-copilot-focus-chip ${
                            focus === refineFocus ? "voice-copilot-focus-chip-active" : ""
                          }`}
                          aria-pressed={focus === refineFocus}
                          disabled={refineBusy || aiUnavailable}
                          onClick={() => setRefineFocus(focus)}
                        >
                          {voiceFocusLabel(focus)}
                        </button>
                      ))}
                    </div>
                    <div className="voice-copilot-actions">
                      <Button
                        variant="primary"
                        onClick={() => runRefine(refineFocus)}
                        disabled={refineBusy || aiUnavailable}
                      >
                        {refineBusy ? "Refining…" : "✨ Refine This"}
                      </Button>
                      <Button variant="ghost" onClick={() => setRefineOpen(false)}>
                        ← Back to Transcript
                      </Button>
                    </div>
                  </>
                )}
              </div>
            ) : (
              <div className="voice-copilot-preview">
                <p className="voice-copilot-preview-title">Voice Transcript</p>
                <p className="voice-copilot-preview-text">{finishedTranscript || "(No speech was captured.)"}</p>

                {finishedTranscript && (
                  <>
                    <label className="voice-copilot-paragraph-toggle">
                      <input
                        type="checkbox"
                        checked={insertMode === "new-paragraph"}
                        onChange={(event) =>
                          setInsertMode(event.target.checked ? "new-paragraph" : "insert")
                        }
                      />
                      Start on a new paragraph
                    </label>

                    <div className="voice-copilot-actions">
                      <Button variant="primary" onClick={() => commitInsert(insertMode)}>
                        Insert
                      </Button>
                      <Button variant="secondary" onClick={openRefine}>
                        Refine First
                      </Button>
                      <Button variant="secondary" onClick={() => commitInsert("append")}>
                        Append
                      </Button>
                      <Button
                        variant="secondary"
                        disabled={!hasSelection}
                        title={hasSelection ? undefined : "Highlight text in the manuscript first"}
                        onClick={() => commitInsert("replace-selection")}
                      >
                        Replace Selection
                      </Button>
                      <Button variant="ghost" onClick={discardTranscript}>
                        Discard
                      </Button>
                    </div>
                  </>
                )}

                {!finishedTranscript && (
                  <div className="voice-copilot-actions">
                    <Button variant="ghost" onClick={discardTranscript}>
                      Try Again
                    </Button>
                  </div>
                )}
              </div>
            )
          ) : (
            <div className="voice-copilot-stage">
              {micError ? (
                <StatusMessage tone="warning" title="Microphone access is disabled.">
                  Continue writing normally.
                  <div className="voice-copilot-actions">
                    <Button variant="secondary" onClick={startRecording}>
                      Enable microphone
                    </Button>
                  </div>
                </StatusMessage>
              ) : (
                <>
                  {state === "ready" && (
                    <div className="voice-copilot-mode-toggle" role="radiogroup" aria-label="Storytelling mode">
                      <button
                        type="button"
                        className={`voice-copilot-mode-option ${mode === "dictation" ? "voice-copilot-mode-option-active" : ""}`}
                        aria-pressed={mode === "dictation"}
                        onClick={() => setMode("dictation")}
                      >
                        Dictation
                      </button>
                      <button
                        type="button"
                        className={`voice-copilot-mode-option ${mode === "storytelling" ? "voice-copilot-mode-option-active" : ""}`}
                        aria-pressed={mode === "storytelling"}
                        onClick={() => setMode("storytelling")}
                      >
                        Storytelling
                      </button>
                    </div>
                  )}

                  <p className="voice-copilot-status-line">
                    {state === "ready" && "Tell your story naturally."}
                    {state === "listening" && `${heroName || "Your hero"} is listening...`}
                    {state === "paused" && "Paused -- resume whenever you're ready."}
                    {state === "processing" && "Processing…"}
                  </p>

                  {(state === "listening" || state === "paused") && (
                    <div className="voice-copilot-waveform" aria-hidden="true">
                      {waveformLevels.map((level, index) => (
                        <span
                          key={index}
                          className="voice-copilot-waveform-bar"
                          style={{ height: `${level}px` }}
                        />
                      ))}
                    </div>
                  )}

                  {commandFlash && <p className="voice-copilot-command-flash">{commandFlash}</p>}

                  {state !== "ready" && (
                    <p className="voice-copilot-timer">{formatElapsed(elapsedSeconds)}</p>
                  )}

                  <div className="voice-copilot-actions">
                    {state === "ready" && (
                      <Button variant="primary" onClick={startRecording}>
                        🎙 Start Recording
                      </Button>
                    )}
                    {state === "listening" && (
                      <>
                        <Button variant="secondary" onClick={pauseRecording}>
                          Pause
                        </Button>
                        <Button variant="primary" onClick={stopRecording}>
                          Stop
                        </Button>
                      </>
                    )}
                    {state === "paused" && (
                      <>
                        <Button variant="secondary" onClick={resumeRecording}>
                          Resume
                        </Button>
                        <Button variant="primary" onClick={stopRecording}>
                          Stop
                        </Button>
                      </>
                    )}
                  </div>
                </>
              )}
            </div>
          )}

          {sessions.length > 0 && state === "ready" && !micError && (
            <div className="voice-copilot-history">
              <p className="voice-copilot-history-title">Today's Voice Sessions</p>
              <ul className="voice-copilot-history-list">
                {sessions.map((session) => (
                  <li key={session.id} className="voice-copilot-history-row">
                    <button
                      type="button"
                      className="voice-copilot-history-open"
                      onClick={() => reopenSession(session)}
                    >
                      {session.label}
                    </button>
                    <button
                      type="button"
                      className="voice-copilot-history-discard"
                      aria-label={`Discard ${session.label}`}
                      onClick={() => discardSession(session.id)}
                    >
                      🗑
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
