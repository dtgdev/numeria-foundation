import { useState } from "react";

import { Badge, Button } from "../ui";

import "./IdentityStatusPanel.css";

/** v1.16.0 -- "Character Identity Consistency for Production". The
 * identity-evaluation sibling of `QualityStatusPanel.tsx` -- same
 * "one place this Foundation renders a take's own evaluation block"
 * discipline, extended for the one real structural difference between
 * the two systems: a single take can involve more than one Character
 * (a Scene Illustration), so this panel renders a per-Character
 * result list rather than a flat check list. Never reads or writes
 * `quality:` -- the two evaluation systems stay side-by-side, per the
 * release's own "One result must never overwrite or hide the other"
 * rule. */
export interface IdentityStatusPanelDrift {
  trait: string;
  severity: string;
  message: string;
  reference_value: string;
  candidate_value: string;
}

export interface IdentityStatusPanelCharacter {
  character_id: string;
  character_name: string;
  status: string;
  effective_status: string;
  score: number | null;
  drift: IdentityStatusPanelDrift[];
  reason: string;
  override: {
    reviewed_by: string;
    reason: string;
    timestamp: string;
  } | null;
}

export interface IdentityStatusPanelData {
  status?: string;
  characters?: IdentityStatusPanelCharacter[];
  error?: { code: string; message: string } | null;
}

export interface IdentityStatusPanelProps {
  identity: IdentityStatusPanelData | undefined;
  busy: boolean;
  onReevaluate: () => void;
  onRequestOverride: (characterId: string, reason: string) => void;
}

function characterTone(status: string): "success" | "warning" | "danger" | "neutral" {
  if (status === "passed") return "success";
  if (status === "needs_review") return "warning";
  if (status === "overridden") return "warning";
  if (status === "failed" || status === "evaluation_error") return "danger";
  return "neutral";
}

/**   status === "evaluation_error" -> "Character Identity Continuity
 *                            could not be evaluated" -- the evaluator
 *                            itself couldn't run (a resolution entity
 *                            missing/malformed). Never a verdict on
 *                            the image.
 *   status === "failed"/"needs_review" -> per-Character results, each
 *                            with its own drifted-trait list and a
 *                            governed Override control -- "a producer
 *                            submits an override with a reason,"
 *                            which never rewrites the automated
 *                            score.
 *   status === "skipped" -> a quiet note; "This must not be reported
 *                            as a failed identity score."
 *   status === "passed"  -> nothing extra to show here.
 *   no status at all     -> not yet evaluated; renders nothing. */
export default function IdentityStatusPanel({
  identity,
  busy,
  onReevaluate,
  onRequestOverride,
}: IdentityStatusPanelProps) {
  const [overrideOpenFor, setOverrideOpenFor] = useState<string | null>(null);
  const [reason, setReason] = useState("");

  if (!identity?.status) {
    return null;
  }

  const characters = identity.characters ?? [];
  const needsAttention = characters.filter(
    (character) =>
      character.effective_status === "needs_review" ||
      character.effective_status === "failed" ||
      character.effective_status === "evaluation_error",
  );

  function submitOverride(characterId: string) {
    if (!reason.trim()) return;
    onRequestOverride(characterId, reason.trim());
    setOverrideOpenFor(null);
    setReason("");
  }

  return (
    <div className="identity-status-panel">
      {identity.status === "evaluation_error" && (
        <div className="identity-status-panel-error">
          <p className="identity-status-panel-error-title">
            Character Identity Continuity could not be evaluated
          </p>
          <p className="identity-status-panel-error-body">
            The image was generated successfully, but Numeria could not evaluate
            whether it matches this Character's governing identity reference.
          </p>
          {identity.error?.message && (
            <p className="identity-status-panel-error-reason">
              Reason: {identity.error.message}
            </p>
          )}
          <div className="identity-status-panel-actions">
            <Button requires="media.approve" variant="secondary" disabled={busy} onClick={onReevaluate}>
              {busy ? "Retrying..." : "Retry Evaluation"}
            </Button>
          </div>
        </div>
      )}

      {identity.status === "skipped" && (
        <p className="identity-status-panel-skipped">
          Character Identity Continuity: skipped -- no identity reference could
          be resolved for the Character(s) in this take. This is not a failed
          score.
        </p>
      )}

      {needsAttention.length > 0 && (
        <div className="identity-status-panel-characters">
          {needsAttention.map((character) => (
            <div
              key={character.character_id}
              className="identity-status-panel-character"
            >
              <p className="identity-status-panel-character-title">
                <Badge tone={characterTone(character.effective_status)}>
                  {character.effective_status}
                </Badge>
                {character.character_name}
                {character.score !== null && (
                  <span className="identity-status-panel-score">
                    score {character.score}
                  </span>
                )}
              </p>

              {character.drift.length > 0 && (
                <ul className="identity-status-panel-drift">
                  {character.drift.map((entry) => (
                    <li key={entry.trait}>{entry.message}</li>
                  ))}
                </ul>
              )}

              {!character.drift.length && character.reason && (
                <p className="identity-status-panel-reason">{character.reason}</p>
              )}

              {character.override ? (
                <p className="identity-status-panel-override-note">
                  Manually overridden by {character.override.reviewed_by}: "
                  {character.override.reason}"
                </p>
              ) : (
                character.effective_status !== "evaluation_error" && (
                  <div className="identity-status-panel-actions">
                    <Button requires="media.approve"
                      variant="ghost"
                      disabled={busy}
                      onClick={() =>
                        setOverrideOpenFor((current) =>
                          current === character.character_id
                            ? null
                            : character.character_id,
                        )
                      }
                    >
                      Override
                    </Button>
                  </div>
                )
              )}

              {overrideOpenFor === character.character_id && (
                <div className="identity-status-panel-override-form">
                  <textarea
                    className="identity-status-panel-override-input"
                    placeholder="Why is this identity drift acceptable? (e.g. intentional costume change, reference set stale)"
                    value={reason}
                    onChange={(event) => setReason(event.target.value)}
                    rows={2}
                  />
                  <div className="identity-status-panel-actions">
                    <Button requires="media.approve"
                      disabled={busy || !reason.trim()}
                      onClick={() => submitOverride(character.character_id)}
                    >
                      Save Override
                    </Button>
                    <Button
                      variant="secondary"
                      disabled={busy}
                      onClick={() => setOverrideOpenFor(null)}
                    >
                      Cancel
                    </Button>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
