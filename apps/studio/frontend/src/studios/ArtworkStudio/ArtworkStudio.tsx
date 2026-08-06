import { useMemo, useState } from "react";

import { Badge, Button, Card, Icon } from "../../components/ui";
import type { BadgeTone } from "../../components/ui";

import { ArtworkAuthoringPanel } from "../../components/authoring/ArtworkAuthoringPanel";
import { ArtworkGenerationPanel } from "../../components/authoring/ArtworkGenerationPanel";

import { useStudio } from "../../hooks";
import { resolveArtworkStudioWorkflow } from "../../workflow";
import WhatsNextCard from "../../components/workflow/WhatsNextCard/WhatsNextCard";

import {
  buildVersionChain,
  groupArtworkRecords,
  resolveArtworkRecords,
} from "./artworkProfile";

import "./ArtworkStudio.css";

function approvalTone(status: string): BadgeTone {
  return status === "approved" ? "success" : "warning";
}

type StudioMode = "generate" | "browse";

/**
 * v0.54.0 -- "Artwork Studio". A Figma/Lightroom-style browser over
 * every Artwork record in the Canon: a category-grouped thumbnail
 * rail (Portrait, Turnaround, Expression, Pose, Palette, Costume,
 * Props) and a detail panel with preview, approval/portrait badges,
 * source prompt, generation metadata, and the version-history chain
 * walked through `supersedes`.
 *
 * v1.6.1 -- "Artwork Generation Experience". Before this release, the
 * only door into this Studio was the read-only gallery above -- a
 * producer with a fully-authored Character (Style, Appearance,
 * Composition, Reference Set, Quality Profile all resolved) still had
 * no visible way to actually generate a picture; that flow only
 * existed as a backend capability (`artwork_pipeline.generate_take()`)
 * and a manual authoring form under an opt-in "Author" toggle. This
 * mode toggle makes "Generate" the default surface -- Target ->
 * Resolved Canon -> Provider -> Generate -> Preview -> Approve ->
 * Publish, via `ArtworkGenerationPanel` -- while "Browse" preserves
 * the original gallery/version-history/manual-authoring experience
 * unchanged for inspecting or hand-editing existing records. Neither
 * mode depends on the other: Browse still works with zero Artwork
 * records ever generated, and Generate works identically whether or
 * not any records exist yet, which is why the old "no records" early
 * return has moved inside the Browse branch instead of gating the
 * whole Studio.
 */
export default function ArtworkStudio() {
  const [mode, setMode] = useState<StudioMode>("generate");

  return (
    <div className="artwork-studio-page">
      <div className="artwork-studio-mode-toggle" role="tablist" aria-label="Artwork Studio mode">
        <Button
          variant={mode === "generate" ? "primary" : "secondary"}
          onClick={() => setMode("generate")}
          aria-pressed={mode === "generate"}
        >
          Generate
        </Button>
        <Button
          variant={mode === "browse" ? "primary" : "secondary"}
          onClick={() => setMode("browse")}
          aria-pressed={mode === "browse"}
        >
          Browse
        </Button>
      </div>

      {mode === "generate" ? <ArtworkGenerationView /> : <ArtworkBrowseView />}
    </div>
  );
}

/**
 * v1.6.1 -- default view. A thin wrapper around `ArtworkGenerationPanel`
 * so the mode toggle above stays free of any gallery-specific state;
 * the panel is entirely self-contained (loads its own Characters/Scene
 * Plans/Creative Brief/providers).
 */
function ArtworkGenerationView() {
  // v1.11.0 -- "Scene Illustration Storytelling Pass". The header
  // used to live here as static copy ("Generate Artwork / Pick a
  // Character...") -- always wrong the moment Scene Illustration mode
  // (v1.6.6) was active. `ArtworkGenerationPanel` now owns its own
  // mode-aware header, since only it knows which of the two workflows
  // is selected; this wrapper is back to being a thin shell.
  return (
    <div className="artwork-studio-generate">
      <ArtworkGenerationPanel />
    </div>
  );
}

/**
 * v0.54.0's original gallery/detail experience, preserved as-is under
 * "Browse" -- unchanged except for moving here out of the top-level
 * component and its "no records" state now describing an empty
 * gallery rather than an empty Studio (Generate remains available
 * regardless).
 */
