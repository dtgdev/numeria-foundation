import { useMemo, useRef, useState } from "react";

import { Badge, Button, Card, Icon } from "../../components/ui";
import type { BadgeTone } from "../../components/ui";

import { ArtworkAuthoringPanel } from "../../components/authoring/ArtworkAuthoringPanel";
import { ArtworkGenerationPanel } from "../../components/authoring/ArtworkGenerationPanel";

import { useStudio } from "../../hooks";
import { mediaUrl } from "../../api/media";
import { uploadArtworkTake } from "../../api/artwork-authoring";

import {
  ARTWORK_CATEGORY_EMOJI,
  ARTWORK_LADDER_STEPS,
  ARTWORK_LADDER_STEP_DETAILS,
  buildVersionChain,
  groupArtworkRecords,
  resolveArtworkDepartmentMetrics,
  resolveArtworkLadderStep,
  resolveArtworkPreviewSource,
  resolveArtworkProductionQueue,
  resolveArtworkRecords,
  resolveArtworkStage,
  resolveCharacterArtworkSummaries,
} from "./artworkProfile";
import type { ArtworkRecord, CharacterArtworkSummary } from "./artworkProfile";

import "./ArtworkStudio.css";
import useWriteAccess from "../../hooks/useWriteAccess";

function approvalTone(status: string): BadgeTone {
  return status === "approved" ? "success" : "warning";
}

type ArtworkViewMode = "dashboard" | "workspace";

/**
 * v0.54.0 -- "Artwork Studio". A Figma/Lightroom-style browser over
 * every Artwork record in the Canon.
 *
 * v1.6.1 -- "Artwork Generation Experience". Introduced a Generate/
 * Browse mode toggle so producers could actually run the generation
 * pipeline, not just inspect existing records.
 *
 * v5.6.0 -- "The Art Department". Replaced the mode toggle with a
 * single 3-column Artwork Workspace (Queue | Preview | Production).
 *
 * v5.7.0 -- "Pixar Polish". A follow-up critique on v5.6.0, its
 * "biggest recommendation" verbatim: "Make the primary object of the
 * Artwork Studio the Character -- not the Artwork record... Artists
 * think: 'I'm working on Vector today.' They do not think: 'I'm
 * editing Artwork Record #27.'" This release makes a Character
 * Dashboard (`resolveCharacterArtworkSummaries`) the Studio's new
 * default landing view -- one card per Character, one row per
 * category (Portrait/Turnaround/Expression/Pose/Palette/Costume/
 * Props), a checkmark or an open circle for each. Clicking a
 * category scopes the existing v5.6.0 workspace (still fully intact
 * underneath, reachable directly via "All Artwork") to that
 * Character and jumps straight to Production for its first
 * incomplete record.
 *
 * Also this release: the header carries a real department metrics
 * strip (critique item 10); the queue is renamed "Today's
 * Production" with a category emoji and narrative phrasing per
 * critique item 1; the Preview column says "CURRENT LIVE ARTWORK"
 * instead of a plain badge once a record reaches `live`, and the
 * stage ladder is relabeled with a one-line explanation of whichever
 * step is furthest reached (critique items 2 and 3); the Production
 * column is gated behind Level-1 Generate/Upload/History buttons
 * instead of always rendering the full generation panel and version
 * chain (critique item 4); "Resolved Creative Brief" is renamed
 * "Creative Brief" and its unresolved rows now carry a one-click
 * "Create X" action into the right Bible Studio instead of just
 * saying "Not authored yet" (critique items 5 and 6, in
 * `ArtworkGenerationPanel.tsx`); and Creative History's version
 * chain now shows a thumbnail per entry (critique item 7).
 */
