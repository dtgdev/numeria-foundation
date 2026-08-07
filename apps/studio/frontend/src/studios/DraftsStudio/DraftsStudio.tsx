import { useMemo, useState } from "react";
import { setPendingWrite } from "../StoryStudio/writingSession";

import { Badge, Button, EmptyState } from "../../components/ui";
import type { BadgeTone } from "../../components/ui";

import { useStudio } from "../../hooks";

import { resolveDraftInventory } from "../../workflow";
import type { WorkInProgress, WorkKind } from "../../workflow";

import "./DraftsStudio.css";

const KIND_LABELS: Record<WorkKind, string> = {
  book: "Stories & Books",
  hero: "Heroes",
  artwork: "Artwork",
  voice: "Voice",
};

const KIND_ICONS: Record<WorkKind, string> = {
  book: "📖",
  hero: "🦸",
  artwork: "🎨",
  voice: "🎙",
};

const KIND_TONES: Record<WorkKind, BadgeTone> = {
  book: "learning",
  hero: "brand",
  artwork: "creative",
  voice: "neutral",
};

/** v4.30.0 -- "Creative Draft Manager" (My Drafts). One place, one
 * search, one Continue for every unfinished creative asset the Canon
 * can honestly identify -- the answer to "what was I working on?",
 * with each Continue executing the Workflow Engine's own
 * deterministic next step for that item (v4.29.0's answer to "what
 * should I do next?"). Finished books appear under Finished rather
 * than vanishing -- the discoverability gap that motivated this
 * release was a *published* book no landing card happened to
 * feature. */
export default function DraftsStudio() {
  const { scopedEntities: entities, selectEntity, setActiveSection } =
    useStudio();

  const [search, setSearch] = useState("");
  const [kindFilter, setKindFilter] = useState<WorkKind | "all">("all");

  const inventory = useMemo(() => resolveDraftInventory(entities), [entities]);

  const query = search.trim().toLowerCase();
  const matches = (item: WorkInProgress) =>
    (kindFilter === "all" || item.kind === kindFilter) &&
    (!query ||
      item.title.toLowerCase().includes(query) ||
      item.subtitle.toLowerCase().includes(query));

  const inProgress = inventory.filter((i) => !i.complete && matches(i));
  const finished = inventory.filter((i) => i.complete && matches(i));

  const counts = useMemo(() => {
    const map = new Map<WorkKind, number>();
    for (const item of inventory) {
      if (!item.complete) map.set(item.kind, (map.get(item.kind) ?? 0) + 1);
    }
    return map;
  }, [inventory]);

  function handleContinue(item: WorkInProgress) {
    // v4.38.0 -- book drafts resume in the exact chapter: hand the
    // writing target to Story Forge's Chapter Writing Workspace.
    if (item.kind === "book" && item.deepLink.section === "stories") {
      setPendingWrite(item.entity.id, item.deepLink.entityId ?? null);
      selectEntity(item.entity.id);
      setActiveSection("stories");
      return;
    }
    if (item.deepLink.entityId) selectEntity(item.deepLink.entityId);
    setActiveSection(item.deepLink.section);
  }

  function DraftCard({ item }: { item: WorkInProgress }) {
    return (
      <div className="drafts-card">
        <div className="drafts-card-head">
          <span aria-hidden="true">{KIND_ICONS[item.kind]}</span>
          <div className="drafts-card-titles">
            <strong>{item.title}</strong>
            <span>{item.subtitle}</span>
          </div>
          <Badge tone={KIND_TONES[item.kind]}>{KIND_LABELS[item.kind]}</Badge>
        </div>
        <p className="drafts-card-stage">
          {item.complete ? "Complete" : item.stageLabel}
        </p>
        <p className="drafts-card-reason">{item.reason}</p>
        <div className="drafts-card-action">
          <Button
            variant={item.complete ? "secondary" : "primary"}
            onClick={() => handleContinue(item)}
          >
            {item.complete ? "Open →" : "Continue →"}
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="drafts-studio">
      <header className="drafts-studio-header">
        <p className="drafts-studio-eyebrow">MY DRAFTS</p>
        <h2>Everything in progress</h2>
        <p>
          Every unfinished creative asset in the Canon, each with its next
          step from the Workflow Engine. Nothing you started can disappear
          from here.
        </p>
      </header>

      <div className="drafts-studio-controls">
        <input
          type="search"
          value={search}
          placeholder="Search your work…"
          onChange={(event) => setSearch(event.target.value)}
        />
        <div className="drafts-studio-filters">
          <button
            type="button"
            className={kindFilter === "all" ? "active" : undefined}
            onClick={() => setKindFilter("all")}
          >
            All
          </button>
          {(Object.keys(KIND_LABELS) as WorkKind[]).map((kind) => (
            <button
              key={kind}
              type="button"
              className={kindFilter === kind ? "active" : undefined}
              onClick={() => setKindFilter(kind)}
            >
              {KIND_ICONS[kind]} {KIND_LABELS[kind]}
              {counts.get(kind) ? ` (${counts.get(kind)})` : ""}
            </button>
          ))}
        </div>
      </div>

      {inProgress.length === 0 && finished.length === 0 ? (
        <EmptyState
          icon="✨"
          title="Nothing is waiting."
          description={
            query || kindFilter !== "all"
              ? "No work in progress matches this search or filter."
              : "Everything you started is finished -- the universe is ready for a new adventure."
          }
          action={
            <Button onClick={() => setActiveSection("stories")}>
              ✍ Start something new
            </Button>
          }
        />
      ) : (
        <>
          {inProgress.length > 0 && (
            <section>
              <h3 className="drafts-studio-section">
                In progress <span>{inProgress.length}</span>
              </h3>
              <div className="drafts-studio-grid">
                {inProgress.map((item) => (
                  <DraftCard key={`${item.kind}-${item.entity.id}`} item={item} />
                ))}
              </div>
            </section>
          )}

          {finished.length > 0 && (
            <section>
              <h3 className="drafts-studio-section">
                Finished <span>{finished.length}</span>
              </h3>
              <div className="drafts-studio-grid">
                {finished.map((item) => (
                  <DraftCard key={`${item.kind}-${item.entity.id}`} item={item} />
                ))}
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
