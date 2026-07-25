import type { CanonEntity } from "../../../../api";

import { Badge, Button } from "../../../../components/ui";
import type { BadgeTone } from "../../../../components/ui";

import type {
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

  const portraitPath = readText(character, "portrait_path", "");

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
            <div
              className="hero-forge-portrait-placeholder"
              aria-label={`${character.name} portrait placeholder`}
            >
              <span>{getInitials(character.name)}</span>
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
            ✨ Forge Another Hero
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
      </div>
    </section>
  );
}
