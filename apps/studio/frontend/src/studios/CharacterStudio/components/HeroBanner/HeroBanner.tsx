import type { CanonEntity } from "../../../../api";

import { Badge, Button, Icon } from "../../../../components/ui";
import type { BadgeTone } from "../../../../components/ui";

import type {
  CharacterArtworkSummary,
  CompletenessResult,
  PowerSummary,
} from "../../characterProfile";
import { readText } from "../../characterProfile";

import "./HeroBanner.css";

interface HeroBannerProps {
  character: CanonEntity;
  completeness: CompletenessResult;
  powerSummary: PowerSummary;
  bondCount: number;
  canonRelationshipCount: number;
  storyCount: number;
  lessonCount: number;
  artworkCount: number;
  portraitArtwork: CharacterArtworkSummary | null;
  onAddRelationship: () => void;
  onForgeHero: () => void;
}

function getInitials(name: string): string {
  const initials = name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("");

  return initials || "N";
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

export default function HeroBanner({
  character,
  completeness,
  powerSummary,
  bondCount,
  canonRelationshipCount,
  storyCount,
  lessonCount,
  artworkCount,
  portraitArtwork,
  onAddRelationship,
  onForgeHero,
}: HeroBannerProps) {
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

  // v0.52.0 -- "Artwork Pipeline Foundation": an approved, portrait-
  // slot Artwork record's `image_path` takes priority over the
  // character's own legacy `portrait_path` field (no real character
  // has ever set that field -- it's the original v0.15.0 placeholder
  // hook). Neither is populated yet for any real character (this
  // release is the Canon foundation, not image generation itself),
  // so the initials placeholder below still renders today -- but now
  // honestly, driven by whether approved art actually exists, not a
  // field nothing has ever authored.
  const portraitPath =
    (portraitArtwork && portraitArtwork.imagePath) ||
    readText(character, "portrait_path", "");

  const { authoredCount, totalCount } = completeness;

  return (
    <section className="hero-forge-banner">
      <div className="hero-forge-background-symbol">Δ</div>

      <div className="hero-forge-portrait-column">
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
            // approved portrait image yet (the Artwork Pipeline
            // Foundation is the Canon-first foundation, not image
            // generation itself), so this state is the *normal* case
            // today, not a degraded one -- it should read as
            // intentional, not unfinished.
            <div
              className="hero-forge-portrait-pending"
              aria-label={`${character.name} portrait pending`}
            >
              <span className="hero-forge-portrait-pending-initials">
                {getInitials(character.name)}
              </span>

              <p className="hero-forge-portrait-pending-eyebrow">
                Artwork Pipeline Active
              </p>

              <p className="hero-forge-portrait-pending-title">
                Portrait Coming Soon
              </p>

              <dl className="hero-forge-portrait-pending-facts">
                <div>
                  <dt>Status</dt>
                  <dd>
                    {portraitArtwork
                      ? "Approved -- Art Pending"
                      : "Waiting for Approved Portrait"}
                  </dd>
                </div>

                <div>
                  <dt>Records</dt>
                  <dd>
                    {artworkCount > 0
                      ? `${artworkCount} Artwork Record${
                          artworkCount === 1 ? "" : "s"
                        }`
                      : "No Artwork Yet"}
                  </dd>
                </div>
              </dl>
            </div>
          )}

          <span
            className="hero-forge-status"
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
        </div>

        <p className="hero-forge-color-theme">{colorTheme}</p>
      </div>

      <div className="hero-forge-content">
        <div className="hero-forge-labels">
          <Badge tone="brand">{role}</Badge>
          <Badge tone="success">Living Canon</Badge>
        </div>

        <h2>{character.name}</h2>

        {nickname && (
          <p className="hero-forge-nickname">“{nickname}”</p>
        )}

        <blockquote>“{signatureQuote}”</blockquote>

        <p className="hero-forge-summary">{summary}</p>

        <p className="hero-forge-power-headline">
          <strong>Power:</strong> {powerSummary.headline}
        </p>

        <div className="hero-forge-actions">
          <Button onClick={onAddRelationship}>
            + Forge Relationship
          </Button>

          <Button variant="secondary" onClick={onForgeHero}>
            <Icon name="sparkle" size={15} />
            Forge Another Hero
          </Button>
        </div>
      </div>

      <div className="hero-forge-stats">
        <a className="hero-forge-stat" href="#character-bonds">
          <strong>{bondCount}</strong>
          <span>Character Bonds</span>
        </a>

        <a
          className="hero-forge-stat"
          href="#character-relationship-galaxy"
        >
          <strong>{canonRelationshipCount}</strong>
          <span>Canon Relationships</span>
        </a>

        <a className="hero-forge-stat" href="#character-story-participation">
          <strong>{storyCount}</strong>
          <span>Story Appearances</span>
        </a>

        <a
          className="hero-forge-stat"
          href="#character-lesson-participation"
        >
          <strong>{lessonCount}</strong>
          <span>Lesson Appearances</span>
        </a>

        <a className="hero-forge-stat" href="#character-artwork-gallery">
          <strong>{artworkCount}</strong>
          <span>Artwork Records</span>
        </a>
      </div>
    </section>
  );
}
