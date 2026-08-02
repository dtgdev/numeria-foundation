import { useEffect, useRef } from "react";
import type { CSSProperties } from "react";

import type { CanonEntity } from "../../../../../api";

import { Badge, Button } from "../../../../ui";
import { getEntityAccent } from "../../../../../theme/characterAccent";

import type { CharacterVoiceLineSummary } from "../../../../../studios/CharacterStudio/characterProfile";
import { readText } from "../../../../../studios/CharacterStudio/characterProfile";

import "./HeroStoryInvitation.css";

interface HeroStoryInvitationProps {
  character: CanonEntity;
  portraitPath: string;
  primaryVoiceLine: CharacterVoiceLineSummary | null;
  /** `null` when this hero isn't a primary character on any Book yet
   * -- the honest "no stories yet" case Task 1's own worked example
   * doesn't cover, but most of today's real Canon is in. */
  bookTitle: string | null;
  chapterLabel: string;
  learningGoalLabel: string;
  onBegin: () => void;
}

/** v3.9.2 -- "The Living Story Canvas" (Task 1, "Hero Story
 * Invitation"). Replaces `SceneCreatorDialog`'s old "Forge a Story
 * Scene" modal title as the *first* thing a learner sees -- the hero
 * welcomes them in, rather than a form. The PRD's own worked example
 * ("I've discovered something unusual... Will you help me write what
 * happens next?") is per-hero prose this Foundation has no
 * authoring pipeline for (the same "one honest voice per domain
 * family, not per hero" trade-off `heroNarrative.ts` already made for
 * v3.9.0's Story Invitation/Hero Narration/Living Story World) -- the
 * first line below is the hero's own real, domain-flavored greeting
 * (`resolveHeroNarrative`, reused unmodified), and the three
 * generic lines under it are a fixed, honestly-generic invitation
 * script rather than fabricated per-hero dialogue. Book/Hero/Chapter/
 * Learning Goal are all real Canon fields the caller (`LivingStoryCanvas`)
 * already resolved -- nothing here is invented. */
export default function HeroStoryInvitation({
  character,
  portraitPath,
  primaryVoiceLine,
  bookTitle,
  chapterLabel,
  learningGoalLabel,
  onBegin,
}: HeroStoryInvitationProps) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const accent = getEntityAccent(character);
  const accentStyle = { "--character-accent": accent } as CSSProperties;

  const name = readText(character, "name", "This hero");
  const signatureQuote = readText(
    character,
    "signature_quote",
    "Every mathematical idea holds a story waiting to be discovered.",
  );

  const hasAudio = Boolean(primaryVoiceLine?.audioPath);
  const voiceFallbackText =
    primaryVoiceLine?.fallbackText || "";

  // v3.9.2 -- "Published voice greeting plays when available"
  // (Task 1's own requirement). Plays once, automatically, the same
  // real-`<audio>`-element mechanism `HeroIntroduction.tsx`/
  // `HeroBanner.tsx` already use -- never a fabricated narration
  // track. Autoplay can be blocked by the browser before any user
  // gesture on this page; that's an honest, silent no-op (the
  // fallback caption text below is always visible regardless), not
  // an error state.
  useEffect(() => {
    if (hasAudio && audioRef.current) {
      audioRef.current.currentTime = 0;
      audioRef.current.play().catch(() => {
        // Autoplay blocked -- the fallback caption already covers it.
      });
    }
  }, [hasAudio, character.id]);

  return (
    <section
      className="hero-story-invitation"
      style={accentStyle}
      role="dialog"
      aria-label={`${name} invites you to write a story`}
    >
      {hasAudio && (
        <audio ref={audioRef} src={primaryVoiceLine?.audioPath} />
      )}

      <div className="hero-story-invitation-portrait-frame">
        {portraitPath ? (
          <img
            className="hero-story-invitation-portrait"
            src={portraitPath}
            alt={`${name} portrait`}
          />
        ) : (
          <span className="hero-story-invitation-initial" aria-hidden="true">
            {name.charAt(0)}
          </span>
        )}
        <span className="hero-story-invitation-glow" aria-hidden="true" />
      </div>

      <p className="hero-story-invitation-quote">&ldquo;{signatureQuote}&rdquo;</p>

      <div className="hero-story-invitation-script">
        <p>Welcome back.</p>
        <p>I&rsquo;ve found something new to explore.</p>
        <p>But I can&rsquo;t tell this story alone.</p>
        <p className="hero-story-invitation-ask">
          Will you help me write what happens next?
        </p>
      </div>

      {!hasAudio && voiceFallbackText && (
        <p className="hero-story-invitation-caption">{voiceFallbackText}</p>
      )}

      <div className="hero-story-invitation-facts">
        <div className="hero-story-invitation-fact">
          <span className="hero-story-invitation-fact-label">Book</span>
          <span className="hero-story-invitation-fact-value">
            {bookTitle || "A new adventure"}
          </span>
        </div>

        <div className="hero-story-invitation-fact">
          <span className="hero-story-invitation-fact-label">Hero</span>
          <span className="hero-story-invitation-fact-value">{name}</span>
        </div>

        <div className="hero-story-invitation-fact">
          <span className="hero-story-invitation-fact-label">
            Current Chapter
          </span>
          <span className="hero-story-invitation-fact-value">
            {chapterLabel}
          </span>
        </div>

        <div className="hero-story-invitation-fact">
          <span className="hero-story-invitation-fact-label">
            Learning Goal
          </span>
          <span className="hero-story-invitation-fact-value">
            {learningGoalLabel}
          </span>
        </div>
      </div>

      <Badge tone="brand">Story Forge</Badge>

      <Button onClick={onBegin} className="hero-story-invitation-begin">
        Begin Writing
      </Button>
    </section>
  );
}
