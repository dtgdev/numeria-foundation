import { useEffect, useState } from "react";

import {
  getScene,
  listScenes,
} from "../../../api/build";
import type {
  BuildEntityRef,
  BuildSceneCardDetail,
  BuildSceneCardSummary,
} from "../../../api/build";

import type { NumeriaEntity } from "../../../engine";

import { Badge, Card, StatusMessage } from "../../../components/ui";

const PRODUCTION_FIELD_LABELS: Record<string, string> = {
  emotional_beat: "Emotional Beat",
  dialogue_objective: "Dialogue Objective",
  visual_action: "Visual Action",
  animation_cues: "Animation Cues",
  misconception_addressed: "Misconception Addressed",
  transition_to_lesson: "Transition to Lesson",
  video_adaptation: "Short-Form Video Adaptation",
};

interface ScenesTabProps {
  onOpenEntity?: (entity: NumeriaEntity) => void;
}

/** "Compiled production card for review and downstream use" (v0.47.0
 * -- "Scene Explorer"). The counterpart to Story/Scene Studio's live
 * Canon-authoring view: this tab only ever reads what
 * `GenerateMissingAssetsStage` already resolved and rendered the last
 * time a real compile ran -- resolved characters/concepts/setting/
 * lesson via the graph, the seven hand-authored production fields,
 * and the rendered SCENE_PRODUCTION_CARD.md itself. Never triggers a
 * compile, never edits Canon YAML. */
