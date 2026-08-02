import { useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties } from "react";

import type { CanonEntity } from "../../../../api";

import { getEntityAccent } from "../../../../theme/characterAccent";

import type {
  CharacterArtworkSummary,
  CharacterVoiceLineSummary,
  CharacterVoiceProfile,
  HeroMathematicalSignature,
} from "../../characterProfile";
import { readText } from "../../characterProfile";

import "./HeroIntroduction.css";

const STORAGE_KEY_PREFIX = "numeria.heroIntroSeen.";

/** v3.7.0 -- "Hero Signature Portrait System" (Task 5, "Hero
 * Introduction Animation"). Has this browser already seen the first-
 * visit introduction for this Character?
 *
 * v3.8.1 -- "Living Hero Browser Validation & Polish" (Task 3) moved
 * this from `localStorage` to `sessionStorage`. The PRD's own
 * requirement is "plays once per hero per session" -- `localStorage`
 * persisted the flag forever (every future browser session too),
 * which is stricter than what was asked for and meant there was no
 * way to see the introduction again without manually clearing
 * storage. `sessionStorage` clears when the tab/browser session
 * ends, which is exactly "once per session" with no extra code. */
export function hasSeenHeroIntroduction(characterId: string): boolean {
  try {
    return window.sessionStorage.getItem(STORAGE_KEY_PREFIX + characterId) === "1";
  } catch {
    return false;
  }
}

function markHeroIntroductionSeen(characterId: string): void {
  try {
    window.sessionStorage.setItem(STORAGE_KEY_PREFIX + characterId, "1");
  } catch {
    // Private-browsing / storage-disabled: the introduction will just
    // replay next time -- a harmless degrade, never a crash.
  }
}

/** v3.8.1 -- "Living Hero Browser Validation & Polish" (Task 3).
 * Read once per mount, not re-evaluated mid-sequence -- if the user
 * changes their OS setting while the overlay is open, the current
 * play-through finishes as it started, consistent with how this
 * setting is read everywhere else in this app. */
