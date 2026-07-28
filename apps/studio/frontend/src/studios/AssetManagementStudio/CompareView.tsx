import { useEffect, useState } from "react";

import { mediaUrl } from "../../api/media";
import { compareArtworkTakes, type AssetCompareResponse, type AssetDetail } from "../../api/asset-management";

interface CompareViewProps {
  takeA: string;
  takeB: string;
  onClose: () => void;
}

function flatten(prefix: string, value: unknown, out: Record<string, string>) {
  if (value === null || value === undefined) {
    out[prefix] = "Not available";
    return;
  }
  if (typeof value === "object" && !Array.isArray(value)) {
    for (const [key, nested] of Object.entries(value as Record<string, unknown>)) {
      flatten(prefix ? `${prefix}.${key}` : key, nested, out);
    }
    return;
  }
  out[prefix] = Array.isArray(value) ? JSON.stringify(value) : String(value);
}

function diffKeys(a: AssetDetail, b: AssetDetail): Set<string> {
  const flatA: Record<string, string> = {};
  const flatB: Record<string, string> = {};
  flatten("", { generation: a.generation, status: a.status, model: a.model, provider_id: a.provider_id }, flatA);
  flatten("", { generation: b.generation, status: b.status, model: b.model, provider_id: b.provider_id }, flatB);

  const keys = new Set([...Object.keys(flatA), ...Object.keys(flatB)]);
  const different = new Set<string>();
  for (const key of keys) {
    if (flatA[key] !== flatB[key]) different.add(key);
  }
  return different;
}

/** Read-only side-by-side comparison of two `ArtworkTake`s -- images
 * rendered simultaneously, metadata differences highlighted. No pixel
 * diff, no AI analysis, per spec. */
export function CompareView({ takeA, takeB, onClose }: CompareViewProps) {
  const [data, setData] = useState<AssetCompareResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setData(null);
    setError(null);

    compareArtworkTakes(takeA, takeB)
      .then((response) => {
        if (!cancelled) setData(response);
      })
      .catch((fetchError: Error) => {
        if (!cancelled) setError(fetchError.message);
      });

    return () => {
      cancelled = true;
    };
  }, [takeA, takeB]);

  const different = data ? diffKeys(data.take_a, data.take_b) : new Set<string>();

  function renderColumn(asset: AssetDetail) {
    const rows: [string, unknown][] = [
      ["status", asset.status],
      ["provider_id", asset.provider_id],
      ["model", asset.model],
      ["generation.requested_at", asset.generation["requested_at"]],
      ["generation.generation_params", asset.generation["generation_params"]],
      [
        "generation.provider_metadata.output_checksum",
        (asset.generation["provider_metadata"] as Record<string, unknown> | undefined)?.[
          "output_checksum"
        ],
      ],
    ];

    return (
      <div className="asset-compare-column">
        <img src={mediaUrl("artwork-take", asset.id)} alt={asset.name} />
        <h4>{asset.name}</h4>
        <table className="asset-compare-table">
          <tbody>
            {rows.map(([key, value]) => (
              <tr key={key} className={different.has(key) ? "asset-compare-diff" : ""}>
                <td>{key}</td>
                <td>{value === null || value === undefined || value === "" ? "Not available" : String(value)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }

  return (
    <div className="asset-compare-overlay">
      <div className="asset-compare-panel">
        <header className="asset-compare-header">
          <h3>Compare Versions</h3>
          <button type="button" onClick={onClose}>
            Close
          </button>
        </header>
        {error && <p className="asset-detail-error">{error}</p>}
        {data && (
          <div className="asset-compare-columns">
            {renderColumn(data.take_a)}
            {renderColumn(data.take_b)}
          </div>
        )}
      </div>
    </div>
  );
}

export default CompareView;
