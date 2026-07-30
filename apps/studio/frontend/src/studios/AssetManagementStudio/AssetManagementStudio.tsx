import { useEffect, useMemo, useState } from "react";

import "./AssetManagementStudio.css";

import { mediaUrl } from "../../api/media";
import { useStudio } from "../../hooks";
import {
  fetchArtworkTakes,
  fetchArtworkTake,
  fetchProductionDashboard,
  type AssetDetail,
  type AssetSummary,
  type ProductionDashboardResponse,
} from "../../api/asset-management";
import { AssetDetailPanel } from "./AssetDetailPanel";
import { CompareView } from "./CompareView";

const STATUS_LABELS: Record<string, string> = {
  published: "Published",
  approved: "Approved",
  rejected: "Rejected",
  draft: "Draft",
};

// v1.6.7 -- "Asset Kind Badge". The two real slot kinds this
// Foundation's ArtworkTake pipeline distinguishes today (see
// AssetSummary.artwork_kind's own doc comment): a Character portrait/
// turnaround/etc. take, or a v1.6.6 Scene Illustration take.
const KIND_LABELS: Record<string, string> = {
  character: "Character",
  scene: "Scene",
};

interface Filters {
  status: string;
  provider_id: string;
  model: string;
  artwork_kind: string;
  character_id: string;
  book_id: string;
  production_id: string;
}

const EMPTY_FILTERS: Filters = {
  status: "",
  provider_id: "",
  model: "",
  artwork_kind: "",
  character_id: "",
  book_id: "",
  production_id: "",
};

function uniqueSorted(values: (string | null)[]): string[] {
  return Array.from(new Set(values.filter((value): value is string => Boolean(value)))).sort();
}

/** v0.98.0 -- "Production Asset Management Studio". Lightroom, not
 * Photoshop: browse every generated `ArtworkTake`, inspect its full
 * provenance, compare versions, see a Production's missing-asset
 * dashboard, and perform existing lifecycle actions -- all a
 * presentation layer over `/api/asset-management` and
 * `/api/artwork-authoring`, no business logic duplicated here. */
