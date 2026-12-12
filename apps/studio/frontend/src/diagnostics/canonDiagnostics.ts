/** Canon-Safe Story Workspace (requirements rev 3 §6, plan rev 4
 * Phase 6). Non-sensitive frontend diagnostics for failed entity
 * loads, unresolved relationships, duplicate IDs and ambiguous
 * search / resume / featured results.
 *
 * The app had no frontend diagnostics pattern to reuse, so this is a
 * deliberately tiny one: a bounded in-memory buffer plus one
 * structured `console.info` line per record. Records carry Canon IDs,
 * a category and a state only -- never story text, prompts, titles or
 * image contents. Nothing is sent over the network. */

export type CanonDiagnosticCategory =
  | "entity_load_failed"
  | "unresolved_relationship"
  | "ambiguous_id"
  | "ambiguous_search"
  | "ambiguous_resume"
  | "featured_choice"
  | "missing_resume_target";

export interface CanonDiagnosticRecord {
  at: string;
  category: CanonDiagnosticCategory;
  ids: string[];
  state: string;
}

const MAX_RECORDS = 200;
const buffer: CanonDiagnosticRecord[] = [];
let lastKey = "";

export function recordCanonDiagnostic(
  category: CanonDiagnosticCategory,
  ids: string[],
  state: string,
): void {
  const record: CanonDiagnosticRecord = {
    at: new Date().toISOString(),
    category,
    ids: [...ids].sort(),
    state,
  };
  // Skip immediate repeats (React re-renders) so the log stays readable.
  const key = `${record.category}|${record.ids.join(",")}|${record.state}`;
  if (key === lastKey) return;
  lastKey = key;

  buffer.push(record);
  if (buffer.length > MAX_RECORDS) buffer.splice(0, buffer.length - MAX_RECORDS);
  if (typeof console !== "undefined") {
    console.info("[canon-diagnostic]", JSON.stringify(record));
  }
}

export function recentCanonDiagnostics(): readonly CanonDiagnosticRecord[] {
  return buffer;
}

/** Tied hero resume (plan rev 4, Phase 3/6): the resolver returned an
 * explicit choice instead of naming one Book. Records the hero and
 * candidate Book IDs only. Accepts any recommendation-shaped value so
 * this module stays independent of the workflow types. */
export function recordResumeTie(
  heroId: string,
  recommendation: { actionId: string; choices?: { id: string }[] } | null | undefined,
): void {
  if (!recommendation || recommendation.actionId !== "hero.choose-book") return;
  recordCanonDiagnostic(
    "ambiguous_resume",
    [heroId, ...(recommendation.choices ?? []).map((choice) => choice.id)],
    `hero_resume_tie ${recommendation.choices?.length ?? 0} books`,
  );
}
