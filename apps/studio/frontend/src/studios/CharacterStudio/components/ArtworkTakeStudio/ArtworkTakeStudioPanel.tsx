import { useEffect, useRef, useState } from "react";

import {
  approveArtworkTake,
  evaluateArtworkTakeIdentity,
  evaluateArtworkTakeQuality,
  generateForTarget,
  getArtwork,
  publishArtworkTake,
  regenerateWithIdentityLock,
  rejectArtworkTake,
  requestManualIdentityOverride,
  requestManualQualityReview,
  updateArtwork,
  uploadArtworkTake,
} from "../../../../api/artwork-authoring";
import type {
  ArtworkDetail,
  ArtworkTakeSummary,
} from "../../../../api/artwork-authoring";

import PublishedArtworkCard from "../../../../components/artwork/PublishedArtworkCard";
import ArtworkTakeGallery from "../../../../components/artwork/ArtworkTakeGallery";
import PublishTakeDialog from "../../../../components/artwork/PublishTakeDialog";
import {
  findPublishedTake,
  formatGeneratedAt,
  providerLabel,
  statusLabel,
  statusTone,
} from "../../../../shared/artwork/artworkTakeProfile";

import { Badge, Button, Card, StatusMessage, TextInput } from "../../../../components/ui";

import "./ArtworkTakeStudioPanel.css";
import useWriteAccess from "../../../../hooks/useWriteAccess";

/** v1.28.0 -- "Artwork Take Studio". The PRD's own framing: "The
 * application exposes Canon structure instead of a user workflow" --
 * this is the fix. Where the old Artwork Gallery just listed records
 * and dead-ended, selecting a record now opens this panel: create a
 * take (Generate or Upload), preview it against whatever is currently
 * Published, and walk it through Draft -> Review -> Approve -> Publish
 * without ever needing to know an "ArtworkTake" is a Canon entity.
 *
 * "Dumb view / smart parent" split, same convention as
 * `ArtworkGenerationPanel.tsx`: `ArtworkTakeGallery`, `PublishedArtworkCard`,
 * and `PublishTakeDialog` are reused unmodified from the standalone
 * Artwork Studio -- this component is the new, narrower "smart"
 * container wiring them to a Character-Studio-embedded workflow: no
 * Creative Brief resolution UI, no Scene Illustration mode, no
 * provider picker -- just this Artwork record's own Character and
 * category, resolved automatically the same way `generate-for-target`
 * already does for every other caller. */
export interface ArtworkTakeStudioPanelProps {
  artworkId: string;
  artworkName: string;
  characterId: string;
  characterName: string;
  category: string;
  onClose: () => void;
  //: Called after any mutation that a consuming view (Character
  //: Library, Hero Command Deck, Book pages) needs to know about --
  //: the parent wires this to `refreshStudio()`, the one existing
  //: "refetch everything" mechanism, so publishing here is visible
  //: everywhere else with no page reload.
  onChanged: () => void;
}