function ArtworkBrowseView() {
  // v0.93.0 -- "scopedEntities" instead of "entities": when a Canon Summary chip's project filter is active, narrows to just that Project's ids -- a no-op otherwise.
  const {
    scopedEntities: entities,
    refreshStudio,
    refreshNeighbors,
    setActiveSection,
  } = useStudio();

  // v0.65.0 -- "Canon Authoring Studio". Off by default, same
  // deliberate-opt-in reasoning `CharacterStudio.tsx`'s own "Author
  // Voice" toggle uses -- this Studio's read-only gallery/detail view
  // (v0.54.0) stays the default experience within Browse.
  const [showAuthoring, setShowAuthoring] = useState(false);

  const records = useMemo(
    () => resolveArtworkRecords(entities),
    [entities],
  );

  const groups = useMemo(
    () => groupArtworkRecords(records),
    [records],
  );

  const [selectedId, setSelectedId] = useState<string | null>(null);

  const selected = useMemo(
    () =>
      records.find((record) => record.id === selectedId) ??
      records[0] ??
      null,
    [records, selectedId],
  );

  const versionChain = useMemo(
    () => (selected ? buildVersionChain(selected, records) : []),
    [selected, records],
  );

  if (records.length === 0) {
    return (
      <div className="artwork-studio">
        <Card
          title="Artwork Studio"
          description="No Artwork records exist in the Canon yet."
        >
          <p>
            Artwork records are authored directly against the Canon
            (`knowledge/artwork/`), or produced from the Generate tab
            above -- once one exists, it appears here automatically.
          </p>
        </Card>
      </div>
    );
  }

  // v4.29.0 -- "Creative Workflow Engine": the art department's
  // surface-scoped next step (focus the first Artwork record without
  // a published take; Animation Studio once all are published).
  const recommendation = resolveArtworkStudioWorkflow(entities);

  return (
    <>
      <WhatsNextCard
        recommendation={recommendation}
        onExecute={(rec) => {
          if (rec.actionId === "artwork.publish" && rec.deepLink?.entityId) {
            setSelectedId(rec.deepLink.entityId);
          } else if (rec.deepLink) {
            setActiveSection(rec.deepLink.section);
          }
        }}
      />

    <div className="artwork-studio">
      <aside className="artwork-studio-gallery">
        <header className="artwork-studio-gallery-header">
          <p className="artwork-studio-eyebrow">ARTWORK PIPELINE</p>
          <h2>Artwork Studio</h2>
          <p>
            {records.length} record{records.length === 1 ? "" : "s"}{" "}
            across the Canon.
          </p>
        </header>

        {groups.map((group) => (
          <section key={group.key} className="artwork-studio-group">
            <h3>
              {group.label}
              <span>{group.records.length}</span>
            </h3>

            <div className="artwork-studio-thumb-grid">
              {group.records.map((record) => (
                <button
                  key={`${group.key}-${record.id}`}
                  type="button"
                  className={[
                    "artwork-studio-thumb",
                    selected?.id === record.id ? "active" : "",
                  ]
                    .filter(Boolean)
                    .join(" ")}
                  onClick={() => setSelectedId(record.id)}
                >
                  <span className="artwork-studio-thumb-preview">
                    {record.imagePath ? (
                      <img src={record.imagePath} alt={record.name} />
                    ) : (
                      <Icon name="artwork" size={20} />
                    )}
                  </span>

                  <strong>{record.characterName}</strong>
                  <small>{record.category}</small>
                </button>
              ))}
            </div>
          </section>
        ))}
      </aside>

      <main className="artwork-studio-detail">
        {selected && (
          <Card
            title={selected.name}
            description={`${selected.characterName} • ${selected.category}`}
            action={
              <div className="artwork-studio-detail-badges">
                {selected.portraitSlot && (
                  <Badge tone="brand">Portrait</Badge>
                )}
                <Badge tone={approvalTone(selected.approvalStatus)}>
                  {selected.approvalStatus}
                </Badge>
                <Button
                  variant="secondary"
                  onClick={() => setShowAuthoring((value) => !value)}
                >
                  {showAuthoring ? "Hide Author" : "Author"}
                </Button>
              </div>
            }
          >
            <div
              key={selected.id}
              className="artwork-studio-preview numeria-fade-in"
            >
              {selected.imagePath ? (
                <img
                  src={selected.imagePath}
                  alt={selected.name}
                  className="artwork-studio-preview-image"
                />
              ) : (
                <div className="artwork-studio-preview-pending">
                  <Icon name="artwork" size={28} />
                  <p>No image generated yet</p>
                  <small>
                    Use the Generate tab above to produce one from this
                    Character's governed Canon.
                  </small>
                </div>
              )}
            </div>

            {selected.sourcePrompt && (
              <div className="artwork-studio-field">
                <h4>Source Prompt</h4>
                <p>{selected.sourcePrompt}</p>
              </div>
            )}

            {Object.keys(selected.generationMetadata).length > 0 && (
              <div className="artwork-studio-field">
                <h4>Generation Metadata</h4>
                <dl className="artwork-studio-metadata">
                  {Object.entries(selected.generationMetadata).map(
                    ([key, value]) => (
                      <div key={key}>
                        <dt>{key}</dt>
                        <dd>{String(value)}</dd>
                      </div>
                    ),
                  )}
                </dl>
              </div>
            )}

            {selected.notes && (
              <div className="artwork-studio-field">
                <h4>Notes</h4>
                <p>{selected.notes}</p>
              </div>
            )}

            <div className="artwork-studio-field">
              <h4>Version History</h4>

              {versionChain.length > 1 ? (
                <ol className="artwork-studio-version-chain">
                  {versionChain.map(({ record, isCurrent }) => (
                    <li
                      key={record.id}
                      className={isCurrent ? "current" : ""}
                    >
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
                  No prior or superseding revisions -- this is the
                  only version of this record in the Canon.
                </p>
              )}
            </div>
          </Card>
        )}

        {selected && showAuthoring && (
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
      </main>
    </div>
    </>
  );
}
