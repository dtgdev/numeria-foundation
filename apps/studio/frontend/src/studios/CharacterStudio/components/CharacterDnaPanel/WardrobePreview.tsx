import { archetypeIcon, artifactIconFor } from "./characterDnaProfile";

import "./WardrobePreview.css";

export interface WardrobePreviewProps {
  archetype: string;
  primaryColors: string[];
  secondaryColors: string[];
  cape: string;
  hat: string;
  footwear: string;
  accessories: string[];
  mathematicalArtifact: string;
  accentColor?: string;
}

//: First sentence/clause of a free-text field, trimmed for the
//: caption list below the preview -- the same "short label out of a
//: long story field" idea `summarizeClothing()`'s `joined()` already
//: uses, just for a single string instead of a list.
function shortLabel(text: string, max = 34): string {
  const firstSentence = text.split(/[.!?\n]/)[0]?.trim() ?? "";
  const candidate = firstSentence || text.trim();
  if (candidate.length <= max) return candidate;
  return `${candidate.slice(0, max).trimEnd()}…`;
}

/**
 * v3.6.0 -- "Hero Wardrobe". Real feedback: "the biggest missing
 * piece" was a live preview that updates as the author picks an
 * outfit, colors, cape, hat, and artifact -- "even if it starts as
 * layered placeholder artwork." This is exactly that: a deterministic
 * inline-SVG silhouette, driven directly by the same `fields.clothing`
 * React state the form fields already write to, so every keystroke
 * or swatch click repaints it instantly -- no save, no network round
 * trip. It is deliberately *not* a generated-artwork preview (that's
 * `ArtworkTakeStudioPanel`'s job, backed by a real provider); this is
 * a same-render-frame sketch of what's been chosen so far, the
 * "meet the hero you're building" feedback loop the PRD asked for.
 */
export default function WardrobePreview({
  archetype,
  primaryColors,
  secondaryColors,
  cape,
  hat,
  footwear,
  accessories,
  mathematicalArtifact,
  accentColor,
}: WardrobePreviewProps) {
  const bodyColor = primaryColors[0] || accentColor || "#8b93a7";
  const capeColor = secondaryColors[0] || primaryColors[1] || bodyColor;
  const hatColor = secondaryColors[0] || bodyColor;
  const outfitGlyph = archetype ? archetypeIcon(archetype) : null;
  const artifactGlyph = mathematicalArtifact.trim() ? artifactIconFor(mathematicalArtifact) : null;
  const accessoryCount = Math.min(accessories.filter((v) => v.trim()).length, 4);

  const isEmpty =
    !archetype && !cape.trim() && !hat.trim() && !footwear.trim() && !mathematicalArtifact.trim();

  return (
    <div className="wardrobe-preview">
      <p className="wardrobe-preview-heading">Character Preview</p>
      <svg
        className="wardrobe-preview-svg"
        viewBox="0 0 220 260"
        role="img"
        aria-label={archetype ? `${archetype} hero, in progress` : "Hero preview, not yet dressed"}
      >
        {cape.trim() && (
          <path
            d="M 60 90 Q 30 170 45 235 L 110 210 L 175 235 Q 190 170 160 90 Z"
            fill={capeColor}
            opacity="0.85"
          />
        )}

        {/* legs / feet */}
        <rect x="88" y="190" width="14" height="38" rx="6" fill="#3a3f4b" />
        <rect x="118" y="190" width="14" height="38" rx="6" fill="#3a3f4b" />
        {footwear.trim() && (
          <>
            <ellipse cx="95" cy="230" rx="12" ry="7" fill="#4a3323" />
            <ellipse cx="125" cy="230" rx="12" ry="7" fill="#4a3323" />
          </>
        )}

        {/* body */}
        <path
          d="M 75 100 Q 110 80 145 100 L 152 195 Q 110 210 68 195 Z"
          fill={bodyColor}
        />

        {/* chest emblem -- reads the archetype even before the label does */}
        {outfitGlyph && (
          <text x="110" y="150" fontSize="20" textAnchor="middle" dominantBaseline="middle">
            {outfitGlyph}
          </text>
        )}

        {/* arms */}
        <rect x="58" y="105" width="16" height="65" rx="8" fill={bodyColor} />
        <rect x="146" y="105" width="16" height="65" rx="8" fill={bodyColor} />

        {/* head */}
        <circle cx="110" cy="65" r="32" fill="#e6c49a" />

        {hat.trim() && (
          <path d="M 78 48 Q 110 18 142 48 Q 110 40 78 48 Z" fill={hatColor} />
        )}

        {/* artifact, held near the hand */}
        {artifactGlyph && (
          <>
            <circle cx="168" cy="178" r="14" fill="#fff" opacity="0.18" />
            <text x="168" y="183" fontSize="18" textAnchor="middle" dominantBaseline="middle">
              {artifactGlyph}
            </text>
          </>
        )}

        {/* a sparkle per accessory, near the shoulders */}
        {Array.from({ length: accessoryCount }).map((_, index) => (
          <text
            key={index}
            x={72 + index * 24}
            y="92"
            fontSize="11"
            textAnchor="middle"
          >
            ✨
          </text>
        ))}
      </svg>

      {isEmpty ? (
        <p className="wardrobe-preview-empty">
          Start dressing your hero -- every choice appears here instantly.
        </p>
      ) : (
        <ul className="wardrobe-preview-caption">
          {archetype && (
            <li>
              {outfitGlyph} {archetype} Outfit
            </li>
          )}
          {cape.trim() && (
            <li>
              🧣 {primaryColors[0] ? `${primaryColors[0]} ` : ""}Cape
            </li>
          )}
          {hat.trim() && <li>🎩 {shortLabel(hat)}</li>}
          {footwear.trim() && <li>👢 {shortLabel(footwear)}</li>}
          {mathematicalArtifact.trim() && (
            <li>
              {artifactGlyph} {shortLabel(mathematicalArtifact)}
            </li>
          )}
        </ul>
      )}
    </div>
  );
}
