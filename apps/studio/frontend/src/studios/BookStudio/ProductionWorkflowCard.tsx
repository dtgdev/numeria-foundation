import { Button } from "../../components/ui";

import type { CanonEntity } from "../../api";
import type { BookChapter, BookExperience } from "./bookExperience";
import {
  findNextChapterMissingLearning,
  findNextUnillustratedChapter,
  findNextUnwrittenChapter,
} from "./bookExperience";

import "./ProductionWorkflowCard.css";

interface ProductionWorkflowRow {
  id: "story" | "illustrate" | "learning" | "canon";
  icon: string;
  label: string;
  done: boolean;
  detail: string;
  /** Only set when this row has a real, working action. */
  action?: {
    label: string;
    onClick: () => void;
  };
  /** Set instead of `action` when the row is conceptually
   * actionable but has no honest destination yet -- an explainable
   * disabled state, never a silently missing button. */
  disabledAction?: {
    label: string;
    reason: string;
  };
}

interface ProductionWorkflowCardProps {
  book: CanonEntity;
  experience: BookExperience;
  learningAuthoredCount: number;
  onWriteChapter: (chapter: BookChapter) => void;
  onIllustrateChapter: (chapter: BookChapter) => void;
}

/** v5.2.0 -- "Production Workflow Card". Book Studio's readiness
 * checklist *is* the production workflow: every incomplete row
 * carries its own one-click action instead of the reader having to
 * infer what to do from a passive status list. This deliberately
 * does not extend the shared `WhatsNextCard`/`WorkflowRecommendation`
 * contract (still used everywhere else -- Character/Artwork/Reel/
 * Hero Studios) -- that contract is "one recommendation, one
 * milestone checklist," and this card's shape ("N independently
 * actionable rows") is a different thing a Book Studio-specific
 * component can express honestly without bending a shared type five
 * other Studios depend on.
 *
 * Mental model: Write -> Illustrate -> Complete Learning -> Publish.
 * "Publish" is deliberately not a row here -- it is the real v5.0.0
 * Release Ceremony (Production Studio's governed `release_book()`),
 * a distinct event from anything this card can compute from a Book's
 * own Scene data. "Saved to Canon" (renamed from the old, misleading
 * "Published to Canon") is the honest name for what this card *can*
 * see: whether the Book entity itself is governed Canon content. */
export default function ProductionWorkflowCard({
  book,
  experience,
  learningAuthoredCount,
  onWriteChapter,
  onIllustrateChapter,
}: ProductionWorkflowCardProps) {
  const total = experience.chapters.length;
  if (total === 0) return null;

  const storyDone = experience.draftedChapterCount === total;
  const illustrateDone = experience.illustratedChapterCount === total;
  const learningDone = learningAuthoredCount === total;

  const status =
    typeof book.data.status === "string"
      ? book.data.status.trim().toUpperCase()
      : "";
  const canonDone = status === "CANON";

  const rows: ProductionWorkflowRow[] = [];

  // -- Story written.
  {
    const target = storyDone ? null : findNextUnwrittenChapter(experience);
    rows.push({
      id: "story",
      icon: "✍",
      label: "Story written",
      done: storyDone,
      detail: `${experience.draftedChapterCount}/${total} chapters`,
      action: target
        ? {
            label: `Write Chapter ${target.number}`,
            onClick: () => onWriteChapter(target),
          }
        : undefined,
    });
  }

  // -- Chapters illustrated. Every chapter with a real SceneArtwork
  // slot gets a working "Illustrate Chapter N" action that opens the
  // in-Studio production screen (v5.2.0's IllustrationProductionScreen)
  // -- no navigation to Artwork Studio, no Artwork/Take/Portrait Slot
  // vocabulary surfaced. Chapters with no slot yet keep the v5.1.0
  // honest disabled state: the reason names the real gap instead of
  // hiding the row.
  {
    const target = illustrateDone
      ? null
      : findNextUnillustratedChapter(experience);
    const row: ProductionWorkflowRow = {
      id: "illustrate",
      icon: "🎨",
      label: "Chapters illustrated",
      done: illustrateDone,
      detail: `${experience.illustratedChapterCount}/${total} chapters`,
    };
    if (target) {
      if (target.sceneArtworkId) {
        row.action = {
          label: `Illustrate Chapter ${target.number}`,
          onClick: () => onIllustrateChapter(target),
        };
      } else {
        row.disabledAction = {
          label: `Illustrate Chapter ${target.number}`,
          reason:
            "No Artwork slot exists yet for this chapter -- it has not been assigned to a SceneArtwork record.",
        };
      }
    }
    rows.push(row);
  }

  // -- Learning model authored. v5.2.0 research confirmed there is no
  // Studio surface (and no backend endpoint) to edit a Scene's
  // `learning` block anywhere in Numeria today -- Story Forge's
  // Chapter Writing Workspace only ever displays it read-only. Rather
  // than a silently missing action (pre-v5.1.0 behavior) or a
  // fabricated destination, this row names the real chapter and the
  // real reason. A backend precedent for closing this gap already
  // exists (`voice_authoring_service.update_voice_block()` edits a
  // governed content block directly on an entity) -- real, buildable,
  // and deliberately out of this release's scope; see
  // PRODUCTION_WORKFLOW_CARD.md's Declined section.
  {
    const target = learningDone
      ? null
      : findNextChapterMissingLearning(experience);
    const row: ProductionWorkflowRow = {
      id: "learning",
      icon: "🎓",
      label: "Learning model authored",
      done: learningDone,
      detail: `${learningAuthoredCount}/${total} chapters`,
    };
    if (target) {
      row.disabledAction = {
        label: `Complete Chapter ${target.number}`,
        reason:
          "No Learning Model editing surface exists yet in Numeria Studio -- this is real, planned future work, not a dead click hidden as a live one.",
      };
    }
    rows.push(row);
  }

  // -- Saved to Canon. No action: this reflects the Book entity's own
  // governed status, not a button-driven step in this card's ladder.
  rows.push({
    id: "canon",
    icon: "📚",
    label: "Saved to Canon",
    done: canonDone,
    detail: canonDone ? "CANON" : status || "draft",
  });

  // The first not-done row among story/illustrate/learning is "where
  // the creator is right now" -- the only row that gets the arrow
  // marker instead of a plain checkmark/circle.
  const currentId = rows.find(
    (row) => !row.done && row.id !== "canon",
  )?.id;

  return (
    <section className="production-workflow" aria-label="Production workflow">
      <span className="production-workflow-kicker">Your Book</span>
      <ul className="production-workflow-rows">
        {rows.map((row) => (
          <li
            key={row.id}
            className={
              row.done
                ? "production-workflow-row done"
                : row.id === currentId
                  ? "production-workflow-row current"
                  : "production-workflow-row"
            }
          >
            <div className="production-workflow-row-head">
              <span className="production-workflow-marker" aria-hidden="true">
                {row.done ? "✓" : row.id === currentId ? "→" : "○"}
              </span>
              {!row.done && <span aria-hidden="true">{row.icon}</span>}
              <span className="production-workflow-label">{row.label}</span>
            </div>
            <div className="production-workflow-row-body">
              <span className="production-workflow-detail">
                {row.detail}
              </span>
              {row.action && (
                <Button variant="secondary" onClick={row.action.onClick}>
                  {row.action.label}
                </Button>
              )}
              {row.disabledAction && (
                <Button
                  variant="ghost"
                  disabled
                  title={row.disabledAction.reason}
                >
                  {row.disabledAction.label}
                </Button>
              )}
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
