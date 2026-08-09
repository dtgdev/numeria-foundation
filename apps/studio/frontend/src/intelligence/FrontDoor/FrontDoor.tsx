import { useCallback, useMemo, useState } from "react";

import { useStudio } from "../../hooks";
import { navigate } from "../../app/router";
import { resolveDraftInventory } from "../../workflow";
import type { WorkInProgress } from "../../workflow";
import {
  getProductionPlan,
  getReleaseReadiness,
} from "../../api/productionStudio";
import type { ProductionPlan, ReleaseReadiness } from "../../api/productionStudio";

import { parseIntent, resolveIntent } from "./intentResolver";
import type { FrontDoorResult, FrontDoorResultItem, ResolvedIntent } from "./intentResolver";

import { Badge, Button, EmptyState } from "../../components/ui";

import "./FrontDoor.css";

/**
 * v7.3.0 -- "Intelligent Studio Front Door". The PRD's central ask,
 * scoped to what's real: one calm entry point with a single intent
 * box ("Ask Numeria anything...") and a small "Continue creating"
 * section, both answered from the same Canon graph and the same
 * deterministic resolvers (`src/workflow/`) every Studio already
 * reads from -- never a second, independent calculation.
 *
 * What this release deliberately is NOT (see
 * docs/architecture/INTELLIGENT_STUDIO_FRONT_DOOR.md's Declined
 * section for the full reasoning): a chat app, a free-form
 * AI-understands-anything box, a replacement for Cosmos or the
 * existing Studio navigation, or a UI that exposes the Agent
 * Registry. The single input here resolves through
 * `intentResolver.ts` -- pattern matching over a bounded, enumerable
 * vocabulary, then real computation over already-loaded Canon data.
 * No network call happens just to understand what the creator typed.
 *
 * Mounted at `/` by `AppRouter.tsx` (see `app/router.ts`) --
 * `/universe` remains a first-class, undiminished path straight to
 * the Cosmos experience; nothing about Cosmos was removed or
 * replaced, only which URL is the default landing.
 */