function prefersReducedMotion(): boolean {
  try {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch {
    return false;
  }
}

interface HeroIntroductionProps {
  character: CanonEntity;
  portraitArtwork: CharacterArtworkSummary | null;
  voiceProfile: CharacterVoiceProfile | null;
  primaryVoiceLine: CharacterVoiceLineSummary | null;
  /** v3.8.0 -- "Living Hero Experience" (Task 3, "Hero Entrance
   * Sequence"). `null` while the caller's own DNA fetch is loading or
   * when no `CharacterDna` resolves for this Character yet -- same
   * optional-until-resolved contract `HeroBanner`/`PortraitHotspots`
   * already follow. Used for two things: (1) the real short DNA
   * glyph, replacing this component's own former `readText(character,
   * "symbol", "")` read of Canon's prose `symbol` field -- the exact
   * bug fixed in HeroBanner.tsx by v3.7.2, latent here the whole
   * time since this component never went through that fix; (2) the
   * new "artifact awakens" beat's real artifact name. */
  heroMathematicalSignature: HeroMathematicalSignature | null;
  /** Called once the sequence finishes (voice line played out, or
   * fallback text was shown for a fixed beat) or the learner skips it
   * -- either way, this marks the introduction seen and hands control
   * back to the real, interactive Hero Command Deck. */
  onComplete: () => void;
}

type IntroStage =
  | "veil"
  | "welcome"
  | "narrator"
  | "materialize"
  | "artifact"
  | "speaking"
  | "done";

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
  heroMathematicalSignature,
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
  // v3.8.0 -- fixes the same "Canon's `symbol` field is prose, not a
  // glyph" bug v3.7.2 fixed in HeroBanner.tsx (see the prop doc
  // above) -- this component's own copy of the read was never
  // touched by that patch. Prefers the real short DNA glyph, falls
  // back to the raw Canon field only if it's short enough to
  // plausibly be one.
  const rawCanonSymbol = readText(character, "symbol", "");
  const mathematicalSymbol =
    heroMathematicalSignature?.mathematicalSymbol ||
    (rawCanonSymbol.length > 0 && rawCanonSymbol.length <= 20 ? rawCanonSymbol : "");
  // v3.8.1 -- "Living Hero Browser Validation & Polish". Browser
  // testing Gradient and Vector surfaced a real Canon data-quality
  // split mirroring the symbol-field bug above: most DNA records keep
  // `mathematical_artifact` as a short badge name ("The Book of
  // Mappings"), but a couple already write it as full lore prose (a
  // 190+ character paragraph for Gradient, 700+ for Vector). Rendered
  // verbatim in "Their {artifact} awakens.", that prose produced an
  // absurd run-on sentence filling the whole overlay. Same guard
  // shape as `mathematicalSymbol` above: only treat it as a
  // displayable badge when it's short enough to plausibly be one;
  // otherwise the beat is skipped entirely (see `hasArtifactBeat`
  // below), never truncated into a fragment that starts or ends
  // mid-thought.
  const rawMathematicalArtifact = heroMathematicalSignature?.mathematicalArtifact || "";
  const mathematicalArtifact =
    rawMathematicalArtifact.length > 0 && rawMathematicalArtifact.length <= 60
      ? rawMathematicalArtifact
      : "";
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
    // v3.8.1 -- "Living Hero Browser Validation & Polish" (Task 3).
    // Explicit stop, not a reliance on unmount alone: `onComplete()`
    // triggers `CharacterStudio.tsx` to stop rendering this overlay
    // on its very next render, which in practice unmounts the
    // `<audio>` element and (via the effect cleanup below) clears any
    // still-pending stage timers -- but pausing here directly means
    // voice playback stops the instant Skip is pressed, not after a
    // render cycle, and guards against a future caller that doesn't
    // unmount synchronously.
    audioRef.current?.pause();
    markHeroIntroductionSeen(character.id);
    onComplete();
  }

  useEffect(() => {
    skippedRef.current = false;
    setStage("veil");

    const timers: number[] = [];

    // v3.8.1 -- "Living Hero Browser Validation & Polish" (Task 3).
    // "Reduced-motion uses a brief fade instead of the full
    // sequence": rather than running the same ~10s, 6-beat choreography
    // with each individual animation zeroed out by CSS (which still
    // leaves the learner waiting through the full real-time length),
    // jump straight to the one stage that shows the hero's real
    // identity -- name, portrait, voice -- and hand off quickly. The
    // overlay's own veil still does a simple opacity fade (a plain
    // fade is the one motion reduced-motion guidance treats as safe);
    // nothing here introduces new motion beyond that.
    if (prefersReducedMotion()) {
      setStage("speaking");
      if (hasAudio && audioRef.current) {
        void audioRef.current.play();
      }
      if (!hasAudio) {
        timers.push(window.setTimeout(finish, 1200));
      }

      return () => {
        timers.forEach((id) => window.clearTimeout(id));
      };
    }

    // v3.8.0 -- "Living Hero Experience" (Task 3, "Hero Entrance
    // Sequence"). Adds one real beat to v3.7.1's sequence: "signature
    // artifact awakens" between the portrait materializing and the
    // hero speaking, using the real `mathematicalArtifact` DNA field
    // (skipped entirely when that field is empty -- see the render
    // below). The PRD's other named beats this Foundation can't
    // honestly deliver -- an ambient music transition (no music
    // pipeline exists for this sequence) and the hero physically
    // "turning toward" the learner (no rig/pose system to drive a
    // reorientation) -- are declined, same reasoning as v3.7.1's own
    // "Declined, with reasons" section.
    const hasArtifactBeat = Boolean(mathematicalArtifact);

    timers.push(window.setTimeout(() => setStage("welcome"), 400));
    timers.push(window.setTimeout(() => setStage("narrator"), 1900));
    timers.push(window.setTimeout(() => setStage("materialize"), 4100));

    const artifactBeatStart = 5900;
    const speakingBeatStart = hasArtifactBeat ? 7600 : artifactBeatStart;

    if (hasArtifactBeat) {
      timers.push(window.setTimeout(() => setStage("artifact"), artifactBeatStart));
    }

    timers.push(
      window.setTimeout(() => {
        setStage("speaking");
        if (hasAudio && audioRef.current) {
          void audioRef.current.play();
        }
      }, speakingBeatStart),
    );

    // If there's no real audio to wait on, the "speaking" beat still
    // gets a fixed, generous reading window for the fallback text
    // before the sequence hands off -- never an indefinite hang.
    if (!hasAudio) {
      timers.push(window.setTimeout(finish, speakingBeatStart + 3000));
    }

    return () => {
      timers.forEach((id) => window.clearTimeout(id));
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [character.id, hasAudio, mathematicalArtifact]);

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

        {(stage === "narrator" ||
          stage === "materialize" ||
          stage === "artifact" ||
          stage === "speaking") && (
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

        {/* v3.8.0 -- "Living Hero Experience" (Task 3, "Signature
         * artifact awakens"). Only rendered when a real
         * `mathematicalArtifact` DNA field resolves for this hero --
         * see `hasArtifactBeat` above for why the stage itself is
         * skipped entirely otherwise, never a fabricated line. */}
        {stage === "artifact" && mathematicalArtifact && (
          <p className="hero-intro-artifact-line">
            Their {mathematicalArtifact.toLowerCase()} awakens.
          </p>
        )}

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
