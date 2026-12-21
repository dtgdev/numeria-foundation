import { useEffect, useState } from "react";

import { mediaUrl } from "../../api/media";
import {
  approveArtworkTake,
  evaluateArtworkTakeQuality,
  generateArtwork,
  generateForSceneTarget,
  publishArtworkTake,
  rejectArtworkTake,
  requestManualQualityReview,
} from "../../api/artwork-authoring";
import {
  fetchArtworkHistory,
  type AssetDetail,
  type ArtworkVersionHistory,
} from "../../api/asset-management";
import QualityStatusPanel from "../../components/artwork/QualityStatusPanel";
import NativeWriteButton from "../../components/ui/Button/NativeWriteButton";

const STATUS_LABELS: Record<string, string> = {
  published: "Published",
  approved: "Approved",
  rejected: "Rejected",
  draft: "Draft",
};

// v1.6.7 -- "Asset Kind Badge". Mirrors AssetManagementStudio.tsx's
// own KIND_LABELS -- kept as a second small const rather than a
// shared import, matching this component's existing STATUS_LABELS
// duplication above (both files intentionally keep their own display
// labels rather than sharing a labels module, since the two never
// need to change in lockstep).
const KIND_LABELS: Record<string, string> = {
  character: "Character",
  scene: "Scene",
};

/** v1.4.0 -- "Artwork Quality Gate Foundation". Tone class suffix for
 * a take's own `quality.status` (PASS/WARNING/FAIL) -- deliberately
 * distinct from the `asset-status-*` classes above, which read
 * `approval_status` (a human review decision), not `quality.status`
 * (a deterministic machine verdict against the Foundation's
 * `ArtworkQualityProfile`). */
function qualityStatusClass(status: string | undefined): string {
  if (status === "PASS") return "asset-quality-pass";
  if (status === "WARNING") return "asset-quality-warning";
  if (status === "FAIL") return "asset-quality-fail";
  return "asset-quality-none";
}

function formatValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "Not available";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

/** A single labeled metadata row -- "Not available" for anything
 * absent from Canon rather than an empty cell or an error, per the
 * spec's own Metadata Inspection acceptance criterion. */
function MetaRow({ label, value }: { label: string; value: unknown }) {
  return (
    <div className="asset-meta-row">
      <span className="asset-meta-label">{label}</span>
      <span className="asset-meta-value">{formatValue(value)}</span>
    </div>
  );
}

interface AssetDetailPanelProps {
  asset: AssetDetail;
  onSelectTake: (takeId: string) => void;
  onCompareRequest: (takeId: string) => void;
  onChanged: () => void;
}

/** Preview + Metadata Inspector + Version History + Timeline +
 * Actions for one selected `ArtworkTake` -- the right-hand detail
 * pane of the Asset Management Studio. Every action button here
 * (Approve/Reject/Publish/Regenerate) calls the existing
 * `/api/artwork-authoring/...` endpoints verbatim (v0.65.0/v0.67.0) --
 * no approval/publish rule is re-implemented here, per spec ("Studio
 * does not implement approval rules; backend remains the source of
 * truth"). */
