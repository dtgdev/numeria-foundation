import { useMemo, useRef, useState } from "react";

import { Badge, Button, Card, Icon } from "../../components/ui";
import type { BadgeTone } from "../../components/ui";

import { ArtworkAuthoringPanel } from "../../components/authoring/ArtworkAuthoringPanel";
import { ArtworkGenerationPanel } from "../../components/authoring/ArtworkGenerationPanel";

import { useStudio } from "../../hooks";
import { mediaUrl } from "../../api/media";
import { uploadArtworkTake } from "../../api/artwork-authoring";

import {
  ARTWORK_LADDER_STEPS,
  buildVersionChain,
  groupArtworkRecords,
  resolveArtworkLadderStep,
  resolveArtworkPreviewSource,
  resolveArtworkProductionQueue,
  resolveArtworkRecords,
  resolveArtworkStage,
} from "./artworkProfile";
import type { ArtworkRecord } from "./artworkProfile";

import "./ArtworkStudio.css";

function approvalTone(status: string): BadgeTone {
  return status === "approved" ? "success" : "warning";
}

/**
 * v0.54.0 -- "Artwork Studio". A Figma/Lightroom-style browser over
 * every Artwork record in the Canon.
 *
 * v1.6.1 -- "Artwork Generation Experience". Introduced a Generate/
 * Browse mode toggle so producers could actually run the generation
 * pipeline, not just inspect existing records.
 *
 * v5.6.0 -- "The Art Department". The mode toggle is gone. A
 * producer who opened this Studio used to land in either a
 * generator that didn't know what was already made, or a gallery
 * whose own detail view -- for a record it was *already showing* --
 * said "No image generated yet... use the Generate tab above,"
 * sending them away from the exact record they'd come to work on.
 * That's a database-browser interaction model wearing a Studio's
 * clothes.
 *
 * This release replaces both with one workspace, three columns:
 * Artwork Queue (every record, grouped, each carrying a status icon
 * that answers "what state is this in" without opening it) | Preview
 * (the artwork itself, dominant, not a caption for its metadata) |
 * Production (the same `ArtworkGenerationPanel` that has always done
 * the real work of generating/approving/publishing, now anchored to
 * whichever record is selected in the Queue via the cross-Studio
 * `selectEntity` mechanism `ArtworkGenerationPanel` already consumes
 * for Book Studio's Scene deep-links -- extended this release to
 * also recognize a plain `Artwork` selection). A producer never
 * changes tabs to go from "look at this" to "work on this."
 *
 * A real, data-derived Production Queue (`resolveArtworkProductionQueue`,
 * `artworkProfile.ts`) replaces the old single-recommendation
 * `WhatsNextCard` -- every record still needing work, not just the
 * first one, ranked and labelled with a real next action.
 */
