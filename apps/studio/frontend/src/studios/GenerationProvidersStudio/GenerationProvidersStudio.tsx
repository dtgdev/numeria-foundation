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

/** v0.98.2 -- maps the statuses the backend distinguishes onto the
 * shared design system's `Badge` tone + `Icon` glyph, per the
 * reviewer's "compact status badges" suggestion, rather than the
 * bespoke dot/badge CSS v0.98.1 introduced. "Configured" means
 * `numeria.yaml` names a preferred provider for this domain but it
 * isn't currently resolvable (e.g. missing credentials); "Unavailable"
 * means no preference is set at all and nothing registered is ready
 * either.
 *
 * v1.6.3 -- "Real Provider Readiness" adds "Not Ready": a domain that
 * *does* have a resolved default provider (registered, and either
 * explicitly configured or the best available candidate), but that
 * provider's own `readiness()` came back `False` -- distinct from
 * "Configured" (no explicit preference at all) and worth its own
 * red/danger treatment per the spec's own red/yellow/green
 * readiness-signaling language, rather than falling through to the
 * generic neutral tone every unrecognized status used to get. */
function statusPresentation(status: string): { tone: BadgeTone; icon: IconName } {
  if (status === "Ready") return { tone: "success", icon: "check" };
  if (status === "Not Ready") return { tone: "danger", icon: "close" };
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
            <p className="generation-providers-registered-intro">
              Every provider actually registered in this process, whether
              or not it's currently ready to generate -- a provider can be
              registered but unready (missing credentials, disabled, or
              misconfigured); this dashboard shows that honestly rather
              than only listing providers that already work.
            </p>
            <div className="generation-providers-card-grid">
              {data.registered_providers.map((provider) => {
                const domains = Object.entries(DOMAIN_LABELS)
                  .filter(([key]) => (provider.capabilities as never)[key])
                  .map(([, label]) => label);
                const { tone, icon } = statusPresentation(
                  provider.ready ? "Ready" : "Not Ready",
                );
                const outputConfig = Object.entries(provider.output_config).filter(
                  ([, value]) => value !== null,
                );

                return (
                  <div
                    key={provider.provider_id}
                    className="generation-providers-provider-card"
                  >
                    <div className="generation-providers-provider-card-header">
                      <h3>{provider.display_name || provider.provider_id}</h3>
                      <Badge tone={tone} className="generation-providers-status-badge">
                        <Icon name={icon} size={12} />
                        {provider.ready ? "Ready" : "Not Ready"}
                      </Badge>
                    </div>

                    <dl className="generation-providers-meta">
                      <div className="generation-providers-meta-row">
                        <dt>Provider ID</dt>
                        <dd><code>{provider.provider_id}</code></dd>
                      </div>
                      <div className="generation-providers-meta-row">
                        <dt>Type</dt>
                        <dd>
                          {provider.provider_kind === "placeholder"
                            ? "Offline Placeholder"
                            : "Real Provider"}
                        </dd>
                      </div>
                      <div className="generation-providers-meta-row">
                        <dt>Version</dt>
                        <dd>{provider.provider_version}</dd>
                      </div>
                      <div className="generation-providers-meta-row">
                        <dt>Domains</dt>
                        <dd>{domains.join(", ") || "—"}</dd>
                      </div>
                      <div className="generation-providers-meta-row">
                        <dt>Registered</dt>
                        <dd>{provider.registered ? "Yes" : "No"}</dd>
                      </div>
                      <div className="generation-providers-meta-row">
                        <dt>Enabled</dt>
                        <dd>{provider.enabled ? "Yes" : "No"}</dd>
                      </div>
                      <div className="generation-providers-meta-row">
                        <dt>Credentials</dt>
                        {/* v1.6.3 Security Requirement: only ever a
                            boolean -- the credential value itself is
                            never present anywhere in this response. */}
                        <dd>{provider.credentials_available ? "Available" : "Unavailable"}</dd>
                      </div>
                      <div className="generation-providers-meta-row">
                        <dt>Default</dt>
                        <dd>{provider.default ? "Yes" : "No"}</dd>
                      </div>
                      <div className="generation-providers-meta-row">
                        <dt>Seed Support</dt>
                        <dd>{provider.capabilities.supports_seed ? "Yes" : "No"}</dd>
                      </div>
                      <div className="generation-providers-meta-row">
                        <dt>Reference Images</dt>
                        <dd>{provider.capabilities.supports_reference_images ? "Yes" : "No"}</dd>
                      </div>
                      <div className="generation-providers-meta-row">
                        <dt>Max Resolution</dt>
                        <dd>
                          {provider.capabilities.max_resolution
                            ? provider.capabilities.max_resolution.join("x")
                            : "—"}
                        </dd>
                      </div>
                    </dl>

                    {outputConfig.length > 0 && (
                      <div className="generation-providers-output-config">
                        <h4>Output Configuration</h4>
                        <dl className="generation-providers-meta">
                          {outputConfig.map(([key, value]) => (
                            <div key={key} className="generation-providers-meta-row">
                              <dt>{key}</dt>
                              <dd>{String(value)}</dd>
                            </div>
                          ))}
                        </dl>
                      </div>
                    )}

                    {provider.diagnostics.length > 0 && (
                      <div className="generation-providers-diagnostics">
                        <h4>Diagnostics</h4>
                        <ul>
                          {provider.diagnostics.map((diagnostic) => (
                            <li key={diagnostic.code}>{diagnostic.message}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </section>
        </>
      )}
    </div>
  );
}

export default GenerationProvidersStudio;
