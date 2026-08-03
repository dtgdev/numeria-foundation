import GeometricAvatar from "../../../../../../components/ui/GeometricAvatar/GeometricAvatar";

import "./WriteHeroCompanion.css";

interface WriteHeroCompanionProps {
  heroName: string;
  /** The active scene's own `emotion` field -- never a fabricated
   * "mood detector," just a direct readout of what the author already
   * wrote in the Blueprint stage. */
  emotion: string;
}

/** v4.11.2 -- "Living Writing Experience" (Living Hero Companion). A
 * compact badge for the Focus Writing Mode header: the hero's real
 * name plus this scene's real emotion field, next to the same
 * `GeometricAvatar` used everywhere else a portrait doesn't exist yet
 * (Hero banner, Character Library). No new "companion personality" or
 * invented dialogue is added here -- see the v4.11.2 Declined section
 * for why a chattier companion was scoped out. The only flourish is a
 * subtle CSS breathing animation on the avatar, disabled under
 * `prefers-reduced-motion`. */
export default function WriteHeroCompanion({ heroName, emotion }: WriteHeroCompanionProps) {
  if (!heroName) {
    return null;
  }

  return (
    <div className="write-hero-companion">
      <span className="write-hero-companion-avatar">
        <GeometricAvatar size={36} />
      </span>
      <span className="write-hero-companion-text">
        <span className="write-hero-companion-name">{heroName}</span>
        {emotion && <span className="write-hero-companion-emotion">{emotion}</span>}
      </span>
    </div>
  );
}
