import type { ArtworkTakeSummary } from "../../api/artwork-authoring";
import type { DownstreamImpact } from "../authoring/ArtworkGenerationPanel/sceneStoryProfile";
import { Button, Dialog } from "../ui";

import "./PublishTakeDialog.css";

/** v1.14.2 -- "Artwork Take Gallery & Published Image Replacement".
 * The confirmation the spec's own mockup insists on before a publish
 * takes effect: "Publishing Take 35 will replace Take 31 for: Book,
 * Story Reel, Animation" -- reusing `resolveDownstreamImpact()`
 * (v1.11.0), the same pure helper the panel's own "Publishing Impact"
 * card already computes from the Scene/Book/Reel/AnimationDirection
 * graph, so this dialog never has to re-derive it. `impact` is `null`
 * for Character Artwork publishes, which have no Book/Reel/Animation
 * consumers in the same sense -- the dialog falls back to a simpler
 * one-line message naming the Target instead. */
export interface PublishTakeDialogProps {
  open: boolean;
  onClose: () => void;
  candidate: ArtworkTakeSummary;
  replacingTakeShortId: string | null;
  targetLabel: string;
  impact: DownstreamImpact | null;
  busy: boolean;
  onConfirm: () => void;
}

export default function PublishTakeDialog({
  open,
  onClose,
  candidate,
  replacingTakeShortId,
  targetLabel,
  impact,
  busy,
  onConfirm,
}: PublishTakeDialogProps) {
  const candidateShortId = candidate.id.split("-").pop();

  const consumers = impact
    ? [impact.book, impact.reel, impact.animation].filter((consumer) => consumer.present)
    : [];

  return (
    <Dialog
      open={open}
      title={`Publish Take ${candidateShortId}?`}
      onClose={onClose}
      width="small"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button onClick={onConfirm} disabled={busy}>
            {busy ? "Publishing..." : `Publish Take ${candidateShortId}`}
          </Button>
        </>
      }
    >
      {replacingTakeShortId ? (
        <p className="publish-take-dialog-lead">
          Publishing Take {candidateShortId} will replace Take {replacingTakeShortId}
          {consumers.length > 0 ? " for:" : `.`}
        </p>
      ) : (
        <p className="publish-take-dialog-lead">
          Publishing Take {candidateShortId} will make it the published illustration for{" "}
          {targetLabel}.
        </p>
      )}

      {consumers.length > 0 && (
        <ul className="publish-take-dialog-impact">
          {consumers.map((consumer) => (
            <li key={consumer.label}>
              {consumer.label}
              {consumer.name ? ` — ${consumer.name}` : ""}
            </li>
          ))}
        </ul>
      )}

      {!impact && replacingTakeShortId && (
        <p className="publish-take-dialog-note">
          This becomes the published artwork for {targetLabel}.
        </p>
      )}
    </Dialog>
  );
}
