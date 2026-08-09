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
  count: string;
  percent: number;
  /** Only set when this row has a real, working action. Deliberately
   * generic ("Continue") -- v5.3.0 stopped naming the chapter number
   * in the button itself: "The author never chooses. The software
   * chooses." The row still targets a real chapter underneath
   * (`onClick`), it just no longer asks the reader to think about
   * which one. */
  action?: {
    onClick: () => void;
  };
  /** Set instead of `action` when the row is conceptually
   * actionable but has no honest destination yet -- an explainable
   * disabled state, never a silently missing button. */
  disabledAction?: {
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

/** v5.2.0/v5.3.0 -- "Production Workflow Card". Book Studio's
 * readiness checklist *is* the production workflow: every incomplete
 * row carries its own one-click action instead of the reader having
 * to infer what to do from a passive status list. This deliberately
 * does not extend the shared `WhatsNextCard`/`WorkflowRecommendation`
 * contract (still used everywhere else -- Character/Artwork/Reel/
 * Hero Studios) -- that contract is "one recommendation, one
 * milestone checklist," and this card's shape ("N independently
 * actionable rows") is a different thing a Book Studio-specific
 * component can express honestly without bending a shared type five
 * other Studios depend on.
 *
 * v5.3.0 -- "The Creative Producer": per the user's own words, "Don't
 * make me think about chapters individually... The author never
 * chooses. The software chooses." Story/Illustration rows changed
 * from "Write/Illustrate Chapter N" buttons to a progress bar +
 * generic "Continue" -- the resolver underneath still finds a real
 * chapter (`findNextUnwrittenChapter`/`findNextUnillustratedChapter`),
 * it's just no longer named in the button. A Chapter Timeline strip
 * (circled chapter numbers, ✓/🎨 status) was added below the rows --
 * the "Pixar production wall" chapter row from the user's own future
 * -vision mockup, built entirely from real chapter data already on
 * `experience` (no new Canon, no invented state).
 *
 * Mental model: Write -> Illustrate -> Complete Learning -> Publish.
 * "Publish" is deliberately not a row here -- it is the real v5.0.0
 * Release Ceremony (Production Studio's governed `release_book()`),
 * a distinct event from anything this card can compute from a Book's
 * own Scene data. "Saved to Canon" is the honest name for what this
 * card *can* see: whether the Book entity itself is governed Canon
 * content. */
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
  const writeTarget = storyDone ? null : findNextUnwrittenChapter(experience);
  rows.push({
    id: "story",
    icon: "✍",
    label: "Story written",
    done: storyDone,
    count: `${experience.draftedChapterCount} of ${total} complete`,
    percent: total > 0 ? Math.round((experience.draftedChapterCount / total) * 100) : 0,
    action: writeTarget ? { onClick: () => onWriteChapter(writeTarget) } : undefined,
  });

  // -- Chapters illustrated. The chapter this points to always has a
  // real SceneArtwork slot (`onIllustrateChapter` opens the in-Studio
  // production screen -- no navigation to Artwork Studio, no Artwork/
  // Take/Portrait Slot vocabulary). Chapters with no slot yet keep the
  // honest disabled state: the reason names the real gap.
  const illustrateTarget = illustrateDone
    ? null
    : findNextUnillustratedChapter(experience);
  {
    const row: ProductionWorkflowRow = {
      id: "illustrate",
      icon: "🎨",
      label: "Chapters illustrated",
      done: illustrateDone,
      count: `${experience.illustratedChapterCount} of ${total} complete`,
      percent:
        total > 0
          ? Math.round((experience.illustratedChapterCount / total) * 100)
          : 0,
    };
    if (illustrateTarget) {
      if (illustrateTarget.sceneArtworkId) {
        row.action = { onClick: () => onIllustrateChapter(illustrateTarget) };
      } else {
        row.disabledAction = {
          reason:
            "No Artwork slot exists yet for this chapter -- it has not been assigned to a SceneArtwork record.",
        };
      }
    }
    rows.push(row);
  }

  // -- Learning model authored. No Studio surface (and no backend
  // endpoint) exists yet to edit a Scene's `learning` block -- see
  // PRODUCTION_WORKFLOW_CARD.md's Declined section. Honest disabled
  // state, not a fabricated destination.
  {
    const target = learningDone
      ? null
      : findNextChapterMissingLearning(experience);
    const row: ProductionWorkflowRow = {
      id: "learning",
      icon: "🎓",
      label: "Learning model authored",
      done: learningDone,
      count: `${learningAuthoredCount} of ${total} complete`,
      percent:
        total > 0 ? Math.round((learningAuthoredCount / total) * 100) : 0,
    };
    if (target) {
      row.disabledAction = {
        reason:
          "No Learning Model editing surface exists yet in Numeria Studio -- this is real, planned future work, not a dead click hidden as a live one.",
      };
    }
    rows.push(row);
  }

  // -- Saved to Canon. Binary, not a countable progress -- no bar.
  rows.push({
    id: "canon",
    icon: "📚",
    label: "Saved to Canon",
    done: canonDone,
    count: canonDone ? "CANON" : status || "draft",
    percent: canonDone ? 100 : 0,
  });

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

            {row.id === "canon" ? (
              <div className="production-workflow-row-body">
                <span className="production-workflow-detail">{row.count}</span>
              </div>
            ) : (
              <div className="production-workflow-progress">
                <div
                  className="production-workflow-bar"
                  role="progressbar"
                  aria-valuenow={row.percent}
                  aria-valuemin={0}
                  aria-valuemax={100}
                >
                  <div
                    className="production-workflow-bar-fill"
                    style={{ width: `${row.percent}%` }}
                  />
                </div>
                <div className="production-workflow-progress-foot">
                  <span className="production-workflow-detail">
                    {row.count}
                  </span>
                  {row.action && (
                    <Button variant="secondary" onClick={row.action.onClick}>
                      Continue →
                    </Button>
                  )}
                  {row.disabledAction && (
                    <Button variant="ghost" disabled title={row.disabledAction.reason}>
                      Continue →
                    </Button>
                  )}
                </div>
              </div>
            )}
          </li>
        ))}
      </ul>

      {/* v5.3.0 -- Chapter Timeline: the "Pixar production wall"
          chapter row, built from real chapter data only. ✓ = a real
          published illustration exists; 🎨 = the chapter this card's
          own Illustration row would open next; a plain number = not
          reached yet. */}
      <ol className="production-workflow-timeline" aria-label="Chapter timeline">
        {experience.chapters.map((chapter) => {
          const isIllustrated = chapter.illustrationUrl !== null;
          const isCurrent =
            !isIllustrated && illustrateTarget?.scene.id === chapter.scene.id;
          return (
            <li
              key={chapter.scene.id}
              className={
                isIllustrated
                  ? "production-workflow-timeline-node done"
                  : isCurrent
                    ? "production-workflow-timeline-node current"
                    : "production-workflow-timeline-node"
              }
              title={`Chapter ${chapter.number} -- ${chapter.title}`}
            >
              {isIllustrated ? "✓" : isCurrent ? "🎨" : chapter.number}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
