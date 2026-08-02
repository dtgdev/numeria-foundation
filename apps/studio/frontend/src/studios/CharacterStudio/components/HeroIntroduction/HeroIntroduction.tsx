import { useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties } from "react";

import type { CanonEntity } from "../../../../api";

import { getEntityAccent } from "../../../../theme/characterAccent";

import type {
  CharacterArtworkSummary,
  CharacterVoiceLineSummary,
  CharacterVoiceProfile,
} from "../../characterProfile";
import { readText } from "../../characterProfile";

import "./HeroIntroduction.css";

const STORAGE_KEY_PREFIX = "numeria.heroIntroSeen.";

/** v3.7.0 -- "Hero Signature Portrait System" (Task 5, "Hero
 * Introduction Animation"). Has this browser already seen the first-
 * visit introduction for this Character? Real per-character
 * persistence (`localStorage`, the same mechanism `CharacterStudio.
 * tsx`'s own navigation state and `FocusCosmosShell.tsx` already use
 * in this app), not a session flag that would replay on every
 * reload. */
export function hasSeenHeroIntroduction(characterId: string): boolean {
  try {
    return window.localStorage.getItem(STORAGE_KEY_PREFIX + characterId) === "1";
  } catch {
    return false;
  }
}

function markHeroIntroductionSeen(characterId: string): void {
  try {
    window.localStorage.setItem(STORAGE_KEY_PREFIX + characterId, "1");
  } catch {
    // Private-browsing / storage-disabled: the introduction will just
    // replay next time -- a harmless degrade, never a crash.
  }
}

interface HeroIntroductionProps {
  character: CanonEntity;
  portraitArtwork: CharacterArtworkSummary | null;
  voiceProfile: CharacterVoiceProfile | null;
  primaryVoiceLine: CharacterVoiceLineSummary | null;
  /** Called once the sequence finishes (voice line played out, or
   * fallback text was shown for a fixed beat) or the learner skips it
   * -- either way, this marks the introduction seen and hands control
   * back to the real, interactive Hero Command Deck. */
  onComplete: () => void;
}

type IntroStage = "veil" | "welcome" | "narrator" | "materialize" | "speaking" | "done";

/** v3.7.0 -- "Hero Signature Portrait System" (Task 5). A real,
 * staged first-visit sequence built entirely from Canon fields this
 * app already resolves (name, role, signature quote, portrait,
 * primary voice line) -- never a fabricated narrator voice track:
 * this Foundation has a real Character-voice pipeline
 * (`numeria_forge.generation`/OpenAI TTS) but no *narrator* voice
 * actor or narration-generation pipeline exists, so the "narrator
 * speaks" beat is a real, on-screen animated caption (the same
 * honest "real motion, real text, no invented audio" choice
 * `HeroBanner`'s own voice-line fallback text already makes) rather
 * than synthesized narration audio. Once the caption beat completes,
 * the portrait materializes and the hero's own *existing* primary
 * voice line plays for real (reusing the same `<audio>` mechanism
 * `HeroBanner` uses) -- that part is real audio, not narration. */
export default function HeroIntroduction({
  character,
  portraitArtwork,
  voiceProfile,
  primaryVoiceLine,
  onComplete,
}: HeroIntroductionProps) {
  const [stage, setStage] = useState<IntroStage>("veil");
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const skippedRef = useRef(false);

  const role = readText(character, "role", "Canon Hero");
  const signatureQuote = readText(
    character,
    "signature_quote",
    "Every mathematical idea holds a story waiting to be discovered.",
  );
  const mathematicalSymbol = readText(character, "symbol", "");
  const portraitPath =
    (portraitArtwork && portraitArtwork.imagePath) ||
    readText(character, "portrait_path", "");

  const accent = getEntityAccent(character);
  const accentStyle = { "--character-accent": accent } as CSSProperties;

  const hasAudio = Boolean(primaryVoiceLine?.audioPath);
  const voiceFallbackText =
    primaryVoiceLine?.fallbackText || voiceProfile?.signatureLine || "";

  // v3.7.1 -- "Hero Signature Portrait Experience" (Task 4, "Hero
  // Entrance Animation"). A short, fixed "Welcome, explorer." beat
  // ahead of the existing per-character narrator line -- the PRD's
  // own example greeting, addressed to the learner rather than
  // naming the hero (that's still `narratorLine`'s job, unchanged).
  // Real animated on-screen text, the same honest substitute for a
  // narrator voice track this release's docs already explain for the
  // beat that follows it.
  const welcomeLine = "Welcome, explorer.";

  const narratorLine = useMemo(
    () => `Meet ${character.name}, ${role}...`,
    [character.name, role],
  );

  function finish() {
    if (skippedRef.current) return;
    skippedRef.current = true;
    markHeroIntroductionSeen(character.id);
    onComplete();
  }

  useEffect(() => {
    skippedRef.current = false;
    setStage("veil");

    const timers: number[] = [];
    timers.push(window.setTimeout(() => setStage("welcome"), 400));
    timers.push(window.setTimeout(() => setStage("narrator"), 1900));
    timers.push(window.setTimeout(() => setStage("materialize"), 4100));
    timers.push(
      window.setTimeout(() => {
        setStage("speaking");
        if (hasAudio && audioRef.current) {
          void audioRef.current.play();
        }
      }, 5900),
    );

    // If there's no real audio to wait on, the "speaking" beat still
    // gets a fixed, generous reading window for the fallback text
    // before the sequence hands off -- never an indefinite hang.
    if (!hasAudio) {
      timers.push(window.setTimeout(finish, 8900));
    }

    return () => {
      timers.forEach((id) => window.clearTimeout(id));
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [character.id, hasAudio]);

  return (
    <div
      className={`hero-intro-overlay hero-intro-stage-${stage}`}
      style={accentStyle}
      role="dialog"
      aria-label={`${character.name} introduction`}
    >
      <div className="hero-intro-veil" />

      <button type="button" className="hero-intro-skip" onClick={finish}>
        Skip Introduction
      </button>

      <div className="hero-intro-content">
        {stage === "welcome" && (
          <p className="hero-intro-welcome-line">{welcomeLine}</p>
        )}

        {(stage === "narrator" || stage === "materialize" || stage === "speaking") && (
          <p className="hero-intro-narrator-line">{narratorLine}</p>
        )}

        <div className="hero-intro-portrait-frame">
          {portraitPath ? (
            <img
              className="hero-intro-portrait-image"
              src={portraitPath}
              alt={`${character.name} portrait`}
            />
          ) : (
            mathematicalSymbol && (
              <span className="hero-intro-portrait-symbol" aria-hidden="true">
                {mathematicalSymbol}
              </span>
            )
          )}

          {mathematicalSymbol && (
            <span className="hero-intro-symbol-glow" aria-hidden="true">
              {mathematicalSymbol}
            </span>
          )}
        </div>

        {stage === "speaking" && (
          <div className="hero-intro-voice">
            <p className="hero-intro-quote">"{signatureQuote}"</p>

            {voiceFallbackText && (
              <p className="hero-intro-fallback">"{voiceFallbackText}"</p>
            )}
          </div>
        )}

        {hasAudio && (
          <audio
            ref={audioRef}
            src={primaryVoiceLine?.audioPath}
            preload="none"
            onEnded={finish}
          />
        )}
      </div>
    </div>
  );
}
