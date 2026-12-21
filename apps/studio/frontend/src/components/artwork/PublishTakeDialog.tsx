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

/** v1.15.0 -- "Creative Interaction & Gallery Experience". Review
 * item 12, verbatim: "after clicking Publish, show visually 'This
 * update affects: Book Page 1 / Animation Scene 1 / Reel Scene 1.'"
 * The standing "Publishing Impact" card (v1.11.0) already shows this
 * on the panel itself with a 📚/🎞️/🎬 icon scheme -- this reuses the
 * exact same icons here, in the one place a producer is actually
 * about to commit to the change. */
function consumerIcon(label: string): string {
  if (label === "Book") return "\u{1F4DA}";
  if (label === "Story Reel") return "\u{1F39E}\uFE0F";
  if (label === "Animation") return "\u{1F3AC}";
  return "\u2022";
}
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
          <Button requires="media.publish" onClick={onConfirm} disabled={busy}>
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
        <div className="publish-take-dialog-impact-block">
          <p className="publish-take-dialog-impact-heading">This update affects:</p>
          <ul className="publish-take-dialog-impact">
            {consumers.map((consumer) => (
              <li key={consumer.label} className="publish-take-dialog-impact-row">
                <span className="publish-take-dialog-impact-icon" aria-hidden="true">
                  {consumerIcon(consumer.label)}
                </span>
                <span>
                  <strong>{consumer.label}</strong>
                  {consumer.name ? ` — ${consumer.name}` : ""}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {!impact && replacingTakeShortId && (
        <p className="publish-take-dialog-note">
          This becomes the published artwork for {targetLabel}.
        </p>
      )}
    </Dialog>
  );
}
