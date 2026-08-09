import { useState } from "react";

import { Button, Card } from "../../../../components/ui";

import type { StudioSection } from "../../../../app/StudioRegistry";
import type {
  CharacterLadderStep,
  CharacterProductionLadder,
} from "../../characterProductionLadder";
import type { CharacterLastActivity } from "../../characterActivity";

import "./ProductionMissionCard.css";

interface ProductionMissionCardProps {
  ladder: CharacterProductionLadder;
  onStepClick: (section: StudioSection) => void;
  lastActivity?: CharacterLastActivity | null;
}

/** v6.0.0 -- "Producer-First Architecture", redesigned v7.0.0 --
 * "Numeria Navigates You". This card used to be a full 11-row
 * checklist with its own "Continue" button underneath, rendered
 * right next to `WhatsNextCard`'s own single-button recommendation --
 * two cards, each with clickable primary-looking actions, competing
 * for the same "what do I do next" attention on the same screen. The
 * v7.0.0 PRD names this directly: "There should never be two
 * competing primary actions" (the "One Button Rule"). This redesign
 * makes this card the *only* mission-control surface on the Hero
 * Command Deck (see `CharacterStudio.tsx` -- `WhatsNextCard` no
 * longer mounts there) and reduces it to exactly one primary action:
 *
 * - A single hero "Continue: {step} ->" button, sourced from the
 *   fuller 11-step ladder (a strictly richer signal than
 *   `WhatsNextCard`'s own 3-step `resolveHeroWorkflow()`).
 * - When the current step is genuinely blocked (the ladder's two
 *   real gates -- Book Illustrations needs Story, Publish needs
 *   Portrait -- see `characterProductionLadder.ts`), the button
 *   targets the *actual* prerequisite step instead of a dead click on
 *   the blocked one, with plain-language framing ("X isn't ready yet.
 *   Before we do X, we need: Y.") -- the PRD's "Blocking Must Become
 *   Guidance" ask, scoped to the two dependencies that are real.
 * - The full 11-step checklist -- still useful, still honest, still
 *   every step's real state -- moves behind a "See full plan"
 *   disclosure, collapsed by default (the PRD's own "Progressive
 *   Disclosure" principle). Expanding it is a deliberate choice to
 *   see the whole map; it no longer competes with the single next
 *   action by default.
 * - An optional real "last worked on" line (`characterActivity.ts`,
 *   v7.0.0) -- computed from actual ArtworkTake/VoiceTake generation
 *   timestamps already in this Studio's scope, never a fabricated
 *   "Yesterday". `undefined`/`null` renders nothing; this is honestly
 *   often the case (a Character with no approved/published take yet
 *   has no real "last worked on" moment to report). */
export default function ProductionMissionCard({
  ladder,
  onStepClick,
  lastActivity,
}: ProductionMissionCardProps) {
  const [showFullPlan, setShowFullPlan] = useState(false);

  const stepByKey = new Map(ladder.steps.map((step) => [step.key, step]));
  const currentStep = ladder.steps.find((step) => step.state !== "done") ?? null;

  // v7.0.0 -- "Blocking Must Become Guidance". If the very next step
  // is blocked, the one primary action on this card should point at
  // the real prerequisite, not restate a dead end.
  const prerequisiteStep: CharacterLadderStep | null =
    currentStep?.state === "blocked" && currentStep.blockedByStepKey
      ? stepByKey.get(currentStep.blockedByStepKey) ?? null
      : null;

  const primaryTargetStep = prerequisiteStep ?? currentStep;

  return (
    <Card
      padding="small"
      title={ladder.missionLabel}
      description={`${ladder.completedCount} of ${ladder.totalCount} complete · ${ladder.percentComplete}%`}
      className="production-mission-card"
    >
      <div
        className="production-mission-progress-track"
        role="progressbar"
        aria-valuenow={ladder.percentComplete}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div
          className="production-mission-progress-fill"
          style={{ width: `${ladder.percentComplete}%` }}
        />
      </div>

      {lastActivity && (
        <p className="production-mission-last-activity">
          {`Last time, you worked on ${lastActivity.stepLabel} — ${lastActivity.relativeLabel}.`}
        </p>
      )}

      {currentStep && currentStep.state === "blocked" && prerequisiteStep ? (
        <div className="production-mission-guidance">
          <p className="production-mission-guidance-lede">
            {`${currentStep.label} isn't ready yet.`}
          </p>
          <p className="production-mission-guidance-detail">
            {`Before we work on ${currentStep.label}, we need:`}
          </p>
          <ul className="production-mission-guidance-list">
            <li>{prerequisiteStep.label}</li>
          </ul>
        </div>
      ) : null}

      {primaryTargetStep && (
        <Button
          variant="primary"
          className="production-mission-primary-action"
          onClick={() => onStepClick(primaryTargetStep.section)}
        >
          {prerequisiteStep
            ? `Let's begin with ${prerequisiteStep.label} →`
            : `Continue: ${primaryTargetStep.label} →`}
        </Button>
      )}

      {!currentStep && (
        <p className="production-mission-complete">
          {`${ladder.missionLabel.replace(/^Publish /, "")} is fully published.`}
        </p>
      )}

      <button
        type="button"
        className="production-mission-toggle"
        onClick={() => setShowFullPlan((value) => !value)}
        aria-expanded={showFullPlan}
      >
        {showFullPlan ? "Hide full plan ▾" : "See full plan ▸"}
      </button>

      {showFullPlan && (
        <ol className="production-mission-steps">
          {ladder.steps.map((step) => (
            <li
              key={step.key}
              className={`production-mission-step production-mission-step--${step.state}`}
            >
              <button
                type="button"
                className="production-mission-step-button"
                onClick={() => onStepClick(step.section)}
                title={step.blockedReason ?? step.detail}
              >
                <span className="production-mission-step-icon" aria-hidden="true">
                  {step.state === "done" ? "✓" : step.state === "blocked" ? "⚠" : "○"}
                </span>
                <span className="production-mission-step-label">{step.label}</span>
              </button>
              {step.blockedReason && (
                <p className="production-mission-step-reason">
                  {step.blockedReason}
                </p>
              )}
            </li>
          ))}
        </ol>
      )}
    </Card>
  );
}
