import { useEffect, useState } from "react";

import {
  getAsset,
  getPage,
  getProductionScene,
  getShot,
  listAssets,
  listProductionScenes,
} from "../../../api/build";
import type {
  BuildAssetDetail,
  BuildAssetSummary,
  BuildEntityRef,
  BuildPageDetail,
  BuildProductionSceneDetail,
  BuildProductionSceneSummary,
  BuildShotDetail,
} from "../../../api/build";

import type { NumeriaEntity } from "../../../engine";

import { Badge, Card, StatusMessage } from "../../../components/ui";
import type { BadgeTone } from "../../../components/ui";

const CATEGORY_TONE: Record<string, BadgeTone> = {
  "dialogue-heavy": "brand",
  "action-heavy": "danger",
  "concept-demonstration": "success",
  transition: "neutral",
  "emotional-anchor": "warning",
};

type SceneSubView = "storyboard" | "page-spread" | "assets";
type ArtifactView = "overview" | "production-element" | "readme";

interface ProductionTabProps {
  onOpenEntity?: (entity: NumeriaEntity) => void;
}

/** Read-only Production Planning Studio (v0.50.0). Implements the exact
 * user journey PRODUCTION_PLANNING_EXPANSION.md's design section
 * recommends: Scene overview -> open storyboard -> inspect shot ->
 * jump to focus character/asset -> switch to page spread -> review
 * compiled artifact. Sequences have no view of their own here -- per
 * that doc they're the storyboard's header metadata, not a separate
 * surface. Never triggers a compile; only reads whatever v0.49.0's
 * Canon content and the last real compile's build/production/ output
 * already contain. */
