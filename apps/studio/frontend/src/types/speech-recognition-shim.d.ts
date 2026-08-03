/**
 * v4.4.0 -- "Voice Storytelling". Narrow ambient shim for the Web
 * Speech API's `SpeechRecognition` interface.
 *
 * This repo's `lib: ["ES2023", "DOM"]` already includes the standard
 * Web Audio (`AudioContext`, `AnalyserNode`) and Media Capture
 * (`navigator.mediaDevices.getUserMedia`) types Voice Storytelling's
 * waveform (Task 11) and mic-permission handling (Task 13) use --
 * those need no shim. `SpeechRecognition` itself, however, is still a
 * non-standard/vendor-prefixed API (`webkitSpeechRecognition` in
 * every browser that ships it today) that TypeScript's own DOM lib
 * doesn't declare, so real dictation (Task 1) needs its own minimal
 * type here -- just the handful of members `VoiceCoPilotPanel.tsx`
 * actually calls, not the full spec surface.
 */

interface SpeechRecognitionResultLike {
  readonly [index: number]: { transcript: string; confidence: number };
  readonly length: number;
  readonly isFinal: boolean;
}

interface SpeechRecognitionResultListLike {
  readonly [index: number]: SpeechRecognitionResultLike;
  readonly length: number;
}

interface SpeechRecognitionEventLike extends Event {
  readonly resultIndex: number;
  readonly results: SpeechRecognitionResultListLike;
}

interface SpeechRecognitionErrorEventLike extends Event {
  readonly error: string;
}

interface SpeechRecognitionLike extends EventTarget {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEventLike) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}

interface Window {
  SpeechRecognition?: new () => SpeechRecognitionLike;
  webkitSpeechRecognition?: new () => SpeechRecognitionLike;
}
