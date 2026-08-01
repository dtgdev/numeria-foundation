import { useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties } from "react";

import type { CanonEntity } from "../../../../api";

import { Button, GeometricAvatar, Icon, ProgressRing } from "../../../../components/ui";

import { useCountUp } from "../../../../hooks";

import { getEntityAccent } from "../../../../theme/characterAccent";
import { hashToIndex } from "../../../../theme/colorHash";

import type {
  CharacterArtworkSummary,
  CharacterVoiceLineSummary,
  CharacterVoiceProfile,
  CompletenessResult,
  PowerSummary,
  PrimaryBook,
} from "../../characterProfile";
import { readText } from "../../characterProfile";

import "./HeroBanner.css";

interface HeroBannerProps {
  character: CanonEntity;
  completeness: CompletenessResult;
  powerSummary: PowerSummary;
  canonRelationshipCount: number;
  storyCount: number;
  lessonCount: number;
  artworkCount: number;
  animationCompleteness: CompletenessResult;
  primaryBook: PrimaryBook | null;
  portraitArtwork: CharacterArtworkSummary | null;
  voiceProfile: CharacterVoiceProfile | null;
  primaryVoiceLine: CharacterVoiceLineSummary | null;
  onAddRelationship: () => void;
  onForgeHero: () => void;
  /** v0.62.0 -- "Living Galaxy". Called every time the "Hear {name}"
   * control is actually triggered (audio playback or a text-fallback
   * reveal alike), so the Relationship Galaxy can play its own
   * ripple in response -- the two surfaces reacting to one moment
   * instead of two disconnected widgets. Optional so HeroBanner keeps
   * working standalone (tests, future reuse) without a Galaxy nearby
   * to notify. */
  onVoiceLineTriggered?: () => void;
}

interface AtmosphereParticle {
  left: number;
  top: number;
  size: number;
  delay: number;
  duration: number;
}

/** v1.24.0 -- "Hero Command Deck". A deterministic scatter of small
 * accent-tinted dots behind the portrait, giving each hero its own
 * quiet "atmosphere" (the vision doc's per-character cinematic
 * background) without authoring any bespoke per-character art --
 * same seeded-hash technique `theme/characterAccent.ts` already uses
 * for accent colors, reused here for placement so the same character
 * always gets the same scatter. Purely decorative: no data is implied
 * by a particle's position, only by its presence (accent color, which
 * is real). */
function buildAtmosphereParticles(seed: string, count: number): AtmosphereParticle[] {
  const particles: AtmosphereParticle[] = [];

  for (let i = 0; i < count; i += 1) {
    const key = `${seed}-particle-${i}`;
    particles.push({
      left: hashToIndex(`${key}-x`, 100),
      top: hashToIndex(`${key}-y`, 100),
      size: 2 + (hashToIndex(`${key}-s`, 4) as number),
      delay: hashToIndex(`${key}-d`, 60) / 10,
      duration: 8 + hashToIndex(`${key}-t`, 10),
    });
  }

  return particles;
}