export default function ArtworkStudio() {
  const {
    scopedEntities: entities,
    selectEntity,
    setActiveSection,
    refreshStudio,
    refreshNeighbors,
  } = useStudio();

  const [showManualEdit, setShowManualEdit] = useState(false);
  const [uploadBusy, setUploadBusy] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const records = useMemo(() => resolveArtworkRecords(entities), [entities]);
  const groups = useMemo(() => groupArtworkRecords(records), [records]);
  const queue = useMemo(
    () => resolveArtworkProductionQueue(records, entities),
    [records, entities],
  );

  const [selectedId, setSelectedId] = useState<string | null>(null);

  const selected = useMemo(
    () => records.find((record) => record.id === selectedId) ?? records[0] ?? null,
    [records, selectedId],
  );

  const selectedStage = useMemo(
    () => (selected ? resolveArtworkStage(selected, entities) : null),
    [selected, entities],
  );

  const previewSource = useMemo(
    () => (selected ? resolveArtworkPreviewSource(selected, entities) : null),
    [selected, entities],
  );

  const ladderStep = useMemo(
    () => (selected ? resolveArtworkLadderStep(selected, entities) : 0),
    [selected, entities],
  );

  const versionChain = useMemo(
    () => (selected ? buildVersionChain(selected, records) : []),
    [selected, records],
  );

  function focusRecord(record: ArtworkRecord) {
    setSelectedId(record.id);
    setUploadError(null);
    selectEntity(record.id);
  }

  function handleUploadClick() {
    fileInputRef.current?.click();
  }

  async function handleFileSelected(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || !selected) return;

    setUploadBusy(true);
    setUploadError(null);

    try {
      await uploadArtworkTake(selected.id, file);
      await refreshStudio();
      if (selected.characterId) {
        await refreshNeighbors(selected.characterId);
      }
    } catch (error) {
      setUploadError(error instanceof Error ? error.message : "Upload failed.");
    } finally {
      setUploadBusy(false);
    }
  }

  if (records.length === 0) {
    return (
      <div className="artwork-workspace-page">
        <Card
          title="The Art Department"
          description="No Artwork records exist in the Canon yet."
        >
          <p>
            Artwork records are authored directly against the Canon
            (`knowledge/artwork/`) -- once one exists, it appears here
            automatically and Production can generate its first take.
          </p>
        </Card>
      </div>
    );
  }

  return (
    <div className="artwork-workspace-page">
      <header className="artwork-workspace-header">
        <p className="artwork-studio-eyebrow">THE ART DEPARTMENT</p>
        <h2>Artwork Workspace</h2>
        <p>
          {records.length} record{records.length === 1 ? "" : "s"} across the
          Canon.
        </p>
      </header>

      {queue.length > 0 ? (
        <section className="artwork-workspace-queue-card" aria-label="Production Queue">
          <h3>Production Queue</h3>
          <ol className="artwork-workspace-queue-list">
            {queue.slice(0, 8).map((item, index) => (
              <li key={item.record.id}>
                <button type="button" onClick={() => focusRecord(item.record)}>
                  <span className="artwork-workspace-queue-index">{index + 1}</span>
                  <span className="artwork-workspace-queue-icon" aria-hidden="true">
                    {item.stage.icon}
                  </span>
                  <span className="artwork-workspace-queue-text">
                    <strong>
                      {item.actionVerb} {item.record.characterName} --{" "}
                      {item.record.category}
                    </strong>
                    <small>
                      {item.stage.label} · {item.record.name}
                    </small>
                  </span>
                </button>
              </li>
            ))}
          </ol>
        </section>
      ) : (
        <section className="artwork-workspace-queue-card artwork-workspace-queue-complete">
          <Icon name="check" size={20} />
          <div>
            <strong>Every Artwork record is Published or Live.</strong>
            <p>
              Nothing left in the queue -- head to Animation Studio to put
              this artwork to work.
            </p>
          </div>
          <Button variant="secondary" onClick={() => setActiveSection("animation")}>
            Open Animation Studio
          </Button>
        </section>
      )}

      <div className="artwork-workspace-columns">
        <aside className="artwork-workspace-queue-column">
          <header className="artwork-studio-gallery-header">
            <p className="artwork-studio-eyebrow">ARTWORK QUEUE</p>
            <h2>Every Record</h2>
          </header>

          {groups.map((group) => (
            <section key={group.key} className="artwork-studio-group">
              <h3>
                {group.label}
                <span>{group.records.length}</span>
              </h3>

              <ul className="artwork-workspace-item-list">
                {group.records.map((record) => {
                  const stage = resolveArtworkStage(record, entities);
                  return (
                    <li key={`${group.key}-${record.id}`}>
                      <button
                        type="button"
                        className={[
                          "artwork-workspace-item",
                          selected?.id === record.id ? "active" : "",
                        ]
                          .filter(Boolean)
                          .join(" ")}
                        onClick={() => focusRecord(record)}
                      >
                        <span
                          className="artwork-workspace-item-icon"
                          aria-label={stage.label}
                          title={stage.label}
                        >
                          {stage.icon}
                        </span>
                        <span className="artwork-workspace-item-text">
                          <strong>{record.characterName}</strong>
                          <small>{record.category}</small>
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}
        </aside>

        <main className="artwork-workspace-center">
          {selected && (
            <>
              <div className="artwork-workspace-preview-frame">
                {previewSource ? (
                  <img
                    key={`${previewSource.kind}-${previewSource.id}`}
                    src={
                      previewSource.kind === "published"
                        ? mediaUrl("artwork", previewSource.id)
                        : mediaUrl("artwork-take", previewSource.id)
                    }
                    alt={selected.name}
                    className="artwork-workspace-preview-image"
                  />
                ) : (
                  <div className="artwork-studio-preview-pending">
                    <Icon name="artwork" size={28} />
                    <p>No take generated yet</p>
                    <small>
                      Use Production, on the right, to generate the first
                      take for this record.
                    </small>
                  </div>
                )}
              </div>

              <div className="artwork-workspace-preview-meta">
                <div>
                  <h2>{selected.name}</h2>
                  <p>
                    {selected.characterName} · {selected.category}
                  </p>
                </div>
                <div className="artwork-studio-detail-badges">
                  {selected.portraitSlot && <Badge tone="brand">Portrait</Badge>}
                  {selectedStage && (
                    <Badge tone={approvalTone(selected.approvalStatus)}>
                      {selectedStage.icon} {selectedStage.label}
                    </Badge>
                  )}
                </div>
              </div>

              <ol className="artwork-workspace-ladder">
                {ARTWORK_LADDER_STEPS.map((step, index) => (
                  <li
                    key={step}
                    className={
                      index <= ladderStep
                        ? "artwork-workspace-ladder-step reached"
                        : "artwork-workspace-ladder-step"
                    }
                  >
                    <span className="artwork-workspace-ladder-dot" />
                    {step}
                  </li>
                ))}
              </ol>

              {selectedStage && (
                <p className="artwork-workspace-stage-detail">
                  {selectedStage.detail}
                </p>
              )}
            </>
          )}
        </main>

        <aside className="artwork-workspace-production-column">
          {selected && (
            <>
              <Card
                title="Production"
                description="Generate, regenerate, upload, and publish -- anchored to the record selected on the left."
                action={
                  <div className="artwork-studio-detail-badges">
                    <Button variant="secondary" onClick={handleUploadClick} disabled={uploadBusy}>
                      {uploadBusy ? "Uploading..." : "Upload"}
                    </Button>
                    <Button
                      variant="secondary"
                      onClick={() => setShowManualEdit((value) => !value)}
                    >
                      {showManualEdit ? "Hide Manual Edit" : "Manual Edit"}
                    </Button>
                  </div>
                }
              >
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="image/png,image/jpeg"
                  className="artwork-workspace-hidden-input"
                  onChange={handleFileSelected}
                />
                {uploadError && (
                  <p className="artwork-workspace-upload-error">{uploadError}</p>
                )}
              </Card>

              {selected.sourcePrompt && (
                <div className="artwork-studio-field">
                  <h4>Creative Direction</h4>
                  <p>{selected.sourcePrompt}</p>
                </div>
              )}

              {selected.notes && (
                <div className="artwork-studio-field">
                  <h4>Art Director Notes</h4>
                  <p>{selected.notes}</p>
                </div>
              )}

              <div className="artwork-studio-field">
                <h4>Creative History</h4>

                {versionChain.length > 1 ? (
                  <ol className="artwork-studio-version-chain">
                    {versionChain.map(({ record, isCurrent }) => (
                      <li key={record.id} className={isCurrent ? "current" : ""}>
                        <div>
                          <strong>{record.name}</strong>
                          <small>{record.id}</small>
                        </div>

                        <Badge tone={approvalTone(record.approvalStatus)}>
                          {record.approvalStatus}
                        </Badge>

                        {isCurrent && (
                          <span className="artwork-studio-version-current-tag">
                            Viewing
                          </span>
                        )}
                      </li>
                    ))}
                  </ol>
                ) : (
                  <p>
                    No prior or superseding revisions -- this is the only
                    version of this record in the Canon.
                  </p>
                )}
              </div>

              <ArtworkGenerationPanel />

              {showManualEdit && (
                <ArtworkAuthoringPanel
                  key={selected.id}
                  artworkId={selected.id}
                  characterId={selected.characterId}
                  onChanged={() => {
                    void refreshStudio();

                    if (selected.characterId) {
                      void refreshNeighbors(selected.characterId);
                    }
                  }}
                  onCreatedVersion={(newArtworkId) => setSelectedId(newArtworkId)}
                />
              )}
            </>
          )}
        </aside>
      </div>
    </div>
  );
}
