import { useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties } from "react";

import type { CanonEntity } from "../../../../api";

import { Button, GeometricAvatar, Icon, ProgressRing } from "../../../../components/ui";

import { useCountUp } from "../../../../hooks";

import { getEntityAccent } from "../../../../theme/characterAccent";
import { resolveHeroNarrative } from "../../../../theme/heroNarrative";
import { hashToIndex } from "../../../../theme/colorHash";

import type {
  CharacterArtworkSummary,
  CharacterTabKey,
  CharacterVoiceLineSummary,
  CharacterVoiceProfile,
  HeroMathematicalSignature,
  HeroTimelineResult,
  PortraitLifecycleResult,
  PowerSummary,
  PrimaryBook,
  ReadinessResult,
} from "../../characterProfile";
import { readText, signatureEffectFamily } from "../../characterProfile";
import PortraitHotspots from "../PortraitHotspots/PortraitHotspots";
import CharacterGallery from "../CharacterGallery/CharacterGallery";

import "./HeroBanner.css";

interface HeroBannerProps {
  character: CanonEntity;
  readiness: ReadinessResult;
  powerSummary: PowerSummary;
  canonRelationshipCount: number;
  storyCount: number;
  lessonCount: number;
  artworkCount: number;
  animationAuthoredCount: number;
  animationTotalCount: number;
  primaryBook: PrimaryBook | null;
  portraitArtwork: CharacterArtworkSummary | null;
  /** v3.7.0 -- "Hero Signature Portrait System" (Task 7). `null`
   * until the caller's own readiness computation resolves (mirrors
   * `readiness` itself never being partially-undefined). */
  portraitLifecycle: PortraitLifecycleResult | null;
  /** v3.7.1 -- "Hero Signature Portrait Experience" (Task 9,
   * "Character Gallery"). This Character's full Artwork list (every
   * category, any approval status) -- `HeroBanner` previously only
   * ever received the plain `artworkCount` number; the Gallery needs
   * the real records to group and render. */
  artworks: CharacterArtworkSummary[];
  /** v3.7.1 (Tasks 3 + 6). `null` while the caller's own DNA fetch is
   * loading or when no `CharacterDna` resolves for this Character yet
   * -- see `readHeroMathematicalSignature()`. */
  heroMathematicalSignature: HeroMathematicalSignature | null;
  /** v3.7.1 (Task 7, "Portrait Story Timeline"). `null` only if the
   * caller's own readiness computation hasn't resolved yet (mirrors
   * `portraitLifecycle` itself). */
  heroTimeline: HeroTimelineResult | null;
  voiceProfile: CharacterVoiceProfile | null;
  primaryVoiceLine: CharacterVoiceLineSummary | null;
  onAddRelationship: () => void;
  onForgeHero: () => void;
  /** v1.26.0 -- "Cinematic Hero Experience". The six former `<a
   * href="#character-...">` stat tiles pointed at section ids that no
   * longer exist in the DOM once v1.25.0 moved their content behind
   * tabs -- real dead links. They (and the new Relationships/Artwork
   * quick actions) now call back into `CharacterStudio`'s own
   * `activeTab` state instead, the same real navigation the tab bar
   * itself uses. */
  onNavigateTab: (tab: CharacterTabKey) => void;
  /** v0.62.0 -- "Living Galaxy". Called every time the "Hear {name}"
   * control is actually triggered (audio playback or a text-fallback
   * reveal alike), so the Relationship Galaxy can play its own
   * ripple in response -- the two surfaces reacting to one moment
   * instead of two disconnected widgets. Optional so HeroBanner keeps
   * working standalone (tests, future reuse) without a Galaxy nearby
   * to notify. */
  onVoiceLineTriggered?: () => void;
  /** v3.8.1 -- "Living Hero Browser Validation & Polish" (Task 3,
   * "Add replay and skip controls"). Skip already lived on
   * `HeroIntroduction` itself (always available while the overlay is
   * up); Replay has nowhere to live once that overlay is gone, since
   * it's a real component unmount, not a hidden state. Optional so
   * `HeroBanner` keeps working standalone (tests, future reuse)
   * without a caller that tracks introduction visibility -- the
   * button only renders when a handler is actually provided. */
  onReplayIntroduction?: () => void;
  /** v3.9.0 -- "Hero Storybook Entry" (Task 1, "The Story
   * Invitation"). Called with `primaryBook.id` when the learner
   * accepts the hero's invitation into their first story. Optional
   * so `HeroBanner` keeps working standalone (tests, future reuse)
   * without a caller that owns the Cinematic Book Transition -- the
   * button only renders when both a handler and a real `primaryBook`
   * are present (a hero with no story yet has nothing honest to
   * invite the learner into). */
  onEnterStory?: (bookId: string) => void;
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
 * new Living White / Canon Blue / Delta Silver palette.
 *
 * v1.24.0 -- "Hero Command Deck". Dark Cinematic Portrait Viewport,
 * Living Canon Ring, cinematic voice control, atmosphere particles.
 *
 * v1.26.0 -- "Cinematic Hero Experience". Restructured from one
 * centered column into a real Cinematic Hero Stage: a two-region grid
 * (portrait viewport | identity column) on wide screens, a slim real
 * Readiness strip (the same v1.25.0 14-dimension `computeReadiness()`
 * result, summarized -- not recomputed here), and the former dead
 * `href="#character-..."` stat-tile anchors rewired into real tab
 * navigation via `onNavigateTab`. Still Living White outside the
 * portrait viewport -- no dark reskin of the identity column.
 */
export default function HeroBanner({
  character,
  readiness,
  powerSummary,
  canonRelationshipCount,
  storyCount,
  lessonCount,
  artworkCount,
  animationAuthoredCount,
  animationTotalCount,
  primaryBook,
  portraitArtwork,
  portraitLifecycle,
  artworks,
  heroMathematicalSignature,
  heroTimeline,
  voiceProfile,
  primaryVoiceLine,
  onAddRelationship,
  onForgeHero,
  onReplayIntroduction,
  onEnterStory,
  onNavigateTab,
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
  const animationAuthoredDisplay = useCountUp(animationAuthoredCount);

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

  // v3.7.0 -- "Hero Signature Portrait System" (Task 3), fixed in
  // v3.7.2. This was originally `readText(character, "symbol", "")`
  // -- the Readiness engine's own "Symbol / Visual Design" dimension
  // checks that same field, so it looked like the right one. It is
  // not: auditing all 19 characters shows Canon's `symbol` field is
  // always a full prose description of a visual motif ("A magnifying
  // glass held over a slope -- the instant a line reveals its
  // steepness." for Detective Derivative), never a short displayable
  // glyph -- rendering it at badge/placeholder scale produced a wall
  // of text overlapping the rest of the portrait. `CharacterDna`'s
  // own `identity.mathematical_symbol` field ("d/dx", "∇", "½", ...)
  // is the real short glyph; prefer it once DNA has resolved. For a
  // character with no DNA yet, only fall back to the raw Canon field
  // if it's actually short (every real glyph value in this Canon is
  // well under 20 characters) -- a long value means "no glyph to
  // show yet", not "show the first 20 characters of a sentence".
  const rawCanonSymbol = readText(character, "symbol", "");
  const mathematicalSymbol =
    heroMathematicalSignature?.mathematicalSymbol ||
    (rawCanonSymbol.length > 0 && rawCanonSymbol.length <= 20 ? rawCanonSymbol : "");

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

  const { authoredCount, totalCount } = readiness;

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

  // v1.26.0 -- "Readiness strip". Two dimensions the PRD's own Hero
  // Stage mockup names by example (portrait, voice) plus the overall
  // "next recommended action" -- a slim, real summary, not the full
  // 14-dimension breakdown (that lives in the Overview tab's
  // Readiness card, grouped, per section 12.2).
  const portraitDimension = readiness.dimensions.find((dimension) => dimension.key === "portrait");
  const voiceLineDimension = readiness.dimensions.find((dimension) => dimension.key === "voice_line");
  const missingCount = readiness.dimensions.filter(
    (dimension) => dimension.status === "missing" || dimension.status === "in_progress",
  ).length;

  // v3.7.1 -- "Hero Signature Portrait Experience" (Tasks 2/3, the
  // "Mathematical Signature Field"). Every glyph this hero's own DNA
  // and Canon fields actually carry -- the primary `symbol` field
  // already used elsewhere on this card, plus (once DNA resolves) the
  // richer `clothing.symbols` list -- deduplicated, real data only,
  // never a fabricated per-hero effect library. Capped at 6 so the
  // ring stays legible even for a hero with a long `symbols` list.
  const signatureGlyphs = useMemo(() => {
    const candidates = [
      mathematicalSymbol,
      ...(heroMathematicalSignature?.symbols ?? []),
    ].map((glyph) => glyph.trim()).filter(Boolean);

    return Array.from(new Set(candidates)).slice(0, 6);
  }, [mathematicalSymbol, heroMathematicalSignature]);

  // v3.8.0 -- "Living Hero Experience" (Task 8, "Signature
  // Mathematical Effect"). Real, domain-driven visual variation for
  // the Mathematical Signature Field -- see `signatureEffectFamily()`
  // in characterProfile.ts for why this groups by mathematical
  // domain rather than fabricating 19 individual effect libraries.
  const effectFamily = useMemo(
    () => signatureEffectFamily(heroMathematicalSignature?.mathematicalDomain ?? ""),
    [heroMathematicalSignature],
  );

  // v3.7.1 -- (Task 8, "Canon Reference Badge"). Distinct from the
  // existing symbol badge: this marks specifically that the *current*
  // portrait is a governed `signature_portrait`-category record (not
  // merely any approved, portrait-slot Artwork -- a `turnaround` or
  // `costume` take can also resolve as the live portrait via
  // `resolvePortraitArtwork()`, but only a real Signature Portrait is
  // "the definitive reference every downstream asset should derive
  // from"). Real category data, never inferred from the mere presence
  // of an image.
  const isSignaturePortraitCanon =
    Boolean(portraitPath) && portraitArtwork?.category === "signature_portrait";

  // v3.7.1 -- (Task 9, "Character Gallery"). Local, ephemeral --
  // mirrors the same "no persistence needed for a view-only overlay"
  // reasoning `ArtworkTakeStudioPanel`'s own lightbox state already
  // uses elsewhere in this Studio.
  const [galleryOpen, setGalleryOpen] = useState(false);

  return (
    <section className="hero-forge-banner numeria-fade-in" style={accentStyle}>
      <div className="hero-forge-glow" aria-hidden="true" />

      <p className="hero-forge-eyebrow">Hero Command Deck</p>

      <div className="hero-forge-stage">
        {/* v1.24.0 -- "Cinematic Portrait Viewport". A dark,
         * atmosphere-tinted instrument around the portrait -- the
         * same deliberate dark-surface language `RelationshipGraph`
         * already established. v1.26.0 moves it into the left half
         * of a two-region stage grid instead of stacking it under
         * the identity block. */}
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

          {/* v3.7.0 -- "Hero Signature Portrait System" (Task 3).
           * A quiet header treatment above the portrait frame itself
           * -- present in both the published and pending states, so
           * the panel always reads as "this hero's one canonical
           * portrait", not just a placeholder label that vanishes
           * once art exists. */}
          <p className="hero-forge-signature-eyebrow">Hero Signature Portrait</p>

          <div className="hero-forge-portrait-frame">
            <span className="hero-forge-portrait-orbit hero-forge-orbit-one" />
            <span className="hero-forge-portrait-orbit hero-forge-orbit-two" />

            {/* v3.7.1 -- "Hero Signature Portrait Experience" (Tasks
             * 2 + 3, "Mathematical Signature Field"). Real DNA/Canon
             * glyphs (see `signatureGlyphs` above) orbiting the
             * portrait on their own ring, each counter-rotating to
             * stay upright -- the honest, data-driven equivalent of
             * the spec's "unique mathematical signature animation"
             * for a Foundation with no per-hero bespoke effects
             * pipeline: real motion, real symbols, never invented
             * per-character art. */}
            {signatureGlyphs.length > 0 && (
              <div
                className={`hero-forge-signature-field hero-forge-signature-field--${effectFamily}`}
                aria-hidden="true"
              >
                {signatureGlyphs.map((glyph, index) => (
                  <span
                    key={`${glyph}-${index}`}
                    className="hero-forge-signature-glyph-slot"
                    style={{
                      transform: `rotate(${(360 / signatureGlyphs.length) * index}deg) translateY(-${
                        signatureGlyphs.length > 4 ? 108 : 96
                      }px)`,
                    }}
                  >
                    <span className="hero-forge-signature-glyph">{glyph}</span>
                  </span>
                ))}
              </div>
            )}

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
              // v3.7.0 -- "Hero Signature Portrait System" (Task 3).
              // Redesigned per the spec's own instruction: name,
              // title, and mathematical symbol replace the old bare
              // "Portrait Coming Soon" wording, and the readiness
              // ring (already a small corner badge, see
              // `.hero-forge-readiness-ring` below) stays the only
              // status indicator -- never the primary focus here.
              <div
                className="hero-forge-portrait-pending"
                aria-label={`${character.name} Hero Signature Portrait pending`}
              >
                {mathematicalSymbol ? (
                  <span className="hero-forge-portrait-pending-symbol" aria-hidden="true">
                    {mathematicalSymbol}
                  </span>
                ) : (
                  <GeometricAvatar
                    size={56}
                    accent={accent}
                    className="hero-forge-portrait-pending-icon"
                  />
                )}

                <p className="hero-forge-portrait-pending-name">{character.name}</p>

                <p className="hero-forge-portrait-pending-label">{role}</p>

                {portraitArtwork && (
                  <p className="hero-forge-portrait-pending-meta">
                    Approved -- art pending
                  </p>
                )}
              </div>
            )}

            {/* v3.7.0 -- (Task 3/4). A small glowing signature-symbol
             * badge on the portrait frame's own edge, present once a
             * real portrait image exists (the pending state already
             * shows the symbol as its centerpiece above) -- the
             * "living painting" ambient glow the spec asks for,
             * built from real Canon data (the same `symbol` field),
             * never a fabricated icon. */}
            {portraitPath && mathematicalSymbol && (
              <span className="hero-forge-portrait-symbol-badge" aria-hidden="true">
                {mathematicalSymbol}
              </span>
            )}

            {/* v3.7.1 -- (Task 8, "Canon Reference Badge"). Only for
             * a real, published `signature_portrait`-category record
             * -- see `isSignaturePortraitCanon` above for why this is
             * a stricter check than "any portrait exists". */}
            {isSignaturePortraitCanon && (
              <span className="hero-forge-canon-badge" title="Living Canon Reference -- every downstream story, book, comic, animation, poster, and promotional asset for this hero derives from this approved portrait.">
                <Icon name="sparkle" size={10} />
                Canon Portrait
              </span>
            )}

            {/* v3.7.1 -- (Task 6, "Portrait Story Hotspots"), fixed in
             * v3.7.2. Originally rendered as a sibling of this frame
             * (one level up, inside `.hero-forge-viewport`) -- its CSS
             * (`.hero-forge-hotspot-ring { position: absolute; inset:
             * 0; }`) then sized/centered against the much larger
             * viewport box instead of this ~140-200px portrait frame,
             * scattering the hotspot markers instead of ringing the
             * portrait. Nested here as a real child of the frame, its
             * `inset: 0` now sizes against the correct box -- a ring
             * of real DNA-backed hotspots around the portrait frame --
             * Artifact / Outfit / Symbol / Title / Background -- each
             * opening a small Canon card with that field's real text.
             * `null` (renders nothing) until DNA resolves, the same
             * "no fabricated placeholder" reasoning every other DNA-
             * dependent surface here follows. */}
            <PortraitHotspots
              characterName={character.name}
              signature={heroMathematicalSignature}
            />
          </div>

          {/* v1.26.0 -- "Living Canon Ring" moves into the viewport
           * itself (top-right corner of the dark instrument) instead
           * of floating over the light card -- reads the real
           * 14-dimension readiness fraction, the same source of
           * truth the Overview tab's Readiness card uses. */}
          <span
            className="hero-forge-readiness-ring"
            title={
              missingCount === 0
                ? "Every readiness dimension is authored, resolved, or published."
                : `${missingCount} area${missingCount === 1 ? "" : "s"} need attention: ${readiness.dimensions
                    .filter((dimension) => dimension.status === "missing" || dimension.status === "in_progress")
                    .map((dimension) => dimension.label)
                    .join(", ")}`
            }
          >
            <ProgressRing value={totalCount === 0 ? 0 : authoredCount / totalCount} size={52} accent={accent}>
              {authoredCount}/{totalCount}
            </ProgressRing>
          </span>

          {/* v3.7.1 -- (Task 9, "Character Gallery"). "beneath the
           * portrait" per the spec -- placed inside the dark
           * viewport itself, below the portrait frame, rather than
           * in the light identity column, so it reads as part of the
           * portrait instrument rather than a generic page action. */}
          {artworks.length > 0 && (
            <button
              type="button"
              className="hero-forge-gallery-button"
              onClick={() => setGalleryOpen(true)}
            >
              <Icon name="artwork" size={12} />
              Gallery
            </button>
          )}
        </div>

        <div className="hero-forge-identity">
          <h2>{character.name}</h2>

          {nickname && (
            <p className="hero-forge-nickname">“{nickname}”</p>
          )}

          <blockquote>“{signatureQuote}”</blockquote>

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

          {/* v1.26.0 -- "Readiness strip". Core Profile fraction plus
           * the two dimensions the spec calls out by name (portrait,
           * voice), each a real status + detail, not a decorative
           * bar. */}
          <div className="hero-forge-readiness-strip">
            <span className="hero-forge-readiness-strip-headline">
              Core Profile: {authoredCount} of {totalCount} ready
            </span>

            {portraitDimension && (
              <span
                className={`hero-forge-readiness-chip hero-forge-readiness-chip-${portraitDimension.status}`}
              >
                {portraitDimension.label}: {portraitDimension.status.replace("_", " ")}
              </span>
            )}

            {voiceLineDimension && (
              <span
                className={`hero-forge-readiness-chip hero-forge-readiness-chip-${voiceLineDimension.status}`}
              >
                {voiceLineDimension.label}: {voiceLineDimension.status.replace("_", " ")}
              </span>
            )}

            {/* v3.7.0 -- "Hero Signature Portrait System" (Task 7).
             * The richer 7-stage portrait production lifecycle,
             * summarized as one chip -- the same "real fraction, real
             * next gap" reasoning the two chips above already use,
             * not a second decorative bar. */}
            {portraitLifecycle && (
              <span
                className={`hero-forge-readiness-chip ${
                  portraitLifecycle.currentStageLabel
                    ? "hero-forge-readiness-chip-in_progress"
                    : "hero-forge-readiness-chip-published"
                }`}
              >
                Portrait Lifecycle: {portraitLifecycle.completedCount}/
                {portraitLifecycle.totalCount}
                {portraitLifecycle.currentStageLabel
                  ? ` -- next: ${portraitLifecycle.currentStageLabel}`
                  : " -- complete"}
              </span>
            )}
          </div>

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

          <p className="hero-forge-color-theme">{colorTheme}</p>

          <p className="hero-forge-summary">{summary}</p>

          {/* v3.9.0 -- "Hero Storybook Entry" (Task 1, "The Story
           * Invitation"). A single, primary, hero-personality-
           * flavored invitation, replacing the generic "click
           * Stories" navigation with something that reads like the
           * hero is speaking -- see `resolveHeroNarrative()` for why
           * the copy is grouped by mathematical-domain family rather
           * than fabricated per character. Only renders when a real
           * `primaryBook` exists: a hero with no authored story yet
           * has nothing honest to invite the learner into, so the
           * Command Deck simply doesn't offer it rather than linking
           * to an empty Story Forge. */}
          {onEnterStory && primaryBook && heroMathematicalSignature && (
            <button
              type="button"
              className="hero-forge-story-invitation"
              onClick={() => onEnterStory(primaryBook.id)}
            >
              {resolveHeroNarrative(heroMathematicalSignature.mathematicalDomain).invitation}
            </button>
          )}

          {/* v1.26.0 -- primary action unchanged (a real, existing
           * capability); secondary actions now include real tab
           * navigation ("Open Artwork", "Relationships") instead of
           * only the two forge actions -- section 7.2's "up to three
           * secondary actions", built from real callbacks this
           * component already had or now receives, never a
           * fabricated "Open Character Editor" route this app
           * doesn't have. */}
          <div className="hero-forge-actions">
            <Button onClick={onAddRelationship}>
              + Forge Relationship
            </Button>

            <Button variant="secondary" onClick={() => onNavigateTab("artwork")}>
              Open Artwork
            </Button>

            <Button variant="secondary" onClick={() => onNavigateTab("relationships")}>
              Relationships
            </Button>

            <Button variant="secondary" onClick={onForgeHero}>
              <Icon name="sparkle" size={15} />
              Forge Another Hero
            </Button>

            {onReplayIntroduction && (
              <Button variant="secondary" onClick={onReplayIntroduction}>
                Replay Introduction
              </Button>
            )}
          </div>
        </div>
      </div>

      {/* v3.7.1 -- (Task 7, "Portrait Story Timeline"). A full-width
       * strip below the two-region stage -- see `computeHeroTimeline()`
       * in characterProfile.ts for what each stage means and why it
       * reuses `portraitLifecycle`'s own stage completions rather
       * than recomputing them. */}
      {heroTimeline && (
        <div className="hero-forge-timeline" aria-label="Hero creative evolution timeline">
          <p className="hero-forge-timeline-headline">
            Creative Evolution: {heroTimeline.completedCount} of {heroTimeline.totalCount}
          </p>

          <ol className="hero-forge-timeline-track">
            {heroTimeline.stages.map((stage) => (
              <li
                key={stage.key}
                className={`hero-forge-timeline-stage ${
                  stage.complete ? "hero-forge-timeline-stage-complete" : ""
                }`}
              >
                <span className="hero-forge-timeline-dot" aria-hidden="true" />
                <span className="hero-forge-timeline-label">{stage.label}</span>
              </li>
            ))}
          </ol>
        </div>
      )}

      <div className="hero-forge-stats">
        <button className="hero-forge-stat" type="button" onClick={() => onNavigateTab("overview")}>
          <span>Power</span>
          <strong className="hero-forge-stat-text">
            {powerSummary.headline}
          </strong>
        </button>

        <button className="hero-forge-stat" type="button" onClick={() => onNavigateTab("stories")}>
          <span>Stories</span>
          <strong>{storyCountDisplay}</strong>
        </button>

        <button className="hero-forge-stat" type="button" onClick={() => onNavigateTab("learning")}>
          <span>Lessons</span>
          <strong>{lessonCountDisplay}</strong>
        </button>

        <button className="hero-forge-stat" type="button" onClick={() => onNavigateTab("relationships")}>
          <span>Relationships</span>
          <strong>{relationshipCountDisplay}</strong>
        </button>

        <button className="hero-forge-stat" type="button" onClick={() => onNavigateTab("artwork")}>
          <span>Artwork</span>
          <strong>{artworkCountDisplay}</strong>
        </button>

        <button className="hero-forge-stat" type="button" onClick={() => onNavigateTab("animation")}>
          <span>Animation</span>
          <strong>
            {animationAuthoredDisplay}/
            {animationTotalCount}
          </strong>
        </button>
      </div>

      {galleryOpen && (
        <CharacterGallery
          characterName={character.name}
          artworks={artworks}
          onClose={() => setGalleryOpen(false)}
        />
      )}
    </section>
  );
}
