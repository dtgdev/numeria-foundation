import type { CanonEntity } from "../../api";
import type { StudioSection } from "../../app/StudioRegistry";
import {
  resolveArtworkRecords,
  resolveCharacterArtworkSummaries,
} from "../ArtworkStudio/artworkProfile";
import { buildCurrentProductions } from "../DashboardStudio/dashboardProfile";

/**
 * v6.0.0 -- "Producer-First Architecture". The Production Center's
 * "Continue Creating" list treats a Character and a Book as the same
 * kind of thing: a Production the creator picked, with one percent-
 * complete number and one Continue action -- the PRD's own framing
 * ("Users create Productions. Studios simply help complete them.").
 *
 * Deliberate scoping note: this resolver reuses `entities`-only data
 * that's already loaded in memory (no per-item network fetch) --
 * `resolveCharacterArtworkSummaries()` (v5.7.0, Artwork Studio's own
 * Character Dashboard) for Characters, and `buildCurrentProductions()`
 * (v1.10.0, Dashboard's own Book cards) for Books. It deliberately
 * does NOT compute the full 14-dimension Readiness/11-step Production
 * Ladder (`characterProductionLadder.ts`) for every Character on this
 * landing page -- that engine needs a per-Character `neighborData`
 * fetch (bonds/voice/story participation), and fetching that for
 * every Character just to render a landing-page list would turn one
 * page load into N. The richer, exact picture is one click away, on
 * the Character's own Hero Command Deck. This list's percent-complete
 * is honestly a narrower signal (published-artwork-category coverage)
 * than the full ladder's -- documented here and again in
 * `docs/architecture/PRODUCER_FIRST_ARCHITECTURE.md` so the two
 * numbers are never mistaken for the same thing.
 */

export type ProductionCenterKind = "character" | "book";

export interface ProductionCenterEntry {
  kind: ProductionCenterKind;
  id: string;
  title: string;
  icon: string;
  percentComplete: number;
  statusLabel: string;
  continueLabel: string;
  continueSection: StudioSection;
}

const CHARACTER_ICON = "🧑";
const BOOK_ICON = "📘";

export function resolveProductionCenterEntries(
  entities: CanonEntity[],
): ProductionCenterEntry[] {
  const artworkRecords = resolveArtworkRecords(entities);
  const characterSummaries = resolveCharacterArtworkSummaries(
    artworkRecords,
    entities,
  );

  const characterEntries: ProductionCenterEntry[] = characterSummaries.map(
    (summary) => {
      const percent =
        summary.totalRecords > 0
          ? Math.round(
              (summary.publishedOrLiveCount / summary.totalRecords) * 100,
            )
          : 0;

      return {
        kind: "character",
        id: summary.characterId,
        title: summary.characterName,
        icon: CHARACTER_ICON,
        percentComplete: percent,
        statusLabel: `${summary.publishedOrLiveCount} of ${summary.totalRecords} artwork records published`,
        continueLabel: "Continue",
        continueSection: "characters",
      };
    },
  );

  const bookCards = buildCurrentProductions(entities);
  const bookEntries: ProductionCenterEntry[] = bookCards.map((card) => ({
    kind: "book",
    id: card.bookId,
    title: card.bookTitle,
    icon: BOOK_ICON,
    percentComplete:
      card.pageCount > 0
        ? Math.round((card.readyPageCount / card.pageCount) * 100)
        : 0,
    statusLabel: card.stateLabel,
    continueLabel: card.primaryAction.label,
    continueSection: card.primaryAction.section,
  }));

  return [...characterEntries, ...bookEntries].sort((a, b) =>
    a.title.localeCompare(b.title),
  );
}