export function AssetManagementStudio() {
  const [assets, setAssets] = useState<AssetSummary[] | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  // v0.99.0 -- if the user arrived here via a Production Workspace
  // Pipeline Card ("Open Assets Studio ->"), `activeProductionId`
  // (StudioContext, mirrors `activeWorkspaceId`/`activeProjectId`)
  // already names the Production they were looking at -- seed the
  // existing `production_id` filter with it instead of opening on an
  // unfiltered "everything" view. Purely an initial value: the user
  // can still clear/change the filter afterward like any other.
  const { activeProductionId, refreshStudio } = useStudio();
  const [filters, setFilters] = useState<Filters>(() => ({
    ...EMPTY_FILTERS,
    production_id: activeProductionId ?? "",
  }));

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedDetail, setSelectedDetail] = useState<AssetDetail | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);

  const [compareTarget, setCompareTarget] = useState<{ a: string; b: string } | null>(null);
  const [compareSource, setCompareSource] = useState<string | null>(null);

  const [dashboardOpen, setDashboardOpen] = useState(false);
  const [dashboard, setDashboard] = useState<ProductionDashboardResponse | null>(null);
  const [dashboardError, setDashboardError] = useState<string | null>(null);

  function refreshList() {
    setLoading(true);
    setListError(null);
    fetchArtworkTakes()
      .then((response) => {
        setAssets(response);
        if (!selectedId && response.length > 0) {
          setSelectedId(response[0].id);
        }
      })
      .catch((error: Error) => setListError(error.message))
      .finally(() => setLoading(false));
  }

  useEffect(refreshList, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!selectedId) {
      setSelectedDetail(null);
      return;
    }
    let cancelled = false;
    setDetailError(null);
    fetchArtworkTake(selectedId)
      .then((detail) => {
        if (!cancelled) setSelectedDetail(detail);
      })
      .catch((error: Error) => {
        if (!cancelled) setDetailError(error.message);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  const options = useMemo(() => {
    const list = assets ?? [];
    return {
      statuses: uniqueSorted(list.map((asset) => asset.status)),
      providers: uniqueSorted(list.map((asset) => asset.provider_id)),
      models: uniqueSorted(list.map((asset) => asset.model)),
      kinds: uniqueSorted(list.map((asset) => asset.artwork_kind)),
      characters: uniqueSorted(list.map((asset) => asset.character_id)),
      books: uniqueSorted(list.map((asset) => asset.book_id)),
      productions: uniqueSorted(list.map((asset) => asset.production_id)),
    };
  }, [assets]);

  const filtered = useMemo(() => {
    const list = assets ?? [];
    return list.filter((asset) => {
      if (filters.status && asset.status !== filters.status) return false;
      if (filters.provider_id && asset.provider_id !== filters.provider_id) return false;
      if (filters.model && asset.model !== filters.model) return false;
      if (filters.artwork_kind && asset.artwork_kind !== filters.artwork_kind) return false;
      if (filters.character_id && asset.character_id !== filters.character_id) return false;
      if (filters.book_id && asset.book_id !== filters.book_id) return false;
      if (filters.production_id && asset.production_id !== filters.production_id) return false;
      return true;
    });
  }, [assets, filters]);

  function updateFilter<K extends keyof Filters>(key: K, value: string) {
    setFilters((prev) => ({ ...prev, [key]: value }));
  }

  function handleChanged() {
    refreshList();
    if (selectedId) {
      fetchArtworkTake(selectedId)
        .then(setSelectedDetail)
        .catch((error: Error) => setDetailError(error.message));
    }
    // v1.9.1 -- "Published Scene Artwork Propagation Fix". This
    // Studio's own `refreshList()` above only refetches its local
    // asset list, not the shared `StudioContext` entity set Book
    // Studio's own page-dependency view is derived from -- publishing
    // a Scene Illustration take from here (instead of Artwork
    // Studio's Generate panel) must refresh Canon exactly the same
    // way, or Book Studio would keep showing a stale take until some
    // unrelated action happened to trigger a refresh.
    void refreshStudio();
  }

  function openDashboard(productionId: string) {
    setDashboardOpen(true);
    setDashboard(null);
    setDashboardError(null);
    fetchProductionDashboard(productionId)
      .then(setDashboard)
      .catch((error: Error) => setDashboardError(error.message));
  }

  return (
    <div className="asset-management-studio">
      <header className="asset-management-header">
        <div>
          <h1>Production Assets</h1>
          <p>
            Every generated <code>ArtworkTake</code> in one place -- browse, inspect provenance,
            compare versions, and act, without leaving this Studio.
          </p>
        </div>
        {options.productions.length > 0 && (
          <div className="asset-dashboard-trigger">
            <select
              value=""
              onChange={(event) => {
                if (event.target.value) openDashboard(event.target.value);
              }}
            >
              <option value="">Missing Asset Dashboard...</option>
              {options.productions.map((productionId) => (
                <option key={productionId} value={productionId}>
                  {productionId}
                </option>
              ))}
            </select>
          </div>
        )}
      </header>

      {dashboardOpen && (
        <section className="asset-dashboard">
          <div className="asset-dashboard-title">
            <h3>Missing Asset Dashboard</h3>
            <button type="button" onClick={() => setDashboardOpen(false)}>
              Close
            </button>
          </div>
          {dashboardError && <p className="asset-detail-error">{dashboardError}</p>}
          {dashboard && (
            <div className="asset-dashboard-grid">
              <div className="asset-dashboard-card">
                <span className="asset-dashboard-number">{dashboard.overall_percent}%</span>
                <span>Production Completion</span>
              </div>
              <div className="asset-dashboard-card">
                <span className="asset-dashboard-number">{dashboard.total_assets}</span>
                <span>Total Assets</span>
              </div>
              <div className="asset-dashboard-card">
                <span className="asset-dashboard-number">{dashboard.published_assets}</span>
                <span>Published</span>
              </div>
              <div className="asset-dashboard-card">
                <span className="asset-dashboard-number">{dashboard.pending_assets}</span>
                <span>Pending</span>
              </div>
              {dashboard.missing.map((group) => (
                <div className="asset-dashboard-card asset-dashboard-card-missing" key={group.kind}>
                  <span className="asset-dashboard-number">{group.missing_count}</span>
                  <span>{group.label}</span>
                  {group.missing_items.length > 0 && (
                    <ul className="asset-dashboard-missing-list">
                      {group.missing_items.map((item) => (
                        <li key={item.id}>{item.label}</li>
                      ))}
                    </ul>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      <section className="asset-filter-toolbar">
        <select value={filters.status} onChange={(event) => updateFilter("status", event.target.value)}>
          <option value="">All statuses</option>
          {options.statuses.map((value) => (
            <option key={value} value={value}>
              {STATUS_LABELS[value] ?? value}
            </option>
          ))}
        </select>
        <select value={filters.provider_id} onChange={(event) => updateFilter("provider_id", event.target.value)}>
          <option value="">All providers</option>
          {options.providers.map((value) => (
            <option key={value} value={value}>
              {value}
            </option>
          ))}
        </select>
        <select value={filters.model} onChange={(event) => updateFilter("model", event.target.value)}>
          <option value="">All models</option>
          {options.models.map((value) => (
            <option key={value} value={value}>
              {value}
            </option>
          ))}
        </select>
        <select value={filters.artwork_kind} onChange={(event) => updateFilter("artwork_kind", event.target.value)}>
          <option value="">All kinds</option>
          {options.kinds.map((value) => (
            <option key={value} value={value}>
              {KIND_LABELS[value] ?? value}
            </option>
          ))}
        </select>
        <select value={filters.character_id} onChange={(event) => updateFilter("character_id", event.target.value)}>
          <option value="">All characters</option>
          {options.characters.map((value) => (
            <option key={value} value={value}>
              {value}
            </option>
          ))}
        </select>
        <select value={filters.book_id} onChange={(event) => updateFilter("book_id", event.target.value)}>
          <option value="">All books</option>
          {options.books.map((value) => (
            <option key={value} value={value}>
              {value}
            </option>
          ))}
        </select>
        <select value={filters.production_id} onChange={(event) => updateFilter("production_id", event.target.value)}>
          <option value="">All productions</option>
          {options.productions.map((value) => (
            <option key={value} value={value}>
              {value}
            </option>
          ))}
        </select>
        <button type="button" onClick={() => setFilters(EMPTY_FILTERS)}>
          Clear filters
        </button>
        <span className="asset-filter-count">{filtered.length} asset(s)</span>
      </section>

      {loading && <p className="asset-management-status">Loading...</p>}
      {listError && <p className="asset-management-status asset-detail-error">{listError}</p>}

      <div className="asset-management-body">
        <div className="asset-grid">
          {filtered.map((asset) => (
            <button
              type="button"
              key={asset.id}
              className={
                "asset-card" + (asset.id === selectedId ? " asset-card-selected" : "")
              }
              onClick={() => setSelectedId(asset.id)}
            >
              <div className="asset-card-thumb">
                <img src={mediaUrl("artwork-take", asset.id)} alt={asset.name} loading="lazy" />
              </div>
              <span className={`asset-status-badge asset-status-${asset.status}`}>
                {STATUS_LABELS[asset.status] ?? asset.status}
              </span>
              {asset.artwork_kind && (
                <span className={`asset-kind-badge asset-kind-${asset.artwork_kind}`}>
                  {KIND_LABELS[asset.artwork_kind] ?? asset.artwork_kind}
                </span>
              )}
              <span className="asset-card-name">{asset.name}</span>
              {compareSource && compareSource !== asset.id && (
                <span
                  className="asset-card-compare-target"
                  onClick={(event) => {
                    event.stopPropagation();
                    setCompareTarget({ a: compareSource, b: asset.id });
                    setCompareSource(null);
                  }}
                >
                  compare with this
                </span>
              )}
            </button>
          ))}
          {!loading && filtered.length === 0 && (
            <p className="asset-management-status">No assets match the current filters.</p>
          )}
        </div>

        <div className="asset-detail-column">
          {detailError && <p className="asset-detail-error">{detailError}</p>}
          {selectedDetail && (
            <AssetDetailPanel
              asset={selectedDetail}
              onSelectTake={setSelectedId}
              onCompareRequest={(takeId) => setCompareSource(takeId)}
              onChanged={handleChanged}
            />
          )}
          {!selectedDetail && !detailError && (
            <p className="asset-management-status">Select an asset to inspect it.</p>
          )}
        </div>
      </div>

      {compareSource && (
        <p className="asset-compare-hint">
          Comparing from <strong>{compareSource}</strong> -- click "compare with this" on another
          card, or{" "}
          <button type="button" onClick={() => setCompareSource(null)}>
            cancel
          </button>
          .
        </p>
      )}

      {compareTarget && (
        <CompareView
          takeA={compareTarget.a}
          takeB={compareTarget.b}
          onClose={() => setCompareTarget(null)}
        />
      )}
    </div>
  );
}

export default AssetManagementStudio;
