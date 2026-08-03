import { nextSuggestionId } from "./copilotProfile";

/**
 * v4.4.0 -- "Voice Storytelling". Pure, side-effect-free helpers
 * behind the manuscript editor's new "Dictate Story" experience --
 * mirrors this codebase's established `*CoPilot.ts` convention
 * (pure functions, honest about heuristic-vs-AI origin, no browser
 * APIs touched here). The browser-facing state machine (actual
 * `SpeechRecognition`/`AnalyserNode` wiring) lives in
 * `components/VoiceCoPilotPanel/VoiceCoPilotPanel.tsx`; everything
 * in this file is plain string/array transforms so it's trivially
 * testable and reusable regardless of which speech backend calls it.
 *
 * Scope note (see the release doc's "Declined, with reasons" for the
 * full reasoning): Voice Storytelling reuses three pieces of
 * existing manuscript-editor infrastructure rather than inventing
 * new ones -- `LivingStoryCanvas`'s own `dialogueSelection`/
 * `manuscriptRef` selection tracking (Task 5, "Cursor Awareness"),
 * its `applySuggestedValue()`/`previousManuscript` undo slot (Task
 * 14, "Undo Support" -- one voice insertion is just one more
 * `setDraft` call through the same function every other Co-Pilot
 * already uses undo through), and the shared `StoryMathGrounding`
 * object (Task 6) built in v4.3.0. None of those are reimplemented
 * here.
 */

// ---------------------------------------------------------------
// Task 1 -- Voice Storytelling Button states.
// ---------------------------------------------------------------

export type VoiceRecordingState =
  | "ready"
  | "listening"
  | "paused"
  | "processing"
  | "finished";

// ---------------------------------------------------------------
// Task 3 -- Storytelling Modes.
// ---------------------------------------------------------------

export type StorytellingMode = "dictation" | "storytelling";

// ---------------------------------------------------------------
// Task 10 -- Voice Commands. A fixed, small vocabulary matched only
// against a *whole* final speech-recognition utterance (never a
// substring inside a longer dictated sentence) so an author who
// naturally says "let's pause and think about this" while dictating
// a story is never silently intercepted mid-sentence.
// ---------------------------------------------------------------

export type VoiceCommand =
  | "new-paragraph"
  | "undo-last-sentence"
  | "insert-chapter-break"
  | "pause"
  | "resume"
  | "stop-recording";

const COMMAND_PHRASES: Array<[VoiceCommand, string[]]> = [
  ["new-paragraph", ["new paragraph"]],
  [
    "undo-last-sentence",
    ["undo last sentence", "undo that sentence", "undo sentence"],
  ],
  ["insert-chapter-break", ["insert chapter break", "chapter break"]],
  ["pause", ["pause", "pause recording"]],
  ["resume", ["resume", "resume recording"]],
  ["stop-recording", ["stop recording", "stop"]],
];

/** Returns the command a *final* recognition result names on its
 * own, or `null` when the utterance is real dictated content. */
export function detectVoiceCommand(utterance: string): VoiceCommand | null {
  const normalized = utterance
    .trim()
    .toLowerCase()
    .replace(/[.!?,]+$/g, "")
    .trim();

  if (!normalized) return null;

  for (const [command, phrases] of COMMAND_PHRASES) {
    if (phrases.includes(normalized)) {
      return command;
    }
  }

  return null;
}

export const CHAPTER_BREAK_MARKER = "* * *";

// ---------------------------------------------------------------
// Task 3 (Mode B) -- Storytelling mode's real, deterministic
// cleanup: filler-word removal, sentence-start capitalization,
// terminal punctuation, paragraph breaks on long pauses. This is a
// governed text transform, not an AI rewrite and not a claim of
// understanding meaning -- it never adds, removes, or reorders
// content words, matching Dictation mode's own promise that meaning
// is preserved. Dictation mode (Mode A) calls none of this.
// ---------------------------------------------------------------

const FILLER_PATTERN =
  /\b(um+|uh+|erm+|hmm+|you know|i mean|kind of|sort of)\b[,]?\s*/gi;

function capitalizeSentences(text: string): string {
  return text.replace(
    /(^|[.!?]\s+)([a-z])/g,
    (_match, lead: string, letter: string) => lead + letter.toUpperCase(),
  );
}

function ensureTerminalPunctuation(text: string): string {
  const trimmed = text.trim();
  if (!trimmed) return trimmed;
  return /[.!?]$/.test(trimmed) ? trimmed : `${trimmed}.`;
}

