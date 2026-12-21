import { useEffect, useRef, useState } from "react";

import {
  ARTWORK_CATEGORIES,
  approveArtwork,
  approveArtworkTake,
  attachAsset,
  createArtwork,
  evaluateArtworkTakeQuality,
  generateArtwork,
  getArtwork,
  publishArtworkTake,
  rejectArtwork,
  rejectArtworkTake,
  setPortraitSlot,
  updateArtwork,
} from "../../../api/artwork-authoring";

import type { ArtworkDetail, ArtworkTakeSummary } from "../../../api/artwork-authoring";

import { mediaUrl } from "../../../api/media";

import { Badge, Button, Card, FormField, TextArea } from "../../ui";
import type { BadgeTone } from "../../ui";

import "./ArtworkAuthoringPanel.css";
import useWriteAccess from "../../../hooks/useWriteAccess";

interface ArtworkAuthoringPanelProps {
  artworkId: string;
  characterId: string | null;
  onChanged: () => void;
  onCreatedVersion: (newArtworkId: string) => void;
}

/** v0.69.0 -- "Artwork Studio Polish". Aligned to the user's own
 * requested semantic scheme (green=Published/LIVE, yellow=Approved,
 * blue=Generated/draft, red=Rejected) so the gallery reads at a
 * glance. Note this reassigns what v0.65.0-v0.68.0 used: `approved`
 * was `success`(green) before -- now `warning`(yellow), reserving
 * green exclusively for the one take that's actually live. */
function statusTone(status: string): BadgeTone {
  if (status === "approved") return "warning";
  if (status === "rejected") return "danger";
  return "brand";
}

/** Human-readable label for an approval_status value -- "draft" reads
 * as "Generated" in the UI (a take that exists but hasn't been
 * reviewed yet), matching the user's own vocabulary for the status. */
function statusLabel(status: string): string {
  if (status === "draft") return "Generated";
  if (status === "approved") return "Approved";
  if (status === "rejected") return "Rejected";
  return status;
}

/** v1.4.0 -- "Artwork Quality Gate Foundation". Tone for a take's own
 * `quality.status` (PASS/WARNING/FAIL) -- deliberately distinct from
 * `statusTone()` above, which reads `approval_status` (a human
 * review decision), not `quality.status` (a deterministic machine
 * verdict against the Foundation's `ArtworkQualityProfile`). */
function qualityTone(status: string | undefined): BadgeTone {
  if (status === "PASS") return "success";
  if (status === "WARNING") return "warning";
  if (status === "FAIL") return "danger";
  return "neutral";
}

/** `v1`, `v2`, ... -- a take's position (1-indexed) in its Artwork
 * slot's own take history, sorted ascending by id (the same order
 * `list_takes()`/`ArtworkTakeSummary[]` already returns). Humans
 * recognize "v2" faster than `NUM-ARTTAKE-000002` -- the raw id stays
 * available as the card's own title attribute / first line for
 * anyone who needs it. */
function takeVersionLabel(index: number): string {
  return `v${index + 1}`;
}

/** A compact, human-readable provenance line for one take -- provider
 * + model version, generation date, seed, and governed-prompt-builder
 * version, pulled from the take's own `generation` block (v0.68.0 --
 * "Artwork Studio Redesign" added `seed`/`prompt_version` recording;
 * older takes generated before that release simply omit those
 * segments rather than showing a placeholder). */
function formatProvenance(take: ArtworkTakeSummary): string {
  const generation = take.generation as Record<string, unknown>;
  const providerId =
    typeof generation.provider_id === "string" ? generation.provider_id : "";
  const providerVersion =
    typeof generation.provider_version === "string"
      ? generation.provider_version
      : "";
  const requestedAt =
    typeof generation.requested_at === "string" ? generation.requested_at : "";
  const promptVersion =
    typeof generation.prompt_version === "string" ? generation.prompt_version : "";
  const generationParams =
    (generation.generation_params as Record<string, unknown> | undefined) ?? {};
  const seed = generationParams.seed;

  const { width, height, format } = take.image;

  const segments: string[] = [];

  if (providerId) {
    segments.push(providerVersion ? `${providerId} v${providerVersion}` : providerId);
  }

  if (width && height) segments.push(`${width}\u00d7${height}`);
  if (format) segments.push(format.toUpperCase());
  if (requestedAt) segments.push(requestedAt);
  if (seed !== undefined && seed !== null) segments.push(`seed ${String(seed)}`);
  if (promptVersion) segments.push(`prompt v${promptVersion}`);

  return segments.length > 0 ? segments.join(" · ") : "No provenance recorded.";
}

