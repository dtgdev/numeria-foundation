import type { CSSProperties } from "react";

import type { CanonEntity } from "../../../../api";
import { Badge, GeometricAvatar, ProgressRing } from "../../../../components/ui";
import type { LibraryCardProfile } from "../../characterProfile";
import { readText } from "../../characterProfile";

import "./CharacterLibraryCard.css";

interface CharacterLibraryCardProps {
  character: CanonEntity;
  profile: LibraryCardProfile;
  accent: string;
  selected: boolean;
  onSelect: () => void;
}

/** A short, human label for a portrait that isn't published yet --
 * never invents progress that isn't real. `approved_pending_render`
 * is the honest, distinct v1.27.0 state: the Artwork record itself is
 * `approved` + `portrait_slot: true`, but no ArtworkTake has actually
 * been generated and published behind it yet (see
 * `resolveLibraryPortrait()` in characterProfile.ts for the full
 * reasoning -- this is a real gap found in 16 of 18 "approved"
 * portrait records in this Canon, not a hypothetical). */
function portraitPendingLabel(
  status: LibraryCardProfile["portrait"]["status"],
): string | null {
  switch (status) {
    case "approved_pending_render":
      return "Portrait approved — art pending";
    case "in_progress":
      return "Artwork in progress";
    default:
      return null;
  }
}

/**
 * v1.27.0 -- "Character Library Premium Experience". Replaces the
 * flat casting-card (small square avatar + two badges) with an
 * artwork-first card: the portrait viewport dominates, a real
 * readiness ring sits in its corner, and the footer carries a role
 * badge, Book association, and a real "N/M Ready" readiness badge --
 * all built from `buildLibraryCardProfile()`'s real, zero-extra-fetch
 * per-card data (characterProfile.ts). Only 2 characters in this
 * Canon have a real published portrait behind them today (Delta,
 * Captain Integral) -- every other card shows the same faceted
 * GeometricAvatar the Library has always used, now paired with an
 * honest status line instead of pretending nothing is missing.
 */
export default function CharacterLibraryCard({
  character,
  profile,
  accent,
  selected,
  onSelect,
}: CharacterLibraryCardProps) {
  const { readiness, portrait, primaryBook, storyCount } = profile;
  const ratio =
    readiness.totalCount > 0
      ? readiness.authoredCount / readiness.totalCount
      : 0;
  const readinessTone =
    ratio >= 0.7 ? "success" : ratio > 0 ? "warning" : "danger";
  const pendingLabel = portraitPendingLabel(portrait.status);

  return (
    <button
      type="button"
      className={[
        "character-library-card",
        selected ? "selected" : "",
      ]
        .filter(Boolean)
        .join(" ")}
      style={{ "--character-accent": accent } as CSSProperties}
      onClick={onSelect}
    >
      <span className="character-library-card-portrait">
        {portrait.status === "published" && portrait.imageUrl ? (
          <img
            src={portrait.imageUrl}
            alt={`${character.name}'s published portrait`}
            className="character-library-card-portrait-image"
          />
        ) : (
          <GeometricAvatar size={84} accent={accent} />
        )}

        <span className="character-library-card-ring">
          <ProgressRing value={ratio} size={40} strokeWidth={4} accent={accent}>
            <span className="character-library-card-ring-label">
              {readiness.authoredCount}/{readiness.totalCount}
            </span>
          </ProgressRing>
        </span>

        {pendingLabel && (
          <span className="character-library-card-pending">
            {pendingLabel}
          </span>
        )}
      </span>

      <span className="character-library-card-body">
        <span className="character-library-card-role">
          {readText(character, "role", "Canon Hero")}
        </span>

        <strong className="character-library-card-name">
          {character.name}
        </strong>

        <span className="character-library-card-footer">
          {primaryBook ? (
            <Badge tone="neutral">Book {primaryBook.roman}</Badge>
          ) : storyCount > 0 ? (
            <Badge tone="neutral">{storyCount} scenes</Badge>
          ) : (
            <Badge tone="neutral">No scenes yet</Badge>
          )}

          <Badge tone={readinessTone}>
            {readiness.authoredCount}/{readiness.totalCount} ready
          </Badge>
        </span>
      </span>
    </button>
  );
}