export default function FrontDoor() {
  const { entities, loading, error, loadStudio, selectEntity, setActiveSection } = useStudio();

  const [input, setInput] = useState("");
  const [lastIntent, setLastIntent] = useState<ResolvedIntent | null>(null);
  const [result, setResult] = useState<FrontDoorResult | null>(null);
  const [enrichment, setEnrichment] = useState<Map<string, ProductionPlan>>(new Map());
  const [readiness, setReadiness] = useState<{ item: FrontDoorResultItem; readiness: ReleaseReadiness } | null>(null);
  const [enrichmentBusy, setEnrichmentBusy] = useState(false);

  const inventory = useMemo(() => resolveDraftInventory(entities), [entities]);
  const continueItems = useMemo(
    () => inventory.filter((item) => !item.complete).slice(0, 4),
    [inventory],
  );

  const productionByBookId = useMemo(() => {
    const map = new Map<string, string>();
    for (const entity of entities) {
      if (entity.type !== "Production") continue;
      const bookId = (entity.data.book as { id?: unknown } | undefined)?.id;
      if (typeof bookId === "string") map.set(bookId, entity.id);
    }
    return map;
  }, [entities]);

  const goTo = useCallback(
    (section: FrontDoorResultItem["targetSection"], entityId: string | null) => {
      selectEntity(entityId);
      setActiveSection(section);
      navigate(`/${section}`);
    },
    [selectEntity, setActiveSection],
  );

  const enrichBookPercent = useCallback(
    async (items: FrontDoorResultItem[]) => {
      const bookItems = items.filter((item) => productionByBookId.has(item.id));
      if (bookItems.length === 0) return;
      setEnrichmentBusy(true);
      const next = new Map(enrichment);
      await Promise.all(
        bookItems.map(async (item) => {
          const productionId = productionByBookId.get(item.id);
          if (!productionId || next.has(productionId)) return;
          try {
            const plan = await getProductionPlan(productionId);
            next.set(productionId, plan);
          } catch {
            // Honest silence -- if the real plan can't be fetched, the
            // item keeps its Workflow Engine stage label instead of a
            // fabricated percentage.
          }
        }),
      );
      setEnrichment(next);
      setEnrichmentBusy(false);
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [productionByBookId],
  );

  const runIntent = useCallback(
    (text: string) => {
      const intent = parseIntent(text, lastIntent);
      const resolved = resolveIntent(intent, entities);
      setLastIntent(intent);
      setResult(resolved);
      setReadiness(null);
      if (resolved.kind === "list") void enrichBookPercent(resolved.items);
      if (intent.type === "PUBLISH_READINESS" && resolved.items[0]) {
        const item = resolved.items[0];
        const productionId = productionByBookId.get(item.id);
        if (productionId) {
          void getReleaseReadiness(productionId)
            .then((r) => setReadiness({ item, readiness: r }))
            .catch(() => setReadiness(null));
        }
      }
    },
    [entities, enrichBookPercent, lastIntent, productionByBookId],
  );

  const handleSubmit = useCallback(() => {
    if (!input.trim()) return;
    runIntent(input);
  }, [input, runIntent]);

  const handleChip = useCallback(
    (text: string) => {
      setInput(text);
      runIntent(text);
    },
    [runIntent],
  );

  const handleContinueItem = useCallback(
    (item: WorkInProgress) => {
      goTo(item.deepLink.section, item.deepLink.entityId ?? item.entity.id);
    },
    [goTo],
  );

  const handleResultAction = useCallback(
    (item: FrontDoorResultItem) => {
      goTo(item.targetSection, item.targetEntityId);
    },
    [goTo],
  );

  if (loading) {
    return (
      <div className="front-door-state" role="status">
        <p className="front-door-mark">Numeria</p>
        <p className="front-door-message">Checking where you left off&hellip;</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="front-door-state front-door-state-error" role="alert">
        <p className="front-door-mark">Numeria</p>
        <p className="front-door-message">I couldn&rsquo;t load the universe.</p>
        <div className="front-door-actions">
          <Button onClick={() => void loadStudio()}>Try Again</Button>
          <Button variant="secondary" onClick={() => navigate("/studio")}>
            Enter Studio
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="front-door">
      <header className="front-door-header">
        <p className="front-door-mark">Numeria</p>
        <p className="front-door-tagline">Tell Numeria what you want. Numeria figures out the rest.</p>
      </header>

      <div className="front-door-input-row">
        <input
          type="text"
          className="front-door-input"
          placeholder="Ask Numeria anything..."
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") handleSubmit();
          }}
          aria-label="Ask Numeria anything"
        />
        <Button onClick={handleSubmit}>Ask</Button>
      </div>

      <div className="front-door-chips" role="list" aria-label="Suggested questions">
        {SUGGESTED_PROMPTS.map((prompt) => (
          <button
            key={prompt}
            type="button"
            className="front-door-chip"
            role="listitem"
            onClick={() => handleChip(prompt)}
          >
            {prompt}
          </button>
        ))}
      </div>

      {result && (
        <section className="front-door-results" aria-live="polite">
          <p className="front-door-results-summary">{result.summary}</p>
          {enrichmentBusy && <p className="front-door-enriching">Checking real production status&hellip;</p>}
          {readiness && (
            <div className="front-door-readiness">
              <p>
                {readiness.readiness.ready
                  ? `${readiness.item.title} is ready for publication. This will publish the current approved production.`
                  : `${readiness.item.title} isn't ready to publish yet.`}
              </p>
              <ul>
                {readiness.readiness.gates.map((gate) => (
                  <li key={gate.name} className={gate.passed ? "gate-passed" : "gate-pending"}>
                    {gate.name}: {gate.passed ? "ready" : gate.reason}
                  </li>
                ))}
              </ul>
              {readiness.readiness.ready && (
                <Button onClick={() => goTo(readiness.item.targetSection, readiness.item.targetEntityId)}>
                  Publish
                </Button>
              )}
            </div>
          )}
          {result.items.length > 0 && (
            <ul className="front-door-result-list">
              {result.items.map((item) => {
                const productionId = productionByBookId.get(item.id);
                const plan = productionId ? enrichment.get(productionId) : undefined;
                return (
                  <li key={item.id} className="front-door-result-card">
                    <div className="front-door-result-copy">
                      <span className="front-door-result-title">{item.title}</span>
                      <span className="front-door-result-subtitle">{item.subtitle}</span>
                      <span className="front-door-result-status">
                        <Badge tone={item.complete ? "success" : "brand"}>{item.statusLabel}</Badge>
                        {plan && (
                          <span className="front-door-result-percent">
                            {plan.completion_percent}% complete
                          </span>
                        )}
                      </span>
                      <span className="front-door-result-detail">{item.detail}</span>
                    </div>
                    <div className="front-door-result-side">
                      <Button onClick={() => handleResultAction(item)}>
                        {item.complete ? "View" : item.actionLabel}
                      </Button>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      )}

      <section className="front-door-continue">
        <h2 className="front-door-section-heading">Continue creating</h2>
        {continueItems.length === 0 ? (
          <EmptyState
            icon="✨"
            title="Everything is caught up."
            description="Ask Numeria to create a new character or book to start something new."
          />
        ) : (
          <ul className="front-door-continue-list">
            {continueItems.map((item) => {
              const productionId = productionByBookId.get(item.entity.id);
              const plan = productionId ? enrichment.get(productionId) : undefined;
              return (
                <li key={`${item.kind}-${item.entity.id}`} className="front-door-continue-card">
                  <div className="front-door-continue-copy">
                    <span className="front-door-continue-title">{item.title}</span>
                    <span className="front-door-continue-subtitle">{item.subtitle}</span>
                    <span className="front-door-continue-next">
                      Next: {item.stageLabel}
                      {plan && ` (${plan.completion_percent}% complete)`}
                    </span>
                  </div>
                  <Button onClick={() => handleContinueItem(item)}>Continue</Button>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      <footer className="front-door-footer">
        <button type="button" className="front-door-link" onClick={() => navigate("/universe")}>
          Explore the Cosmos
        </button>
        <button type="button" className="front-door-link" onClick={() => navigate("/studio")}>
          Open Studio navigation
        </button>
      </footer>
    </div>
  );
}

const SUGGESTED_PROMPTS = [
  "What should I work on today?",
  "Show me all characters",
  "What's blocking me?",
  "Continue Vector",
  "Show me all books",
  "Characters missing voice",
];
