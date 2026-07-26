import { useEffect, useRef, useState } from "react";

import {
  ARTWORK_CATEGORIES,
  approveArtwork,
  attachAsset,
  createArtwork,
  getArtwork,
  rejectArtwork,
  setPortraitSlot,
  updateArtwork,
} from "../../../api/artwork-authoring";

import type { ArtworkDetail } from "../../../api/artwork-authoring";

import { mediaUrl } from "../../../api/media";

import { Badge, Button, Card, FormField, TextArea } from "../../ui";
import type { BadgeTone } from "../../ui";

import "./ArtworkAuthoringPanel.css";

interface ArtworkAuthoringPanelProps {
  artworkId: string;
  characterId: string | null;
  onChanged: () => void;
  onCreatedVersion: (newArtworkId: string) => void;
}

function statusTone(status: string): BadgeTone {
  if (status === "approved") return "success";
  if (status === "rejected") return "danger";
  return "warning";
}

/**
 * v0.65.0 -- "Canon Authoring Studio". Closes the Artwork half of the
 * Author -> Generate -> Review -> Approve -> Compile -> Experience
 * loop: `ArtworkStudio.tsx` (v0.54.0) has always been read-only, this
 * adds the write side against `/api/artwork-authoring` -- edit
 * prompt/metadata, attach an asset file, approve/reject, select the
 * portrait slot, and create a new version (a fresh `Artwork` record
 * with `supersedes` pointing at this one).
 */
export default function ArtworkAuthoringPanel({
  artworkId,
  characterId,
  onChanged,
  onCreatedVersion,
}: ArtworkAuthoringPanelProps) {
  const [detail, setDetail] = useState<ArtworkDetail | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [previousDetail, setPreviousDetail] = useState<ArtworkDetail | null>(
    null,
  );
  const [showComparison, setShowComparison] = useState(false);
  const [comparisonError, setComparisonError] = useState("");
  const [comparisonBusy, setComparisonBusy] = useState(false);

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

  return (
    <Card
      title="Author Artwork"
      description={`${detail.name} -- editing prompt, metadata, and review state.`}
      className="artwork-authoring-panel"
    >
      <div>
        <Badge tone={statusTone(detail.approval_status)}>
          {detail.approval_status}
        </Badge>{" "}
        {detail.approval_status === "approved" && (
          <Badge tone="success">Published / Live</Badge>
        )}{" "}
        {detail.portrait_slot && <Badge tone="brand">Portrait Slot</Badge>}
      </div>

      <div className="artwork-authoring-preview-row">
        <div className="artwork-authoring-preview-block">
          <span className="artwork-authoring-preview-label">Image Preview</span>
          {detail.image_path ? (
            <img
              key={detail.id}
              className="artwork-authoring-preview-image"
              src={mediaUrl("artwork", detail.id)}
              alt={detail.name}
            />
          ) : (
            <div className="artwork-authoring-preview-empty">
              No asset attached yet.
            </div>
          )}
        </div>

        <div className="artwork-authoring-preview-block">
          <span className="artwork-authoring-preview-label">
            Portrait Crop Preview
          </span>
          {detail.image_path ? (
            <div
              className="artwork-authoring-crop-preview"
              style={{
                backgroundImage: `url(${mediaUrl("artwork", detail.id)})`,
              }}
            />
          ) : (
            <div className="artwork-authoring-preview-empty">
              No asset attached yet.
            </div>
          )}
        </div>
      </div>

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
          rows={4}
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
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) void handleAttachAsset(file);
          }}
        />
      </FormField>

      {error && <p className="artwork-authoring-error">{error}</p>}

      <div className="artwork-authoring-actions">
        <Button onClick={handleSaveFields} disabled={busy}>
          Save Fields
        </Button>
        <Button variant="secondary" onClick={handleApprove} disabled={busy}>
          Approve
        </Button>
        <Button variant="secondary" onClick={handleReject} disabled={busy}>
          Reject
        </Button>
        <Button
          variant="secondary"
          onClick={handleTogglePortraitSlot}
          disabled={busy || detail.approval_status !== "approved"}
        >
          {detail.portrait_slot ? "Unset Portrait Slot" : "Select as Portrait"}
        </Button>
        <Button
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

      {comparisonError && (
        <p className="artwork-authoring-error">{comparisonError}</p>
      )}

      {showComparison && previousDetail && (
        <div className="artwork-authoring-compare">
          <div className="artwork-authoring-preview-block">
            <span className="artwork-authoring-preview-label">
              {previousDetail.id} (previous -- {previousDetail.approval_status})
            </span>
            {previousDetail.image_path ? (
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
            {detail.image_path ? (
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
      )}
    </Card>
  );
}