export default function ScenesTab({ onOpenEntity }: ScenesTabProps) {
  const [scenes, setScenes] = useState<BuildSceneCardSummary[] | null>(null);
  const [selectedId, setSelectedId] = useState("");
  const [detail, setDetail] = useState<BuildSceneCardDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<"overview" | "rendered-card" | "readme">(
    "overview",
  );

  useEffect(() => {
    setLoading(true);

    listScenes()
      .then((result) => {
        setScenes(result);

        if (result.length > 0) {
          setSelectedId(result[0].id);
        }
      })
      .catch((err) =>
        setError(
          err instanceof Error ? err.message : "Failed to load scenes.",
        ),
      )
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }

    setDetailLoading(true);

    getScene(selectedId)
      .then(setDetail)
      .catch((err) =>
        setError(
          err instanceof Error ? err.message : "Failed to load the scene.",
        ),
      )
      .finally(() => setDetailLoading(false));
  }, [selectedId]);

  function openRef(ref: BuildEntityRef) {
    onOpenEntity?.({
      id: ref.id,
      type: ref.type,
      name: ref.name,
      path: "",
      data: {},
    });
  }

  function RefChip({ ref }: { ref: BuildEntityRef }) {
    return (
      <button
        type="button"
        className="scene-explorer-ref-chip"
        onClick={() => openRef(ref)}
        disabled={!onOpenEntity}
        title={onOpenEntity ? `Open ${ref.name}` : ref.name}
      >
        {ref.name}
      </button>
    );
  }

  if (loading) {
    return <div className="build-studio-loading">Loading scenes…</div>;
  }

  if (error) {
    return <StatusMessage tone="danger">{error}</StatusMessage>;
  }

  if (!scenes || scenes.length === 0) {
    return (
      <StatusMessage tone="info">
        No Scene entities found in the Canon.
      </StatusMessage>
    );
  }

  const missingFields = detail?.missing_fields ?? [];
  const authoredCount = 7 - missingFields.length;
  const activeAsset =
    view === "rendered-card"
      ? detail?.scene_production_card
      : view === "readme"
        ? detail?.readme
        : null;

  return (
    <div className="build-explorer-split">
      <Card title="Scenes" padding="small" className="build-explorer-list">
        <ul className="build-explorer-picker-list">
          {scenes.map((scene) => (
            <li key={scene.id}>
              <button
                type="button"
                className={scene.id === selectedId ? "active" : ""}
                onClick={() => setSelectedId(scene.id)}
              >
                <strong>{scene.name}</strong>
                {scene.book && <small>{scene.book.name}</small>}
              </button>
            </li>
          ))}
        </ul>
      </Card>

      <Card
        title={detail?.name ?? "Select a scene"}
        description={
          detail?.book ? `From ${detail.book.name}` : undefined
        }
        padding="small"
        className="build-explorer-detail"
      >
        {detailLoading ? (
          <div className="build-studio-loading">Loading…</div>
        ) : detail ? (
          <>
            <div className="build-explorer-view-toggle">
              {(
                [
                  ["overview", "Overview"],
                  ["rendered-card", "Rendered Card"],
                  ["readme", "Readme"],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  className={view === key ? "active" : ""}
                  onClick={() => setView(key)}
                >
                  {label}
                </button>
              ))}
            </div>

            {detail.book && (
              <p>
                <Badge tone="brand">Story</Badge>{" "}
                <RefChip ref={detail.book} />
              </p>
            )}

            {view === "overview" && (
              <>
                <div className="scene-explorer-completeness">
                  <Badge
                    tone={
                      missingFields.length === 0
                        ? "success"
                        : authoredCount === 0
                          ? "neutral"
                          : "warning"
                    }
                  >
                    {authoredCount} / 7 production fields authored
                  </Badge>

                  {missingFields.length > 0 && (
                    <span className="scene-explorer-missing-list">
                      Missing:{" "}
                      {missingFields
                        .map(
                          (field) =>
                            PRODUCTION_FIELD_LABELS[field] ?? field,
                        )
                        .join(", ")}
                    </span>
                  )}
                </div>

                <section className="scene-explorer-refs">
                  <div>
                    <h4>Characters Present</h4>
                    {detail.characters_present.length === 0 ? (
                      <p className="scene-explorer-unresolved">
                        Not yet resolved in the Canon graph.
                      </p>
                    ) : (
                      <div className="scene-explorer-chip-list">
                        {detail.characters_present.map((ref) => (
                          <RefChip key={ref.id} ref={ref} />
                        ))}
                      </div>
                    )}
                  </div>

                  <div>
                    <h4>Concepts Taught</h4>
                    {detail.concepts_taught.length === 0 ? (
                      <p className="scene-explorer-unresolved">
                        Not yet resolved in the Canon graph.
                      </p>
                    ) : (
                      <div className="scene-explorer-chip-list">
                        {detail.concepts_taught.map((ref) => (
                          <RefChip key={ref.id} ref={ref} />
                        ))}
                      </div>
                    )}
                  </div>

                  <div>
                    <h4>Setting</h4>
                    {detail.setting ? (
                      <RefChip ref={detail.setting} />
                    ) : (
                      <p className="scene-explorer-unresolved">
                        Not yet resolved in the Canon graph.
                      </p>
                    )}
                  </div>

                  <div>
                    <h4>Lesson</h4>
                    {detail.lesson ? (
                      <RefChip ref={detail.lesson} />
                    ) : (
                      <p className="scene-explorer-unresolved">
                        No Lesson USES_SCENE this scene.
                      </p>
                    )}
                  </div>
                </section>

                <section className="scene-explorer-production-fields">
                  <div>
                    <h4>Emotional Beat</h4>
                    <p>
                      {detail.emotional_beat ?? (
                        <em>Not yet authored in the Canon.</em>
                      )}
                    </p>
                  </div>

                  <div>
                    <h4>Dialogue Objective</h4>
                    <p>
                      {detail.dialogue_objective ?? (
                        <em>Not yet authored in the Canon.</em>
                      )}
                    </p>
                  </div>

                  <div>
                    <h4>Visual Action</h4>
                    <p>
                      {detail.visual_action ?? (
                        <em>Not yet authored in the Canon.</em>
                      )}
                    </p>
                  </div>

                  <div>
                    <h4>Animation Cues</h4>
                    {detail.animation_cues.length === 0 ? (
                      <p>
                        <em>Not yet authored in the Canon.</em>
                      </p>
                    ) : (
                      <ul>
                        {detail.animation_cues.map((cue) => (
                          <li key={cue}>{cue}</li>
                        ))}
                      </ul>
                    )}
                  </div>

                  <div>
                    <h4>Misconception Addressed</h4>
                    <p>
                      {detail.misconception_addressed ?? (
                        <em>Not yet authored in the Canon.</em>
                      )}
                    </p>
                  </div>

                  <div>
                    <h4>Transition to Lesson</h4>
                    <p>
                      {detail.transition_to_lesson ?? (
                        <em>Not yet authored in the Canon.</em>
                      )}
                    </p>
                  </div>

                  <div>
                    <h4>Short-Form Video Adaptation</h4>
                    <p>
                      {detail.video_adaptation ?? (
                        <em>Not yet authored in the Canon.</em>
                      )}
                    </p>
                  </div>
                </section>

                {detail.scene_production_card?.path && (
                  <p className="scene-explorer-source-path">
                    Source artifact:{" "}
                    <code>{detail.scene_production_card.path}</code>
                  </p>
                )}
              </>
            )}

            {view !== "overview" &&
              (activeAsset?.content ? (
                <pre className="build-explorer-asset">
                  {activeAsset.content}
                </pre>
              ) : (
                <StatusMessage tone="info">
                  Not generated yet -- run a compile to produce{" "}
                  <code>{activeAsset?.path}</code>.
                </StatusMessage>
              ))}
          </>
        ) : (
          <p>Select a scene from the list.</p>
        )}
      </Card>
    </div>
  );
}
