import type { WorkflowRecommendation, WorkflowMilestone } from "../../workflow";
import type { WorkKind } from "../../workflow";

/**
 * v7.7.0 -- "Producer Truth Engine". The PRD's own framing: "The
 * Producer should never expose raw workflow data directly to the
 * creator. Instead, it should reconcile all underlying Canon,
 * workflow, and production state into one coherent explanation of
 * where the production actually stands."
 *
 * This module is that reconciliation layer -- but built the same way
 * every other release in this project has been: as a pure function
 * over data this app *already computes honestly*
 * (`WorkflowRecommendation` from `resolveWorkflow()`), never a new
 * Canon read, never a fabricated signal.
 *
 * Concretely, this release's Truth Engine does three real things:
 *
 * 1. **Human stage summary.** `WorkflowRecommendation.actionId`
 *    ("book.write", "hero.portrait", ...) is already a closed,
 *    enumerable vocabulary -- one line of human narration per
 *    action id, informed by the real counts already encoded in each
 *    milestone's own `detail` string ("3/6"), parsed back out rather
 *    than recomputed.
 * 2. **Human milestone labels.** A small rename table for the one
 *    label the PRD's own worked example specifically calls out
 *    ("Saved to Canon" -> "Safe") -- everything else in this
 *    codebase's milestone labels was already written in plain
 *    language by earlier releases (`bookExperience.ts`/
 *    `heroWorkflow.ts`), so this table stays intentionally small
 *    rather than inventing renames nothing asked for.
 * 3. **Contradiction detection -- Book only.** The one real
 *    "impossible-looking" pattern this Canon's data model can
 *    actually produce: `bookExperience.ts` computes "Story written"
 *    from `Scene.draft` text and "Chapters illustrated" from a
 *    completely independent `SceneArtwork`/`ArtworkTake.published`
 *    chain -- two unrelated Canon facts that can disagree in either
 *    direction. When illustrated-chapter count exceeds
 *    story-written count, that's real and current in this Canon
 *    today (Detective Derivative, NUM-BOOK-000001: 0/6 chapters
 *    written, 6/6 illustrated) -- not a hypothetical. Hero
 *    milestones (portrait/voice/appears-in-story) carry no such
 *    forward dependency in this data model, so no contradiction
 *    check is declared for "hero" this release (see Declined in
 *    docs/architecture/PRODUCER_TRUTH_ENGINE.md).
 */

export interface HumanMilestone {
  label: string;
  detail: string;
  done: boolean;
}

export interface ProductionContradiction {
  /** The single human sentence explaining the mismatch -- never a
   * raw side-by-side number dump. */
  message: string;
}

export type ProductionConfidence = "confirmed" | "needs-review";

export interface ProductionTruth {
  /** One human sentence describing where the production stands --
   * never a percentage ("Writing needs attention.", "Illustrations
   * are underway."). */
  stageSummary: string;
  /** Milestones with human labels/details -- still real done/detail
   * data, just spoken plainly. */
  milestones: HumanMilestone[];
  /** Present only when a real, detected mismatch exists between two
   * independent Canon signals. `null` the overwhelming majority of
   * the time. */
  contradiction: ProductionContradiction | null;
  /** "needs-review" exactly when `contradiction` is non-null;
   * "confirmed" otherwise. A closed two-value classification, not
   * the PRD's own three-value "Confirmed / Likely / Needs review" --
   * this release has no real data source that would ever produce
   * "Likely" (a probabilistic middle state), so only the two
   * deterministic ends are implemented; see Declined section. */
  confidence: ProductionConfidence;
}

/** Extracts the leading integer from a "3/6" or "3/6 chapters"-style
 * detail string. `null` when the detail doesn't carry a real count
 * (e.g. "CANON"/"draft" on the Saved-to-Canon milestone) -- callers
 * must treat that as "no count available," never as zero. */