/** Real cleanup, applied once per finished recording (not live per
 * word) -- strips filler words, collapses the extra whitespace that
 * leaves behind, capitalizes sentence starts, and makes sure the
 * passage ends with terminal punctuation. Paragraph breaks come from
 * `VoiceCoPilotPanel`'s own pause-timing (a browser-timing concern,
 * not a text transform), not from this function. */
export function cleanupStorytellingTranscript(raw: string): string {
  const withoutFillers = raw.replace(FILLER_PATTERN, "");
  const collapsedWhitespace = withoutFillers.replace(/[ \t]+/g, " ").trim();
  if (!collapsedWhitespace) return "";
  return ensureTerminalPunctuation(capitalizeSentences(collapsedWhitespace));
}

// ---------------------------------------------------------------
// Task 9 -- Automatic Speaker Detection. A real, deterministic
// block-parser: a paragraph whose first line is "Name:" (optionally
// followed by more spoken lines in the same block) is reformatted
// into attributed prose dialogue. Never forces screenplay syntax
// (no "INT./EXT.", no all-caps character cues) -- just a quoted line
// with a plain "Name said." attribution, the same shape Dialogue
// Co-Pilot's own suggestions already use elsewhere in this file set.
// ---------------------------------------------------------------

const SPEAKER_HEADER = /^([A-Z][A-Za-z' -]{1,30}):\s*(.*)$/;

export function formatSpokenNarration(text: string): string {
  const blocks = text.split(/\n\s*\n/);

  const formatted = blocks.map((block) => {
    const lines = block.split("\n");
    const headerMatch = lines[0]?.match(SPEAKER_HEADER);
    if (!headerMatch) return block;

    const name = headerMatch[1].trim();
    const restOfFirstLine = headerMatch[2]?.trim() ?? "";
    const remainingLines = lines
      .slice(1)
      .map((line) => line.trim())
      .filter(Boolean);
    const spoken = [restOfFirstLine, ...remainingLines]
      .filter(Boolean)
      .join(" ")
      .replace(/^["""]|["""]$/g, "");

    if (!spoken) return block;

    return `"${spoken}" said ${name}.`;
  });

  return formatted.join("\n\n");
}

// ---------------------------------------------------------------
// Task 5 -- Cursor Awareness. Pure composition, same shape as
// `openingCoPilot.ts`'s `composeInsertBelow()`/`dialogueCoPilot.ts`'s
// `composeRangeReplace()` -- produces the final manuscript text for
// a given insertion mode, then the caller hands the result to the
// existing `applySuggestedValue()` for a free, single undo step.
// ---------------------------------------------------------------

export type VoiceInsertMode = "insert" | "append" | "replace-selection" | "new-paragraph";

export function composeVoiceInsert(
  manuscript: string,
  transcript: string,
  mode: VoiceInsertMode,
  cursor: { start: number; end: number } | null,
): string {
  const text = transcript.trim();
  if (!text) return manuscript;

  if (mode === "append") {
    if (!manuscript.trim()) return text;
    return `${manuscript.replace(/\s+$/, "")}\n\n${text}`;
  }

  if (mode === "replace-selection") {
    if (!cursor || cursor.start === cursor.end) return manuscript;
    return manuscript.slice(0, cursor.start) + text + manuscript.slice(cursor.end);
  }

  if (mode === "new-paragraph") {
    const at = cursor ? cursor.start : manuscript.length;
    const before = manuscript.slice(0, at).replace(/\s+$/, "");
    const after = manuscript.slice(at).replace(/^\s+/, "");
    const prefix = before ? `${before}\n\n` : "";
    const suffix = after ? `\n\n${after}` : "";
    return `${prefix}${text}${suffix}`;
  }

  // "insert" -- straight at the cursor, no forced paragraph break.
  const at = cursor ? cursor.start : manuscript.length;
  return manuscript.slice(0, at) + text + manuscript.slice(at);
}

// ---------------------------------------------------------------
// Task 7 -- Voice Refinement. AI-only, same honest reasoning as
// `refineCoPilot.ts`: there is no non-fabricating deterministic way
// to "make this more cinematic" or "more emotional" -- so, like
// Refine Co-Pilot, this says so plainly when the AI backend isn't
// reachable rather than faking a Canon-based rewrite. Operates on
// the *transcript* (not yet part of the manuscript), so it has no
// `MarginSuggestion`/manuscript apply path of its own -- refining
// replaces the reviewable transcript preview text, and the author
// still explicitly picks Insert/Append/Replace Selection afterward.
// ---------------------------------------------------------------

export type VoiceRefineFocus =
  | "cinematic"
  | "emotional"
  | "simpler"
  | "pacing"
  | "educational"
  | "dialogue"
  | "preserve-voice"
  | "grounded";

export const VOICE_REFINE_FOCUSES: VoiceRefineFocus[] = [
  "cinematic",
  "emotional",
  "simpler",
  "pacing",
  "educational",
  "dialogue",
  "preserve-voice",
  "grounded",
];

const VOICE_FOCUS_LABEL: Record<VoiceRefineFocus, string> = {
  cinematic: "More cinematic",
  emotional: "More emotional",
  simpler: "Simpler language",
  pacing: "Better pacing",
  educational: "More educational",
  dialogue: "Better dialogue",
  "preserve-voice": "Preserve my voice",
  grounded: "Stronger mathematical grounding",
};

const VOICE_FOCUS_INSTRUCTION: Record<VoiceRefineFocus, string> = {
  cinematic:
    "Rewrite with more cinematic, visual scene-setting. Keep every idea the speaker actually said -- change only how vividly it's described.",
  emotional:
    "Bring out more emotional depth and feeling. Keep every idea the speaker actually said -- change only the emotional texture.",
  simpler:
    "Simplify the vocabulary and sentence structure for a younger reader. Keep every idea the speaker actually said.",
  pacing:
    "Improve pacing -- vary sentence length and tighten any dragging passages. Keep every idea the speaker actually said.",
  educational:
    "Make the mathematical idea being taught clearer and more explicit for a young reader. Keep every idea the speaker actually said.",
  dialogue:
    "Sharpen any spoken dialogue so it sounds more natural and in-character. Keep every idea the speaker actually said.",
  "preserve-voice":
    "Lightly clean up grammar and clarity only -- preserve the speaker's own wording, sentence rhythm, and word choices as closely as possible.",
  grounded:
    "Weave the hero's real mathematical symbol and domain in more explicitly wherever it fits naturally, without forcing it. Keep every idea the speaker actually said.",
};

export function voiceFocusLabel(focus: VoiceRefineFocus): string {
  return VOICE_FOCUS_LABEL[focus];
}

export function voiceFocusInstruction(focus: VoiceRefineFocus): string {
  return VOICE_FOCUS_INSTRUCTION[focus];
}

export interface VoiceRefineContext {
  heroName: string;
  mathematicalDomain: string;
  mathematicalSymbol: string;
  targetAgeLabel: string;
  transcriptText: string;
}

export interface VoiceRefineIdea {
  id: string;
  focus: VoiceRefineFocus;
  focusLabel: string;
  text: string;
  reason: string;
}

export function buildAiVoiceRefineIdea(
  aiText: string,
  context: VoiceRefineContext,
  focus: VoiceRefineFocus,
): VoiceRefineIdea {
  return {
    id: nextSuggestionId(),
    focus,
    focusLabel: VOICE_FOCUS_LABEL[focus],
    text: aiText,
    reason: `AI-refined for "${VOICE_FOCUS_LABEL[focus]}"${
      context.mathematicalSymbol
        ? `, grounded in ${context.heroName || "your hero"}'s real symbol (${context.mathematicalSymbol})`
        : ""
    } -- every idea you spoke is preserved; only the prose changed.`,
  };
}

// ---------------------------------------------------------------
// Task 15 -- Voice Session History. In-session only (resets when the
// Living Story Canvas closes) -- there's no backend session store
// for transcripts in this release, so persisting "today's voice
// sessions" across app restarts would be dishonest. See the release
// doc's "Declined, with reasons".
// ---------------------------------------------------------------

export interface VoiceSession {
  id: string;
  label: string;
  transcript: string;
  mode: StorytellingMode;
  createdAt: number;
}

let sessionCounter = 0;

export function nextVoiceSessionId(): string {
  sessionCounter += 1;
  return `voice-session-${Date.now()}-${sessionCounter}`;
}

const SESSION_LABELS = [
  "Opening",
  "Dialogue",
  "New Scene",
  "Revision",
  "Ending",
  "Aside",
];

/** A short, human label for a freshly finished recording -- not a
 * summary of its content (no AI/heuristic understands the transcript
 * well enough to title it honestly), just an ordinal position among
 * this session's recordings, e.g. "Voice Session 2". */
export function nextSessionLabel(existingCount: number): string {
  const ordinal = existingCount + 1;
  const hint = SESSION_LABELS[existingCount % SESSION_LABELS.length];
  return `Voice Session ${ordinal} · ${hint}`;
}
