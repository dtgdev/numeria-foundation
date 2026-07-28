import { useEffect, useState } from "react";

import "./GenerationProvidersStudio.css";

import {
  fetchGenerationProviders,
  type GenerationProvidersResponse,
} from "../../api/generationProviders";
import { Badge, Icon, type BadgeTone, type IconName } from "../../components/ui";

const DOMAIN_LABELS: Record<string, string> = {
  artwork: "Artwork",
  voice: "Voice",
  animation: "Animation",
  video: "Video",
  music: "Music",
  book_rendering: "Book Rendering",
};

/** v0.98.2 -- maps the three statuses the backend now distinguishes
 * (`Ready`, `Configured`, `Unavailable`) onto the shared design
 * system's `Badge` tone + `Icon` glyph, per the reviewer's "compact
 * status badges" suggestion, rather than the bespoke dot/badge CSS
 * v0.98.1 introduced. "Configured" means `numeria.yaml` names a
 * preferred provider for this domain but it isn't currently
 * resolvable (e.g. missing credentials); "Unavailable" means no
 * preference is set at all. */
function statusPresentation(status: string): { tone: BadgeTone; icon: IconName } {
  if (status === "Ready") return { tone: "success", icon: "check" };
  if (status === "Configured") return { tone: "warning", icon: "circle" };
  return { tone: "neutral", icon: "circle" };
}

/** v0.96.0 -- "Creative Generation Provider Framework". Read-only:
 * lists every generation domain's currently-resolved default provider
 * (config-driven via `numeria.yaml`'s `generation:` block, falling
 * back to the first registered provider supporting that domain) and
 * every registered provider's advertised capabilities. No provider
 * editing here yet, per spec -- that's `forge generation provider
 * set`, a CLI-only surface in this release. */
export function GenerationProvidersStudio() {
  const [data, setData] = useState<GenerationProvidersResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;

    fetchGenerationProviders()
      .then((response) => {
        if (!cancelled) setData(response);
      })
      .catch((fetchError: Error) => {
        if (!cancelled) setError(fetchError.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div className="generation-providers-studio">
      <header className="generation-providers-header">
        <h1>Generation Providers</h1>
        <p>
          Every creative-generation domain's currently active provider.
          The Canon never stores which engine produced a take -- this
          page reads it from the runtime registry and{" "}
          <code>numeria.yaml</code>, not from Canon.
        </p>
      </header>

      {loading && <p className="generation-providers-status">Loading...</p>}
      {error && (
        <p className="generation-providers-status generation-providers-error">
          {error}
        </p>
      )}

      {data && (
        <>
          <div className="generation-providers-domain-grid">
            {data.domains.map((domain) => {
              const { tone, icon } = statusPresentation(domain.status);
              return (
                <div key={domain.domain} className="generation-providers-domain-card">
                  <h2>{DOMAIN_LABELS[domain.domain] ?? domain.domain}</h2>
                  <Badge tone={tone} className="generation-providers-status-badge">
                    <Icon name={icon} size={12} />
                    {domain.status}
                  </Badge>
                  <dl className="generation-providers-meta">
                    <div className="generation-providers-meta-row">
                      <dt>Provider</dt>
                      <dd>{domain.provider_id ?? "—"}</dd>
                    </div>
                    <div className="generation-providers-meta-row">
                      <dt>Version</dt>
                      <dd>{domain.provider_version ?? "—"}</dd>
                    </div>
                  </dl>
                  {domain.status === "Ready" && domain.configured && (
                    <small className="generation-providers-configured-note">
                      configured in numeria.yaml
                    </small>
                  )}
                </div>
              );
            })}
          </div>

          <section className="generation-providers-registered">
            <h2>Registered Providers</h2>
            <table className="generation-providers-table">
              <thead>
                <tr>
                  <th>Provider ID</th>
                  <th>Version</th>
                  <th>Domains</th>
                  <th>Seed</th>
                  <th>Max Resolution</th>
                </tr>
              </thead>
              <tbody>
                {data.registered_providers.map((provider) => {
                  const domains = Object.entries(DOMAIN_LABELS)
                    .filter(([key]) => (provider.capabilities as never)[key])
                    .map(([, label]) => label);
                  return (
                    <tr key={provider.provider_id}>
                      <td>{provider.provider_id}</td>
                      <td>{provider.provider_version}</td>
                      <td>{domains.join(", ") || "—"}</td>
                      <td>{provider.capabilities.supports_seed ? "Yes" : "No"}</td>
                      <td>
                        {provider.capabilities.max_resolution
                          ? provider.capabilities.max_resolution.join("x")
                          : "—"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </section>
        </>
      )}
    </div>
  );
}

export default GenerationProvidersStudio;