export default function ArtworkStudio() {
  const {
    scopedEntities: entities,
    selectEntity,
    setActiveSection,
    refreshStudio,
    refreshNeighbors,
  } = useStudio();

  const [viewMode, setViewMode] = useState<ArtworkViewMode>("dashboard");
  const writeAccess = useWriteAccess(); // C3
  const [scopedCharacterId, setScopedCharacterId] = useState<string | null>(null);

  const [showManualEdit, setShowManualEdit] = useState(false);
  const [productionExpanded, setProductionExpanded] = useState(false);
  const [historyExpanded, setHistoryExpanded] = useState(false);
  const [uploadBusy, setUploadBusy] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const records = useMemo(() => resolveArtworkRecords(entities), [entities]);

  const scopedRecords = useMemo(
    () =>
      scopedCharacterId
        ? records.filter((record) => record.characterId === scopedCharacterId)
        : records,
    [records, scopedCharacterId],
  );

  const groups = useMemo(() => groupArtworkRecords(scopedRecords), [scopedRecords]);

  const queue = useMemo(
    () => resolveArtworkProductionQueue(scopedRecords, entities),
    [scopedRecords, entities],
  );

  const metrics = useMemo(
    () => resolveArtworkDepartmentMetrics(records, entities),
    [records, entities],
  );

  const characterSummaries = useMemo(
    () => resolveCharacterArtworkSummaries(records, entities),
    [records, entities],
  );

  const [selectedId, setSelectedId] = useState<string | null>(null);

  const selected = useMemo(
    () =>
      scopedRecords.find((record) => record.id === selectedId) ??
      scopedRecords[0] ??
      null,
    [scopedRecords, selectedId],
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
    setProductionExpanded(false);
    setHistoryExpanded(false);
    selectEntity(record.id);
  }

  function openCharacterCategory(summary: CharacterArtworkSummary, categoryKey: string) {
    const group = groupArtworkRecords(summary.records).find((g) => g.key === categoryKey);
    setScopedCharacterId(summary.characterId);
    setViewMode("workspace");
    if (group && group.records.length > 0) {
      focusRecord(group.records[0]);
    }
  }

  function openCharacterWorkspace(summary: CharacterArtworkSummary) {
    setScopedCharacterId(summary.characterId);
    setViewMode("workspace");
    if (summary.records.length > 0) {
      focusRecord(summary.records[0]);
    }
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

  const currentLadderLabel = ARTWORK_LADDER_STEPS[ladderStep];

  return (
    <div className="artwork-workspace-page">
      <header className="artwork-workspace-header">
        <div className="artwork-workspace-header-top">
          <div>
            <p className="artwork-studio-eyebrow">THE ART DEPARTMENT</p>
            <h2>Artwork Workspace</h2>
          </div>

          <div className="artwork-workspace-view-toggle" role="tablist" aria-label="Artwork Studio view">
            <Button
              variant={viewMode === "dashboard" ? "primary" : "secondary"}
              onClick={() => setViewMode("dashboard")}
              aria-pressed={viewMode === "dashboard"}
            >
              By Character
            </Button>
            <Button
              variant={viewMode === "workspace" ? "primary" : "secondary"}
              onClick={() => {
                setScopedCharacterId(null);
                setViewMode("workspace");
              }}
              aria-pressed={viewMode === "workspace"}
            >
              All Artwork
            </Button>
          </div>
        </div>

        <div className="artwork-department-metrics">
          <div className="artwork-department-metric">
            <strong>{metrics.total}</strong>
            <span>records</span>
          </div>
          <div className="artwork-department-metric">
            <strong>{metrics.missing}</strong>
            <span>missing</span>
          </div>
          <div className="artwork-department-metric">
            <strong>{metrics.published}</strong>
            <span>published</span>
          </div>
          <div className="artwork-department-metric">
            <strong>{metrics.live}</strong>
            <span>live</span>
          </div>
          <div className="artwork-department-progress">
            <div className="artwork-department-progress-label">
              <span>Overall progress</span>
              <span>{metrics.progressPercent}%</span>
            </div>
            <div className="artwork-department-progress-track">
              <div
                className="artwork-department-progress-fill"
                style={{ width: `${metrics.progressPercent}%` }}
              />
            </div>
          </div>
        </div>
      </header>

      {viewMode === "dashboard" ? (
        <section className="artwork-character-dashboard">
          {characterSummaries.map((summary) => (
            <article key={summary.characterId} className="artwork-character-card">
              <header className="artwork-character-card-header">
                <button
                  type="button"
                  className="artwork-character-card-avatar"
                  onClick={() => openCharacterWorkspace(summary)}
                  aria-label={`Open ${summary.characterName}'s production package`}
                >
                  {summary.categories.some((c) => c.key === "portrait" && c.complete) ? (
                    <img
                      src={mediaUrl(
                        "artwork",
                        summary.records.find((r) => r.portraitSlot)?.id ?? summary.records[0].id,
                      )}
                      alt={summary.characterName}
                    />
                  ) : (
                    <Icon name="artwork" size={20} />
                  )}
                </button>
                <div>
                  <h3>{summary.characterName}</h3>
                  <small>
                    {summary.publishedOrLiveCount} of {summary.totalRecords} published
                  </small>
                </div>
              </header>

              <ul className="artwork-character-card-categories">
                {summary.categories.map((category) => (
                  <li key={category.key}>
                    <button
                      type="button"
                      className={
                        category.complete
                          ? "artwork-character-category complete"
                          : "artwork-character-category"
                      }
                      onClick={() => openCharacterCategory(summary, category.key)}
                    >
                      <span aria-hidden="true">
                        {ARTWORK_CATEGORY_EMOJI[category.key] ?? "\u{1F4E6}"}
                      </span>
                      <span className="artwork-character-category-label">{category.label}</span>
                      <span className="artwork-character-category-status">
                        {category.complete ? "✓" : `${category.total} ○`}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </article>
          ))}
        </section>
      ) : (
        <>
          {scopedCharacterId && (
            <div className="artwork-workspace-scope-banner">
              <span>
                Showing{" "}
                <strong>
                  {characterSummaries.find((s) => s.characterId === scopedCharacterId)
                    ?.characterName ?? "this Character"}
                </strong>
                &apos;s production package
              </span>
              <Button
                variant="ghost"
                onClick={() => {
                  setScopedCharacterId(null);
                  setViewMode("dashboard");
                }}
              >
                &larr; Back to Characters
              </Button>
            </div>
          )}

          {queue.length > 0 ? (
            <section className="artwork-workspace-queue-card" aria-label="Today's Production">
              <h3>Today&apos;s Production</h3>
              <ol className="artwork-workspace-queue-list">
                {queue.slice(0, 8).map((item, index) => (
                  <li key={item.record.id}>
                    <button type="button" onClick={() => focusRecord(item.record)}>
                      <span className="artwork-workspace-queue-index">{index + 1}</span>
                      <span className="artwork-workspace-queue-icon" aria-hidden="true">
                        {ARTWORK_CATEGORY_EMOJI[item.record.category] ?? item.stage.icon}
                      </span>
                      <span className="artwork-workspace-queue-text">
                        <strong>{item.record.characterName}</strong>
                        <small>
                          {item.actionVerb} {item.record.category}
                          {item.stage.stage === "needs-revision" ? " -- needs revision" : ""}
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
                <strong>
                  {scopedCharacterId
                    ? "This Character's artwork is Published or Live."
                    : "Every Artwork record is Published or Live."}
                </strong>
                <p>
                  Nothing left in today&apos;s production -- head to Animation Studio to put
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
                      {selectedStage?.stage === "live" && (
                        <p className="artwork-studio-eyebrow">CURRENT LIVE ARTWORK</p>
                      )}
                      <h2>{selected.characterName}</h2>
                      <p>
                        {selected.name} &middot; {selected.category}
                      </p>
                    </div>
                    <div className="artwork-studio-detail-badges">
                      {selected.portraitSlot && <Badge tone="brand">Portrait</Badge>}
                      {selectedStage && selectedStage.stage !== "live" && (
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

                  <p className="artwork-workspace-stage-detail">
                    {ARTWORK_LADDER_STEP_DETAILS[currentLadderLabel]}
                  </p>
                </>
              )}
            </main>

            <aside className="artwork-workspace-production-column">
              {selected && (
                <>
                  <Card title="Production" description="What do you want to do with this artwork?">
                    <div className="artwork-workspace-level1-actions">
                      <Button
                        variant={productionExpanded ? "primary" : "secondary"}
                        onClick={() => setProductionExpanded((value) => !value)}
                      >
                        {productionExpanded ? "Hide Generate" : "Generate"}
                      </Button>
                      <Button requires="canon.write" variant="secondary" onClick={handleUploadClick} disabled={uploadBusy}>
                        {uploadBusy ? "Uploading..." : "Upload"}
                      </Button>
                      <Button
                        variant={historyExpanded ? "primary" : "secondary"}
                        onClick={() => setHistoryExpanded((value) => !value)}
                      >
                        History
                      </Button>
                    </div>

                    <input
                      ref={fileInputRef}
                      type="file"
                      accept="image/png,image/jpeg"
                      className="artwork-workspace-hidden-input"
                      {...writeAccess.control("canon.write")}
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

                  {historyExpanded && (
                    <div className="artwork-studio-field">
                      <h4>Creative History</h4>

                      {versionChain.length > 1 ? (
                        <ol className="artwork-studio-version-chain">
                          {versionChain.map(({ record, isCurrent }) => (
                            <li key={record.id} className={isCurrent ? "current" : ""}>
                              <span className="artwork-studio-version-thumb">
                                <img
                                  src={mediaUrl("artwork", record.id)}
                                  alt=""
                                  onError={(event) => {
                                    (event.currentTarget as HTMLImageElement).style.display =
                                      "none";
                                  }}
                                />
                              </span>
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

                      <Button
                        variant="ghost"
                        onClick={() => setShowManualEdit((value) => !value)}
                      >
                        {showManualEdit ? "Hide Manual Edit" : "Manual Edit"}
                      </Button>
                    </div>
                  )}

                  {productionExpanded && <ArtworkGenerationPanel />}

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
        </>
      )}
    </div>
  );
}