/**
 * v0.53.2 -- "the dream UI". A ground-up rebuild of the Hero on the
 * new Living White / Canon Blue / Delta Silver palette: a light,
 * soft-glow card instead of the v0.51-v0.53.0 dark gradient banner,
 * a centered name -> quote -> portrait -> tag-row column instead of
 * a two-column split, and a 2x3 stat grid (Power, Stories, Lessons,
 * Relationships, Artwork, Animation) replacing the old 5-stat row.
 * "Character Bonds" is no longer one of the six tiles (the dream UI
 * mockup only names six) -- that content hasn't disappeared, it's
 * still a full Card of its own further down the page
 * (`#character-bonds`), just no longer duplicated as a Hero stat.
 *
 * v0.55 -- "Hero: Character color". The glow, the portrait-pending
 * gradient, and the stat-tile hover highlight all derive from this
 * character's own generated accent (theme/characterAccent.ts) via a
 * `--character-accent` custom property on the root section, instead
 * of the fixed Canon-Blue/Limit-Violet/Aurora-Cyan brand colors the
 * v0.53.2 build hardcoded.
 *
 * v0.56 -- "Progress: never blue, completion is emotional." The
 * authored-count badge reverted off the character accent onto the
 * 5-tone Progress palette: fully authored -> success (Probability
 * Emerald), zero authored -> error (Soft Crimson), partial ->
 * warning (Integral Gold). Hero itself is still character-colored --
 * only the thing that's literally labeled "Progress" moved back to
 * emotional/semantic tones.
 *
 * v0.61.0 -- "Character Voice Canon". A small, quiet "Hear {name}"
 * control beneath the signature quote -- real `<audio>` playback if
 * an approved, line-slotted VoiceLine has an `audio_path`; otherwise
 * a click reveals the character's fallback text (the VoiceLine's own
 * `fallback_text`, or the `voice.signature_line` if no VoiceLine
 * record exists yet) in place, rather than silently doing nothing.
 * Unlike the Artwork Gallery stat (which always renders, even at
 * zero records), this control doesn't render at all for a character
 * with no voice content of any kind -- there's nothing honest to
 * show yet, not even a pending state.
 */
