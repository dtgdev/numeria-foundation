import { useMemo, useState } from "react";

import { Badge, Button, Card, Icon } from "../../components/ui";
import type { BadgeTone } from "../../components/ui";

import { ArtworkAuthoringPanel } from "../../components/authoring/ArtworkAuthoringPanel";

import { useStudio } from "../../hooks";

import {
  buildVersionChain,
  groupArtworkRecords,
  resolveArtworkRecords,
} from "./artworkProfile";

import "./ArtworkStudio.css";

function approvalTone(status: string): BadgeTone {
  return status === "approved" ? "success" : "warning";
}

/**
 * v0.54.0 -- "Artwork Studio". A Figma/Lightroom-style browser over
 * every Artwork record in the Canon: a category-grouped thumbnail
 * rail (Portrait, Turnaround, Expression, Pose, Palette, Costume,
 * Props) and a detail panel with preview, approval/portrait badges,
 * source prompt, generation metadata, and the version-history chain
 * walked through `supersedes`.
 *
 * Read-only against the live Canon-authoring graph, matching every
 * other Studio surface's own read-only-first precedent (Character/
 * Concept/Scene creators all came well after their read-only display
 * existed). No new backend endpoint -- everything here derives from
 * `entities`, the same full Canon list `StudioContext` already loads
 * once for the whole app.
 */
export default function ArtworkStudio() {
  // v0.93.0 -- "scopedEntities" instead of "entities": when a Canon Summary chip's project filter is active, narrows to just that Project's ids -- a no-op otherwise.
  const { scopedEntities: entities, refreshStudio, refreshNeighbors } = useStudio();

  // v0.65.0 -- "Canon Authoring Studio". Off by default, same
  // deliberate-opt-in reasoning `CharacterStudio.tsx`'s own "Author
  // Voice" toggle uses -- this Studio's read-only gallery/detail view
  // (v0.54.0) stays the default experience.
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
            (`knowledge/artwork/`) -- once one exists, it appears here
            automatically.
          </p>
        </Card>
      </div>
    );
  }

  return (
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
                    This release is the Canon foundation -- image
                    generation is a later round.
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
  );
}
