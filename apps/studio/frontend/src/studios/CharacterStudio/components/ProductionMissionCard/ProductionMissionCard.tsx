import { useState } from "react";

import { Button, Card } from "../../../../components/ui";

import type { StudioSection } from "../../../../app/StudioRegistry";
import type {
  CharacterLadderStep,
  CharacterProductionLadder,
} from "../../characterProductionLadder";
import type { CharacterLastActivity } from "../../characterActivity";
import {
  PRODUCER_LABEL,
  specialistForLadderStep,
  composeWelcomeBack,
  composeMilestoneMoment,
} from "../../../../workflow";

import "./ProductionMissionCard.css";

interface ProductionMissionCardProps {
  ladder: CharacterProductionLadder;
  onStepClick: (section: StudioSection) => void;
  lastActivity?: CharacterLastActivity | null;
}

/** v6.0.0 -- "Producer-First Architecture", redesigned v7.0.0 --
 * "Numeria Navigates You", extended v7.1.0 -- "One Guide, Many
 * Agents". This card used to be a full 11-row checklist with its own
 * "Continue" button underneath, rendered right next to
 * `WhatsNextCard`'s own single-button recommendation -- two cards,
 * each with clickable primary-looking actions, competing for the
 * same "what do I do next" attention on the same screen. v7.0.0 made
 * this card the *only* mission-control surface on the Hero Command
 * Deck and reduced it to one primary action.
 *
 * v7.1.0 gives that single surface the PRD's own persona: this is
 * where a creator meets "Your Producer" (see `producerVoice.ts` for
 * why this app doesn't stand up separate LLM agent processes to earn
 * that framing -- the real multi-specialist architecture behind this
 * card is the deterministic ladder/resolver system that already
 * existed). Four additions, all pure reprojections of data this card
 * (or its inputs) already computed:
 *
 * - A "Welcome back" line stitching `characterActivity.ts`'s real
 *   last-worked-on signal (v7.0.0) to the ladder's current step into
 *   one continuous sentence (PRD §5), instead of two disconnected
 *   lines.
 * - A specialist credit line above the primary action ("Art
 *   Director's recommendation", PRD §16) -- a label, not a routed
 *   call.
 * - A "Why this next?" disclosure answering PRD §12 from the current
 *   step's own real `detail` field -- no new computation.
 * - A milestone banner (PRD §20) computed from the ladder's own
 *   current step states -- see `composeMilestoneMoment`'s own honesty
 *   note on why it never claims something "just happened".
 *
 * The full 11-step checklist still moves behind "See full plan"
 * (Progressive Disclosure), and now carries its own further-collapsed
 * "Advanced" reveal (PRD §22) showing each step's specialist and real
 * dependency data -- still no new fields, just a second disclosure
 * layer over what `characterProductionLadder.ts` already returns. */
export default function ProductionMissionCard({
  ladder,
  onStepClick,
  lastActivity,
}: ProductionMissionCardProps) {
  const [showFullPlan, setShowFullPlan] = useState(false);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [showWhy, setShowWhy] = useState(false);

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
  const isBlockedGuidance = Boolean(
    currentStep && currentStep.state === "blocked" && prerequisiteStep,
  );

  const welcomeBack = composeWelcomeBack(
    lastActivity,
    currentStep?.label ?? null,
    ladder.missionLabel,
  );
  const milestoneMoment = composeMilestoneMoment(ladder);

  return (
    <Card
      padding="small"
      title={ladder.missionLabel}
      description={`${ladder.completedCount} of ${ladder.totalCount} complete · ${ladder.percentComplete}%`}
      className="production-mission-card"
    >
      <span className="production-mission-kicker">{PRODUCER_LABEL}</span>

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

      {milestoneMoment && (
        <p className="production-mission-milestone">{milestoneMoment}</p>
      )}

      {welcomeBack && (
        <p className="production-mission-last-activity">{welcomeBack}</p>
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

      {primaryTargetStep && !isBlockedGuidance && (
        <span className="production-mission-specialist">
          {`${specialistForLadderStep(primaryTargetStep.key)}'s recommendation`}
        </span>
      )}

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

      {currentStep && !isBlockedGuidance && (
        <>
          <button
            type="button"
            className="production-mission-toggle"
            onClick={() => setShowWhy((value) => !value)}
            aria-expanded={showWhy}
          >
            {showWhy ? "Hide why ▾" : "Why this next? ▸"}
          </button>
          {showWhy && (
            <p className="production-mission-why">{currentStep.detail}</p>
          )}
        </>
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
        <>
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
                {showAdvanced && (
                  <p className="production-mission-step-advanced">
                    {specialistForLadderStep(step.key)}
                    {step.blockedByStepKey
                      ? ` · blocked by ${stepByKey.get(step.blockedByStepKey)?.label ?? step.blockedByStepKey}`
                      : ""}
                  </p>
                )}
              </li>
            ))}
          </ol>

          <button
            type="button"
            className="production-mission-toggle"
            onClick={() => setShowAdvanced((value) => !value)}
            aria-expanded={showAdvanced}
          >
            {showAdvanced ? "Hide advanced ▾" : "Advanced ▸"}
          </button>
        </>
      )}
    </Card>
  );
}