export default function ProductionTab({ onOpenEntity }: ProductionTabProps) {
  const [scenes, setScenes] = useState<BuildProductionSceneSummary[] | null>(
    null,
  );
  const [selectedSceneId, setSelectedSceneId] = useState("");
  const [sceneDetail, setSceneDetail] =
    useState<BuildProductionSceneDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [sceneLoading, setSceneLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [subView, setSubView] = useState<SceneSubView>("storyboard");

  const [selectedShotId, setSelectedShotId] = useState<string | null>(null);
  const [shotDetail, setShotDetail] = useState<BuildShotDetail | null>(null);
  const [shotLoading, setShotLoading] = useState(false);

  const [selectedPageId, setSelectedPageId] = useState<string | null>(null);
  const [pageDetail, setPageDetail] = useState<BuildPageDetail | null>(null);
  const [pageLoading, setPageLoading] = useState(false);

  const [assets, setAssets] = useState<BuildAssetSummary[] | null>(null);
  const [assetsLoading, setAssetsLoading] = useState(false);
  const [selectedAssetId, setSelectedAssetId] = useState<string | null>(null);
  const [assetDetail, setAssetDetail] = useState<BuildAssetDetail | null>(
    null,
  );
  const [assetLoading, setAssetLoading] = useState(false);

  const [artifactView, setArtifactView] = useState<ArtifactView>("overview");

  useEffect(() => {
    setLoading(true);

    listProductionScenes()
      .then((result) => {
        setScenes(result);

        if (result.length > 0) {
          setSelectedSceneId(result[0].id);
        }
      })
      .catch((err) =>
        setError(
          err instanceof Error
            ? err.message
            : "Failed to load production scenes.",
        ),
      )
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!selectedSceneId) {
      setSceneDetail(null);
      return;
    }

    setSceneLoading(true);
    setSelectedShotId(null);
    setShotDetail(null);
    setSelectedPageId(null);
    setPageDetail(null);
    setSubView("storyboard");
    setArtifactView("overview");

    getProductionScene(selectedSceneId)
      .then(setSceneDetail)
      .catch((err) =>
        setError(
          err instanceof Error
            ? err.message
            : "Failed to load the scene's production detail.",
        ),
      )
      .finally(() => setSceneLoading(false));
  }, [selectedSceneId]);

  useEffect(() => {
    if (!selectedShotId) {
      setShotDetail(null);
      return;
    }

    setShotLoading(true);
    setArtifactView("overview");

    getShot(selectedShotId)
      .then(setShotDetail)
      .catch((err) =>
        setError(
          err instanceof Error ? err.message : "Failed to load the shot.",
        ),
      )
      .finally(() => setShotLoading(false));
  }, [selectedShotId]);

  useEffect(() => {
    if (!selectedPageId) {
      setPageDetail(null);
      return;
    }

    setPageLoading(true);
    setArtifactView("overview");

    getPage(selectedPageId)
      .then(setPageDetail)
      .catch((err) =>
        setError(
          err instanceof Error ? err.message : "Failed to load the page.",
        ),
      )
      .finally(() => setPageLoading(false));
  }, [selectedPageId]);

  useEffect(() => {
    if (subView !== "assets" || assets !== null) {
      return;
    }

    setAssetsLoading(true);

    listAssets()
      .then(setAssets)
      .catch((err) =>
        setError(
          err instanceof Error ? err.message : "Failed to load assets.",
        ),
      )
      .finally(() => setAssetsLoading(false));
  }, [subView, assets]);

  useEffect(() => {
    if (!selectedAssetId) {
      setAssetDetail(null);
      return;
    }

    setAssetLoading(true);
    setArtifactView("overview");

    getAsset(selectedAssetId)
      .then(setAssetDetail)
      .catch((err) =>
        setError(
          err instanceof Error ? err.message : "Failed to load the asset.",
        ),
      )
      .finally(() => setAssetLoading(false));
  }, [selectedAssetId]);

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

  function switchToSubView(next: SceneSubView) {
    setSubView(next);
    setSelectedShotId(null);
    setSelectedPageId(null);
    setSelectedAssetId(null);
  }

  function ArtifactPanel({
    readme,
    productionElement,
  }: {
    readme: { path: string; content: string | null } | null;
    productionElement: { path: string; content: string | null } | null;
  }) {
    const active =
      artifactView === "production-element" ? productionElement : readme;

    return (
      <>
        <div className="build-explorer-view-toggle">
          {(
            [
              ["overview", "Overview"],
              ["production-element", "Production Element"],
              ["readme", "Readme"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              className={artifactView === key ? "active" : ""}
              onClick={() => setArtifactView(key)}
            >
              {label}
            </button>
          ))}
        </div>

        {artifactView !== "overview" &&
          (active?.content ? (
            <pre className="build-explorer-asset">{active.content}</pre>
          ) : (
            <StatusMessage tone="info">
              Not generated yet -- run a compile to produce{" "}
              <code>{active?.path}</code>.
            </StatusMessage>
          ))}
      </>
    );
  }

  if (loading) {
    return (
      <div className="build-studio-loading">Loading production scenes…</div>
    );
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

  return (
    <div className="build-explorer-split">
      <Card
        title="Scenes"
        description="Shot / page counts and category, from the Production Planning Canon."
        padding="small"
        className="build-explorer-list"
      >
        <ul className="build-explorer-picker-list production-scene-list">
          {scenes.map((scene) => (
            <li key={scene.id}>
              <button
                type="button"
                className={scene.id === selectedSceneId ? "active" : ""}
                onClick={() => setSelectedSceneId(scene.id)}
              >
                <strong>{scene.name}</strong>
                <span className="production-scene-list-meta">
                  {scene.category && (
                    <Badge tone={CATEGORY_TONE[scene.category] ?? "neutral"}>
                      {scene.category}
                    </Badge>
                  )}
                  <small>
                    {scene.shot_count} shots · {scene.page_count} pages ·{" "}
                    {scene.asset_count} assets
                  </small>
                </span>
              </button>
            </li>
          ))}
        </ul>
      </Card>

      <Card
        title={sceneDetail?.name ?? "Select a scene"}
        description={
          sceneDetail?.book ? `From ${sceneDetail.book.name}` : undefined
        }
        padding="small"
        className="build-explorer-detail"
      >
        {sceneLoading ? (
          <div className="build-studio-loading">Loading…</div>
        ) : sceneDetail ? (
          <>
            <div className="build-explorer-view-toggle">
              {(
                [
                  ["storyboard", "Storyboard"],
                  ["page-spread", "Page Spread"],
                  ["assets", "Assets"],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  className={subView === key ? "active" : ""}
                  onClick={() => switchToSubView(key)}
                >
                  {label}
                </button>
              ))}
            </div>

            {subView === "storyboard" && (
              <>
                {sceneDetail.sequence && (
                  <div className="production-sequence-header">
                    <h4>{sceneDetail.sequence.name}</h4>
                    <dl>
                      {sceneDetail.sequence.pacing && (
                        <>
                          <dt>Pacing</dt>
                          <dd>{sceneDetail.sequence.pacing}</dd>
                        </>
                      )}
                      {sceneDetail.sequence.transitions && (
                        <>
                          <dt>Transitions</dt>
                          <dd>{sceneDetail.sequence.transitions}</dd>
                        </>
                      )}
                      {sceneDetail.sequence.emotional_arc && (
                        <>
                          <dt>Emotional Arc</dt>
                          <dd>{sceneDetail.sequence.emotional_arc}</dd>
                        </>
                      )}
                    </dl>
                  </div>
                )}

                {sceneDetail.shots.length === 0 ? (
                  <StatusMessage tone="info">
                    No Shots authored for this Scene yet.
                  </StatusMessage>
                ) : (
                  <div className="production-storyboard">
                    {sceneDetail.shots.map((shot) => (
                      <button
                        key={shot.id}
                        type="button"
                        className={
                          "production-shot-card" +
                          (shot.id === selectedShotId ? " active" : "")
                        }
                        style={{
                          flexGrow: Math.max(shot.duration_seconds ?? 1, 1),
                        }}
                        onClick={() => setSelectedShotId(shot.id)}
                      >
                        <span className="production-shot-number">
                          Shot {shot.shot_number}
                        </span>
                        <strong>{shot.name}</strong>
                        <small>{shot.camera_framing}</small>
                        <small>
                          {shot.duration_seconds != null
                            ? `${shot.duration_seconds}s`
                            : "—"}
                        </small>
                        {shot.focus_character && (
                          <small className="production-shot-focus">
                            Focus: {shot.focus_character.name}
                          </small>
                        )}
                      </button>
                    ))}
                  </div>
                )}

                {shotLoading ? (
                  <div className="build-studio-loading">
                    Loading shot…
                  </div>
                ) : (
                  shotDetail && (
                    <div className="production-inspector">
                      <h3>{shotDetail.name}</h3>

                      <div className="production-inspector-refs">
                        {shotDetail.scene && (
                          <p>
                            <Badge tone="brand">Scene</Badge>{" "}
                            <RefChip ref={shotDetail.scene} />
                          </p>
                        )}
                        {shotDetail.sequence && (
                          <p>
                            <Badge tone="neutral">Sequence</Badge>{" "}
                            {shotDetail.sequence.name}
                          </p>
                        )}
                        {shotDetail.focus_character ? (
                          <p>
                            <Badge tone="success">Focus Character</Badge>{" "}
                            <RefChip ref={shotDetail.focus_character} />
                          </p>
                        ) : (
                          <p className="scene-explorer-unresolved">
                            No focus character -- an establishing/wide/
                            ensemble shot.
                          </p>
                        )}
                      </div>

                      <dl className="production-shot-facts">
                        <dt>Transition</dt>
                        <dd>{shotDetail.transition || "—"}</dd>
                        <dt>Motion</dt>
                        <dd>{shotDetail.motion || "—"}</dd>
                        <dt>Dialogue Reference</dt>
                        <dd>{shotDetail.dialogue_reference || "—"}</dd>
                      </dl>

                      {shotDetail.assets_used.length > 0 && (
                        <div>
                          <h4>Assets Used</h4>
                          <div className="scene-explorer-chip-list">
                            {shotDetail.assets_used.map((asset) => (
                              <RefChip key={asset.id} ref={asset} />
                            ))}
                          </div>
                        </div>
                      )}

                      <ArtifactPanel
                        readme={shotDetail.readme}
                        productionElement={shotDetail.production_element}
                      />
                    </div>
                  )
                )}
              </>
            )}

            {subView === "page-spread" &&
              (sceneDetail.pages.length === 0 ? (
                <StatusMessage tone="info">
                  No Pages authored for this Scene yet.
                </StatusMessage>
              ) : (
                <>
                  <div className="production-page-spread">
                    {sceneDetail.pages.map((page) => (
                      <button
                        key={page.id}
                        type="button"
                        className={
                          "production-page-card" +
                          (page.id === selectedPageId ? " active" : "")
                        }
                        onClick={() => setSelectedPageId(page.id)}
                      >
                        <span className="production-shot-number">
                          Page {page.page_number}
                        </span>
                        <strong>{page.name}</strong>
                        <small>{page.layout}</small>
                        <small>
                          {page.panel_count != null
                            ? `${page.panel_count} panels`
                            : "—"}
                        </small>
                      </button>
                    ))}
                  </div>

                  {pageLoading ? (
                    <div className="build-studio-loading">
                      Loading page…
                    </div>
                  ) : (
                    pageDetail && (
                      <div className="production-inspector">
                        <h3>{pageDetail.name}</h3>

                        {pageDetail.scene && (
                          <p>
                            <Badge tone="brand">Scene</Badge>{" "}
                            <RefChip ref={pageDetail.scene} />
                          </p>
                        )}

                        <dl className="production-shot-facts">
                          <dt>Reading Flow</dt>
                          <dd>{pageDetail.reading_flow || "—"}</dd>
                          <dt>Page Turn</dt>
                          <dd>{pageDetail.page_turn || "—"}</dd>
                          <dt>Illustration Prompt</dt>
                          <dd>{pageDetail.illustration_prompt || "—"}</dd>
                        </dl>

                        <ArtifactPanel
                          readme={pageDetail.readme}
                          productionElement={pageDetail.production_element}
                        />
                      </div>
                    )
                  )}
                </>
              ))}

            {subView === "assets" &&
              (assetsLoading ? (
                <div className="build-studio-loading">Loading assets…</div>
              ) : !assets || assets.length === 0 ? (
                <StatusMessage tone="info">
                  No Asset entities found in the Canon.
                </StatusMessage>
              ) : (
                <>
                  <table className="production-asset-table">
                    <thead>
                      <tr>
                        <th>Name</th>
                        <th>Type</th>
                        <th>Reusable</th>
                        <th>Used By</th>
                      </tr>
                    </thead>
                    <tbody>
                      {assets.map((asset) => (
                        <tr
                          key={asset.id}
                          className={
                            asset.id === selectedAssetId ? "active" : ""
                          }
                          onClick={() => setSelectedAssetId(asset.id)}
                        >
                          <td>{asset.name}</td>
                          <td>{asset.asset_type || "—"}</td>
                          <td>{asset.reusable ? "Yes" : "No"}</td>
                          <td>{asset.used_by_count}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>

                  {assetLoading ? (
                    <div className="build-studio-loading">
                      Loading asset…
                    </div>
                  ) : (
                    assetDetail && (
                      <div className="production-inspector">
                        <h3>{assetDetail.name}</h3>

                        <dl className="production-shot-facts">
                          <dt>Description</dt>
                          <dd>{assetDetail.description || "—"}</dd>
                          <dt>Sound Cue</dt>
                          <dd>{assetDetail.sound_cue || "—"}</dd>
                        </dl>

                        <h4>Used By</h4>
                        {assetDetail.used_by.length === 0 ? (
                          <p className="scene-explorer-unresolved">
                            Not yet referenced by any Shot or Page.
                          </p>
                        ) : (
                          <div className="scene-explorer-chip-list">
                            {assetDetail.used_by.map((user) => (
                              <RefChip key={user.id} ref={user} />
                            ))}
                          </div>
                        )}

                        <ArtifactPanel
                          readme={assetDetail.readme}
                          productionElement={assetDetail.production_element}
                        />
                      </div>
                    )
                  )}
                </>
              ))}
          </>
        ) : (
          <p>Select a scene from the list.</p>
        )}
      </Card>
    </div>
  );
}