export function AssetDetailPanel({
  asset,
  onSelectTake,
  onCompareRequest,
  onChanged,
}: AssetDetailPanelProps) {
  const [history, setHistory] = useState<ArtworkVersionHistory | null>(null);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionBusy, setActionBusy] = useState(false);
  const [imageBroken, setImageBroken] = useState(false);
  const [qualityBusy, setQualityBusy] = useState(false);

  useEffect(() => {
    setHistory(null);
    setHistoryError(null);
    setImageBroken(false);

    if (!asset.artwork_id) return;

    let cancelled = false;
    fetchArtworkHistory(asset.artwork_id)
      .then((response) => {
        if (!cancelled) setHistory(response);
      })
      .catch((error: Error) => {
        if (!cancelled) setHistoryError(error.message);
      });

    return () => {
      cancelled = true;
    };
  }, [asset.artwork_id]);

  async function runAction(action: () => Promise<unknown>) {
    setActionBusy(true);
    setActionError(null);
    try {
      await action();
      onChanged();
    } catch (error) {
      setActionError(error instanceof Error ? error.message : String(error));
    } finally {
      setActionBusy(false);
    }
  }

  async function handleEvaluateQuality() {
    setQualityBusy(true);
    setActionError(null);
    try {
      await evaluateArtworkTakeQuality(asset.id);
      onChanged();
    } catch (error) {
      setActionError(error instanceof Error ? error.message : String(error));
    } finally {
      setQualityBusy(false);
    }
  }

  // v1.14.3 -- "Artwork Quality Evaluation Transparency". Same
  // governed fallback as ArtworkGenerationPanel.tsx's own handler --
  // records a `manual_review` block, never overwrites the automated
  // `status`/`checks`/`error`.
  async function handleRequestManualReview(reason: string) {
    setQualityBusy(true);
    setActionError(null);
    try {
      await requestManualQualityReview(asset.id, reason);
      onChanged();
    } catch (error) {
      setActionError(error instanceof Error ? error.message : String(error));
    } finally {
      setQualityBusy(false);
    }
  }

  const generationMetadata = asset.generation ?? {};
  const providerMetadata =
    (generationMetadata["provider_metadata"] as Record<string, unknown> | undefined) ?? null;

  return (
    <div className="asset-detail-panel">
      <header className="asset-detail-header">
        <h2>{asset.name}</h2>
        <span className={`asset-status-badge asset-status-${asset.status}`}>
          {STATUS_LABELS[asset.status] ?? asset.status}
        </span>
        {asset.artwork_kind && (
          <span className={`asset-kind-badge asset-kind-${asset.artwork_kind}`}>
            {KIND_LABELS[asset.artwork_kind] ?? asset.artwork_kind}
          </span>
        )}
      </header>

      <div className="asset-detail-preview">
        {imageBroken ? (
          <div className="asset-preview-placeholder">
            Preview unavailable -- image file could not be loaded for this take.
          </div>
        ) : (
          <img
            key={asset.id}
            src={mediaUrl("artwork-take", asset.id)}
            alt={asset.name}
            onError={() => setImageBroken(true)}
          />
        )}
      </div>

      <section className="asset-detail-actions">
        <NativeWriteButton requires="media.approve"
          type="button"
          disabled={actionBusy || asset.published}
          onClick={() => runAction(() => approveArtworkTake(asset.id))}
        >
          Approve
        </NativeWriteButton>
        <NativeWriteButton requires="media.approve"
          type="button"
          disabled={actionBusy || asset.published}
          onClick={() => runAction(() => rejectArtworkTake(asset.id))}
        >
          Reject
        </NativeWriteButton>
        <NativeWriteButton requires="media.publish"
          type="button"
          disabled={actionBusy || asset.status !== "approved"}
          onClick={() => runAction(() => publishArtworkTake(asset.id))}
        >
          Publish
        </NativeWriteButton>
        <NativeWriteButton requires="media.generate"
          type="button"
          disabled={actionBusy || !asset.artwork_id}
          onClick={() => {
            if (!asset.artwork_id) return;
            // v1.6.7 -- fixes a latent bug this release's own "Asset
            // Kind Badge" investigation surfaced: this button always
            // called `generateArtwork()` -- the Character-only
            // `POST /artwork/{artwork_id}/generate` endpoint, which
            // calls `generate_take()` and 404s/errors against a
            // `SceneArtwork` id. A Scene take now regenerates through
            // `generateForSceneTarget()` (v1.6.6's own `POST
            // /scene-illustration/generate`) instead, matching
            // whichever slot type `asset.artwork_kind` actually names.
            if (asset.artwork_kind === "scene") {
              runAction(() => generateForSceneTarget({ scene_artwork_id: asset.artwork_id! }));
            } else {
              runAction(() => generateArtwork(asset.artwork_id!));
            }
          }}
        >
          Regenerate
        </NativeWriteButton>
        <button type="button" disabled={actionBusy} onClick={() => onCompareRequest(asset.id)}>
          Compare this version...
        </button>
      </section>
      {actionError && <p className="asset-detail-error">{actionError}</p>}

      <section className="asset-detail-section">
        <h3>Metadata</h3>
        <MetaRow label="Take ID" value={asset.id} />
        <MetaRow label="Generation Provider" value={asset.provider_id} />
        <MetaRow label="Provider Version" value={asset.provider_version} />
        <MetaRow label="Model" value={asset.model} />
        <MetaRow label="Generated" value={asset.requested_at} />
        <MetaRow label="Resolution" value={
          asset.image.width && asset.image.height
            ? `${asset.image.width}x${asset.image.height}`
            : null
        } />
        <MetaRow label="File Size (bytes)" value={asset.image.file_size_bytes} />
        <MetaRow label="Validation Passed" value={asset.validation.passed} />
        <MetaRow
          label={asset.artwork_kind === "scene" ? "Scene" : "Character"}
          value={
            asset.artwork_kind === "scene"
              ? asset.scene_name ?? asset.scene_id
              : asset.character_name ?? asset.character_id
          }
        />
        <MetaRow label="Book" value={asset.book_id} />
        <MetaRow label="Production" value={asset.production_id} />
        <MetaRow label="Notes" value={asset.notes} />
      </section>

      <section className="asset-detail-section">
        <h3>Quality</h3>
        <div className={`asset-quality-card ${qualityStatusClass(asset.quality?.status)}`}>
          <span className="asset-quality-status">
            {asset.quality?.status ? `Quality: ${asset.quality.status}` : "Not evaluated"}
          </span>
          {/* v1.14.3 -- "Artwork Quality Evaluation Transparency".
              Replaces the old flat failed-checks `<ul>` with the
              shared panel used everywhere else a take's `quality:`
              block is shown -- same evaluator-error vs
              checks-failed split, same manual-review fallback. */}
          <QualityStatusPanel
            quality={asset.quality}
            busy={qualityBusy}
            onReevaluate={handleEvaluateQuality}
            onRequestManualReview={handleRequestManualReview}
          />
          <NativeWriteButton requires="media.approve" type="button" disabled={qualityBusy} onClick={handleEvaluateQuality}>
            {qualityBusy
              ? "Evaluating..."
              : asset.quality?.status
                ? "Re-evaluate Quality"
                : "Evaluate Quality"}
          </NativeWriteButton>
        </div>
      </section>

      <section className="asset-detail-section">
        <h3>Generation Provenance</h3>
        <MetaRow label="Prompt Hash" value={providerMetadata?.["normalized_prompt_checksum"]} />
        <MetaRow label="Output Hash" value={providerMetadata?.["output_checksum"]} />
        <MetaRow label="Request ID" value={providerMetadata?.["external_request_id"]} />
        <MetaRow label="Revised Prompt" value={providerMetadata?.["revised_prompt"]} />
        <MetaRow
          label="Generation Parameters"
          value={generationMetadata["generation_params"] ?? providerMetadata?.["request_parameters"]}
        />
        <MetaRow label="Seed" value={generationMetadata["generation_params"] ? (generationMetadata["generation_params"] as Record<string, unknown>)["seed"] : null} />
        <MetaRow label="Prompt Version" value={generationMetadata["prompt_version"]} />
      </section>

      <section className="asset-detail-section">
        <h3>Version History{asset.artwork_id ? ` -- ${asset.artwork_id}` : ""}</h3>
        {!asset.artwork_id && <p className="asset-status-note">This take has no parent Artwork reference.</p>}
        {historyError && <p className="asset-detail-error">{historyError}</p>}
        {history && (
          <ul className="asset-version-list">
            {history.takes.map((version) => (
              <li key={version.id}>
                <button
                  type="button"
                  className={
                    "asset-version-item" + (version.id === asset.id ? " asset-version-item-active" : "")
                  }
                  onClick={() => onSelectTake(version.id)}
                >
                  <span className={`asset-status-dot asset-status-${version.status}`} />
                  {version.name}
                  {version.id === history.published_take_id && (
                    <span className="asset-published-tag">current</span>
                  )}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      {history && history.takes.length > 1 && (
        <section className="asset-detail-section">
          <h3>Timeline</h3>
          <div className="asset-timeline">
            {history.takes.map((version, index) => (
              <div className="asset-timeline-step" key={version.id}>
                <span className="asset-timeline-generate">Generate</span>
                <span className={`asset-timeline-outcome asset-status-${version.status}`}>
                  {STATUS_LABELS[version.status] ?? version.status}
                </span>
                {index < history.takes.length - 1 && <span className="asset-timeline-arrow">&#8595;</span>}
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

export default AssetDetailPanel;
