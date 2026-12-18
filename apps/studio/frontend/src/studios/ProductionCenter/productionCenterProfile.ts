import type { CanonEntity } from "../../api";
import type { StudioSection } from "../../app/StudioRegistry";
import { duplicateIdPaths, DUPLICATE_ID_WARNING, similarTitleIds } from "../../workflow/canonSafeSelection";
import {
  resolveArtworkRecords,
  resolveCharacterArtworkSummaries,
} from "../ArtworkStudio/artworkProfile";
import { buildCurrentProductions } from "../DashboardStudio/dashboardProfile";
import {
  resolveCharacterLastActivity,
  type CharacterLastActivity,
} from "../CharacterStudio/characterActivity";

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
  /** v7.0.0 -- "Numeria Navigates You". True only for Characters at
   * 100% published-artwork-category coverage -- the same honest
   * signal `percentComplete` already reflects, just past its own
   * threshold. Deliberately NOT extended to Books: an honest Book
   * "Published" state would mean checking the real Release Ceremony
   * record (`numeria_forge.production.release`), which needs a
   * per-Book fetch this landing page's own "entities-only, no N
   * fetches" design (see the file header) declines to add. Declined,
   * documented, not faked -- Books keep their existing real
   * `statusLabel`/`continueLabel` instead of a fabricated "Published"
   * claim. */
  isPublished: boolean;
  /** v7.0.0 -- real "last worked on" signal for Characters, computed
   * from actual ArtworkTake/VoiceTake generation timestamps already
   * in `entities` (see `characterActivity.ts`). `null` for Books
   * (same fetch-cost reasoning as `isPublished`) and for Characters
   * with no approved/published take yet -- an honest "nothing to
   * report" rather than a guess. */
  lastActivity: CharacterLastActivity | null;
  /** Present only for a duplicate-ID Book integrity row; no Continue action is rendered. */
  integrityPaths?: string[];
  /** Same-title peer IDs; warning only, never a selection rule. */
  similarBookIds?: string[];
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
      const isPublished = summary.totalRecords > 0 && percent >= 100;

      return {
        kind: "character",
        id: summary.characterId,
        title: summary.characterName,
        icon: CHARACTER_ICON,
        percentComplete: percent,
        statusLabel: isPublished
          ? "All artwork records published"
          : `${summary.publishedOrLiveCount} of ${summary.totalRecords} artwork records published`,
        continueLabel: isPublished ? "View" : "Continue",
        continueSection: "characters",
        isPublished,
        lastActivity: resolveCharacterLastActivity(
          summary.characterId,
          entities,
        ),
      };
    },
  );

  const bookCards = buildCurrentProductions(entities);
  const similarBooks = similarTitleIds(entities.filter((entity) => entity.type === "Book"));
  const duplicateBooks = duplicateIdPaths(entities, "Book");
  const seenBookIds = new Set<string>();
  const bookEntries = bookCards.flatMap<ProductionCenterEntry>((card) => {
    const paths = duplicateBooks.get(card.bookId);
    if (paths) {
      if (seenBookIds.has(card.bookId)) return [];
      seenBookIds.add(card.bookId);
      return [{
        kind: "book",
        id: card.bookId,
        title: card.bookTitle,
        icon: BOOK_ICON,
        percentComplete: 0,
        statusLabel: DUPLICATE_ID_WARNING,
        continueLabel: "",
        continueSection: "books",
        isPublished: false,
        lastActivity: null,
        integrityPaths: paths,
      }];
    }
    return [{
      kind: "book",
      id: card.bookId,
      title: card.bookTitle,
      similarBookIds: similarBooks.get(card.bookId) ?? [],
      icon: BOOK_ICON,
      percentComplete:
        card.pageCount > 0
          ? Math.round((card.readyPageCount / card.pageCount) * 100)
          : 0,
      statusLabel: card.stateLabel,
      continueLabel: card.primaryAction.label,
      continueSection: card.primaryAction.section,
      isPublished: false,
      lastActivity: null,
    }];
  });

  return [...characterEntries, ...bookEntries].sort((a, b) =>
    a.title.localeCompare(b.title),
  );
}

/** v7.0.0 -- "Numeria Navigates You". A real, honest time-of-day
 * greeting ("Good morning" / "Good afternoon" / "Good evening"),
 * computed from the caller's actual clock -- never a fabricated
 * session log. Takes `now` as a parameter (defaulting to the real
 * current time) purely so it stays testable without mocking global
 * state. */
export function resolveGreeting(now: Date = new Date()): string {
  const hour = now.getHours();
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}