function parseCount(detail: string): number | null {
  const match = detail.match(/^(\d+)\s*\//);
  return match ? Number(match[1]) : null;
}

function findMilestone(
  milestones: WorkflowMilestone[],
  label: string,
): WorkflowMilestone | null {
  return milestones.find((m) => m.label === label) ?? null;
}

const MILESTONE_LABEL_RENAMES: Record<string, string> = {
  // PRD's own worked example: "Instead of 'Saved to Canon' show
  // 'Safe'." The detail line still carries the real state via
  // `humanizeMilestones()` below -- this table only renames the
  // label itself.
  "Saved to Canon": "Safe",
};

function humanizeMilestones(milestones: WorkflowMilestone[]): HumanMilestone[] {
  return milestones.map((m) => {
    const label = MILESTONE_LABEL_RENAMES[m.label] ?? m.label;
    if (m.label === "Saved to Canon") {
      return {
        label,
        detail: m.done
          ? "Everything you've completed is saved."
          : "Not yet saved to Canon.",
        done: m.done,
      };
    }
    return { label, detail: m.detail, done: m.done };
  });
}

/** Book-only contradiction check (see module docstring for why).
 * Compares the real counts already encoded in the "Story written"
 * and "Chapters illustrated" milestone `detail` strings -- no new
 * Canon read, just reading the two numbers this recommendation
 * already carries. */
function detectBookContradiction(
  milestones: WorkflowMilestone[],
): ProductionContradiction | null {
  const story = findMilestone(milestones, "Story written");
  const illustrated = findMilestone(milestones, "Chapters illustrated");
  if (!story || !illustrated) return null;

  const storyCount = parseCount(story.detail);
  const illustratedCount = parseCount(illustrated.detail);
  if (storyCount === null || illustratedCount === null) return null;

  if (illustratedCount > storyCount) {
    return {
      message:
        illustratedCount > 0 && storyCount === 0
          ? "Illustrations already exist for chapters that don't have their story written yet. We'll continue by finishing the story."
          : "Some chapters have illustrations further along than their written story. We'll continue by catching the story up.",
    };
  }
  return null;
}

/** One human sentence per real `actionId` -- a closed, enumerable
 * vocabulary (every `actionId` any resolver in `src/workflow/`
 * emits today), informed by the real counts already on the
 * recommendation's own milestones (parsed from their `detail`
 * strings, never recomputed). Falls back to the recommendation's own
 * `title` for any `actionId` this table doesn't yet name -- an
 * honest fallback, never a blank line. */
function composeStageSummary(
  rec: WorkflowRecommendation,
): string {
  const storyCount = parseCount(findMilestone(rec.milestones, "Story written")?.detail ?? "");
  const illustratedCount = parseCount(
    findMilestone(rec.milestones, "Chapters illustrated")?.detail ?? "",
  );

  switch (rec.actionId) {
    case "book.write":
      return storyCount === 0
        ? "Writing hasn't started."
        : "Writing needs attention.";
    case "book.illustrate":
      return illustratedCount && illustratedCount > 0
        ? "Illustrations are underway."
        : "Illustrations haven't started.";
    case "book.learning":
      return "The learning model needs attention.";
    case "book.publish":
      return "Almost ready to publish.";
    case "book.compile":
      return "Ready to generate the printable book.";
    case "book.read":
      return "This book is complete.";
    case "hero.portrait":
      return "The portrait needs to be created.";
    case "hero.first-story":
      return "The portrait is ready. Waiting on a first story.";
    case "hero.next-story":
      return "Everything is ready.";
    default:
      return rec.title;
  }
}

/** The Truth Engine's one entry point -- reconciles a single
 * `WorkflowRecommendation` (already the one real "what's next"
 * signal every Studio agrees on) into the human explanation the
 * Producer speaks. `kind` selects which contradiction checks apply
 * (Book only, this release). */
export function resolveProductionTruth(
  kind: WorkKind,
  rec: WorkflowRecommendation,
): ProductionTruth {
  const contradiction =
    kind === "book" ? detectBookContradiction(rec.milestones) : null;

  return {
    stageSummary: composeStageSummary(rec),
    milestones: humanizeMilestones(rec.milestones),
    contradiction,
    confidence: contradiction ? "needs-review" : "confirmed",
  };
}