/**
 * v0.65.0 -- "Canon Authoring Studio". Closes the Artwork half of the
 * Author -> Generate -> Review -> Approve -> Compile -> Experience
 * loop: `ArtworkStudio.tsx` (v0.54.0) has always been read-only, this
 * adds the write side against `/api/artwork-authoring` -- edit
 * prompt/metadata, attach an asset file, approve/reject, select the
 * portrait slot, and create a new version (a fresh `Artwork` record
 * with `supersedes` pointing at this one). v0.67.0 added take
 * generation/review/publish. v0.68.0 -- "Artwork Studio Redesign"
 * restructured the panel around the published image as the hero
 * element (rather than treating prompt/metadata/buttons as equally
 * weighted with the artwork itself), and turned "Generated Takes"
 * into a thumbnail-first "Generation History" -- humans recognize
 * images before ids.
 */
export default function ArtworkAuthoringPanel({
  artworkId,
  characterId,
  onChanged,
  onCreatedVersion,
}: ArtworkAuthoringPanelProps) {
  const [detail, setDetail] = useState<ArtworkDetail | null>(null);
  const [busy, setBusy] = useState(false);
  const writeAccess = useWriteAccess(); // C3
  const [error, setError] = useState("");
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [previousDetail, setPreviousDetail] = useState<ArtworkDetail | null>(
    null,
  );
  const [showComparison, setShowComparison] = useState(false);
  const [comparisonError, setComparisonError] = useState("");
  const [comparisonBusy, setComparisonBusy] = useState(false);

  const [generating, setGenerating] = useState(false);
  const [takeBusyId, setTakeBusyId] = useState<string | null>(null);  const [qualityBusyId, setQualityBusyId] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    setShowComparison(false);
    setPreviousDetail(null);
    setComparisonError("");

    getArtwork(artworkId)
      .then((loaded) => {
        if (!cancelled) setDetail(loaded);
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setError(
            caught instanceof Error ? caught.message : "Failed to load Artwork.",
          );
        }
      });

    return () => {
      cancelled = true;
    };
  }, [artworkId]);

  async function refresh() {
    const loaded = await getArtwork(artworkId);
    setDetail(loaded);
  }

  async function handleSaveFields() {
    if (!detail) return;

    setBusy(true);
    setError("");

    try {
      const saved = await updateArtwork(detail.id, {
        category: detail.category,
        source_prompt: detail.source_prompt,
        notes: detail.notes,
      });
      setDetail(saved);
      onChanged();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Failed to save.");
    } finally {
      setBusy(false);
    }
  }

  async function handleAttachAsset(file: File) {
    setBusy(true);
    setError("");

    try {
      await attachAsset(artworkId, file);
      await refresh();
      onChanged();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Failed to attach asset.");
    } finally {
      setBusy(false);
    }
  }

  async function handleApprove() {
    setBusy(true);
    setError("");

    try {
      await approveArtwork(artworkId);
      await refresh();
      onChanged();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Failed to approve.");
    } finally {
      setBusy(false);
    }
  }

  async function handleReject() {
    setBusy(true);
    setError("");

    try {
      await rejectArtwork(artworkId, "Rejected in Studio.");
      await refresh();
      onChanged();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Failed to reject.");
    } finally {
      setBusy(false);
    }
  }

  async function handleTogglePortraitSlot() {
    if (!detail) return;

    setBusy(true);
    setError("");

    try {
      await setPortraitSlot(artworkId, !detail.portrait_slot);
      await refresh();
      onChanged();
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "Failed to update portrait slot.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function handleGenerate() {
    setGenerating(true);
    setError("");

    try {
      await generateArtwork(artworkId);
      await refresh();
      onChanged();
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "Failed to generate artwork.",
      );
    } finally {
      setGenerating(false);
    }
  }

  async function handleTakeAction(
    takeId: string,
    action: "approve" | "reject" | "publish",
  ) {
    setTakeBusyId(takeId);
    setError("");

    try {
      if (action === "approve") await approveArtworkTake(takeId);
      else if (action === "reject")
        await rejectArtworkTake(takeId, "Rejected in Studio.");
      else await publishArtworkTake(takeId);

      await refresh();
      onChanged();
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : `Failed to ${action} take.`,
      );
    } finally {
      setTakeBusyId(null);
    }
  }

  async function handleEvaluateQuality(takeId: string) {
    setQualityBusyId(takeId);
    setError("");

    try {
      await evaluateArtworkTakeQuality(takeId);
      await refresh();
      onChanged();
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "Failed to evaluate quality.",
      );
    } finally {
      setQualityBusyId(null);
    }
  }

  async function handleToggleComparison() {
    if (!detail || !detail.supersedes) return;

    if (showComparison) {
      setShowComparison(false);
      return;
    }

    setComparisonBusy(true);
    setComparisonError("");

    try {
      const loaded = await getArtwork(detail.supersedes);
      setPreviousDetail(loaded);
      setShowComparison(true);
    } catch (caught) {
      setComparisonError(
        caught instanceof Error
          ? caught.message
          : "Failed to load previous version.",
      );
    } finally {
      setComparisonBusy(false);
    }
  }

  async function handleCreateVersion() {
    if (!detail || !characterId) return;

    setBusy(true);
    setError("");

    try {
      const published = await createArtwork({
        character_id: characterId,
        category: detail.category,
        name: `${detail.name} (v2)`,
        source_prompt: detail.source_prompt,
        supersedes: detail.id,
      });
      onCreatedVersion(published.id);
      onChanged();
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "Failed to create new version.",
      );
    } finally {
      setBusy(false);
    }
  }

  if (!detail) {
    return (
      <Card title="Author Artwork">
        {error ? <p className="artwork-authoring-error">{error}</p> : <p>Loading...</p>}
      </Card>
    );
  }

  const hasHeroImage = Boolean(detail.image_path || detail.published_take_id);
  const publishedTakeIndex = detail.takes.findIndex((take) => take.published);
  const publishedVersionLabel =
    publishedTakeIndex >= 0 ? takeVersionLabel(publishedTakeIndex) : null;

  return (
    <Card className="artwork-authoring-panel">
      {/* ---------------------------------------------------- Hero --
          v0.68.0: the artwork itself leads -- large image first,
          identity/status/version as a badge row directly beneath it,
          primary actions right there too, so nothing about "what is
          this and what state is it in" requires scrolling past
          form fields first. */}
      <div className="artwork-authoring-hero">
        {hasHeroImage ? (
          <img
            key={detail.published_take_id ?? detail.id}
            className="artwork-authoring-hero-image"
            src={mediaUrl("artwork", detail.id)}
            alt={detail.name}
          />
        ) : (
          <div className="artwork-authoring-hero-image-empty">
            No image generated yet -- use Generate below to produce
            the first candidate.
          </div>
        )}

        <h3 className="artwork-authoring-hero-title">{detail.name}</h3>

        <div className="artwork-authoring-hero-badges">
          <Badge tone={statusTone(detail.approval_status)}>
            {statusLabel(detail.approval_status)}
          </Badge>
          {publishedVersionLabel && (
            <Badge tone="success" className="artwork-authoring-live-badge">
              ★ LIVE — {publishedVersionLabel}
            </Badge>
          )}
          {detail.portrait_slot && <Badge tone="creative">Portrait Slot</Badge>}
        </div>

        <div className="artwork-authoring-hero-actions">
          <Button requires="media.generate" onClick={handleGenerate} disabled={generating}>
            {generating ? "Generating..." : "Generate"}
          </Button>
          <Button requires="canon.write" variant="secondary" onClick={handleApprove} disabled={busy}>
            Approve
          </Button>
          <Button requires="canon.write" variant="secondary" onClick={handleReject} disabled={busy}>
            Reject
          </Button>
          <Button requires="canon.write"
            variant="secondary"
            onClick={handleTogglePortraitSlot}
            disabled={busy || detail.approval_status !== "approved"}
          >
            {detail.portrait_slot ? "Unset Portrait Slot" : "Select as Portrait"}
          </Button>
          <Button requires="canon.write"
            variant="secondary"
            onClick={handleCreateVersion}
            disabled={busy || !characterId}
          >
            + New Version
          </Button>
          {detail.supersedes && (
            <Button
              variant="secondary"
              onClick={handleToggleComparison}
              disabled={comparisonBusy}
            >
              {showComparison
                ? "Hide Comparison"
                : `Compare with ${detail.supersedes}`}
            </Button>
          )}
        </div>

        {error && <p className="artwork-authoring-error">{error}</p>}
      </div>

      {/* ------------------------------------------- Prompt & Metadata
          Kept fully editable (this is still how a governed prompt's
          source fields ultimately trace back, and how a manual asset
          gets attached), but visually secondary to the hero above. */}
      <section className="artwork-authoring-section artwork-authoring-metadata">
        <h4>Prompt &amp; Metadata</h4>

        <FormField label="Category">
          <select
            className="artwork-authoring-category-select"
            value={detail.category}
            onChange={(event) =>
              setDetail({ ...detail, category: event.target.value })
            }
          >
            {ARTWORK_CATEGORIES.map((category) => (
              <option key={category} value={category}>
                {category}
              </option>
            ))}
          </select>
        </FormField>

        <FormField label="Source Prompt">
          <TextArea
            rows={3}
            value={detail.source_prompt}
            onChange={(event) =>
              setDetail({ ...detail, source_prompt: event.target.value })
            }
          />
        </FormField>

        <FormField label="Notes">
          <TextArea
            rows={2}
            value={detail.notes}
            onChange={(event) => setDetail({ ...detail, notes: event.target.value })}
          />
        </FormField>

        <FormField
          label="Attach Asset"
          description="PNG, JPG, WEBP, GIF, or SVG -- saved as image.<ext> in this record's own directory."
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".png,.jpg,.jpeg,.webp,.gif,.svg"
            {...writeAccess.control("canon.write", busy)}
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) void handleAttachAsset(file);
            }}
          />
        </FormField>

        <Button requires="canon.write" variant="secondary" onClick={handleSaveFields} disabled={busy}>
          Save Fields
        </Button>
      </section>

      {/* ---------------------------------------------- Generation
          History -- thumbnail-first cards, newest-looking data
          (version label, status, published) up top on each card,
          provenance as a single compact line, actions inline. */}
      <section className="artwork-authoring-section">
        <h4>Generation History</h4>

        {detail.takes.length === 0 && (
          <p className="artwork-authoring-empty-note">
            No takes generated yet -- click Generate above to produce v1.
          </p>
        )}

        <div className="artwork-authoring-take-grid">
          {detail.takes.map((take, index) => (
            <div key={take.id} className="artwork-authoring-take-card">
              <img
                className="artwork-authoring-take-thumb"
                src={mediaUrl("artwork-take", take.id)}
                alt={take.name}
                title={take.id}
              />

              <div className="artwork-authoring-take-card-header">
                <strong>{takeVersionLabel(index)}</strong>
                <div className="artwork-authoring-take-card-badges">
                  <Badge tone={statusTone(take.approval_status)}>
                    {statusLabel(take.approval_status)}
                  </Badge>
                  {take.published && (
                    <Badge tone="success" className="artwork-authoring-live-badge">
                      ★ LIVE
                    </Badge>
                  )}
                </div>
              </div>

              <small
                className="artwork-authoring-take-provenance"
                title={`${take.id} · ${take.image.width ?? "?"}x${take.image.height ?? "?"}px · ${take.validation.passed ? "validation passed" : "validation failed"}`}
              >
                {formatProvenance(take)}
              </small>

              {/* -------------------------------------------- Quality
                  v1.4.0 -- "Artwork Quality Gate Foundation". `Numeria
                  verifying what it generated`, not `judging whether
                  the art is good` -- a PASS/WARNING/FAIL badge plus
                  every individual check's outcome, read straight from
                  the take's own recorded `quality:` block (empty
                  until evaluated at least once). */}
              <div className="artwork-authoring-take-quality">
                {take.quality?.status ? (
                  <>
                    <Badge tone={qualityTone(take.quality.status)}>
                      Quality: {take.quality.status}
                    </Badge>
                    {take.quality.checks && take.quality.checks.length > 0 && (
                      <ul className="artwork-authoring-take-quality-checks">
                        {take.quality.checks
                          .filter((check) => !check.passed)
                          .map((check) => (
                            <li
                              key={check.code}
                              className={
                                check.blocking
                                  ? "artwork-authoring-take-quality-check-fail"
                                  : "artwork-authoring-take-quality-check-warn"
                              }
                            >
                              {check.label}: {check.message}
                            </li>
                          ))}
                      </ul>
                    )}
                  </>
                ) : (
                  <span className="artwork-authoring-take-quality-none">
                    Not evaluated
                  </span>
                )}
                <Button requires="media.approve"
                  variant="secondary"
                  disabled={qualityBusyId === take.id}
                  onClick={() => handleEvaluateQuality(take.id)}
                >
                  {qualityBusyId === take.id
                    ? "Evaluating..."
                    : take.quality?.status
                      ? "Re-evaluate Quality"
                      : "Evaluate Quality"}
                </Button>
              </div>

              <div className="artwork-authoring-take-actions">
                <Button requires="media.approve"
                  variant="secondary"
                  disabled={
                    takeBusyId === take.id || take.approval_status === "approved"
                  }
                  onClick={() => handleTakeAction(take.id, "approve")}
                >
                  Approve
                </Button>
                <Button requires="media.approve"
                  variant="secondary"
                  disabled={takeBusyId === take.id}
                  onClick={() => handleTakeAction(take.id, "reject")}
                >
                  Reject
                </Button>
                <Button requires="media.publish"
                  disabled={
                    takeBusyId === take.id ||
                    take.approval_status !== "approved" ||
                    take.published
                  }
                  onClick={() => handleTakeAction(take.id, "publish")}
                >
                  Publish
                </Button>
              </div>
            </div>
          ))}
        </div>
      </section>

      {comparisonError && (
        <p className="artwork-authoring-error">{comparisonError}</p>
      )}

      {showComparison && previousDetail && (
        <section className="artwork-authoring-section">
          <h4>Version Comparison</h4>
          <div className="artwork-authoring-compare">
            <div className="artwork-authoring-preview-block">
              <span className="artwork-authoring-preview-label">
                {previousDetail.id} (previous -- {previousDetail.approval_status})
              </span>
              {previousDetail.image_path || previousDetail.published_take_id ? (
                <img
                  className="artwork-authoring-preview-image"
                  src={mediaUrl("artwork", previousDetail.id)}
                  alt={previousDetail.name}
                />
              ) : (
                <div className="artwork-authoring-preview-empty">
                  No asset attached.
                </div>
              )}
            </div>

            <div className="artwork-authoring-preview-block">
              <span className="artwork-authoring-preview-label">
                {detail.id} (this version -- {detail.approval_status})
              </span>
              {hasHeroImage ? (
                <img
                  className="artwork-authoring-preview-image"
                  src={mediaUrl("artwork", detail.id)}
                  alt={detail.name}
                />
              ) : (
                <div className="artwork-authoring-preview-empty">
                  No asset attached.
                </div>
              )}
            </div>
          </div>
        </section>
      )}
    </Card>
  );
}
