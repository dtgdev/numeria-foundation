import { useState } from "react";

import { Badge, Button } from "../ui";

import "./QualityStatusPanel.css";

/** v1.14.3 -- "Artwork Quality Evaluation Transparency". A structural
 * (not imported) type: `AssetDetail.quality` and `ArtworkTakeSummary.
 * quality` are declared independently in their own api/ modules but
 * are field-for-field identical, both mirroring `numeria_forge.
 * quality.evaluator.QualityReport.to_dict()` -- this interface is the
 * shared shape both satisfy, so one component can render either
 * without either api/ module importing the other. */
export interface QualityStatusPanelCheck {
  code: string;
  label: string;
  passed: boolean;
  blocking: boolean;
  /** v1.16.2 -- "Character Bootstrap Workflow". `false` for a check
   * that simply doesn't apply to this take at all (today, only the
   * Appearance Bible Provenance check on a Character's bootstrap-phase
   * first Turnaround) -- a distinct third state, never folded into
   * `passed`/`blocking`. Defaults to `true` for every check this
   * Foundation produced before this release. */
  applicable?: boolean;
  severity?: string;
  message: string;
}

export interface QualityStatusPanelData {
  status?: string;
  checks?: QualityStatusPanelCheck[];
  error?: { code: string; message: string } | null;
  manual_review?: {
    review_type: string;
    reviewed_by: string;
    reason: string;
    timestamp: string;
  };
}

export interface QualityStatusPanelProps {
  quality: QualityStatusPanelData | undefined;
  busy: boolean;
  onReevaluate: () => void;
  onRequestManualReview: (reason: string) => void;
}

/** The one place this Foundation renders a take's `quality:` block --
 * used by the Artwork Studio Result Card, the Take Gallery preview,
 * and Asset Management's own detail panel, so the fix for "`generation
 * .quality-failed` is too generic" (three failure modes collapsed into
 * one message) only has to happen once.
 *
 *   status === "ERROR"   -> "Quality evaluation could not be
 *                            completed" -- the evaluator itself
 *                            couldn't run. Never a verdict on the
 *                            image. Offers Retry + a governed manual
 *                            review fallback.
 *   status === "FAIL"    -> "Quality Review Required" -- the
 *                            evaluator ran fine and the image did not
 *                            pass one or more blocking checks. The
 *                            image is never hidden; every failed check
 *                            is listed by name.
 *   status === "WARNING" -> an advisory-only check failed (never
 *                            blocks anything) -- a single quiet line.
 *   status === "PASS"    -> nothing extra to show here (the status
 *                            badge elsewhere already says enough).
 *   no status at all     -> not yet evaluated; renders nothing. */
export default function QualityStatusPanel({
  quality,
  busy,
  onReevaluate,
  onRequestManualReview,
}: QualityStatusPanelProps) {
  const [reviewOpen, setReviewOpen] = useState(false);
  const [reason, setReason] = useState("");

  if (!quality?.status) {
    return null;
  }

  const checks = quality.checks ?? [];
  const notApplicable = checks.filter((check) => check.applicable === false);
  const applicableChecks = checks.filter((check) => check.applicable !== false);
  const failedBlocking = applicableChecks.filter((check) => !check.passed && check.blocking);
  const failedAdvisory = applicableChecks.filter((check) => !check.passed && !check.blocking);

  function submitManualReview() {
    if (!reason.trim()) return;
    onRequestManualReview(reason.trim());
    setReviewOpen(false);
    setReason("");
  }

  return (
    <div className="quality-status-panel">
      {/* v1.16.2 -- "Character Bootstrap Workflow". Rendered
        * unconditionally (independent of overall status -- a Character
        * Bootstrap take with nothing else wrong rolls up to PASS, and
        * this note is exactly the kind of transparency that should
        * still show even then), one line per not-applicable check.
        * Never counted as a failure, never hidden as a silent pass. */}
      {notApplicable.length > 0 && (
        <ul className="quality-status-panel-not-applicable">
          {notApplicable.map((check) => (
            <li key={check.code}>
              <Badge tone="neutral">Not Applicable</Badge>
              {check.label}: {check.message}
            </li>
          ))}
        </ul>
      )}

      {quality.status === "ERROR" && (
        <div className="quality-status-panel-error">
          <p className="quality-status-panel-error-title">
            Quality evaluation could not be completed
          </p>
          <p className="quality-status-panel-error-body">
            The image was generated successfully, but Numeria could not evaluate it.
          </p>
          {quality.error?.message && (
            <p className="quality-status-panel-error-reason">
              Reason: {quality.error.message}
            </p>
          )}
          <div className="quality-status-panel-actions">
            <Button requires="media.approve" variant="secondary" disabled={busy} onClick={onReevaluate}>
              {busy ? "Retrying..." : "Retry Evaluation"}
            </Button>
            <Button requires="media.approve"
              variant="ghost"
              disabled={busy}
              onClick={() => setReviewOpen((open) => !open)}
            >
              Request Manual Review
            </Button>
          </div>
        </div>
      )}

      {quality.status === "FAIL" && (
        <div className="quality-status-panel-fail">
          <p className="quality-status-panel-fail-title">
            Quality Review Required —{" "}
            {failedBlocking.length} {failedBlocking.length === 1 ? "check" : "checks"} failed
          </p>
          <ul className="quality-status-panel-checks">
            {failedBlocking.map((check) => (
              <li key={check.code}>
                <Badge tone="danger">Blocking</Badge>
                {check.label}: {check.message}
              </li>
            ))}
            {failedAdvisory.map((check) => (
              <li key={check.code}>
                <Badge tone="neutral">Advisory</Badge>
                {check.label}: {check.message}
              </li>
            ))}
          </ul>
        </div>
      )}

      {quality.status === "WARNING" && failedAdvisory.length > 0 && (
        <p className="quality-status-panel-warning">
          {failedAdvisory.map((check) => check.message).join(" ")}
        </p>
      )}

      {quality.manual_review && (
        <p className="quality-status-panel-manual-review">
          Manually reviewed by {quality.manual_review.reviewed_by}: "{quality.manual_review.reason}"
        </p>
      )}

      {reviewOpen && (
        <div className="quality-status-panel-review-form">
          <textarea
            className="quality-status-panel-review-input"
            placeholder="Why are you approving this by eye? (e.g. reference set unavailable, evaluator down)"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            rows={2}
          />
          <div className="quality-status-panel-actions">
            <Button requires="media.approve" disabled={busy || !reason.trim()} onClick={submitManualReview}>
              Save Manual Review
            </Button>
            <Button variant="secondary" disabled={busy} onClick={() => setReviewOpen(false)}>
              Cancel
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