export default function ArtworkTakeStudioPanel({
  artworkId,
  artworkName,
  characterId,
  characterName,
  category,
  onClose,
  onChanged,
}: ArtworkTakeStudioPanelProps) {
  const [artwork, setArtwork] = useState<ArtworkDetail | null>(null);
  const writeAccess = useWriteAccess(); // C3
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [busy, setBusy] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [qualityBusy, setQualityBusy] = useState(false);
  const [identityBusy, setIdentityBusy] = useState(false);

  const [galleryOpen, setGalleryOpen] = useState(false);
  const [publishCandidate, setPublishCandidate] = useState<ArtworkTakeSummary | null>(null);

  const [renaming, setRenaming] = useState(false);
  const [nameDraft, setNameDraft] = useState(artworkName);
  const [renameBusy, setRenameBusy] = useState(false);

  const fileInputRef = useRef<HTMLInputElement | null>(null);

  async function refresh() {
    const detail = await getArtwork(artworkId);
    setArtwork(detail);
    return detail;
  }

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    getArtwork(artworkId)
      .then((detail) => {
        if (!cancelled) setArtwork(detail);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [artworkId]);

  useEffect(() => {
    setNameDraft(artworkName);
  }, [artworkName]);

  async function withBusy<T>(setter: (value: boolean) => void, fn: () => Promise<T>): Promise<T | null> {
    setter(true);
    setError(null);
    try {
      return await fn();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      return null;
    } finally {
      setter(false);
    }
  }

  async function handleGenerate() {
    await withBusy(setGenerating, async () => {
      await generateForTarget({ character_id: characterId, category });
      await refresh();
      onChanged();
    });
  }

  async function handleUploadClick() {
    fileInputRef.current?.click();
  }

  async function handleFileSelected(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    await withBusy(setUploading, async () => {
      await uploadArtworkTake(artworkId, file);
      await refresh();
      onChanged();
    });
  }

  async function handleApprove(takeId: string) {
    await withBusy(setBusy, async () => {
      await approveArtworkTake(takeId);
      await refresh();
    });
  }

  async function handleReject(takeId: string) {
    await withBusy(setBusy, async () => {
      await rejectArtworkTake(takeId);
      await refresh();
    });
  }

  function handlePublishClick(take: ArtworkTakeSummary) {
    setPublishCandidate(take);
  }

  async function handleConfirmPublish() {
    if (!publishCandidate) return;
    await withBusy(setBusy, async () => {
      await publishArtworkTake(publishCandidate.id);
      await refresh();
      setPublishCandidate(null);
      setGalleryOpen(false);
      onChanged();
    });
  }

  async function handleRenameSave() {
    const trimmed = nameDraft.trim();
    if (!trimmed || trimmed === artworkName) {
      setRenaming(false);
      return;
    }
    setRenameBusy(true);
    try {
      await updateArtwork(artworkId, { name: trimmed });
      onChanged();
      setRenaming(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setRenameBusy(false);
    }
  }

  async function handleReevaluateQuality(takeId: string) {
    await withBusy(setQualityBusy, async () => {
      await evaluateArtworkTakeQuality(takeId);
      await refresh();
    });
  }

  async function handleRequestManualReview(takeId: string, reason: string) {
    await withBusy(setQualityBusy, async () => {
      await requestManualQualityReview(takeId, reason);
      await refresh();
    });
  }

  async function handleReevaluateIdentity(takeId: string) {
    await withBusy(setIdentityBusy, async () => {
      await evaluateArtworkTakeIdentity(takeId);
      await refresh();
    });
  }

  async function handleRequestIdentityOverride(takeId: string, charId: string, reason: string) {
    await withBusy(setIdentityBusy, async () => {
      await requestManualIdentityOverride(takeId, charId, reason);
      await refresh();
    });
  }

  async function handleRegenerateWithIdentityLock(takeId: string) {
    await withBusy(setIdentityBusy, async () => {
      await regenerateWithIdentityLock(takeId);
      await refresh();
      onChanged();
    });
  }

  const takes = artwork?.takes ?? [];
  const publishedTake = findPublishedTake(takes);

  return (
    <Card
      id="artwork-take-studio"
      title="Artwork Take Studio"
      description={`Create, review, approve, and publish artwork for ${characterName} -- no Canon knowledge required.`}
      action={
        <div className="artwork-take-studio-toolbar">
          <Button variant="ghost" onClick={() => void refresh()} disabled={loading}>
            Refresh
          </Button>
          {takes.length > 0 && (
            <Button variant="ghost" onClick={() => setGalleryOpen(true)}>
              History ({takes.length})
            </Button>
          )}
          <Button variant="secondary" onClick={onClose}>
            Back to Gallery
          </Button>
        </div>
      }
    >
      <input
        ref={fileInputRef}
        type="file"
        accept="image/png"
        className="artwork-take-studio-file-input"
        {...writeAccess.control("canon.write")}
        onChange={(event) => void handleFileSelected(event)}
      />

      {error && <StatusMessage tone="danger">{error}</StatusMessage>}

      {loading && !artwork ? (
        <p>Loading artwork...</p>
      ) : (
        <div className="artwork-take-studio-layout">
          <div className="artwork-take-studio-preview">
            {takes.length === 0 ? (
              <div className="artwork-take-studio-empty">
                <p className="artwork-take-studio-empty-title">
                  No artwork has been created yet.
                </p>
                <p className="artwork-take-studio-empty-subtitle">
                  Choose how to begin.
                </p>
                <div className="artwork-take-studio-empty-actions">
                  <Button requires="media.generate" onClick={() => void handleGenerate()} disabled={generating}>
                    {generating ? "Generating..." : "Generate Artwork"}
                  </Button>
                  <Button requires="canon.write"
                    variant="secondary"
                    onClick={() => void handleUploadClick()}
                    disabled={uploading}
                  >
                    {uploading ? "Uploading..." : "Upload Artwork"}
                  </Button>
                </div>
                <p className="artwork-take-studio-empty-caption">
                  Portrait Coming Soon -- No Artwork Take Published
                </p>
              </div>
            ) : (
              <PublishedArtworkCard
                artwork={artwork}
                targetName={artworkName}
                onViewTakes={() => setGalleryOpen(true)}
                onGenerateNew={() => void handleGenerate()}
                generating={generating}
              />
            )}

            {takes.length > 0 && (
              <Button requires="canon.write"
                variant="ghost"
                onClick={() => void handleUploadClick()}
                disabled={uploading}
              >
                {uploading ? "Uploading..." : "Upload New Version"}
              </Button>
            )}
          </div>

          <div className="artwork-take-studio-metadata">
            <h4>Metadata</h4>

            <dl className="artwork-take-studio-metadata-list">
              <dt>Artwork Name</dt>
              <dd>
                {renaming ? (
                  <span className="artwork-take-studio-rename-row">
                    <TextInput
                      value={nameDraft}
                      onChange={(event) => setNameDraft(event.target.value)}
                      disabled={renameBusy}
                    />
                    <Button requires="canon.write"
                      variant="ghost"
                      onClick={() => void handleRenameSave()}
                      disabled={renameBusy}
                    >
                      Save
                    </Button>
                    <Button
                      variant="ghost"
                      onClick={() => {
                        setNameDraft(artworkName);
                        setRenaming(false);
                      }}
                      disabled={renameBusy}
                    >
                      Cancel
                    </Button>
                  </span>
                ) : (
                  <span className="artwork-take-studio-rename-row">
                    {artworkName}
                    <Button requires="canon.write" variant="ghost" onClick={() => setRenaming(true)}>
                      Rename
                    </Button>
                  </span>
                )}
              </dd>

              <dt>Artwork Type</dt>
              <dd>{category || "uncategorized"}</dd>

              <dt>Character</dt>
              <dd>{characterName}</dd>

              <dt>Current Published Take</dt>
              <dd>
                {publishedTake ? (
                  <Badge tone="success">
                    Take {publishedTake.id.split("-").pop()}
                  </Badge>
                ) : (
                  <Badge tone="neutral">None published</Badge>
                )}
              </dd>

              <dt>Approval Status</dt>
              <dd>
                <Badge tone={artwork ? statusTone(artwork.approval_status) : "neutral"}>
                  {artwork ? statusLabel(artwork.approval_status) : "--"}
                </Badge>
              </dd>

              <dt>Published Status</dt>
              <dd>
                <Badge tone={artwork?.published_take_id ? "success" : "warning"}>
                  {artwork?.published_take_id ? "Published" : "Not Published"}
                </Badge>
              </dd>

              {publishedTake && (
                <>
                  <dt>Generator</dt>
                  <dd>{providerLabel(publishedTake)}</dd>

                  <dt>Last Updated</dt>
                  <dd>
                    {formatGeneratedAt(
                      (publishedTake.generation as Record<string, unknown>)?.["generated_at"] ??
                        (publishedTake.generation as Record<string, unknown>)?.["uploaded_at"],
                    )}
                  </dd>

                  <dt>Created By</dt>
                  <dd>
                    {(publishedTake.generation as Record<string, unknown>)?.["source"] ===
                    "manual_upload"
                      ? String(
                          (publishedTake.generation as Record<string, unknown>)?.["uploaded_by"] ||
                            "Manual upload",
                        )
                      : "Generated"}
                  </dd>
                </>
              )}
            </dl>
          </div>
        </div>
      )}

      {artwork && (
        <ArtworkTakeGallery
          open={galleryOpen}
          onClose={() => setGalleryOpen(false)}
          targetName={artworkName}
          artwork={artwork}
          busy={busy}
          onApprove={(takeId) => void handleApprove(takeId)}
          onReject={(takeId) => void handleReject(takeId)}
          onRegenerate={() => void handleGenerate()}
          onPublishClick={handlePublishClick}
          qualityBusy={qualityBusy}
          onReevaluateQuality={(takeId) => void handleReevaluateQuality(takeId)}
          onRequestManualReview={(takeId, reason) =>
            void handleRequestManualReview(takeId, reason)
          }
          identityBusy={identityBusy}
          onReevaluateIdentity={(takeId) => void handleReevaluateIdentity(takeId)}
          onRequestIdentityOverride={(takeId, charId, reason) =>
            void handleRequestIdentityOverride(takeId, charId, reason)
          }
          onRegenerateWithIdentityLock={(takeId) =>
            void handleRegenerateWithIdentityLock(takeId)
          }
        />
      )}

      {publishCandidate && (
        <PublishTakeDialog
          open={publishCandidate !== null}
          onClose={() => setPublishCandidate(null)}
          candidate={publishCandidate}
          replacingTakeShortId={publishedTake ? publishedTake.id.split("-").pop() ?? null : null}
          targetLabel={artworkName}
          impact={null}
          busy={busy}
          onConfirm={() => void handleConfirmPublish()}
        />
      )}
    </Card>
  );
}
