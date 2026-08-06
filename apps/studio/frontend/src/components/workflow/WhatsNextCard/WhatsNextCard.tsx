import { Button } from "../../ui";

import type { WorkflowRecommendation } from "../../../workflow";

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
 * differs between Studios. */
export default function WhatsNextCard({
  recommendation,
  onExecute,
  busyLabel,
}: WhatsNextCardProps) {
  return (
    <section className="whats-next">
      <div className="whats-next-copy">
        <span className="whats-next-kicker">
          {recommendation.complete ? "Everything is ready" : "What's next?"}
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
