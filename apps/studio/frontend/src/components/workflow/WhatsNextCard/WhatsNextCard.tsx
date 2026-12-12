import { useEffect } from "react";

import { Button } from "../../ui";
import { recordResumeTie } from "../../../diagnostics/canonDiagnostics";

import type { WorkflowRecommendation } from "../../../workflow";
import { PRODUCER_LABEL, specialistForActionId } from "../../../workflow";

import "./WhatsNextCard.css";

interface WhatsNextCardProps {
  recommendation: WorkflowRecommendation;
  /** The hosting Studio executes: deep-link navigation or a local
   * action, keyed by `recommendation.actionId`/`deepLink`. */
  onExecute: (recommendation: WorkflowRecommendation) => void;
  /** Overrides the button label ("Compiling…" while busy). */
  busyLabel?: string | null;
}

/** v4.29.0 -- the one shared recommendation card every Studio
 * renders (extracted from Book Studio's v4.28.0 card, visuals and
 * behavior unchanged there). Primary action, structural reason,
 * one-click execute, milestone checklist -- only the content
 * differs between Studios.
 *
 * v7.1.0 -- "One Guide, Many Agents". This card is, and always was,
 * the single rendering surface for every domain-specialized workflow
 * resolver (`bookWorkflow.ts`, `heroWorkflow.ts`, `artworkWorkflow.ts`,
 * `reelWorkflow.ts` -- see `producerVoice.ts` for why that's this
 * app's real "many specialists, one guide" architecture, not a new
 * AI system). This release gives it the PRD's own persona ("Your
 * Producer") and a contextual specialist credit line (PRD §16 --
 * "Art Director's Recommendation") derived from the resolver's own
 * `actionId`, purely a display label over data this card already
 * had. The structural `reason` line right below it already answers
 * "why are we doing this next" (PRD §12) -- it was never hidden
 * behind a click. */
export default function WhatsNextCard({
  recommendation,
  onExecute,
  busyLabel,
}: WhatsNextCardProps) {
  const specialist = specialistForActionId(recommendation.actionId);

  // Canon-Safe Story Workspace (Phase 6): record a tied hero resume
  // (IDs only) whenever one is shown.
  useEffect(() => {
    recordResumeTie(recommendation.deepLink?.entityId ?? "", recommendation);
  }, [recommendation]);

  return (
    <section className="whats-next">
      <div className="whats-next-copy">
        <span className="whats-next-kicker">{PRODUCER_LABEL}</span>
        <span className="whats-next-specialist">
          {recommendation.complete
            ? "Everything is ready"
            : `${specialist}'s recommendation`}
        </span>
        <strong>{recommendation.title}</strong>
        <span className="whats-next-reason">{recommendation.reason}</span>
      </div>
      <div className="whats-next-side">
        <Button
          onClick={() => onExecute(recommendation)}
          disabled={Boolean(busyLabel)}
        >
          {busyLabel ?? `${recommendation.title} →`}
        </Button>
        <ul className="whats-next-milestones">
          {recommendation.milestones.map((milestone) => (
            <li
              key={milestone.label}
              className={milestone.done ? "done" : undefined}
            >
              <span aria-hidden="true">{milestone.done ? "✓" : "○"}</span>
              {milestone.label}
              <small>{milestone.detail}</small>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