export default function HeroBanner({
  character,
  completeness,
  powerSummary,
  canonRelationshipCount,
  storyCount,
  lessonCount,
  artworkCount,
  animationCompleteness,
  primaryBook,
  portraitArtwork,
  voiceProfile,
  primaryVoiceLine,
  onAddRelationship,
  onForgeHero,
  onVoiceLineTriggered,
}: HeroBannerProps) {
  // v0.60 -- "Statistics count up from zero." One useCountUp per
  // numeric tile; this component remounts per character (see the
  // `key={character.id}` at its call site), so every reveal counts
  // up fresh rather than only doing so once.
  const storyCountDisplay = useCountUp(storyCount);
  const lessonCountDisplay = useCountUp(lessonCount);
  const relationshipCountDisplay = useCountUp(canonRelationshipCount);
  const artworkCountDisplay = useCountUp(artworkCount);
  const animationAuthoredDisplay = useCountUp(
    animationCompleteness.authoredCount,
  );

  const role = readText(character, "role", "Canon Hero");

  const nickname = readText(character, "nickname", "");

  const summary = readText(
    character,
    "summary",
    "This hero's canonical story is still being written.",
  );

  const signatureQuote = readText(
    character,
    "signature_quote",
    "Every mathematical idea holds a story waiting to be discovered.",
  );

  const colorTheme = readText(
    character,
    "color_theme",
    "Canon Blue and Delta Silver",
  );

  const portraitPath =
    (portraitArtwork && portraitArtwork.imagePath) ||
    readText(character, "portrait_path", "");

  // v0.61.0 -- "Character Voice Canon". `hasAudio` gates real
  // `<audio>` playback; otherwise the control's fallback text is the
  // VoiceLine's own `fallback_text` if one exists, or the raw
  // `voice.signature_line` if only the Character's `voice:` block
  // has been authored (no VoiceLine record yet). `hasVoiceContent`
  // being false hides the control entirely -- there's nothing
  // honest to surface.
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [voiceRevealed, setVoiceRevealed] = useState(false);

  const hasAudio = Boolean(primaryVoiceLine?.audioPath);
  const voiceFallbackText =
    primaryVoiceLine?.fallbackText || voiceProfile?.signatureLine || "";
  const hasVoiceContent = hasAudio || Boolean(voiceFallbackText);

  // v1.24.0 -- "Cinematic Voice Control". `isSpeaking` mirrors the
  // real `<audio>` element's own play/pause/ended state (not a timer,
  // not assumed) -- it drives the waveform bars and the subtitle
  // reveal, so both only ever show while audio is actually playing.
  const [isSpeaking, setIsSpeaking] = useState(false);

  useEffect(() => {
    setIsSpeaking(false);
  }, [character.id]);

  function handleHear() {
    onVoiceLineTriggered?.();

    if (hasAudio && audioRef.current) {
      audioRef.current.currentTime = 0;
      void audioRef.current.play();
      return;
    }

    setVoiceRevealed((previous) => !previous);
  }

  const { authoredCount, totalCount } = completeness;

  const accent = getEntityAccent(character);
  const accentStyle = {
    "--character-accent": accent,
  } as CSSProperties;

  // v1.24.0 -- "Cinematic atmosphere." A small, deterministic dot
  // scatter behind the portrait viewport, seeded by this character's
  // own id so it's stable across renders/sessions without storing
  // anything -- see `buildAtmosphereParticles()` above.
  const atmosphereParticles = useMemo(
    () => buildAtmosphereParticles(character.id, 14),
    [character.id],
  );

  return (
    <section className="hero-forge-banner numeria-fade-in" style={accentStyle}>
      <div className="hero-forge-glow" aria-hidden="true" />

      <span
        className="hero-forge-completeness"
        title={
          authoredCount === totalCount
            ? "Every profile field is authored."
            : `Missing: ${completeness.fields
                .filter((field) => !field.present)
                .map((field) => field.label)
                .join(", ")}`
        }
      >
        {/* v1.24.0 -- "Living Canon Ring". Replaces the plain "N/8
         * authored" badge with an animated ring reading the same
         * real fraction -- the vision doc's "instead of '6/8', show
         * an animated progress ring." The exact text stays inside
         * it, unchanged, just re-presented. */}
        <ProgressRing
          value={totalCount === 0 ? 0 : authoredCount / totalCount}
          size={48}
          accent={accent}
        >
          {authoredCount}/{totalCount}
        </ProgressRing>
      </span>

      <div className="hero-forge-identity">
        <p className="hero-forge-eyebrow">Hero Command Deck</p>

        <h2>{character.name}</h2>

        {nickname && (
          <p className="hero-forge-nickname">“{nickname}”</p>
        )}

        <blockquote>“{signatureQuote}”</blockquote>

        {hasVoiceContent && (
          <div className="hero-forge-hear">
            {/* v1.24.0 -- "Cinematic Voice Control". The pill itself
             * now doubles as a small dark instrument (same treatment
             * as the portrait viewport below) with animated waveform
             * bars driven by `isSpeaking` -- the real `<audio>`
             * element's own play/pause/ended state, not a fabricated
             * timer or a fake amplitude reading. */}
            <button
              type="button"
              className={[
                "hero-forge-hear-control",
                isSpeaking ? "hero-forge-hear-control-speaking" : "",
              ]
                .filter(Boolean)
                .join(" ")}
              onClick={handleHear}
              aria-expanded={hasAudio ? undefined : voiceRevealed}
            >
              <Icon name="play" size={10} />
              Hear {character.name}

              {hasAudio && (
                <span className="hero-forge-hear-waveform" aria-hidden="true">
                  {Array.from({ length: 5 }).map((_, index) => (
                    <span
                      key={index}
                      className="hero-forge-hear-waveform-bar"
                      style={{ "--bar-index": index } as CSSProperties}
                    />
                  ))}
                </span>
              )}
            </button>

            {((!hasAudio && voiceRevealed) || (hasAudio && isSpeaking)) &&
              voiceFallbackText && (
                <p className="hero-forge-hear-fallback">
                  “{voiceFallbackText}”
                </p>
              )}

            {hasAudio && (
              <audio
                ref={audioRef}
                src={primaryVoiceLine?.audioPath}
                preload="none"
                onPlay={() => setIsSpeaking(true)}
                onPause={() => setIsSpeaking(false)}
                onEnded={() => setIsSpeaking(false)}
              />
            )}
          </div>
        )}
      </div>

      {/* v1.24.0 -- "Cinematic Portrait Viewport". The vision doc's
       * "the portrait becomes the focal point, not a small
       * placeholder" -- a dark, atmosphere-tinted instrument (the
       * same deliberate dark-surface language `RelationshipGraph`
       * already established as the app's one other cinematic
       * viewport) surrounding a larger portrait, instead of a small
       * circle floating loose on the light card. The orbit rings and
       * the "Portrait Coming Soon" pending state are unchanged in
       * substance, only restyled to read against the dark backdrop. */}
      <div className="hero-forge-viewport">
        <div className="hero-forge-atmosphere" aria-hidden="true">
          {atmosphereParticles.map((particle, index) => (
            <span
              key={index}
              className="hero-forge-atmosphere-dot"
              style={{
                left: `${particle.left}%`,
                top: `${particle.top}%`,
                width: particle.size,
                height: particle.size,
                animationDelay: `${particle.delay}s`,
                animationDuration: `${particle.duration}s`,
              }}
            />
          ))}
        </div>

        <div className="hero-forge-portrait-frame">
          <span className="hero-forge-portrait-orbit hero-forge-orbit-one" />
          <span className="hero-forge-portrait-orbit hero-forge-orbit-two" />

          {portraitPath ? (
            <img
              className="hero-forge-portrait-image hero-forge-portrait-breathing"
              src={portraitPath}
              alt={`${character.name} portrait`}
            />
          ) : (
            // v0.52.1 -- a deliberate "Portrait Pending" card, not a
            // silent initials fallback: no real character has an
            // approved portrait image yet, so this is the *normal*
            // state today, not a degraded one.
            //
            // v0.57 -- replaced the initials + status/records readout
            // with a quieter, more premium placeholder per feedback
            // that it was "the only part that feels unfinished": a
            // silhouette icon on the soft character-accent gradient
            // and one small caption, not a block of pipeline status
            // text nobody asked to read.
            <div
              className="hero-forge-portrait-pending"
              aria-label={`${character.name} portrait pending`}
            >
              <GeometricAvatar
                size={56}
                accent={accent}
                className="hero-forge-portrait-pending-icon"
              />

              <p className="hero-forge-portrait-pending-label">
                Portrait
                <br />
                Coming Soon
              </p>

              {portraitArtwork && (
                <p className="hero-forge-portrait-pending-meta">
                  Approved -- art pending
                </p>
              )}
            </div>
          )}
        </div>
      </div>

      <p className="hero-forge-color-theme">{colorTheme}</p>

      <div className="hero-forge-tags">
        <span>{role}</span>
        <span className="hero-forge-tag-dot" aria-hidden="true" />
        <span>Living Canon</span>

        {primaryBook && (
          <>
            <span className="hero-forge-tag-dot" aria-hidden="true" />
            <span>Book {primaryBook.roman}</span>
          </>
        )}
      </div>

      <p className="hero-forge-summary">{summary}</p>

      <div className="hero-forge-actions">
        <Button onClick={onAddRelationship}>
          + Forge Relationship
        </Button>

        <Button variant="secondary" onClick={onForgeHero}>
          <Icon name="sparkle" size={15} />
          Forge Another Hero
        </Button>
      </div>

      <div className="hero-forge-stats">
        <a className="hero-forge-stat" href="#character-power">
          <span>Power</span>
          <strong className="hero-forge-stat-text">
            {powerSummary.headline}
          </strong>
        </a>

        <a className="hero-forge-stat" href="#character-story-participation">
          <span>Stories</span>
          <strong>{storyCountDisplay}</strong>
        </a>

        <a className="hero-forge-stat" href="#character-lesson-participation">
          <span>Lessons</span>
          <strong>{lessonCountDisplay}</strong>
        </a>

        <a
          className="hero-forge-stat"
          href="#character-relationship-galaxy"
        >
          <span>Relationships</span>
          <strong>{relationshipCountDisplay}</strong>
        </a>

        <a className="hero-forge-stat" href="#character-artwork-gallery">
          <span>Artwork</span>
          <strong>{artworkCountDisplay}</strong>
        </a>

        <a className="hero-forge-stat" href="#character-animation">
          <span>Animation</span>
          <strong>
            {animationAuthoredDisplay}/
            {animationCompleteness.totalCount}
          </strong>
        </a>
      </div>
    </section>
  );
}
