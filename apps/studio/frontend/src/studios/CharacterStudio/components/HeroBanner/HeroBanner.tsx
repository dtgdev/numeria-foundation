import { useRef, useState } from "react";
import type { CSSProperties } from "react";

import type { CanonEntity } from "../../../../api";

import { Badge, Button, GeometricAvatar, Icon } from "../../../../components/ui";
import type { BadgeTone } from "../../../../components/ui";

import { useCountUp } from "../../../../hooks";

import { getEntityAccent } from "../../../../theme/characterAccent";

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

function completenessTone(
  authoredCount: number,
  totalCount: number,
): BadgeTone {
  if (authoredCount === totalCount) {
    return "success";
  }

  if (authoredCount === 0) {
    return "danger";
  }

  return "warning";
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
        <Badge tone={completenessTone(authoredCount, totalCount)}>
          {authoredCount}/{totalCount} authored
        </Badge>
      </span>

      <div className="hero-forge-identity">
        <h2>{character.name}</h2>

        {nickname && (
          <p className="hero-forge-nickname">“{nickname}”</p>
        )}

        <blockquote>“{signatureQuote}”</blockquote>

        {hasVoiceContent && (
          <div className="hero-forge-hear">
            <button
              type="button"
              className="hero-forge-hear-control"
              onClick={handleHear}
              aria-expanded={hasAudio ? undefined : voiceRevealed}
            >
              <Icon name="play" size={10} />
              Hear {character.name}
            </button>

            {!hasAudio && voiceRevealed && (
              <p className="hero-forge-hear-fallback">
                “{voiceFallbackText}”
              </p>
            )}

            {hasAudio && (
              <audio ref={audioRef} src={primaryVoiceLine?.audioPath} preload="none" />
            )}
          </div>
        )}
      </div>

      <div className="hero-forge-portrait-frame">
        <span className="hero-forge-portrait-orbit hero-forge-orbit-one" />
        <span className="hero-forge-portrait-orbit hero-forge-orbit-two" />

        {portraitPath ? (
          <img
            className="hero-forge-portrait-image"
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
