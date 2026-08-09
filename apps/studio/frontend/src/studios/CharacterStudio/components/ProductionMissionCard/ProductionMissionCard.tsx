import { Button, Card } from "../../../../components/ui";

import type { StudioSection } from "../../../../app/StudioRegistry";
import type { CharacterProductionLadder } from "../../characterProductionLadder";

import "./ProductionMissionCard.css";

interface ProductionMissionCardProps {
  ladder: CharacterProductionLadder;
  onStepClick: (section: StudioSection) => void;
}

/** v6.0.0 -- "Producer-First Architecture". The Hero Command Deck's
 * mission checklist: "Publish {Name}" as one production ladder
 * instead of the reader having to infer a plan from the 14-dimension
 * Readiness panel elsewhere on this page. Every row is clickable --
 * it deep-links into the real Studio that owns that step, the same
 * `setActiveSection`/`selectEntity` primitive `WhatsNextCard` and
 * every other cross-Studio jump in this app already uses. This card
 * does not replace `WhatsNextCard` (still rendered on this page for
 * the single "what's the very next thing to do" recommendation) --
 * this one shows the whole map, that one shows the next step. */
export default function ProductionMissionCard({
  ladder,
  onStepClick,
}: ProductionMissionCardProps) {
  const currentStep =
    ladder.steps.find((step) => step.state !== "done") ?? null;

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

      {currentStep && (
        <Button
          variant="primary"
          onClick={() => onStepClick(currentStep.section)}
        >
          {`Continue: ${currentStep.label} →`}
        </Button>
      )}
    </Card>
  );
}
